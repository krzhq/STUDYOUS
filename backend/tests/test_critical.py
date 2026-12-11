"""Real PostgreSQL integration checks; every run uses a fresh disposable database."""

import os
import subprocess
import sys
import uuid
from datetime import timedelta
from pathlib import Path
import psycopg
from psycopg import sql
import pytest
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.testing_database import test_database_config as database_config

values = dotenv_values(ROOT / ".env")
admin_args, database_url = database_config(values)
TEST_DB = "studyous_test_" + uuid.uuid4().hex[:12]
with psycopg.connect(**admin_args) as conn:
    conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(TEST_DB)))
os.environ["DATABASE_URL"] = database_url(TEST_DB)
os.environ["UPLOAD_DIR"] = str(ROOT / ".runtime/test-uploads" / TEST_DB)
os.environ["STORAGE_BACKEND"] = "local"
os.environ["FRONTEND_URL"] = ""
os.environ["COOKIE_SAMESITE"] = "strict"
os.environ["COOKIE_SECURE"] = "false"
os.environ["ALLOWED_ORIGINS"] = "http://localhost:8000,http://127.0.0.1:8000"
os.environ["JWT_SECRET"] = "studyous-isolated-tests-only-secret-32-plus"
os.environ["AI_API_KEY"] = ""
os.environ["SUPABASE_URL"] = ""
os.environ["SUPABASE_SECRET_KEY"] = ""
os.environ["SUPABASE_SERVICE_ROLE_KEY"] = ""
os.environ["PYTHONPATH"] = str(ROOT / "backend")
sys.path.insert(0, str(ROOT / "backend"))
subprocess.run(
    [sys.executable, "-m", "alembic", "-c", "backend/alembic.ini", "upgrade", "head"],
    cwd=ROOT,
    check=True,
    capture_output=True,
    env=os.environ.copy(),
)
from fastapi.testclient import TestClient
from app.main import app
from app.database import SessionLocal, engine
from app.models import StudySession, Room, Player, Answer, GameResult, RateBucket, now
from sqlalchemy import select, delete


@pytest.fixture(scope="session", autouse=True)
def cleanup():
    yield
    engine.dispose()
    with psycopg.connect(**admin_args) as conn:
        conn.execute(
            sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(TEST_DB))
        )


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def reset_test_rate_buckets():
    import time
    from app.services.matches import matches

    deadline = time.monotonic() + 5
    while matches.saving and time.monotonic() < deadline:
        time.sleep(0.01)
    with matches.lock:
        matches.rooms.clear()
        matches.pending.clear()
        matches.retry_at.clear()
    with SessionLocal() as db:
        db.execute(delete(RateBucket))
        db.commit()


def receive_room(ws, status):
    for _ in range(20):
        event = ws.receive_json()
        if event.get("type") == "room" and event["room"]["status"] == status:
            return event["room"]
    raise AssertionError("Expected room phase was not received")


@pytest.fixture
def tiny_pool():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    test_engine = create_engine(
        engine.url,
        pool_size=1,
        max_overflow=0,
        pool_timeout=0.25,
        connect_args={"prepare_threshold": None},
    )
    factory = sessionmaker(test_engine, expire_on_commit=False)
    try:
        yield test_engine, factory
    finally:
        test_engine.dispose()


def bind_test_sessions(monkeypatch, module, factory):
    monkeypatch.setattr(module, "SessionLocal", factory)


def test_pool_configuration_and_http_dependency_cleanup(client, monkeypatch, tiny_pool):
    from app import database

    assert engine.pool.size() == 5
    assert engine.pool._max_overflow == 5
    assert engine.pool.timeout() == 5
    assert engine.pool._recycle == 180
    with engine.connect() as connection:
        assert connection.connection.driver_connection.prepare_threshold is None
    user, headers = register(client)
    pool, factory = tiny_pool
    monkeypatch.setattr(database, "SessionLocal", factory)
    dependency = database.get_db()
    db = next(dependency)
    db.execute(select(1))
    assert pool.pool.checkedout() == 1
    with pytest.raises(RuntimeError, match="cancelled request"):
        dependency.throw(RuntimeError("cancelled request"))
    assert pool.pool.checkedout() == 0
    # Both normal and exception HTTP responses must return their checkout.
    for _ in range(4):
        assert client.get("/api/auth/me", headers=headers).status_code == 200
        assert client.get("/api/rooms/not-a-room", headers=headers).status_code == 404
        assert pool.pool.checkedout() == 0


def test_database_timeout_returns_503_without_invalidating_login(client, monkeypatch):
    from app.database import get_db
    from sqlalchemy.exc import TimeoutError as DatabaseTimeout

    user, headers = register(client)

    def unavailable():
        raise DatabaseTimeout("simulated pool pressure")

    with monkeypatch.context() as patch:
        patch.setitem(app.dependency_overrides, get_db, unavailable)
        response = client.get("/api/study/subjects", headers=headers)
        assert response.status_code == 503
        assert response.json()["detail"] == "database_unavailable"
        assert response.headers["retry-after"] == "2"
    assert client.get("/api/auth/me", headers=headers).json()["id"] == user["id"]


def test_async_database_guard_and_websocket_signature():
    import ast
    import asyncio
    import inspect
    from app import main, database

    assert list(inspect.signature(main.websocket).parameters) == ["ws"]
    for file in (ROOT / "backend/app").rglob("*.py"):
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            if isinstance(node, ast.AsyncFunctionDef):
                for call in ast.walk(node):
                    if isinstance(call, ast.Call):
                        assert not (
                            isinstance(call.func, ast.Name)
                            and call.func.id == "SessionLocal"
                        ), str(file)
                        assert not (
                            isinstance(call.func, ast.Attribute)
                            and isinstance(call.func.value, ast.Name)
                            and call.func.value.id == "db"
                        ), str(file)

    async def invalid_sql_context():
        with pytest.raises(RuntimeError, match="Synchronous SQL in event loop"):
            database.prohibit_event_loop_sql(None, None, None, None, None, None)

    asyncio.run(invalid_sql_context())


@pytest.mark.parametrize("source", ["presence", "clock"])
def test_slow_room_broadcast_releases_connection_before_network(
    client, monkeypatch, tiny_pool, source
):
    import asyncio
    import threading
    from collections import defaultdict
    from app import main
    from app.services import rooms as room_service, realtime

    host, headers = register(client, "teacher")
    game = create_game(client, headers)
    rid = client.post(
        "/api/rooms", headers=headers, json={"game_id": game["id"]}
    ).json()["id"]
    pool, factory = tiny_pool
    owner = threading.get_ident()
    bind_test_sessions(monkeypatch, main, factory)
    monkeypatch.setattr(
        realtime.hub, "connections", defaultdict(set, {host["id"]: {object()}})
    )
    if source == "clock":
        monkeypatch.setattr(main, "active_room_ids", lambda: [])
        from app.services.matches import matches

        with matches.lock:
            state = matches.rooms[rid]
            state.room.mode = "standing"
            state.room.status = "question"
            state.room.question_index = 0
            state.room.question_started = now()

    async def scenario():
        sending = asyncio.Event()
        blocked = asyncio.Event()

        async def slow_send(user_ids, payload):
            if threading.get_ident() != owner:
                return
            assert pool.pool.checkedout() == 0
            sending.set()
            await blocked.wait()

        monkeypatch.setattr(realtime.hub, "send", slow_send)

        async def tick_once():
            from app.database import run_db

            await realtime.publish(await run_db(main.tick_room_events, rid))

        task = asyncio.create_task(
            room_service.broadcast_presence(host["id"])
            if source == "presence"
            else tick_once()
        )
        try:
            await asyncio.wait_for(sending.wait(), 3)

            # While the socket is stalled, the only connection and row lock
            # must be available for another transaction.
            def verify_available():
                with factory() as db:
                    assert (
                        db.scalar(
                            select(Room.id)
                            .where(Room.id == rid)
                            .with_for_update(nowait=True)
                        )
                        == rid
                    )

            from app.database import run_db

            await run_db(verify_available)
            assert pool.pool.checkedout() == 0
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        assert pool.pool.checkedout() == 0

    asyncio.run(scenario())


