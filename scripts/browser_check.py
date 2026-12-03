"""Run browser checks against a fresh PostgreSQL DB, leaving the user's DB untouched."""

import os
import subprocess
import sys
import time
import uuid
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import urlopen
import psycopg
from psycopg import sql
from dotenv import dotenv_values

root = Path(__file__).resolve().parents[1]
values = dotenv_values(root / ".env")
url = urlparse(values["DATABASE_URL"].replace("postgresql+psycopg", "postgresql"))
name = "studyous_browser_" + uuid.uuid4().hex[:10]
args = dict(
    host=url.hostname,
    port=url.port,
    user=url.username,
    password=url.password,
    dbname="postgres",
    autocommit=True,
)
env = {
    **os.environ,
    "DATABASE_URL": values["DATABASE_URL"].rsplit("/", 1)[0] + "/" + name,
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
browser_script = (
    "frontend/tests/browser-characters.mjs"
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
                with urlopen(
                    env["STUDYOUS_TEST_URL"] + "/api/health", timeout=1
                ) as response:
                    if response.status == 200:
                        break
            except Exception:
                time.sleep(0.2)
        else:
            raise RuntimeError(
                "Test server did not start; see .runtime/browser-server.log"
            )
        result = subprocess.run(["node", browser_script], cwd=root, env=env)
        if result.returncode:
            raise SystemExit(result.returncode)
finally:
    if process:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True
            )
        else:
            process.terminate()
        process.wait(timeout=15)
    with psycopg.connect(**args) as conn:
        conn.execute(
            sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name))
        )
