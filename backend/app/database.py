import asyncio
import logging
import time

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import settings

engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    pool_recycle=180,
    pool_size=5,
    max_overflow=5,
    pool_timeout=5,
    # Psycopg 3: None disables automatic server-side PREPARE, including when
    # DATABASE_URL points at Supabase's transaction pooler on port 6543.
    connect_args={"prepare_threshold": None},
)
SessionLocal = sessionmaker(engine, expire_on_commit=False)
log = logging.getLogger("studyous.database")


async def run_db(operation, *args, **kwargs):
    """The operation must create/close its own Session and return plain data."""
    return await asyncio.to_thread(operation, *args, **kwargs)


@event.listens_for(engine, "before_cursor_execute")
def prohibit_event_loop_sql(
    connection, cursor, statement, parameters, context, executemany
):
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return
    raise RuntimeError(
        "Synchronous SQL in event loop: use a def endpoint or run_db with a thread-local Session"
    )


@event.listens_for(engine, "checkout")
def log_checkout(connection, record, proxy):
    record.info["checkout_started"] = time.monotonic()
    log.debug("DB checkout: active=%s", engine.pool.checkedout())


@event.listens_for(engine, "checkin")
def log_checkin(connection, record):
    started = record.info.pop("checkout_started", None)
    if started is not None and time.monotonic() - started > 2:
        log.warning(
            "Slow DB checkout: held=%.2fs active_before_return=%s",
            time.monotonic() - started,
            engine.pool.checkedout(),
        )


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        # close() also rolls back unfinished transactions and returns checkout.
        db.close()