def test_thirty_real_websockets_in_lobby_return_all_connections(client, monkeypatch):
    import time
    from contextlib import ExitStack
    from app import main

    # No active match in this test: disable unrelated timer polling so the
    # measurement concerns ten actual open lobby sockets and their HTTP calls.
    monkeypatch.setattr(main, "active_room_ids", lambda: [])
    host, headers = register(client, "teacher")
    game = create_game(client, headers)
    room = client.post(
        "/api/rooms", headers=headers, json={"game_id": game["id"], "mode": "standing"}
    ).json()
    # Test setup needs eleven accounts from the same synthetic IP; keep the
    # production limit unchanged and reset only this setup registration bucket.
    with SessionLocal() as db:
        db.execute(delete(RateBucket).where(RateBucket.key.like("register:%")))
        db.commit()
    students = []
    for index in range(30):
        if index % 10 == 0:
            with SessionLocal() as db:
                db.execute(delete(RateBucket).where(RateBucket.key.like("register:%")))
                db.commit()
        students.append(register(client))
    for user, auth in students:
        assert (
            client.post(
                "/api/rooms/join", headers=auth, json={"code": room["code"]}
            ).status_code
            == 200
        )
    tickets = [
        client.post("/api/auth/socket-ticket", headers=auth).json()["ticket"]
        for _, auth in students
    ]
    with ExitStack() as stack:
        sockets = [
            stack.enter_context(
                client.websocket_connect(
                    "/ws?ticket=" + ticket, headers={"origin": "http://localhost:8000"}
                )
            )
            for ticket in tickets
        ]

        def ping_all():
            for socket in sockets:
                socket.send_text("ping")
            for socket in sockets:
                for _ in range(40):
                    if socket.receive_json().get("type") == "pong":
                        break
                else:
                    raise AssertionError("Lobby WebSocket stopped responding")

        ping_all()
        for _ in range(3):
            response = client.get("/api/rooms/" + room["id"], headers=headers)
            assert response.status_code == 200 and len(response.json()["players"]) == 30
            ping_all()
            deadline = time.monotonic() + 3
            while engine.pool.checkedout() and time.monotonic() < deadline:
                time.sleep(0.01)
            assert engine.pool.checkedout() == 0
            assert client.get("/api/auth/me", headers=students[0][1]).status_code == 200
        # Even ten subscribers must require zero SQL reads for a room snapshot.
        from sqlalchemy import event
        from app.services.matches import matches
        import threading

        owner = threading.get_ident()
        queries = []

        def count_queries(*args):
            if threading.get_ident() == owner:
                queries.append(1)

        event.listen(engine, "before_cursor_execute", count_queries)
        try:
            with matches.lock:
                events = matches.events(matches.rooms[room["id"]])
        finally:
            event.remove(engine, "before_cursor_execute", count_queries)
            assert len(events) == 30
        assert len(queries) == 0
        assert all(event[1]["room"]["title"] == "" for event in events)


def register(client, role="student"):
    response = client.post(
        "/api/auth/register",
        json={
            "email": uuid.uuid4().hex + "@example.org",
            "password": "Test-strong-password-2026",
            "name": "Integration " + role,
            "role": role,
        },
    )
    assert response.status_code == 201, response.text
    data = response.json()
    return data["user"], {"Authorization": "Bearer " + data["access_token"]}


def create_game(client, headers):
    response = client.post(
        "/api/games",
        headers=headers,
        json={
            "title": "Real integration quiz",
            "questions": [
                {
                    "text": "2 + 2?",
                    "options": ["3", "4", "5", "6"],
                    "correct": 1,
                    "seconds": 30,
                    "explanation": "Two pairs make four.",
                }
            ],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_sql_injection_payloads_stay_data_and_preserve_ownership(client):
    from app.models import Subject, User

    user, headers = register(client)
    _, outsider = register(client)
    payload = "x'); DROP TABLE users; --"
    created = client.post(
        "/api/study/subjects", headers=headers, json={"name": payload}
    )
    assert created.status_code == 201
    subject_id = created.json()["id"]
    assert created.json()["name"] == payload
    assert client.get("/api/study/subjects", headers=outsider).json() == []
    assert (
        client.delete("/api/study/subjects/' OR '1'='1", headers=headers).status_code
        == 404
    )
    assert (
        client.delete("/api/study/subjects/" + subject_id, headers=outsider).status_code
        == 404
    )
    assert client.get("/api/rooms/' OR '1'='1", headers=headers).status_code == 404
    assert (
        client.get(
            "/api/leaderboard", headers=headers, params={"period": payload}
        ).status_code
        == 422
    )
    with SessionLocal() as db:
        assert db.get(User, user["id"]) is not None
        saved = db.get(Subject, subject_id)
        assert (
            saved.name == payload and saved.user_id == user["id"] and not saved.archived
        )


def test_render_origins_and_cross_site_cookie_settings(monkeypatch):
    from app.config import Settings

    config = Settings(
        _env_file=None,
        database_url="postgresql://example:example@localhost/test",
        jwt_secret="test-secret-longer-than-32-characters",
        allowed_origins="https://studyous.example/ ,https://studyous.example",
        frontend_url="https://studyous.vercel.app/",
        cookie_secure=True,
        cookie_samesite="none",
    )
    assert config.cookie_secure is True
    assert config.origins == [
        "https://studyous.example",
        "https://studyous.vercel.app",
    ]
    assert "https://evil.example" not in config.origins
    with pytest.raises(ValueError):
        Settings(
            _env_file=None,
            database_url=config.database_url,
            jwt_secret=config.jwt_secret,
            cookie_secure=False,
            cookie_samesite="none",
        )


def test_supabase_media_uploads_use_server_key_and_public_urls(tmp_path):
    import asyncio
    import httpx
    from fastapi import HTTPException
    from app.config import settings
    from app.services.media import MediaStorage

    for secret in ("sb_secret_test_placeholder", "test-service-role-placeholder"):
        config = settings.model_copy(
            update={
                "storage_backend": "supabase",
                "supabase_url": "https://storage.example",
                "upload_dir": str(tmp_path),
            }
        )
        from pydantic import SecretStr

        config.supabase_secret_key = SecretStr(secret)

        def handle(request):
            assert request.headers["apikey"] == secret
            assert request.content == b"fake-image-data"
            assert (
                request.url.path == "/storage/v1/object/studyous-media/avatars/test.jpg"
            )
            if secret.startswith("sb_secret_"):
                assert "authorization" not in request.headers
            else:
                assert request.headers["authorization"] == "Bearer " + secret
            return httpx.Response(200, json={"Key": "avatars/test.jpg"})

        storage = MediaStorage(config, httpx.MockTransport(handle))
        saved = asyncio.run(
            storage.save("avatars/test.jpg", b"fake-image-data", "image/jpeg")
        )
        assert (
            saved
            == "https://storage.example/storage/v1/object/public/studyous-media/avatars/test.jpg"
        )
        assert list(tmp_path.iterdir()) == []
        with pytest.raises(ValueError):
            storage.public_url("avatars/../private.txt")
        failing = MediaStorage(
            config,
            httpx.MockTransport(
                lambda request: httpx.Response(503, text="upstream detail")
            ),
        )
        with pytest.raises(HTTPException) as error:
            asyncio.run(failing.save("avatars/test.jpg", b"x", "image/jpeg"))
        assert (
            error.value.status_code == 502
            and error.value.detail == "storage_unavailable"
        )


def test_media_migration_rewrites_urls_and_preserves_concurrent_avatar_changes(
    client, tmp_path
):
    import zipfile
    from scripts.migrate_media import files_index, plan_changes, apply_paths
    from app.services.media import MediaStorage
    from app.config import settings
    from app.models import User

    user, headers = register(client)
    old = "/media/avatars/old.jpg"
    with SessionLocal() as db:
        db.get(User, user["id"]).avatar = old
        db.commit()
        config = settings.model_copy(update={"supabase_url": "https://storage.example"})
        changes = [
            row
            for row in plan_changes(db, MediaStorage(config))
            if row["id"] == user["id"]
        ]
        assert len(changes) == 1
        assert apply_paths(db, changes) == 1
        assert db.get(User, user["id"]).avatar.endswith(
            "/public/studyous-media/avatars/old.jpg"
        )
        db.get(User, user["id"]).avatar = "/media/avatars/new.jpg"
        db.commit()
        assert apply_paths(db, changes) == 0
        assert db.get(User, user["id"]).avatar == "/media/avatars/new.jpg"
    archive = tmp_path / "uploads.zip"
    with zipfile.ZipFile(archive, "w") as zipped:
        zipped.writestr("backend/uploads/avatars/old.jpg", b"image")
        zipped.writestr("backend/uploads/presentations/test.txt", b"lesson")
    assert set(files_index(archive=archive)) == {
        "avatars/old.jpg",
        "presentations/test.txt",
    }
    with zipfile.ZipFile(archive, "w") as zipped:
        zipped.writestr("../../avatars/secret.jpg", b"image")
    with pytest.raises(ValueError):
        files_index(archive=archive)


def test_database_checks_never_implicitly_use_supabase(monkeypatch):
    monkeypatch.delenv("TEST_DATABASE_URL", raising=False)
    args, uri = database_config(
        {
            "DATABASE_URL": "postgresql://postgres:not-a-real-password@project.supabase.co/postgres",
            "POSTGRES_PASSWORD": "local-placeholder",
        }
    )
    assert args["host"] == "127.0.0.1" and args["port"] == "5433"
    assert "/studyous_test_example" in uri("studyous_test_example")
    monkeypatch.setenv(
        "TEST_DATABASE_URL",
        "postgresql://test_user:p%40ss@127.0.0.1:5433/postgres?sslmode=disable",
    )
    args, uri = database_config({})
    assert args["password"] == "p@ss" and args["sslmode"] == "disable"
    assert uri("studyous_test_example").endswith(
        "/studyous_test_example?sslmode=disable"
    )


def test_avatar_storage_url_is_persisted_only_after_upload(
    client, monkeypatch, tiny_pool
):
    import io
    import httpx
    from PIL import Image
    from pydantic import SecretStr
    from app.config import settings
    from app.models import User
    from app.routers import social
    from app.services.media import MediaStorage
    from app import database

    user, headers = register(client)
    pool, factory = tiny_pool
    monkeypatch.setattr(database, "SessionLocal", factory)

    def upload_response(request):
        assert pool.pool.checkedout() == 0
        return httpx.Response(200)

    image = io.BytesIO()
    Image.new("RGB", (16, 16)).save(image, "PNG")
    config = settings.model_copy(
        update={
            "storage_backend": "supabase",
            "supabase_url": "https://storage.example",
            "supabase_secret_key": SecretStr("sb_secret_test_only"),
        }
    )
    monkeypatch.setattr(
        social,
        "media_storage",
        MediaStorage(config, httpx.MockTransport(upload_response)),
    )
    saved = client.post(
        "/api/profile/avatar",
        headers=headers,
        files={"file": ("avatar.png", image.getvalue(), "image/png")},
    )
    assert saved.status_code == 200
    avatar_url = saved.json()["avatar"]
    assert avatar_url.startswith(
        "https://storage.example/storage/v1/object/public/studyous-media/avatars/"
    )
    monkeypatch.setattr(
        social,
        "media_storage",
        MediaStorage(config, httpx.MockTransport(lambda request: httpx.Response(503))),
    )
    failed = client.post(
        "/api/profile/avatar",
        headers=headers,
        files={"file": ("avatar.png", image.getvalue(), "image/png")},
    )
    assert failed.status_code == 502
    with SessionLocal() as db:
        assert db.get(User, user["id"]).avatar == avatar_url


def test_missing_storage_configuration_blocks_ai_before_generation(client, monkeypatch):
    from app.config import settings
    from app.routers import games
    from app.services.media import MediaStorage

    user, headers = register(client, "teacher")
    monkeypatch.setattr(settings, "ai_api_key", "test-only-not-a-real-key")
    monkeypatch.setattr(
        games,
        "media_storage",
        MediaStorage(
            settings.model_copy(
                update={"storage_backend": "supabase", "supabase_url": ""}
            )
        ),
    )

    async def forbidden_generation(*args, **kwargs):
        raise AssertionError(
            "AI must not be called without working media configuration"
        )

    monkeypatch.setattr(games, "generate", forbidden_generation)
    response = client.post(
        "/api/games/generate",
        headers=headers,
        data={"count": 3, "mode": "quiz"},
        files={"file": ("lesson.txt", b"A lesson about geometry.", "text/plain")},
    )
    assert (
        response.status_code == 503
        and response.json()["detail"] == "storage_not_configured"
    )


@pytest.mark.parametrize("operation", ["join", "character"])
def test_http_notifications_release_checkout_before_send(
    client, monkeypatch, tiny_pool, operation
):
    import asyncio
    from app import database
    from app.services.realtime import hub

    host, headers = register(client, "teacher")
    game = create_game(client, headers)
    room = client.post(
        "/api/rooms", headers=headers, json={"game_id": game["id"]}
    ).json()
    student, student_headers = register(client)
    pool, factory = tiny_pool
    monkeypatch.setattr(database, "SessionLocal", factory)
    notifications = []

    async def send(ids, payload):
        assert pool.pool.checkedout() == 0
        with factory() as db:
            assert db.scalar(select(1)) == 1
        notifications.append(payload)
        await asyncio.sleep(0.01)

    monkeypatch.setattr(hub, "send", send)
    if operation == "join":
        from collections import defaultdict

        monkeypatch.setattr(
            hub, "connections", defaultdict(set, {host["id"]: {object()}})
        )
        response = client.post(
            "/api/rooms/join", headers=student_headers, json={"code": room["code"]}
        )
    else:
        response = client.put(
            "/api/characters/me",
            headers=student_headers,
            json={
                "character": student["character"],
                "character_revision": student["character_revision"],
            },
        )
    assert response.status_code == 200
    assert notifications and pool.pool.checkedout() == 0


def test_ai_generation_returns_checkout_while_waiting_for_provider(
    client, monkeypatch, tiny_pool
):
    import httpx
    import json
    from app import database
    from app.config import settings
    from app.services import generation

    host, headers = register(client, "teacher")
    pool, factory = tiny_pool
    monkeypatch.setattr(database, "SessionLocal", factory)
    monkeypatch.setattr(settings, "ai_api_key", "test-only-placeholder")
    monkeypatch.setattr(settings, "ai_base_url", "https://ai.invalid/v1")
    monkeypatch.setattr(settings, "ai_model", "gpt-4.1-mini")
    monkeypatch.setattr(generation, "request_budget", lambda payload: 1000)
    original_client = httpx.AsyncClient

    def response(request):
        assert pool.pool.checkedout() == 0
        with factory() as db:
            assert db.scalar(select(1)) == 1
        question = {
            "text": "How many sides has a triangle?",
            "options": ["3", "4", "5", "6"],
            "correct": 0,
            "seconds": 30,
            "explanation": "Three sides.",
        }
        return httpx.Response(
            200,
            json={
                "model": "gpt-4.1-mini",
                "usage": {"prompt_tokens": 100, "completion_tokens": 100},
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {
                            "content": json.dumps(
                                {
                                    "title": "Pool regression",
                                    "questions": [question] * 3,
                                }
                            )
                        },
                    }
                ],
            },
        )

    monkeypatch.setattr(
        generation.httpx,
        "AsyncClient",
        lambda **kwargs: original_client(
            transport=httpx.MockTransport(response), **kwargs
        ),
    )
    result = client.post(
        "/api/games/generate",
        headers=headers,
        data={"count": 3, "mode": "quiz"},
        files={
            "file": (
                "lesson.txt",
                b"A triangle has three sides. A square has four equal sides. A right angle measures ninety degrees.",
                "text/plain",
            )
        },
    )
    assert result.status_code == 201
    assert len(result.json()["questions"]) == 3
    assert pool.pool.checkedout() == 0


