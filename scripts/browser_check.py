"""Run browser checks against a fresh PostgreSQL DB, leaving the user's DB untouched."""

import os
import subprocess
import sys
import time
import uuid
from pathlib import Path
from urllib.request import urlopen
import psycopg
from psycopg import sql
from dotenv import dotenv_values
from testing_database import test_database_config

root = Path(__file__).resolve().parents[1]
values = dotenv_values(root / ".env")
args, database_url = test_database_config(values)
name = "studyous_browser_" + uuid.uuid4().hex[:10]
env = {
    **os.environ,
    "DATABASE_URL": database_url(name),
    "UPLOAD_DIR": str(root / ".runtime/test-uploads" / name),
    "STORAGE_BACKEND": "local",
    "SUPABASE_URL": "",
    "SUPABASE_SECRET_KEY": "",
    "SUPABASE_SERVICE_ROLE_KEY": "",
    "FRONTEND_URL": "",
    "COOKIE_SAMESITE": "strict",
    "COOKIE_SECURE": "false",
    "SERVE_FRONTEND": "true",
    "JWT_SECRET": "studyous-isolated-browser-tests-secret-32-plus",
    "ALLOWED_ORIGINS": "http://127.0.0.1:8001",
    "PYTHONPATH": str(root / "backend"),
    "STUDYOUS_BROWSER_TEST": "1",
    "STUDYOUS_TEST_URL": "http://127.0.0.1:8001",
    "AI_API_KEY": values.get("AI_API_KEY", "") if "--ai" in sys.argv else "",
    "STUDYOUS_TEST_AI": "1" if "--ai" in sys.argv else "0",
}
if "--ai" in sys.argv:
    from pptx import Presentation

    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[1])
    slide.shapes.title.text = "Classroom geometry"
    slide.placeholders[
        1
    ].text = "A triangle has three sides. In Euclidean geometry its interior angles add up to 180 degrees. A square has four equal sides and four right angles. A right angle measures 90 degrees. A pentagon has five sides. The perimeter of a square is four times its side length."
    deck.save(root / ".runtime" / "game-ai-material.pptx")
process = None
preview = None
auth_check = "--auth" in sys.argv
split = "--split" in sys.argv or auth_check
if split:
    origin = "http://localhost:4173" if auth_check else "http://127.0.0.1:4173"
    env["ALLOWED_ORIGINS"] = origin
    env["FRONTEND_URL"] = origin
    env["BACKEND_URL"] = "http://127.0.0.1:8001"
    env["SERVE_FRONTEND"] = "false"
    env["STUDYOUS_TEST_URL"] = origin
browser_script = (
    "frontend/tests/browser-auth.mjs"
    if auth_check
    else
    "frontend/tests/browser-split.mjs"
    if split
    else "frontend/tests/browser-characters.mjs"
    if "--characters" in sys.argv
    else "frontend/tests/browser-games.mjs"
    if "--games" in sys.argv
    else "frontend/tests/browser-check.mjs"
)
with psycopg.connect(**args) as conn:
    conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
try:
    subprocess.run(
        [
            sys.executable,
            "-m",
            "alembic",
            "-c",
            "backend/alembic.ini",
            "upgrade",
            "head",
        ],
        cwd=root,
        env=env,
        check=True,
    )
    with (root / ".runtime" / "browser-server.log").open(
        "w", encoding="utf-8"
    ) as logfile:
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "app.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                "8001",
                "--no-access-log",
            ],
            cwd=root,
            env=env,
            stdout=logfile,
            stderr=logfile,
        )
        for attempt in range(50):
            try:
                with urlopen("http://127.0.0.1:8001/api/health", timeout=1) as response:
                    if response.status == 200:
                        break
            except Exception:
                time.sleep(0.2)
        else:
            raise RuntimeError(
                "Test server did not start; see .runtime/browser-server.log"
            )
        if split:
            vite_cli = next(
                path
                for path in (
                    root / "frontend/node_modules/vite/bin/vite.js",
                    root / "node_modules/vite/bin/vite.js",
                )
                if path.exists()
            )
            preview = subprocess.Popen(
                [
                    "node",
                    str(vite_cli),
                    "preview",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    "4173",
                    "--strictPort",
                ],
                cwd=root / "frontend",
                env=env,
                stdout=logfile,
                stderr=logfile,
            )
            for attempt in range(50):
                try:
                    with urlopen(env["STUDYOUS_TEST_URL"], timeout=1) as response:
                        if response.status == 200:
                            break
                except Exception:
                    time.sleep(0.2)
            else:
                raise RuntimeError("Vite preview did not start")
        result = subprocess.run(["node", browser_script], cwd=root, env=env)
        if result.returncode:
            raise SystemExit(result.returncode)
finally:
    for running in (preview, process):
        if not running:
            continue
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/PID", str(running.pid), "/T", "/F"], capture_output=True
            )
        else:
            running.terminate()
        running.wait(timeout=15)
    with psycopg.connect(**args) as conn:
        conn.execute(
            sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name))
        )
