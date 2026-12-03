"""Export private app data for SQL Editor and verify it in a disposable DB."""

import argparse
import hashlib
import logging
import os
import re
import subprocess
import uuid
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import quote, unquote, urlparse

import psycopg
from dotenv import dotenv_values
from psycopg import sql

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument(
    "--local",
    action="store_true",
    help="Use the original local cluster on port 5433 and POSTGRES_PASSWORD, even if DATABASE_URL now points at Supabase",
)
cli = parser.parse_args()
# Only connection fields are needed; unrelated malformed .env lines stay untouched.
logging.getLogger("dotenv.main").setLevel(logging.ERROR)
values = dotenv_values(root / ".env")
source_url = values["DATABASE_URL"]
if cli.local:
    source_url = (
        "postgresql://studyous:"
        + quote(values["POSTGRES_PASSWORD"], safe="")
        + "@127.0.0.1:5433/studyous"
    )
url = urlparse(source_url.replace("postgresql+psycopg", "postgresql"))
if url.hostname not in ("localhost", "127.0.0.1"):
    raise SystemExit(
        "Export only supports the local source database; remote databases are never changed."
    )
args = {
    "host": url.hostname,
    "port": url.port or 5432,
    "user": unquote(url.username),
    "password": unquote(url.password or ""),
    "options": "-c timezone=UTC",
}
source_name = unquote(url.path.lstrip("/"))
folder = (
    root
    / "private_exports"
    / datetime.now(UTC).strftime("studyous_%Y%m%d_%H%M%S_UTC")
)
folder.mkdir(parents=True, exist_ok=False)
target = folder / "supabase_data.unverified.sql"
scratch_name = "studyous_import_" + uuid.uuid4().hex[:12]
excluded = {"alembic_version", "credentials", "rate_buckets"}


def fingerprint(conn, table):
    digest = hashlib.sha256()
    count = 0
    with conn.cursor(name="verify_" + uuid.uuid4().hex[:8]) as cursor:
        cursor.execute(
            sql.SQL("SELECT to_jsonb(t)::text FROM public.{} t ORDER BY id").format(
                sql.Identifier(table)
            )
        )
        for (row,) in cursor:
            digest.update(row.encode("utf-8") + b"\n")
            count += 1
    return count, digest.hexdigest()


with psycopg.connect(**args, dbname=source_name) as source:
    source.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
    tables = [
        row[0]
        for row in source.execute(
            "SELECT tablename FROM pg_catalog.pg_tables WHERE schemaname='public' ORDER BY tablename"
        )
        if row[0] not in excluded
    ]
    snapshot = source.execute("SELECT pg_export_snapshot()").fetchone()[0]
    original = {table: fingerprint(source, table) for table in tables}
    command = [
        str(root / ".runtime/postgres/pgsql/bin/pg_dump.exe"),
        "--data-only",
        "--schema=public",
        "--column-inserts",
        "--rows-per-insert=100",
        "--no-owner",
        "--no-privileges",
        "--snapshot=" + snapshot,
        "-h",
        args["host"],
        "-p",
        str(args["port"]),
        "-U",
        args["user"],
        "-d",
        source_name,
    ]
    for table in sorted(excluded):
        command.append("--exclude-table-data=public." + table)
    result = subprocess.run(
        command,
        env={**os.environ, "PGPASSWORD": args["password"]},
        capture_output=True,
        check=False,
    )
    if result.returncode:
        raise SystemExit(
            "pg_dump failed; no data printed. Check local PostgreSQL connection."
        )
    dump = result.stdout.decode("utf-8")
    if os.name == "nt":
        # Windows pg_dump expands LF to CRLF, including inside SQL literals.
        # Undo that once, then use bytes for storage/restore to preserve data CRs.
        dump = dump.replace("\r\n", "\n")
    # Remove only pg_dump's known psql guards, never arbitrary lines from data.
    for guard in re.findall(r"(?m)^\\restrict ([A-Za-z0-9]+)\r?$", dump):
        dump = re.sub(r"(?m)^\\restrict " + guard + r"\r?\n", "", dump, count=1)
        dump = re.sub(r"(?m)^\\unrestrict " + guard + r"\r?\n", "", dump, count=1)
    dump = re.sub(r"(?m)^SET transaction_timeout = 0;\r?\n", "", dump, count=1)
    dump = re.sub(r"(?m)^SET row_security = off;\r?\n", "", dump, count=1)
    guard_sql = "\n".join(
        f"IF EXISTS (SELECT 1 FROM public.\"{table}\" LIMIT 1) THEN RAISE EXCEPTION 'Target Studyous tables must be empty; import cancelled'; END IF;"
        for table in tables
    )
    header = """-- PRIVATE STUDYOUS DATA: personal information and password hashes.
-- Run as postgres AFTER supabase_schema.sql in an EMPTY Studyous database.
-- Do not commit or publish. Existing passwords remain valid in Studyous.
-- Auth sessions, rate limits and migration metadata intentionally excluded.
-- This is a snapshot: changes made locally after export are not included.
BEGIN;
SET LOCAL TIME ZONE 'UTC';
DO $empty_target$
BEGIN
"""
    target.write_bytes(
        (
            header + guard_sql + "\nEND\n$empty_target$;\n\n" + dump + "\nCOMMIT;\n"
        ).encode("utf-8")
    )