def test_supabase_connection_uri_uses_existing_psycopg_driver():
    from app.config import Settings

    for scheme in ("postgres", "postgresql", "postgresql+psycopg"):
        config = Settings(
            _env_file=None,
            database_url=f"{scheme}://postgres.ref:example@db.example.com:5432/postgres?sslmode=require",
            jwt_secret="test-only-secret-at-least-32-characters",
        )
        assert (
            config.database_url
            == "postgresql+psycopg://postgres.ref:example@db.example.com:5432/postgres?sslmode=require"
        )


def test_ai_key_rejects_pasted_prompt_text():
    import pytest
    from pydantic import ValidationError
    from app.config import Settings

    with pytest.raises(ValidationError, match="AI_API_KEY contains invalid characters"):
        Settings(
            _env_file=None,
            database_url="postgresql+psycopg://user:pass@localhost:5432/test",
            jwt_secret="test-only-secret-at-least-32-characters",
            ai_api_key="sk-test-invalid-key-ошибка",
        )

    with pytest.raises(ValidationError, match="AI_API_KEY contains invalid characters"):
        Settings(
            _env_file=None,
            database_url="postgresql+psycopg://user:pass@localhost:5432/test",
            jwt_secret="test-only-secret-at-least-32-characters",
            ai_api_key="sk-" + "a" * 300,
        )


def test_large_presentation_upload_and_missing_cookie_recovery(client, monkeypatch):
    from app.routers import games as routes
    from app.services.generation import GeneratedGame
    from app.config import settings

    _, auth = register(client, "teacher")
    client.cookies.clear()
    restored = client.post("/api/auth/restore", headers=auth)
    assert restored.status_code == 200
    assert client.post("/api/auth/refresh").status_code == 200
    monkeypatch.setattr(settings, "ai_api_key", "sk-test")
    monkeypatch.setattr(routes, "extract", lambda *args: "A valid document text. " * 10)

    async def generated(*args, **kwargs):
        return GeneratedGame.model_validate({
            "title": "Large presentation",
            "questions": [{"text": "Two plus two?", "options": ["1", "2", "3", "4"],
                           "correct": 3, "seconds": 30, "explanation": "Four."}] * 3,
        })

    monkeypatch.setattr(routes, "generate", generated)
    result = client.post("/api/games/generate", headers=auth, data={"count": 3},
                         files={"file": ("large.pptx", b"x" * (17 * 1024 * 1024), "application/octet-stream")})
    assert result.status_code == 201, result.text
    rejected = client.post("/api/games/generate", headers={**auth, "content-length": str(102 * 1024 * 1024)})
    assert rejected.status_code == 413


def test_timer_restore_pause_finish_idempotency_and_ownership(client):
    user, headers = register(client)
    _, other = register(client)
    subject = client.post(
        "/api/study/subjects", headers=headers, json={"name": "Mathematics"}
    ).json()
    session = client.post(
        "/api/study/session", headers=headers, json={"subject_id": subject["id"]}
    ).json()
    assert (
        client.post(
            "/api/study/session", headers=headers, json={"subject_id": subject["id"]}
        ).status_code
        == 409
    )
    assert (
        client.post(
            "/api/study/session", headers=other, json={"subject_id": subject["id"]}
        ).status_code
        == 404
    )
    with SessionLocal() as db:
        db.get(StudySession, session["id"]).started_at = now() - timedelta(seconds=5)
        db.commit()
    restored = client.get("/api/study/session", headers=headers).json()
    assert restored["id"] == session["id"] and restored["elapsed_ms"] >= 5000
    paused = client.post(
        f"/api/study/session/{session['id']}/pause", headers=headers
    ).json()
    assert paused["status"] == "paused"
    assert (
        client.post(
            f"/api/study/session/{session['id']}/finish", headers=other
        ).status_code
        == 404
    )
    client.post(f"/api/study/session/{session['id']}/resume", headers=headers)
    with SessionLocal() as db:
        db.get(StudySession, session["id"]).started_at = now() - timedelta(seconds=3)
        db.commit()
    client.post(f"/api/study/session/{session['id']}/finish", headers=headers)
    first = client.get("/api/study/stats?period=day", headers=headers).json()[
        "total_seconds"
    ]
    client.post(f"/api/study/session/{session['id']}/finish", headers=headers)
    second = client.get("/api/study/stats?period=day", headers=headers).json()[
        "total_seconds"
    ]
    assert 8 <= first <= 10 and first == second
    assert client.get("/api/study/session", headers=headers).json() is None


