"""Build a clean SQL Editor snapshot from migrations in a disposable local DB."""

import importlib.util
import os
import re
import subprocess
import sys
import uuid
from pathlib import Path
from urllib.parse import unquote, urlparse

import psycopg
from dotenv import dotenv_values
from psycopg import sql

root = Path(__file__).resolve().parents[1]
url = urlparse(
    dotenv_values(root / ".env")["DATABASE_URL"].replace(
        "postgresql+psycopg", "postgresql"
    )
)
if url.hostname not in ("localhost", "127.0.0.1"):
    raise SystemExit(
        "Export uses disposable local databases only; leave the remote database untouched."
    )
name = "studyous_schema_" + uuid.uuid4().hex[:12]
args = {
    "host": url.hostname,
    "port": url.port or 5432,
    "user": unquote(url.username),
    "password": unquote(url.password or ""),
}
env = {
    **os.environ,
    "DATABASE_URL": dotenv_values(root / ".env")["DATABASE_URL"].rsplit("/", 1)[0]
    + "/"
    + name,
    "PYTHONPATH": str(root / "backend"),
    "AI_API_KEY": "",
}
with psycopg.connect(**args, dbname="postgres", autocommit=True) as admin:
    admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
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
        capture_output=True,
    )
    dump_env = {**os.environ, "PGPASSWORD": args["password"]}
    dump = subprocess.run(
        [
            str(root / ".runtime/postgres/pgsql/bin/pg_dump.exe"),
            "--schema-only",
            "--schema=public",
            "--no-owner",
            "--no-privileges",
            "--no-comments",
            "-h",
            args["host"],
            "-p",
            str(args["port"]),
            "-U",
            args["user"],
            "-d",
            name,
        ],
        env=dump_env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    ).stdout
    # psql metacommands cannot run in Supabase's SQL Editor. public already exists.
    lines = [
        line
        for line in dump.splitlines()
        if not line.startswith(("\\", "--"))
        and line
        not in (
            "CREATE SCHEMA public;",
            "SET row_security = off;",
            "SET transaction_timeout = 0;",
        )
    ]
    dump = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    with psycopg.connect(**args, dbname=name) as conn:
        revision = conn.execute(
            "SELECT version_num FROM public.alembic_version"
        ).fetchone()[0]
        triggers = conn.execute(
            "SELECT count(*) FROM pg_trigger WHERE NOT tgisinternal"
        ).fetchone()[0]
        functions = conn.execute(
            "SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='public'"
        ).fetchone()[0]
    migration = root / "backend/alembic/versions/f124c6d73b05_private_database_api.py"
    spec = importlib.util.spec_from_file_location("security_migration", migration)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    grants = []
    for table in module.TABLES:
        grants.append(f'REVOKE ALL ON TABLE public."{table}" FROM PUBLIC;')
        grants.append(f"""DO $permissions$
DECLARE api_role text;
BEGIN
  FOREACH api_role IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
    IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = api_role) THEN
      EXECUTE format('REVOKE ALL ON TABLE public.%I FROM %I', '{table}', api_role);
    END IF;
  END LOOP;
END
$permissions$;""")
    header = f"""-- Studyous: complete schema for a NEW / EMPTY Supabase project.
-- Generated from Alembic head {revision}; contains no users, passwords or API keys.
-- Run the entire file in SQL Editor as postgres. Existing Studyous tables cause
-- an error and rollback: this is a fresh install, not an overwrite/migration.
-- Current application has {functions} public functions and {triggers} custom triggers;
-- game logic and timestamps are managed by FastAPI, not database triggers.
-- Auth is Studyous JWT, not Supabase Auth. Browser Data API access is denied.
-- Backend DATABASE_URL must connect as the table owner (postgres), bypassing RLS.
-- Do not replace the deny policy with auth.uid() policies: IDs use custom auth.
BEGIN;
"""
    output = (
        header
        + dump
        + "\n\n"
        + "\n\n".join(grants)
        + f"\n\nINSERT INTO public.alembic_version (version_num) VALUES ('{revision}');\nCOMMIT;\n"
    )
    (root / "supabase_schema.sql").write_text(output, encoding="utf-8")
    print(
        f"Exported supabase_schema.sql: {len(module.TABLES)} tables, {functions} functions, {triggers} custom triggers; no application data."
    )
finally:
    with psycopg.connect(**args, dbname="postgres", autocommit=True) as admin:
        admin.execute(
            sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name))
        )
