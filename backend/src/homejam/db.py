"""PostgreSQL engine and sessions. Synchronous SQLAlchemy 2; FastAPI runs sync endpoints in threads."""

import re
import time
from collections.abc import Iterator
from typing import Any

import psycopg
from fastapi import Request
from psycopg.types.string import StrDumper
from sqlalchemy import Engine, create_engine, event, func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.sql.elements import ColumnElement

from homejam.config import ConfigError, Settings

# Any number, the same for every connection to this database.
WRITE_LOCK = 4_655_001
_HAS_LOCK = "homejam_has_write_lock"
_WRITES = re.compile(
    r"\s*(INSERT|UPDATE|DELETE|MERGE|COPY|WITH\b.*\b(INSERT|UPDATE|DELETE|MERGE))\b",
    re.IGNORECASE | re.DOTALL,
)
LOCK_TIMEOUT_S = 30
CONNECT_TIMEOUT_S = 10


class _Text(StrDumper):
    """Tags of files and titles of videos can contain the character zero, which PostgreSQL refuses."""

    def dump(self, obj: str) -> Any:
        return super().dump(obj.replace("\0", ""))


def make_engine(settings: Settings) -> Engine:
    if settings.database_url is None:
        raise ConfigError(
            "DATABASE_URL is missing: postgresql://user:password@host:5432/name, or compose.postgres.yaml "
            "in COMPOSE_FILE for a database next to the server"
        )
    # No limit of connections: requests can keep theirs while they wait for the lock of the player, and
    # whoever has the lock needs one as well. With a limit both wait for each other. `limit_concurrency` of
    # the web server bounds them.
    engine = create_engine(
        settings.database_url,
        hide_parameters=True,
        pool_size=10,
        max_overflow=-1,
        # The database may have restarted.
        pool_pre_ping=True,
        connect_args={"connect_timeout": CONNECT_TIMEOUT_S, "application_name": "homejam"},
    )

    @event.listens_for(engine, "connect")
    def _on_connect(connection: psycopg.Connection[Any], _record: Any) -> None:
        connection.adapters.register_dumper(str, _Text)
        connection.execute(f"SET lock_timeout = '{LOCK_TIMEOUT_S}s'")
        # The worker has read something and then downloads for minutes. Some providers end that.
        connection.execute("SET idle_in_transaction_session_timeout = 0")
        connection.commit()

    _one_writer(engine)
    return engine


def _one_writer(engine: Engine) -> None:
    """Only one transaction writes at a time, the others wait before their first change. Much of the code
    reads something and then writes what follows from it, and nothing may change in between; two that change
    the same rows in another order would also stop each other. For a server at home it is fast enough."""

    @event.listens_for(engine, "before_cursor_execute")
    def _before(connection: Any, cursor: Any, statement: str, *_: Any) -> None:
        if _WRITES.match(statement):
            _wait_for_lock(connection.info, cursor)

    def _ended(connection: Any, *_: Any) -> None:
        # A connection that broke has nothing any more, and asking it would hide the reason.
        if not connection.invalidated:
            connection.info.pop(_HAS_LOCK, None)

    for name in ("commit", "rollback", "rollback_savepoint"):
        event.listen(engine, name, _ended)


def _wait_for_lock(info: dict[str, Any], cursor: Any) -> None:
    if not info.get(_HAS_LOCK):
        cursor.execute(f"SELECT pg_advisory_xact_lock({WRITE_LOCK})")
        info[_HAS_LOCK] = True


def make_sessionmaker(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False)


def begin_write(db: Session) -> None:
    """Keep the next read and write together: from here on nobody else writes until the transaction ends."""
    connection = db.connection()
    cursor = connection.connection.cursor()
    try:
        _wait_for_lock(connection.info, cursor)
    finally:
        cursor.close()


def write_alone(connection: Any) -> None:
    """For a transaction that only writes into tables of its own, so that nobody has to wait for it."""
    connection.info[_HAS_LOCK] = True


def nocase(column: Any) -> ColumnElement[str]:
    """To sort and compare without a difference between upper and lower case. Only A to Z: all texts have the
    collation "C" (`models.TEXT`), so the order does not depend on the database."""
    return func.lower(column)


def database_bytes(db: Session) -> int:
    return db.scalar(select(func.pg_database_size(func.current_database()))) or 0


def wait_for_database(engine: Engine, timeout_s: float = 60) -> None:
    """After a start of the computer the database may need longer than the server."""
    deadline = time.monotonic() + timeout_s
    while True:
        try:
            with engine.connect():
                return
        except OperationalError as exc:
            # Nothing else of the address: the password can also stand behind the question mark.
            where = f"{engine.url.database} on {engine.url.host}"
            reason = str(exc.orig).strip()
            # What the server itself says has a code, except when nobody got through to it.
            is_refused = any(text in reason for text in ("authentication failed", "does not exist", "pg_hba"))
            if is_refused or time.monotonic() >= deadline:
                raise ConfigError(f"The database {where} cannot be opened: {reason}") from None
            time.sleep(1)


def get_db(request: Request) -> Iterator[Session]:
    """FastAPI dependency: one session per request, committed by the endpoint itself."""
    session_factory: sessionmaker[Session] = request.app.state.sessionmaker
    with session_factory() as session:
        yield session