def test_focus_deadline_capped_exactly_once(client):
    _, headers = register(client)
    subject = client.post(
        "/api/study/subjects", headers=headers, json={"name": "Reading"}
    ).json()
    session = client.post(
        "/api/study/session",
        headers=headers,
        json={"subject_id": subject["id"], "mode": "ice", "duration": 60},
    ).json()
    with SessionLocal() as db:
        db.get(StudySession, session["id"]).started_at = now() - timedelta(seconds=120)
        db.commit()
    assert client.get("/api/study/session", headers=headers).json() is None
    for _ in range(2):
        stats = client.get("/api/study/stats?period=day", headers=headers).json()
        assert stats["total_seconds"] == 60
        assert "first_session" in stats["achievements"]


def test_real_multiplayer_sockets_chat_invites_and_server_score(client):
    host, hh = register(client, "teacher")
    student, sh = register(client)
    student2, sh2 = register(client)
    _, outsider = register(client)
    assert (
        client.post(
            "/api/friends", headers=hh, json={"public_id": student["public_id"]}
        ).status_code
        == 201
    )
    friend = client.get("/api/friends", headers=sh).json()[0]
    assert (
        client.post(
            "/api/friends/" + friend["friendship_id"] + "/accept", headers=sh
        ).status_code
        == 200
    )
    game = create_game(client, hh)
    assert (
        client.put(
            "/api/games/" + game["id"],
            headers=outsider,
            json={"title": "x", "questions": game["questions"]},
        ).status_code
        == 403
    )
    room = client.post("/api/rooms", headers=hh, json={"game_id": game["id"]}).json()
    rid = room["id"]
    assert room["title"] == game["title"]
    assert len(room["code"]) == 6 and room["code"].isdigit()
    assert client.get("/api/rooms/" + rid, headers=outsider).status_code == 404
    assert (
        client.post(
            f"/api/rooms/{rid}/invite", headers=hh, json={"user_id": student["id"]}
        ).status_code
        == 200
    )
    assert client.get("/api/invitations", headers=sh).json()[0]["code"] == room["code"]
    for headers in (sh, sh2):
        assert (
            client.post(
                "/api/rooms/join", headers=headers, json={"code": room["code"]}
            ).status_code
            == 200
        )
    ticket1 = client.post("/api/auth/socket-ticket", headers=sh).json()["ticket"]
    assert client.get("/api/rooms/" + rid, headers=sh).json()["title"] == ""
    assert (
        next(r for r in client.get("/api/rooms", headers=sh).json() if r["id"] == rid)[
            "title"
        ]
        == ""
    )
    assert client.get("/api/rooms/" + rid, headers=hh).json()["title"] == game["title"]
    ticket2 = client.post("/api/auth/socket-ticket", headers=sh2).json()["ticket"]
    with (
        client.websocket_connect(
            "/ws?ticket=" + ticket1, headers={"origin": "http://localhost:8000"}
        ) as ws1,
        client.websocket_connect(
            "/ws?ticket=" + ticket2, headers={"origin": "http://localhost:8000"}
        ) as ws2,
    ):
        assert ws1.receive_json()["type"] == "connected"
        assert ws2.receive_json()["type"] == "connected"
        started = client.post(f"/api/rooms/{rid}/next", headers=hh).json()
        assert started["status"] == "question" and "correct" not in started["question"]
        student_room = receive_room(ws1, "question")
        assert student_room["status"] == "question"
        assert student_room["title"] == ""
        assert receive_room(ws2, "question")["status"] == "question"
        first = client.post(
            f"/api/rooms/{rid}/answer",
            headers=sh,
            json={"choice": 1, "question_index": 0, "points": 999999},
        ).json()
        assert first["own_answer"] == 1 and "correct" not in first["question"]
        assert all(p["score"] == 0 for p in first["players"])
        ws1.receive_json()
        ws2.receive_json()
        assert (
            client.post(
                f"/api/rooms/{rid}/answer",
                headers=sh,
                json={"choice": 1, "question_index": 0},
            ).status_code
            == 409
        )
        second = client.post(
            f"/api/rooms/{rid}/answer",
            headers=sh2,
            json={"choice": 0, "question_index": 0},
        ).json()
        assert second["status"] == "reveal" and second["question"]["correct"] == 1
        assert (
            500
            <= next(p for p in second["players"] if p["id"] == student["id"])["score"]
            <= 1000
        )
        assert (
            next(p for p in second["players"] if p["id"] == student2["id"])["score"]
            == 0
        )
        assert receive_room(ws1, "reveal")["status"] == "reveal"
        ws2.receive_json()
        assert (
            client.post(
                f"/api/rooms/{rid}/messages",
                headers=sh,
                json={"body": "<script>alert(1)</script>"},
            ).status_code
            == 200
        )
        assert (
            ws2.receive_json()["room"]["messages"][-1]["body"]
            == "<script>alert(1)</script>"
        )
        ws1.receive_json()
        ended = client.post(f"/api/rooms/{rid}/next", headers=hh).json()
        assert ended["status"] == "finished"
        assert receive_room(ws1, "finished")["status"] == "finished"
        ws2.receive_json()
    wait_saved(rid)
    assert (
        "first_game"
        in client.get("/api/study/stats", headers=sh).json()["achievements"]
    )


def test_auth_roles_month_session_refresh_upload_and_origin(client):
    _, student = register(client)
    assert client.get("/api/games", headers=student).status_code == 403
    assert client.get("/api/study/subjects").status_code == 401
    assert (
        client.post(
            "/api/auth/refresh", headers={"origin": "https://evil.invalid"}
        ).status_code
        == 403
    )
    old_cookie = client.cookies.get("studyous_refresh")
    refreshed = client.post("/api/auth/refresh")
    assert refreshed.status_code == 200
    assert (
        "HttpOnly" in refreshed.headers["set-cookie"]
        and "SameSite=strict" in refreshed.headers["set-cookie"]
    )
    assert (
        client.post(
            "/api/auth/refresh", headers={"cookie": "studyous_refresh=" + old_cookie}
        ).status_code
        == 200
    )
    _, teacher = register(client, "teacher")
    assert (
        client.post(
            "/api/games/generate",
            headers=teacher,
            files={"file": ("lesson.pdf", b"fake", "application/pdf")},
        ).status_code
        == 503
    )
    assert (
        client.post(
            "/api/profile/avatar",
            headers=teacher,
            files={"file": ("fake.png", b"<svg onload=alert(1)>", "image/png")},
        ).status_code
        == 422
    )


def test_month_session_survives_concurrent_refresh_and_logout_revokes_it(client):
    from concurrent.futures import ThreadPoolExecutor
    from app.models import Credential
    from app.security import digest

    user, _ = register(client)
    raw = client.cookies.get("studyous_refresh")
    with SessionLocal() as db:
        credential = db.get(Credential, digest(raw))
        original_expiry = credential.expires_at
        assert timedelta(days=29, hours=23) < original_expiry - now() <= timedelta(days=30)
    def renew(_):
        response = client.post("/api/auth/refresh", headers={"cookie":"studyous_refresh="+raw})
        assert response.status_code == 200
        assert response.json()["user"]["id"] == user["id"]
        assert response.headers["cache-control"] == "no-store"
        assert "HttpOnly" in response.headers["set-cookie"]
        return response
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert len(list(pool.map(renew, range(8)))) == 8
    assert client.cookies.get("studyous_refresh") == raw
    with SessionLocal() as db:
        assert db.get(Credential, digest(raw)).expires_at == original_expiry
        assert len(db.scalars(select(Credential).where(Credential.user_id == user["id"],Credential.kind=="refresh")).all()) == 1
    assert client.post("/api/auth/logout").status_code == 200
    assert client.post("/api/auth/refresh",headers={"cookie":"studyous_refresh="+raw}).status_code == 401


def test_expired_month_session_cannot_be_refreshed(client):
    from app.models import Credential
    from app.security import digest

    register(client)
    raw = client.cookies.get("studyous_refresh")
    with SessionLocal() as db:
        credential = db.get(Credential,digest(raw))
        credential.expires_at = now()-timedelta(seconds=1)
        db.commit()
    assert client.post("/api/auth/refresh").status_code == 401


