"""Open the project's PostgreSQL console without putting a password in argv."""

import argparse
import os
import subprocess
from pathlib import Path
from urllib.parse import unquote, urlparse

from dotenv import dotenv_values

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(
    description="Studyous database console (read-only by default)"
)
parser.add_argument(
    "--tables", action="store_true", help="List all public tables and exit"
)
parser.add_argument(
    "--users",
    action="store_true",
    help="Show registered users, without password hashes",
)
parser.add_argument(
    "--feedback", action="store_true", help="Show feedback with author identity"
)
args = parser.parse_args()
url = urlparse(
    dotenv_values(root / ".env")["DATABASE_URL"].replace(
        "postgresql+psycopg", "postgresql"
    )
)
psql = root / ".runtime/postgres/pgsql/bin/psql.exe"
if not psql.exists():
    raise SystemExit(
        "Local psql not found. Use DBeaver or run scripts/setup.ps1 first."
    )
command = [
    str(psql),
    "-X",
    "-h",
    url.hostname,
    "-p",
    str(url.port or 5432),
    "-U",
    unquote(url.username),
    "-d",
    unquote(url.path.lstrip("/")),
]
if args.tables:
    command += ["-c", "\\dt public.*"]
elif args.users:
    command += [
        "-c",
        "SELECT id, public_id, name, email, role, created_at FROM users ORDER BY created_at DESC;",
    ]
elif args.feedback:
    command += [
        "-c",
        "SELECT created_at, user_name, user_public_id, user_id, body FROM feedback ORDER BY created_at DESC;",
    ]
else:
    print(
        "Studyous PostgreSQL. Read-only session. List tables: \\dt  |  View users: TABLE users;  |  Exit: \\q",
        flush=True,
    )
env = {
    **os.environ,
    "PGPASSWORD": unquote(url.password or ""),
    "PGOPTIONS": "-c default_transaction_read_only=on",
    "PGCLIENTENCODING": "UTF8",
    "PSQL_PAGER": "",
}
raise SystemExit(subprocess.run(command, env=env, check=False).returncode)
