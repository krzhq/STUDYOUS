import asyncio
import logging
import secrets
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.exc import TimeoutError as DatabaseTimeout

from .config import settings
from .database import SessionLocal, run_db
from .models import Credential, Player, Room, now
from .routers import auth, characters, feedback, games, rooms, social, study
from .schemas import MovementIn
from .security import digest
from .services.inputs import inputs
from .services.media import media_storage
from .services.realtime import hub, publish, wake_clock
from .services.rooms import (
    broadcast_presence,
    motion_events,
    room_events,
    tick_room,
)
from .services.standing import controls

log = logging.getLogger("studyous")


def active_room_ids():
    with SessionLocal() as db:
        return db.scalars(
            select(Room.id).where(
                (Room.status == "question")
                | ((Room.status == "reveal") & (Room.mode != "quiz"))
            )
        ).all()


def tick_room_events(room_id):
    with SessionLocal() as db:
        room = db.scalar(
            select(Room).where(Room.id == room_id).with_for_update(skip_locked=True)
        )
        if not room:
            return []  # Keep pending one-shot jumps when another request holds the room.
        pending = inputs.for_room(room_id)
        if pending and room.mode == "standing" and room.status == "question":
            players = {
                p.user_id: p
                for p in db.scalars(select(Player).where(Player.room_id == room_id))
            }
            deadline = (
                room.question_started.timestamp()
                + room.questions[room.question_index]["seconds"]
            )
            for item in pending:
                if item.received_at.timestamp() > deadline:
                    continue
                try:
                    controls(
                        db,
                        room,
                        players.get(item.user_id),
                        item.data,
                        item.source,
                        commit=False,
                        received_at=item.received_at,
                    )
                except HTTPException:
                    pass
        changed = tick_room(db, room)
        events = (
            room_events(db, room)
            if changed
            else motion_events(db, room)
            if getattr(room, "motion_changed", False)
            else []
        )
        db.commit()
    inputs.acknowledge(pending)  # Clear jumps only after successful persistence.
    return events


async def room_clock():
    while True:
        room_ids = []
        try:
            room_ids = await run_db(active_room_ids)
            for room_id in room_ids:
                events = await run_db(tick_room_events, room_id)
                await publish(events)
        except Exception:
            log.exception("Room clock failed")
        if room_ids or hub.clock_wakeup is None:
            await asyncio.sleep(0.08 if room_ids else 1)
        else:
            try:
                await asyncio.wait_for(hub.clock_wakeup.wait(), timeout=1)
            except TimeoutError:
                pass
            hub.clock_wakeup.clear()


@asynccontextmanager
async def lifespan(app):
    hub.clock_wakeup = asyncio.Event()
    task = asyncio.create_task(room_clock())
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


app = FastAPI(title="Studyous", lifespan=lifespan)


@app.exception_handler(DatabaseTimeout)
@app.exception_handler(OperationalError)
async def database_unavailable(request: Request, error):
    log.warning("Database temporarily unavailable: %s", type(error).__name__)
    return JSONResponse(
        {"detail": "database_unavailable"},
        status_code=503,
        headers={"Retry-After": "2"},
    )


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def headers(request: Request, call_next):
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        origin = request.headers.get("origin")
        if origin and origin not in settings.origins:
            return JSONResponse({"detail": "origin_denied"}, status_code=403)
    size = request.headers.get("content-length")
    if size and (not size.isdigit() or int(size) > 16 * 1024 * 1024):
        return JSONResponse({"detail": "file_too_large"}, status_code=413)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Content-Security-Policy"] = (
        f"default-src 'self'; img-src 'self' data: blob: {settings.supabase_url}; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self' ws: wss:; font-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
    )
    if request.url.path.startswith("/api"):
        response.headers["Cache-Control"] = "no-store"
    return response


for router in (
    auth.router,
    study.router,
    games.router,
    rooms.router,
    social.router,
    characters.router,
    feedback.router,
):
    app.include_router(router)


@app.get("/api/health")
def health():
    with SessionLocal() as db:
        db.execute(select(1))
    return {"status": "ok"}


def consume_socket_ticket(ticket):
    with SessionLocal() as db:
        credential = db.scalar(
            select(Credential)
            .where(
                Credential.id == digest(ticket),
                Credential.kind == "socket",
                Credential.expires_at > now(),
            )
            .with_for_update()
        )
        user_id = credential.user_id if credential else None
        if credential:
            db.delete(credential)
            db.commit()
        return user_id


@app.websocket("/ws")
async def websocket(ws: WebSocket):
    if ws.headers.get("origin") not in settings.origins:
        await ws.close(code=1008)
        return
    try:
        user_id = await run_db(consume_socket_ticket, ws.query_params.get("ticket", ""))
    except (DatabaseTimeout, OperationalError):
        await ws.close(code=1013)
        return
    if user_id is None:
        await ws.close(code=1008)
        return
    await ws.accept()
    hub.connections[user_id].add(ws)
    connection_key, last_move = secrets.token_hex(8), 0.0
    try:
        await ws.send_json({"type": "connected"})
        await broadcast_presence(user_id)
        while True:
            message = await asyncio.wait_for(ws.receive_text(), timeout=60)
            if message == "ping":
                await ws.send_json({"type": "pong"})
            elif len(message) < 512 and message.startswith("{"):
                if time.monotonic() - last_move < 0.035:
                    continue
                last_move = time.monotonic()
                try:
                    data = MovementIn.model_validate_json(message)
                    inputs.submit(user_id, connection_key, data)
                    await wake_clock()
                except ValidationError:
                    pass  # Stale/forged inputs never change the world or answers.
            else:
                await ws.close(code=1008)
                break
    except (WebSocketDisconnect, TimeoutError, RuntimeError):
        pass
    finally:
        inputs.disconnect(user_id, connection_key)
        hub.connections[user_id].discard(ws)
        await broadcast_presence(user_id)


if settings.storage_backend == "local":
    avatar_dir = Path(settings.upload_dir) / "avatars"
    avatar_dir.mkdir(parents=True, exist_ok=True)
    app.mount("/media/avatars", StaticFiles(directory=avatar_dir), name="avatars")
else:

    @app.get("/media/{category}/{filename}", include_in_schema=False)
    def legacy_media(category: str, filename: str):
        try:
            url = media_storage.public_url(category + "/" + filename)
        except ValueError:
            raise HTTPException(404, "not_found") from None
        return RedirectResponse(url, status_code=307)


dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if settings.serve_frontend and dist.exists():
    app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/{path:path}")
    def frontend(path: str):
        if path.startswith(("api/", "media/")):
            return JSONResponse({"detail": "not_found"}, status_code=404)
        candidate = (dist / path).resolve()
        if candidate.is_relative_to(dist.resolve()) and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(dist / "index.html")
