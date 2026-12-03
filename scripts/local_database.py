"""Initialize the isolated local database without exposing credentials in shell arguments."""

from pathlib import Path
import secrets
import subprocess
from urllib.parse import urlparse
import psycopg
from dotenv import dotenv_values

root = Path(__file__).resolve().parents[1]
env = root / ".env"
runtime = root / ".runtime"
runtime.mkdir(exist_ok=True)
if not env.exists():
    password = secrets.token_hex(24)
    env.write_text(
        f"POSTGRES_PASSWORD={password}\nDATABASE_URL=postgresql+psycopg://studyous:{password}@127.0.0.1:5433/studyous\nJWT_SECRET={secrets.token_hex(48)}\nALLOWED_ORIGINS=http://localhost:8000,http://127.0.0.1:8000,http://localhost:5173,http://127.0.0.1:5173\nCOOKIE_SECURE=false\nAI_API_KEY=\nAI_BASE_URL=https://api.openai.com/v1\nAI_MODEL=gpt-4.1-mini\n",
        encoding="utf-8",
    )
values = dotenv_values(env)
url = urlparse(values["DATABASE_URL"].replace("postgresql+psycopg", "postgresql"))
if url.hostname not in ("127.0.0.1", "localhost") or url.port != 5433:
    print("Using the configured external database; local cluster setup skipped.")
    raise SystemExit(0)
binary = runtime / "postgres" / "pgsql" / "bin"
data = runtime / "pgdata"
if not (data / "PG_VERSION").exists():
    password_file = runtime / "pg-password"
    password_file.write_text(url.password, encoding="utf-8")
    try:
        subprocess.run(
            [
                str(binary / "initdb.exe"),
                "-D",
                str(data),
                "-U",
                url.username,
                "--pwfile=" + str(password_file),
                "-A",
                "scram-sha-256",
                "-E",
                "UTF8",
                "--locale=C",
            ],
            check=True,
        )
    finally:
        password_file.unlink(missing_ok=True)
status = subprocess.run(
    [str(binary / "pg_ctl.exe"), "-D", str(data), "status"], capture_output=True
)
if status.returncode:
    subprocess.run(
        [
            str(binary / "pg_ctl.exe"),
            "-D",
            str(data),
            "-l",
            str(runtime / "postgres.log"),
            "-o",
            "-h 127.0.0.1 -p 5433",
            "start",
        ],
        check=True,
    )
with psycopg.connect(
    host=url.hostname,
    port=url.port,
    user=url.username,
    password=url.password,
    dbname="postgres",
    autocommit=True,
) as conn:
    if not conn.execute(
        "SELECT 1 FROM pg_database WHERE datname = %s", (url.path[1:],)
    ).fetchone():
        conn.execute(
            psycopg.sql.SQL("CREATE DATABASE {}").format(
                psycopg.sql.Identifier(url.path[1:])
            )
        )
print("Local PostgreSQL is ready.")