def mode_room(client, mode, count=3, size=2):
    host, hh = register(client, "teacher")
    students = [register(client) for _ in range(size)]
    response = client.post(
        "/api/games",
        headers=hh,
        json={
            "title": "Mode integration",
            "mode": mode,
            "questions": [
                {
                    "text": f"Question {i + 1}: two plus two?",
                    "options": ["Three", "Four", "Five", "Six"],
                    "correct": 1,
                    "seconds": 5,
                    "explanation": "Two pairs make four.",
                }
                for i in range(count)
            ],
        },
    )
    assert response.status_code == 201, response.text
    room = client.post(
        "/api/rooms", headers=hh, json={"game_id": response.json()["id"]}
    ).json()
    for user, headers in students:
        assert (
            client.post(
                "/api/rooms/join", headers=headers, json={"code": room["code"]}
            ).status_code
            == 200
        )
    assert client.post(f"/api/rooms/{room['id']}/next", headers=hh).status_code == 200
    return room["id"], hh, students


def wait_saved(rid):
    import time
    from app.services.matches import matches

    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        with matches.lock:
            state = matches.rooms[rid]
            if state.saved_revision >= state.room.revision:
                return
        time.sleep(0.01)
    raise AssertionError("Boundary checkpoint was not persisted")


@pytest.mark.parametrize("mode", ["quiz", "spike", "standing"])
def test_host_controls_guest_join_and_same_code_replay(client, mode):
    rid, host, students = mode_room(client, mode, count=3, size=3)
    room = client.get("/api/rooms/" + rid, headers=host).json()
    assert client.get("/api/rooms/code/" + room["code"]).status_code == 200
    guest = client.post("/api/auth/guest", json={"code": room["code"], "name": "Guest pupil"})
    assert guest.status_code == 200, guest.text
    assert guest.json()["user"]["is_guest"]
    guest_auth = {"Authorization": "Bearer " + guest.json()["access_token"]}
    joined = client.post("/api/rooms/join", headers=guest_auth, json={"code": room["code"]})
    assert joined.status_code == 200, joined.text
    assert len(joined.json()["players"]) == 4
    ticket = client.post("/api/auth/socket-ticket", headers=guest_auth).json()["ticket"]
    with client.websocket_connect("/ws?ticket=" + ticket, headers={"origin": "http://localhost:8000"}) as socket:
        assert socket.receive_json()["type"] == "connected"
        assert receive_room(socket, "question")["id"] == rid
    assert client.post(f"/api/rooms/{rid}/control/finish", headers=guest_auth).status_code == 403
    early = client.post(f"/api/rooms/{rid}/next", headers=host)
    assert early.status_code == 200 and early.json()["status"] == "reveal"
    end = client.post(f"/api/rooms/{rid}/control/finish", headers=host)
    assert end.status_code == 200 and end.json()["status"] == "finished"
    assert client.post(f"/api/rooms/{rid}/leave", headers=students[2][1]).status_code == 200
    replay = client.post(f"/api/rooms/{rid}/control/restart", headers=host)
    assert replay.status_code == 200, replay.text
    assert replay.json()["code"] == room["code"]
    assert replay.json()["status"] == "question"
    assert len(replay.json()["players"]) == 3
    assert all(p["alive"] and p["score"] == 0 for p in replay.json()["players"])
    wait_saved(rid)
    rejoined = client.post("/api/rooms/join", headers=students[2][1], json={"code": room["code"]})
    assert rejoined.status_code == 200, rejoined.text
    assert len(rejoined.json()["players"]) == 4
    upgraded = client.post("/api/auth/register", json={
        "name": "Registered pupil", "email": f"{mode}-{rid}@example.com",
        "password": "a-long-test-password", "role": "student",
    })
    assert upgraded.status_code == 201, upgraded.text
    assert upgraded.json()["user"]["id"] == guest.json()["user"]["id"]
    assert upgraded.json()["user"]["is_guest"] is False


def expire_round(client, rid, headers):
    from app import main
    from app.services.matches import matches

    with matches.lock:
        matches.rooms[rid].room.question_started = now() - timedelta(seconds=10)
        main.tick_room_events(rid)
    response = client.get("/api/rooms/" + rid, headers=headers)
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "reveal"
    wait_saved(rid)
    return response.json()


def after_animation(client, rid, headers):
    from app import main
    from app.services.matches import matches

    with matches.lock:
        matches.rooms[rid].room.resolved_at = now() - timedelta(seconds=10)
        main.tick_room_events(rid)
    wait_saved(rid)
    return client.get("/api/rooms/" + rid, headers=headers).json()


def stand_on_island(rid, user_id, choice):
    from app.services.standing import spawn, ISLANDS
    from app.services.matches import matches

    with matches.lock:
        state = matches.rooms[rid]
        p = state.players[user_id]
        p.motion = spawn(p, now(), state.room.question_index)
        p.motion.update(
            x=ISLANDS[choice][0] * 960,
            y=ISLANDS[choice][1] * 600,
            choice=choice,
            choice_since=now().isoformat(),
        )


def test_spike_fractional_damage_simultaneous_elimination_and_two_player_tie(client):
    rid, hh, students = mode_room(client, "spike", count=3)
    for index in range(3):
        resolved = expire_round(client, rid, hh)
        assert all(p["health_units"] == 2 - index for p in resolved["players"])
        assert all(p["hp"] == (2 - index) * 100 / 3 for p in resolved["players"])
        again = client.get("/api/rooms/" + rid, headers=hh).json()
        assert [p["health_units"] for p in again["players"]] == [2 - index, 2 - index]
        state = after_animation(client, rid, hh)
    assert state["status"] == "finished"
    assert state["result_reason"] == "simultaneous_elimination"
    assert len(state["players"]) == 2 and all(
        p["rank"] == 1 and p["hp"] == 0 for p in state["players"]
    )
    with SessionLocal() as db:
        assert (
            len(db.scalars(select(GameResult).where(GameResult.room_id == rid)).all())
            == 2
        )


def test_spike_shield_and_server_only_health_and_winner(client):
    rid, hh, students = mode_room(client, "spike", count=1)
    user, sh = students[0]
    answer = client.post(
        "/api/rooms/" + rid + "/answer",
        headers=sh,
        json={"choice": 1, "question_index": 0, "hp": 9999, "score": 999999},
    ).json()
    assert answer["status"] == "question" and "correct" not in answer["question"]
    resolved = expire_round(client, rid, hh)
    assert resolved["round_outcome"]["players"][user["id"]]["blocked"] is True
    winner = next(p for p in resolved["players"] if p["id"] == user["id"])
    assert winner["hp"] == 100 and winner["correct_count"] == 1
    result = after_animation(client, rid, hh)
    assert result["winners"] == [user["id"]]
    assert (
        "spike_survivor"
        in client.get("/api/study/stats", headers=sh).json()["achievements"]
    )


def test_spike_equal_full_hp_ranks_faster_answers_first(client, monkeypatch):
    from app import main
    from app.services import matches as module

    monkeypatch.setattr(main, "active_room_ids", lambda: [])
    rid, hh, students = mode_room(client, "spike", count=1)
    state = module.matches.rooms[rid]
    clock = [state.room.question_started + timedelta(seconds=1)]
    monkeypatch.setattr(module, "now", lambda: clock[0])
    fast, slow = students[1], students[0]
    assert (
        client.post(
            f"/api/rooms/{rid}/answer",
            headers=fast[1],
            json={"choice": 1, "question_index": 0},
        ).status_code
        == 200
    )
    clock[0] = state.room.question_started + timedelta(seconds=3)
    assert (
        client.post(
            f"/api/rooms/{rid}/answer",
            headers=slow[1],
            json={"choice": 1, "question_index": 0},
        ).status_code
        == 200
    )
    clock[0] = state.room.question_started + timedelta(seconds=9)
    module.matches.tick(rid)
    result = after_animation(client, rid, hh)
    assert [p["hp"] for p in result["players"]] == [100, 100]
    assert [p["id"] for p in result["players"]] == [fast[0]["id"], slow[0]["id"]]
    assert [p["rank"] for p in result["players"]] == [1, 2]
    assert [p["response_avg_ms"] for p in result["players"]] == [1000, 3000]
    assert result["winners"] == [fast[0]["id"]]


def test_standing_all_wrong_replays_new_question_and_reconnect_restores_position(
    client,
):
    rid, hh, students = mode_room(client, "standing", count=2)
    first = expire_round(client, rid, hh)
    assert first["round_outcome"]["replay"] and all(
        p["alive"] for p in first["players"]
    )
    second = after_animation(client, rid, hh)
    assert second["question_index"] == 1 and second["status"] == "question"
    user, sh = students[0]
    rejected = client.post(
        "/api/rooms/" + rid + "/answer",
        headers=sh,
        json={"choice": 1, "question_index": 1},
    )
    assert rejected.status_code == 409
    stand_on_island(rid, user["id"], 1)
    answered = client.get("/api/rooms/" + rid, headers=sh).json()
    pos = next(p["position"] for p in answered["players"] if p["id"] == user["id"])
    ticket = client.post("/api/auth/socket-ticket", headers=sh).json()["ticket"]
    with client.websocket_connect(
        "/ws?ticket=" + ticket, headers={"origin": "http://localhost:8000"}
    ) as ws:
        assert ws.receive_json()["type"] == "connected"
        recovered = receive_room(ws, "question")
        assert recovered["own_answer"] == 1
        assert (
            next(p["position"] for p in recovered["players"] if p["id"] == user["id"])
            == pos
        )
        assert len(recovered["players"]) == 2
    resolved = expire_round(client, rid, hh)
    assert not resolved["round_outcome"]["replay"]
    loser_headers = students[1][1]
    assert (
        client.post(
            "/api/rooms/" + rid + "/answer",
            headers=loser_headers,
            json={"choice": 1, "question_index": 1},
        ).status_code
        == 409
    )
    final = after_animation(client, rid, hh)
    assert final["winners"] == [user["id"]]