# Restore the exact two SQL files, then compare EVERY persisted row, not just counts.
with psycopg.connect(**args, dbname="postgres", autocommit=True) as admin:
    admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(scratch_name)))
try:
    with psycopg.connect(**args, dbname=scratch_name, autocommit=True) as restored:
        restored.execute((root / "supabase_schema.sql").read_text(encoding="utf-8"))
        restored.execute(target.read_bytes().decode("utf-8"))
    with psycopg.connect(**args, dbname=scratch_name) as restored:
        for table in tables:
            if fingerprint(restored, table) != original[table]:
                raise RuntimeError("Restore verification failed for table " + table)
finally:
    with psycopg.connect(**args, dbname="postgres", autocommit=True) as admin:
        admin.execute(
            sql.SQL("DROP DATABASE {} WITH (FORCE)").format(
                sql.Identifier(scratch_name)
            )
        )

target.rename(folder / "supabase_data.sql")
uploads = Path(values.get("UPLOAD_DIR") or "backend/uploads")
if not uploads.is_absolute():
    uploads = root / uploads
file_count = 0
if uploads.is_dir():
    with zipfile.ZipFile(
        folder / "uploads.zip", "w", compression=zipfile.ZIP_DEFLATED
    ) as archive:
        for file in uploads.rglob("*"):
            if file.is_file() and file.resolve().is_relative_to(uploads.resolve()):
                archive.write(
                    file, "backend/uploads/" + file.relative_to(uploads).as_posix()
                )
                file_count += 1

counts = "\n".join(f"- `{table}`: {original[table][0]}" for table in tables)
(folder / "IMPORT.md").write_text(
    f"""# Перенос данных Studyous

1. В SQL Editor Supabase выполните `supabase_schema.sql` из корня проекта (если ещё не выполнен).
2. В SQL Editor от имени `postgres` выполните ВЕСЬ `supabase_data.sql` из этой папки.
3. Подключите FastAPI к Supabase через `DATABASE_URL`, как описано в `SUPABASE_SETUP.md`.
4. Войдите на сайте Studyous со старой почтой и паролем. Это НЕ Supabase Auth: пользователи находятся в `public.users`, а не `auth.users`.
5. Если есть `uploads.zip`, перенесите его в Supabase Storage через `scripts/migrate_media.py --zip ПУТЬ_К_АРХИВУ`, затем повторите с `--apply` (см. `DEPLOYMENT.md`). В архиве {file_count} файлов. SQL Editor не загружает файлы в Storage; скрипт обновляет ссылки в БД.

Все данные проверены восстановлением в отдельную локальную базу: содержимое каждой строки совпало. Рабочая база не изменялась. Импорт отменится целиком, если в целевых таблицах уже есть записи. Не запускайте поверх новых регистраций.

Активные токены входа, технические rate limits и версия Alembic не переносятся; нужен повторный вход. Пароли сохранены как исходные хеши, статистика и внешность сохранены. Это снимок на момент экспорта: последующие изменения не попадут в него автоматически.

Дамп содержит персональные данные и хеши паролей; храните приватно. Папка исключена из Git и Docker.

## Количество записей

{counts}
""",
    encoding="utf-8",
)
print("PASS: full row-by-row restore verification completed.")
print("Private export: " + str(folder.relative_to(root)))
print(
    f"Tables: {len(tables)}; users: {original['users'][0]}; total rows: {sum(value[0] for value in original.values())}; uploaded files: {file_count}."
)
