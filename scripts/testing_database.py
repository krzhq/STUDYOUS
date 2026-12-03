"""Choose explicit test infrastructure, never implicitly test against Supabase."""

import os
from urllib.parse import quote, unquote, urlparse, urlunparse


def test_database_config(values):
    explicit = os.getenv("TEST_DATABASE_URL")
    candidate = explicit or values.get("DATABASE_URL", "")
    url = urlparse(candidate.replace("postgresql+psycopg", "postgresql"))
    if not explicit and url.hostname not in ("127.0.0.1", "localhost"):
        password = values.get("POSTGRES_PASSWORD")
        if not password:
            raise RuntimeError(
                "Set TEST_DATABASE_URL for an isolated test PostgreSQL server"
            )
        candidate = (
            "postgresql+psycopg://studyous:"
            + quote(password, safe="")
            + "@127.0.0.1:5433/studyous"
        )
        url = urlparse(candidate.replace("postgresql+psycopg", "postgresql"))
    if url.scheme not in ("postgres", "postgresql") or not url.hostname:
        raise RuntimeError("TEST_DATABASE_URL must be a PostgreSQL URI")
    args = {
        "host": url.hostname,
        "port": url.port or 5432,
        "user": unquote(url.username or ""),
        "password": unquote(url.password or ""),
        "dbname": "postgres",
        "autocommit": True,
    }
    # Preserve TLS and other connection options for explicitly configured test DBs.
    from psycopg.conninfo import conninfo_to_dict

    args.update(conninfo_to_dict(urlunparse(url._replace(path="/postgres"))))
    args["autocommit"] = True

    def database_url(name):
        return urlunparse(url._replace(scheme="postgresql+psycopg", path="/" + name))

    return args, database_url