def test_standing_final_all_wrong_preserves_previous_ranking_and_spectators(client):
    rid, hh, students = mode_room(client, "standing", count=2, size=3)
    for student, _ in students[:2]:
        stand_on_island(rid, student["id"], 1)
    first = expire_round(client, rid, hh)
    previous = {
        p["id"]: (p["correct_count"], p["response_ms"], p["alive"])
        for p in first["players"]
    }
    assert sum(p["alive"] for p in first["players"]) == 2
    assert client.get("/api/rooms/" + rid, headers=students[2][1]).status_code == 200
    after_animation(client, rid, hh)
    spectator = students[2][1]
    ticket = client.post("/api/auth/socket-ticket", headers=spectator).json()["ticket"]
    with client.websocket_connect(
        "/ws?ticket=" + ticket, headers={"origin": "http://localhost:8000"}
    ) as socket:
        assert socket.receive_json()["type"] == "connected"
        observed = receive_room(socket, "question")
        assert observed["question_index"] == 1
        assert not next(p for p in observed["players"] if p["id"] == students[2][0]["id"])["alive"]
        socket.send_text("ping")
        for _ in range(30):
            if socket.receive_json().get("type") == "pong":
                break
        else:
            raise AssertionError("Eliminated spectator disconnected")
    final_round = expire_round(client, rid, hh)
    assert final_round["round_outcome"]["replay"]
    final = after_animation(client, rid, hh)
    assert final["status"] == "finished" and final["result_reason"] == "all_wrong_final"
    assert {
        p["id"]: (p["correct_count"], p["response_ms"], p["alive"])
        for p in final["players"]
    } == previous
    assert final["players"][-1]["id"] == students[2][0]["id"]


def test_character_defaults_catalog_validation_and_cross_device_revision(client):
    student, sh = register(client)
    teacher, hh = register(client, "teacher")
    assert student["character"] and teacher["character"]
    catalog = client.get("/api/characters/catalog").json()
    assert len(catalog["groups"]["hair"]) >= 30
    assert len(catalog["groups"]["eyes"]) >= 10
    assert sum(len(items) for items in catalog["groups"].values()) == 128
    mine = client.get("/api/characters/me", headers=sh).json()
    updated = __import__("copy").deepcopy(mine)
    updated["character"]["body"] = "feminine"
    updated["character"]["hair"] = "hair-m-09"  # Every hairstyle works on either base.
    updated["character"]["colors"]["hair"] = "#aa24e7"
    response = client.put("/api/characters/me", headers=sh, json=updated)
    assert response.status_code == 200, response.text
    saved = response.json()
    assert saved["character"]["colors"]["hair"] == "#AA24E7"
    assert saved["character_revision"] == mine["character_revision"] + 1
    assert (
        client.get("/api/auth/me", headers=sh).json()["character"] == saved["character"]
    )
    assert (
        client.get("/api/characters/me", headers=hh).json()["character"]
        == teacher["character"]
    )
    assert client.put("/api/characters/me", headers=sh, json=updated).status_code == 409
    invalid = __import__("copy").deepcopy(saved)
    invalid["character"]["hair"] = "../../private/file.png"
    assert client.put("/api/characters/me", headers=sh, json=invalid).status_code == 422
    invalid["character"]["hair"] = "hair-m-00"
    invalid["character"]["colors"]["hair"] = "url(javascript:alert(1))"
    assert client.put("/api/characters/me", headers=sh, json=invalid).status_code == 422
    assert client.put("/api/characters/me", json=updated).status_code == 401


def test_custom_character_updates_live_room_and_teacher_renderer_config(client):
    rid, hh, students = mode_room(client, "spike", count=3)
    user, sh = students[0]
    ticket = client.post("/api/auth/socket-ticket", headers=students[1][1]).json()[
        "ticket"
    ]
    with client.websocket_connect(
        "/ws?ticket=" + ticket, headers={"origin": "http://localhost:8000"}
    ) as ws:
        assert ws.receive_json()["type"] == "connected"
        before = receive_room(ws, "question")
        me = client.get("/api/characters/me", headers=sh).json()
        me["character"]["top"] = "top-14"
        me["character"]["hair"] = "hair-f-10"
        me["character"]["hat"] = "hat-05"
        assert client.put("/api/characters/me", headers=sh, json=me).status_code == 200
        current = receive_room(ws, "question")
        player = next(p for p in current["players"] if p["id"] == user["id"])
        assert player["character"]["hair"] == "hair-f-10"
        assert player["character"]["top"] == "top-14"
        assert player["character_revision"] == user["character_revision"] + 1
        assert current["host"]["character"]


def fake_generation_provider(monkeypatch, calls, *, invalid_json=False, timeout=False):
    import httpx
    import json
    from app.config import settings
    from app.services import generation

    monkeypatch.setattr(settings, "ai_api_key", "test-key-never-sent")
    monkeypatch.setattr(settings, "ai_model", "gpt-4.1-mini")
    monkeypatch.setattr(settings, "ai_base_url", "https://api.openai.com/v1")
    original = httpx.AsyncClient

    def handle(request):
        payload = json.loads(request.content)
        calls.append(payload)
        if timeout:
            raise httpx.ReadTimeout("Test timeout")
        return httpx.Response(
            200,
            json={
                "model": "gpt-4.1-mini-2025-04-14",
                "usage": {"prompt_tokens": 1000, "completion_tokens": 400},
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {
                            "content": "invalid"
                            if invalid_json
                            else json.dumps(
                                {
                                    "title": "Geometry",
                                    "questions": [
                                        {
                                            "text": f"How many sides does a triangle have? Round {i + 1}",
                                            "options": ["Three", "Four", "Five", "Six"],
                                            "correct": 0,
                                            "seconds": 30,
                                            "explanation": "A triangle has three sides.",
                                        }
                                        for i in range(3)
                                    ],
                                }
                            )
                        },
                    }
                ],
            },
        )

    monkeypatch.setattr(
        generation.httpx,
        "AsyncClient",
        lambda **kwargs: original(transport=httpx.MockTransport(handle), **kwargs),
    )


def test_ai_generation_uses_document_caches_and_accounts_usage(client, monkeypatch):
    from app.models import AiDocumentBudget

    calls = []
    fake_generation_provider(monkeypatch, calls)
    user, headers = register(client, "teacher")
    material = b"A triangle has three sides. A square has four equal sides. A pentagon has five sides."

    def upload(name):
        return client.post(
            "/api/games/generate",
            headers=headers,
            data={"count": 3, "mode": "standing", "seconds": 12},
            files={"file": (name, material, "text/plain")},
        )

    first, second = upload("geometry.txt"), upload("renamed-copy.txt")
    assert first.status_code == second.status_code == 201
    for original, cached in zip(first.json()["questions"], second.json()["questions"]):
        assert original["text"] == cached["text"]
        assert sorted(original["options"]) == sorted(cached["options"])
        assert original["options"][original["correct"]] == cached["options"][cached["correct"]]
    assert len(calls) == 1
    changed_timer = client.post(
        "/api/games/generate",
        headers=headers,
        data={"count": 3, "mode": "standing", "seconds": 25},
        files={"file": ("geometry.txt", material, "text/plain")},
    )
    assert changed_timer.status_code == 201 and len(calls) == 1
    assert all(q["seconds"] == 25 for q in changed_timer.json()["questions"])
    assert material.decode() in calls[0]["messages"][1]["content"]
    assert calls[0]["max_completion_tokens"] == 1250 and calls[0]["n"] == 1
    assert calls[0]["store"] is False
    assert all(q["seconds"] == 12 for q in first.json()["questions"])
    with SessionLocal() as db:
        row = db.scalar(
            select(AiDocumentBudget).where(AiDocumentBudget.user_id == user["id"])
        )
        assert row.spent_microusd == 1040 < 30000
        assert row.last_usage["prompt_tokens"] == 1000
        assert len(row.results) == 1 and row.pending_key is None


def test_ai_rejects_over_budget_before_contacting_provider(client, monkeypatch):
    calls = []
    fake_generation_provider(monkeypatch, calls)
    _, headers = register(client, "teacher")
    response = client.post(
        "/api/games/generate",
        headers=headers,
        data={"count": 30},
        files={"file": ("large.txt", ("\U00020000" * 170000).encode(), "text/plain")},
    )
    assert response.status_code == 422
    assert response.json()["detail"] == "ai_document_budget_exceeded"
    assert calls == []


def test_ai_failed_validation_is_billed_without_paid_retries(client, monkeypatch):
    from app.models import AiDocumentBudget

    calls = []
    fake_generation_provider(monkeypatch, calls, invalid_json=True)
    user, headers = register(client, "teacher")
    response = client.post(
        "/api/games/generate",
        headers=headers,
        data={"count": 3},
        files={
            "file": (
                "lesson.txt",
                b"The Earth revolves around the Sun. The Moon revolves around the Earth.",
                "text/plain",
            )
        },
    )
    assert response.status_code == 502 and len(calls) == 1
    with SessionLocal() as db:
        row = db.scalar(
            select(AiDocumentBudget).where(AiDocumentBudget.user_id == user["id"])
        )
        assert row.spent_microusd == 1040 and not row.results


