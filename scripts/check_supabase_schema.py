"""Restore the SQL Editor file and verify RLS in a disposable local database."""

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
if url.hostname not in ("127.0.0.1", "localhost"):
    raise SystemExit("Schema checks run only against disposable local databases.")
name = "studyous_restore_" + uuid.uuid4().hex[:12]
probe_role = "studyous_rls_" + uuid.uuid4().hex[:12]
args = {
    "host": url.hostname,
    "port": url.port or 5432,
    "user": unquote(url.username),
    "password": unquote(url.password or ""),
}
with psycopg.connect(**args, dbname="postgres", autocommit=True) as admin:
    admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
try:
    with psycopg.connect(**args, dbname=name, autocommit=True) as conn:
        conn.execute((root / "supabase_schema.sql").read_text(encoding="utf-8"))
        tables = conn.execute(
            "SELECT relname, relrowsecurity, relforcerowsecurity FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relkind='r'"
        ).fetchall()
        assert len(tables) == 19 and all(
            enabled and not forced for _, enabled, forced in tables
        )
        assert (
            conn.execute(
                "SELECT count(*) FROM pg_policies WHERE schemaname='public' AND policyname='studyous_api_deny_all'"
            ).fetchone()[0]
            == 19
        )
        assert (
            conn.execute("SELECT version_num FROM public.alembic_version").fetchone()[0]
            == "f124c6d73b05"
        )
        # Both the temporary NOLOGIN role and fixture row are rolled back.
        conn.execute("BEGIN")
        try:
            conn.execute(
                sql.SQL("CREATE ROLE {} NOLOGIN").format(sql.Identifier(probe_role))
            )
            assert not conn.execute(
                "SELECT has_table_privilege(%s, 'public.users', 'SELECT')",
                (probe_role,),
            ).fetchone()[0]
            conn.execute(
                "INSERT INTO public.rate_buckets (key, count, expires_at) VALUES ('rls_probe', 1, now())"
            )
            conn.execute(
                sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(
                    sql.Identifier(probe_role)
                )
            )
            conn.execute(
                sql.SQL(
                    "GRANT SELECT, INSERT, UPDATE, DELETE ON public.rate_buckets TO {}"
                ).format(sql.Identifier(probe_role))
            )
            conn.execute(
                sql.SQL("SET LOCAL ROLE {}").format(sql.Identifier(probe_role))
            )
            assert (
                conn.execute("SELECT count(*) FROM public.rate_buckets").fetchone()[0]
                == 0
            )
            assert (
                conn.execute("UPDATE public.rate_buckets SET count=999").rowcount == 0
            )
            assert conn.execute("DELETE FROM public.rate_buckets").rowcount == 0
            conn.execute("SAVEPOINT denied_write")
            try:
                conn.execute(
                    "INSERT INTO public.rate_buckets (key, count, expires_at) VALUES ('forged', 1, now())"
                )
            except psycopg.errors.InsufficientPrivilege:
                conn.execute("ROLLBACK TO SAVEPOINT denied_write")
            else:
                raise AssertionError("RLS unexpectedly allowed INSERT")
        finally:
            conn.execute("ROLLBACK")
    print(
        "PASS: SQL restored; 19 tables and deny policies; owner access works; unprivileged SELECT/INSERT/UPDATE/DELETE blocked."
    )
finally:
    with psycopg.connect(**args, dbname="postgres", autocommit=True) as admin:
        admin.execute(
            sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name))
        )