def test_ai_reservations_prevent_duplicates_and_keep_unknown_charges(client):
    from app.services.ai_budget import reserve, settle
    from fastapi import HTTPException

    user, _ = register(client, "teacher")
    with SessionLocal() as a, SessionLocal() as b:
        reservation, _ = reserve(
            a, user["id"], "same material", {"mode": "spike"}, 20000
        )
        with pytest.raises(HTTPException) as duplicate:
            reserve(b, user["id"], "same material", {"mode": "standing"}, 20000)
        assert duplicate.value.detail == "ai_generation_in_progress"
        settle(a, reservation, None, {})
        with pytest.raises(HTTPException) as exhausted:
            reserve(b, user["id"], "same material", {"mode": "standing"}, 20000)
        assert exhausted.value.detail == "ai_document_budget_exhausted"


def test_docx_and_pptx_tables_are_extracted_locally():
    import io
    import zipfile
    from pptx import Presentation as Deck
    from pptx.util import Inches
    from app.services.generation import extract

    text = "Photosynthesis uses sunlight, water and carbon dioxide to produce glucose and oxygen."
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr(
            "word/document.xml",
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:tbl><w:tr><w:tc><w:p><w:r><w:t>'
            + text
            + "</w:t></w:r></w:p></w:tc></w:tr></w:tbl></w:body></w:document>",
        )
    assert text in extract(output.getvalue(), ".docx")
    deck = Deck()
    slide = deck.slides.add_slide(deck.slide_layouts[6])
    table = slide.shapes.add_table(
        1, 1, Inches(1), Inches(1), Inches(6), Inches(2)
    ).table
    table.cell(0, 0).text = text
    output = io.BytesIO()
    deck.save(output)
    assert text in extract(output.getvalue(), ".pptx")


def test_standing_keys_drive_jump_and_only_final_island_counts(client, monkeypatch):
    from app.services import standing
    from app.schemas import MovementIn
    from pydantic import ValidationError

    rid, hh, students = mode_room(client, "standing", count=1)
    user, headers = students[0]
    clock = [now()]
    monkeypatch.setattr(standing, "now", lambda: clock[0])
    from app.services.matches import matches

    with matches.lock:
        room = matches.rooms[rid].room
        player = matches.rooms[rid].players[user["id"]]
        player.motion = standing.spawn(player, clock[0], 0)
        start_x = player.motion["x"]
        for i in range(32):
            data = MovementIn(
                type="move",
                room_id=rid,
                question_index=0,
                dx=-1 if i < 18 else 0,
                dy=-1 if i < 8 else 0,
                jump=i == 0,
                seq=i,
            )
            standing.apply_controls(room, player, data, "test-connection")
            clock[0] += timedelta(seconds=0.05)
            standing.simulate_players(room, list(matches.rooms[rid].players.values()))
        assert player.motion["choice"] == 0 and not player.motion["jump_start"]
        assert 0 < start_x - player.motion["x"] < 300
        with pytest.raises(ValidationError):
            MovementIn(
                type="move",
                room_id=rid,
                question_index=0,
                dx=0,
                dy=0,
                seq=20,
                x=0.77,
                y=0.28,
            )
    # Changing island before time runs out replaces the provisional choice;
    # no Answer record is created by touching the first island.
    with SessionLocal() as db:
        assert not db.scalars(select(Answer).where(Answer.room_id == rid)).all()
    stand_on_island(rid, user["id"], 1)
    result = expire_round(client, rid, hh)
    assert result["round_outcome"]["players"][user["id"]]["choice"] == 1
    assert result["round_outcome"]["players"][user["id"]]["correct"] is True


def test_movement_socket_skips_locked_room_without_freezing_server(client):
    rid, _, students = mode_room(client, "standing", count=2)
    _, headers = students[0]
    ticket = client.post("/api/auth/socket-ticket", headers=headers).json()["ticket"]
    with client.websocket_connect(
        "/ws?ticket=" + ticket, headers={"origin": "http://localhost:8000"}
    ) as ws:
        assert ws.receive_json()["type"] == "connected"
        receive_room(ws, "question")
        with SessionLocal() as locked:
            locked.scalar(select(Room).where(Room.id == rid).with_for_update())
            ws.send_json(
                {
                    "type": "move",
                    "room_id": rid,
                    "question_index": 0,
                    "dx": 1,
                    "dy": 0,
                    "jump": False,
                    "seq": 0,
                }
            )
            ws.send_text("ping")
            for _ in range(20):
                if ws.receive_json().get("type") == "pong":
                    break
            else:
                raise AssertionError(
                    "Movement blocked the event loop behind a room lock"
                )


def test_input_mailbox_preserves_jump_and_newer_keys():
    from app.schemas import MovementIn
    from app.services.inputs import InputMailbox

    mailbox = InputMailbox()
    rid = "a" * 32

    def send(seq, jump=False, dx=1):
        mailbox.submit(
            "user",
            "socket",
            MovementIn(
                type="move",
                room_id=rid,
                question_index=0,
                dx=dx,
                dy=0,
                jump=jump,
                seq=seq,
            ),
        )

    send(1, jump=True)
    send(2)
    consumed = mailbox.for_room(rid)
    assert consumed[0].data.jump
    send(3, dx=-1)
    mailbox.acknowledge(consumed)
    latest = mailbox.for_room(rid)
    assert latest[0].data.dx == -1 and not latest[0].data.jump
    send(4, jump=True)
    mailbox.acknowledge(latest)
    assert mailbox.for_room(rid)[0].data.jump
    mailbox.disconnect("user", "old-socket")
    assert mailbox.for_room(rid)
    mailbox.disconnect("user", "socket")
    assert not mailbox.for_room(rid)


def test_ram_physics_ignores_sql_locks_and_issues_zero_queries(client, monkeypatch):
    from app import main
    from app.schemas import MovementIn
    from app.services import standing
    from app.services.inputs import inputs
    from app.services.matches import matches
    from sqlalchemy import event

    monkeypatch.setattr(main, "active_room_ids", lambda: [])
    rid, _, students = mode_room(client, "standing", count=2)
    wait_saved(rid)
    uid = students[0][0]["id"]
    clock = [now()]
    monkeypatch.setattr(standing, "now", lambda: clock[0])
    with matches.lock:
        state = matches.rooms[rid]
        player = state.players[uid]
        player.motion = standing.spawn(player, clock[0], 0)
        start_x = player.motion["x"]
    with SessionLocal() as locked:
        locked.scalar(select(Room).where(Room.id == rid).with_for_update())
        statements = []

        def record(*args):
            statements.append(args[2])

        event.listen(engine, "before_cursor_execute", record)
        try:
            for seq in range(19):
                inputs.submit(
                    uid,
                    "socket",
                    MovementIn(
                        type="move",
                        room_id=rid,
                        question_index=0,
                        dx=-1 if seq < 18 else 0,
                        dy=-1 if seq < 8 else 0,
                        jump=seq == 0,
                        seq=seq,
                    ),
                )
                clock[0] += timedelta(seconds=0.05)
                events = main.tick_room_events(rid)
                assert events and events[0][1]["type"] == "motion"
                assert matches.view(rid, uid)["status"] == "question"
            assert not statements, f"Realtime performed {len(statements)} SQL calls"
            assert player.motion["x"] < start_x - 150
            assert player.motion["choice"] == 0
        finally:
            event.remove(engine, "before_cursor_execute", record)


@pytest.mark.parametrize("target", range(4))
def test_walk_edges_transfer_via_center_without_falling(monkeypatch, target):
    from types import SimpleNamespace
    from app.services import standing
    from app.schemas import MovementIn

    beginning = now()
    clock = [beginning]
    monkeypatch.setattr(standing, "now", lambda: clock[0])
    room = SimpleNamespace(
        mode="standing",
        status="question",
        question_index=0,
        question_started=beginning,
        questions=[{"seconds": 30}],
    )
    for slot in range(30):
        clock[0] = beginning
        p = SimpleNamespace(slot=slot, alive=True, motion={})
        p.motion = standing.spawn(p, beginning, 0)
        seq = 0
        for destination in (target, -1):
            transferring = False
            for step in range(70):
                tx, ty = standing.center(destination)
                dx, dy = tx - p.motion["x"], ty - p.motion["y"]
                length = max(1, (dx * dx + dy * dy) ** 0.5)
                data = MovementIn(
                    type="move",
                    room_id="a" * 32,
                    question_index=0,
                    dx=0 if transferring else dx / length,
                    dy=0 if transferring else dy / length,
                    jump=True,
                    seq=seq,
                )
                seq += 1
                standing.apply_controls(room, p, data, "walking")
                clock[0] += timedelta(seconds=0.05)
                standing.simulate_players(room, [p])
                assert not p.motion.get("fall_start")
                if step == 0:
                    assert not p.motion.get("hop"), (
                        "A manual jump must not bypass walking"
                    )
                if p.motion.get("hop"):
                    transferring = True
                    assert p.motion["hop"]["island"] == destination
                if transferring and not p.motion.get("hop"):
                    assert standing.surface(p.motion["x"], p.motion["y"]) == destination
                    assert p.motion["choice"] == (
                        destination if destination >= 0 else None
                    )
                    break
            else:
                raise AssertionError("Walking to an edge did not transfer the player")


def test_answer_signal_completes_automatic_transfer_without_midair_elimination(
    monkeypatch,
):
    from types import SimpleNamespace
    from app.services import standing

    at = now()
    monkeypatch.setattr(standing, "now", lambda: at)
    room = SimpleNamespace(
        mode="standing",
        status="question",
        question_index=0,
        question_started=at - timedelta(seconds=8),
        questions=[{"seconds": 8}],
    )
    p = SimpleNamespace(slot=0, alive=True, motion={})
    p.motion = standing.spawn(p, at - timedelta(seconds=0.1), 0)
    p.motion.update(
        jump_start=(at - timedelta(seconds=0.1)).isoformat(),
        hop={"from": [420, 260], "to": list(standing.center(1)), "island": 1},
    )
    standing.simulate_players(room, [p])
    assert p.motion["choice"] == 1 and p.motion["choice_since"] == at.isoformat()
    assert not p.motion["jump_start"] and not p.motion.get("hop")
    assert not standing.render_motion(p)["falling"]


def test_feedback_persists_authenticated_identity_and_rejects_impersonation(client):
    from app.models import Feedback

    assert (
        client.post("/api/feedback", json={"body": "Great learning game"}).status_code
        == 401
    )
    user, headers = register(client)
    created = client.post(
        "/api/feedback", headers=headers, json={"body": "  Great learning game!  "}
    )
    assert created.status_code == 201
    with SessionLocal() as db:
        saved = db.get(Feedback, created.json()["id"])
        assert saved.body == "Great learning game!"
        assert saved.user_id == user["id"]
        assert (
            saved.user_name == user["name"]
            and saved.user_public_id == user["public_id"]
        )
        assert saved.created_at is not None
    assert (
        client.post(
            "/api/feedback",
            headers=headers,
            json={"body": "Another review", "user_id": "forged-user"},
        ).status_code
        == 422
    )
    assert (
        client.post("/api/feedback", headers=headers, json={"body": "   "}).status_code
        == 422
    )
    assert (
        client.post(
            "/api/feedback", headers=headers, json={"body": "x" * 3001}
        ).status_code
        == 422
    )


@pytest.mark.parametrize("mode", ["standing", "spike"])
def test_live_sockets_and_cached_room_updates_use_zero_sql(client, monkeypatch, mode):
    from contextlib import ExitStack
    from sqlalchemy import event
    from app import main
    from app.services import standing
    from app.services.matches import matches
    from app.services.realtime import publish

    monkeypatch.setattr(main, "active_room_ids", lambda: [])
    rid, _, students = mode_room(client, mode, count=2)
    wait_saved(rid)
    tickets = [
        client.post("/api/auth/socket-ticket", headers=h).json()["ticket"]
        for _, h in students
    ]
    with ExitStack() as stack:
        sockets = [
            stack.enter_context(
                client.websocket_connect(
                    "/ws?ticket=" + t, headers={"origin": "http://localhost:8000"}
                )
            )
            for t in tickets
        ]
        for ws in sockets:
            assert ws.receive_json()["type"] == "connected"
            receive_room(ws, "question")
        clock = [now()]
        monkeypatch.setattr(standing, "now", lambda: clock[0])
        with matches.lock:
            state = matches.rooms[rid]
            for p in state.players.values():
                p.motion = standing.spawn(p, clock[0], 0)
        statements = []

        def record(*args):
            statements.append(args[2])

        event.listen(engine, "before_cursor_execute", record)
        try:
            for seq in range(12):
                for ws in sockets:
                    ws.send_json(
                        {
                            "type": "move",
                            "room_id": rid,
                            "question_index": 0,
                            "dx": -1,
                            "dy": -1,
                            "jump": seq == 0,
                            "seq": seq,
                        }
                    )
                    ws.send_text("ping")
                    for _ in range(30):
                        if ws.receive_json().get("type") == "pong":
                            break
                    else:
                        raise AssertionError("Socket stopped responding")
                clock[0] += timedelta(seconds=0.05)
                events = main.tick_room_events(rid)
                client.portal.call(publish, events)
                for _, headers in students:
                    assert (
                        client.get("/api/rooms/" + rid, headers=headers).status_code
                        == 200
                    )
            if mode == "standing":
                event_data = next(e for _, e in events if e["type"] == "motion")
                assert all(p["motion"]["airborne"] for p in event_data["players"])
            else:
                assert (
                    client.post(
                        "/api/rooms/" + rid + "/answer",
                        headers=students[0][1],
                        json={"choice": 1, "question_index": 0},
                    ).status_code
                    == 200
                )
            assert statements == [], f"Realtime made {len(statements)} SQL calls"
            assert engine.pool.checkedout() == 0
        finally:
            event.remove(engine, "before_cursor_execute", record)


def test_slow_checkpoint_never_blocks_physics(client, monkeypatch):
    import threading
    import time
    from app import main
    from app.services import matches as module, standing
    from app.schemas import MovementIn
    from app.services.inputs import inputs

    started, release = threading.Event(), threading.Event()
    save = module.save_checkpoint

    def delayed(state):
        started.set()
        assert release.wait(5)
        save(state)

    monkeypatch.setattr(module, "save_checkpoint", delayed)
    monkeypatch.setattr(main, "active_room_ids", lambda: [])
    try:
        rid, _, students = mode_room(client, "standing", count=2)
        assert started.wait(3)
        uid = students[0][0]["id"]
        clock = [now()]
        monkeypatch.setattr(standing, "now", lambda: clock[0])
        state = module.matches.rooms[rid]
        p = state.players[uid]
        p.motion = standing.spawn(p, clock[0], 0)
        initial = p.motion["x"]
        inputs.submit(
            uid,
            "socket",
            MovementIn(
                type="move",
                room_id=rid,
                question_index=0,
                dx=-1,
                dy=-1,
                jump=True,
                seq=0,
            ),
        )
        clock[0] += timedelta(seconds=0.4)
        began = time.monotonic()
        events = main.tick_room_events(rid)
        assert time.monotonic() - began < 0.5
        assert events and p.motion["x"] < initial - 30 and p.motion["jump_start"]
        assert not release.is_set(), "Movement waited for the persistence task"
    finally:
        release.set()
    wait_saved(rid)


def test_checkpoint_retry_keeps_newest_result_and_is_idempotent(client, monkeypatch):
    import asyncio
    import threading
    from copy import deepcopy
    from app import main
    from app.services import matches as module

    monkeypatch.setattr(main, "active_room_ids", lambda: [])
    rid, _, _ = mode_room(client, "spike", count=2)
    wait_saved(rid)
    service = module.Matches()
    state = deepcopy(module.matches.rooms[rid])
    service.rooms[rid] = state
    state.room.status = "finished"
    state.room.revision += 1
    service.checkpoint(state)
    save = module.save_checkpoint
    started, release = threading.Event(), threading.Event()
    attempts = []

    def transient_failure(snapshot):
        attempts.append(snapshot.room.revision)
        if len(attempts) == 1:
            started.set()
            assert release.wait(3)
            raise ConnectionError("Simulated storage outage")
        save(snapshot)

    monkeypatch.setattr(module, "save_checkpoint", transient_failure)

    async def scenario():
        task = asyncio.create_task(service.persistence_worker())
        try:
            assert await asyncio.to_thread(started.wait, 2)
            with service.lock:
                state.room.revision += 1
                for p in state.players.values():
                    p.score = 100
                service.checkpoint(state)
            release.set()
            for _ in range(200):
                with service.lock:
                    if rid in service.retry_at:
                        assert service.pending[rid].room.revision == state.room.revision
                        service.retry_at[rid] = 0
                        break
                await asyncio.sleep(0.01)
            else:
                raise AssertionError("Failed snapshot was not queued for retry")
            for _ in range(300):
                if state.saved_revision >= state.room.revision:
                    break
                await asyncio.sleep(0.01)
            else:
                raise AssertionError("Latest result was not saved")
        finally:
            release.set()
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    asyncio.run(scenario())
    save(
        deepcopy(state)
    )  # A retried final checkpoint cannot duplicate rewards/results.
    with SessionLocal() as db:
        results = db.scalars(select(GameResult).where(GameResult.room_id == rid)).all()
        assert len(results) == 2 and all(r.score == 100 for r in results)


def test_restart_replays_interrupted_question_from_last_checkpoint(client, monkeypatch):
    from app import main
    from app.services.matches import matches
    from app.services import standing

    monkeypatch.setattr(main, "active_room_ids", lambda: [])
    rid, _, students = mode_room(client, "standing", count=2)
    wait_saved(rid)
    user, headers = students[0]
    with matches.lock:
        previous = matches.rooms.pop(rid)
        p = previous.players[user["id"]]
        initial = standing.spawn(p, now(), 0)
        p.motion.update(x=900, y=500)
    recovered = client.get("/api/rooms/" + rid, headers=headers)
    assert recovered.status_code == 200
    result = recovered.json()
    assert result["status"] == "question" and result["question_index"] == 0
    player = next(p for p in result["players"] if p["id"] == user["id"])
    assert player["position"] == {"x": initial["x"] / 960, "y": initial["y"] / 600}
    assert result["question_started"] > previous.room.question_started.isoformat()
