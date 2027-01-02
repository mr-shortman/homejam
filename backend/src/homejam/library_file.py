"""The whole database as one SQLite file: backups, what one server sends another, and the libraries of
servers from before PostgreSQL. Such a file needs no program besides Homejam, fits every version of
PostgreSQL, and any later Homejam can read it.

It has the tables of the database with the same names and columns, and nothing else: no index, no foreign
keys. `alembic_version` says which version of the schema it is. To read an older one, the schema of that
version is made in the database, filled, and then migrated like every other database."""

import itertools
import logging
import secrets
import sqlite3
import warnings
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from alembic.util import CommandError
from sqlalchemy import Connection, Engine
from sqlalchemy.orm import Session
from sqlalchemy.types import TypeEngine

from homejam.catalog import reindex_all
from homejam.config import ConfigError, Settings, check_media_dir
from homejam.db import wait_for_database, write_alone
from homejam.migrate import alembic_config, sqlite_config, upgrade_to_head
from homejam.models import Base, ServerState, Track, set_server_state
from homejam.old_name import adopt_old_data

logger = logging.getLogger(__name__)

VERSION_TABLE = "alembic_version"
# Made from the other tables.
NOT_SAVED = frozenset(("track_search",))
# What PostgreSQL began with.
_FIRST = "0036"
_CHUNK = 500
_TEMPORARY_SCHEMA = "homejam_reading"


# How far the ids are, also of rows that were deleted: a new row must never get the id of an old one, which
# apps, queues and other servers may still know.
_IDS = sa.Table(
    "id_sequences",
    sa.MetaData(),
    sa.Column("name", sa.String, primary_key=True),
    sa.Column("last_id", sa.BigInteger, nullable=False),
)
# In the data folder: there is a library in the database.
MARK = ".homejam-library"


class UnknownVersionError(Exception):
    """The file comes from a newer Homejam."""


class IncompleteError(sqlite3.DatabaseError):
    """Tables or columns are missing."""


def open_file(file: Path) -> Engine:
    engine = sa.create_engine(sa.URL.create("sqlite", database=str(file)), hide_parameters=True)

    @sa.event.listens_for(engine, "connect")
    def _on_connect(connection: sqlite3.Connection, _record: object) -> None:
        connection.execute("PRAGMA foreign_keys=ON")

    return engine


@contextmanager
def _opened(file: Path) -> Iterator[Engine]:
    engine = open_file(file)
    try:
        yield engine
    finally:
        engine.dispose()


def check_file(file: Path) -> str:
    """What is wrong with it, or "ok"."""
    try:
        with closing(sqlite3.connect(f"{file.resolve().as_uri()}?mode=ro", uri=True)) as db:
            return str(db.execute("PRAGMA integrity_check").fetchone()[0])
    except sqlite3.Error as exc:
        return str(exc)


def version_of(file: Path) -> str:
    """Raises `sqlite3.Error` when it is no library."""
    with closing(sqlite3.connect(file)) as db:
        row = db.execute(f"SELECT version_num FROM {VERSION_TABLE}").fetchone()
    if row is None:
        raise sqlite3.DatabaseError("The file has no version")
    return str(row[0])


# --- writing --------------------------------------------------------------------------------------------


def write_file(engine: Engine, target: Path) -> None:
    """The database as it is at this moment, while the server goes on working. An older `target` stays until
    the new one is complete."""
    unfinished = target.with_name(f".{target.name}.{secrets.token_hex(4)}.new")
    try:
        with engine.connect().execution_options(
            isolation_level="REPEATABLE READ", postgresql_readonly=True
        ) as connection:
            if not _has_library(connection):
                raise ConfigError("There is no library in the database")
            _write(connection, unfinished)
        problem = check_file(unfinished)
        if problem != "ok":
            raise RuntimeError(f"The snapshot is damaged: {problem}")
        unfinished.replace(target)
    finally:
        unfinished.unlink(missing_ok=True)


def _write(connection: Connection, target: Path) -> None:
    present = _tables(connection)
    with _opened(target) as engine, engine.begin() as file:
        copies = {name: _plain(table) for name, table in present.items() if name not in NOT_SAVED}
        for name, copy in copies.items():
            copy.create(file)
            rows = connection.execute(sa.select(present[name]), execution_options={"yield_per": _CHUNK})
            for chunk in rows.mappings().partitions():
                file.execute(copy.insert(), [dict(row) for row in chunk])
        _IDS.create(file)
        for name in copies:
            sequence = _sequence(connection, present[name])
            if sequence is not None:
                last = connection.exec_driver_sql(
                    f"SELECT last_value FROM {sequence} WHERE is_called"
                ).scalar()
                if last is not None:
                    file.execute(_IDS.insert().values(name=name, last_id=last))


def _sequence(connection: Connection, table: sa.Table) -> str | None:
    """What gives the rows their ids."""
    key = list(table.primary_key.columns)
    if len(key) != 1 or key[0].autoincrement is not True:
        return None
    return connection.scalar(sa.select(sa.func.pg_get_serial_sequence(table.name, key[0].name)))


def _tables(connection: Connection) -> dict[str, sa.Table]:
    """The tables that are there, whatever version they have; what others depend on comes first."""
    metadata = sa.MetaData()
    with warnings.catch_warnings():
        # Indexes with expressions, which nobody needs here.
        warnings.simplefilter("ignore", sa.exc.SAWarning)
        metadata.reflect(connection)
    return {table.name: table for table in metadata.sorted_tables}


def _plain(table: sa.Table) -> sa.Table:
    return sa.Table(
        table.name,
        sa.MetaData(),
        *(
            sa.Column(
                column.name, _type(column.type), primary_key=column.primary_key, nullable=column.nullable
            )
            for column in table.c
        ),
    )


def _type(there: TypeEngine[Any]) -> TypeEngine[Any]:
    """Types that both databases convert to the same values in Python."""
    if isinstance(there, sa.JSON):
        return sa.JSON(none_as_null=True)
    for known in (sa.Boolean, sa.BigInteger, sa.Float, sa.Date, sa.DateTime, sa.LargeBinary, sa.String):
        if isinstance(there, known):
            return known()
    raise TypeError(f"No type for {there!r}")


# --- reading --------------------------------------------------------------------------------------------


def load_file(connection: Connection, file: Path) -> None:
    """Fill an empty schema from a file and bring it to the version of this program. The file is changed when
    it is from before PostgreSQL, so it has to be a copy. Everything in the transaction of the caller."""
    version = version_of(file)
    if version < _FIRST:
        with _opened(file) as old:
            _check_version(sqlite_config(old), version)
            command.upgrade(sqlite_config(old), "head")
        version = _FIRST
    config = alembic_config(connection)
    _check_version(config, version)
    command.upgrade(config, version)
    with _opened(file) as engine, engine.connect() as source:
        there = sa.inspect(source)
        names = set(there.get_table_names())
        ids = {name: last for name, last in source.execute(sa.select(_IDS))} if _IDS.name in names else {}
        for name, table in _tables(connection).items():
            if name == VERSION_TABLE or name in NOT_SAVED:
                continue
            columns = {str(column["name"]) for column in there.get_columns(name)} if name in names else set()
            missing = {column.name for column in table.c} - columns
            if missing:
                raise IncompleteError(f"{name} has no {', '.join(sorted(missing))}")
            _fill(connection, table, source, ids.get(name, 0))
    upgrade_to_head(connection)
    reindex_all(connection)


def _check_version(config: Config, version: str) -> None:
    try:
        revision = ScriptDirectory.from_config(config).get_revision(version)
    except CommandError as exc:
        raise UnknownVersionError(version) from exc
    # Alembic also accepts command-line shortcuts like "head" and partial ids.
    if revision is None or revision.revision != version:
        raise UnknownVersionError(version)


def _fill(connection: Connection, table: sa.Table, source: Connection, last_id: int) -> None:
    # Both sides with the same types, see `_type`.
    plain = _plain(table)
    for chunk in source.execute(sa.select(plain)).mappings().partitions(_CHUNK):
        connection.execute(plain.insert(), [dict(row) for row in chunk])
    sequence = _sequence(connection, table)
    if sequence is not None:
        highest = connection.scalar(sa.select(sa.func.max(next(iter(table.primary_key.columns))))) or 0
        if max(highest, last_id) > 0:
            connection.execute(sa.select(sa.func.setval(sequence, max(highest, last_id))))


@contextmanager
def _own_schema(engine: Engine) -> Iterator[Connection]:
    """Tables that nobody else ever sees: nothing of it is committed."""
    with engine.connect() as connection:
        write_alone(connection)
        connection.exec_driver_sql(f"CREATE SCHEMA {_TEMPORARY_SCHEMA}")
        connection.exec_driver_sql(f"SET LOCAL search_path TO {_TEMPORARY_SCHEMA}")
        try:
            yield connection
        finally:
            connection.rollback()


def renew_file(engine: Engine, file: Path) -> None:
    """Bring a file to the version of this program."""
    if version_of(file) == ScriptDirectory.from_config(alembic_config()).get_current_head():
        return
    new = file.with_name(f"{file.name}.new")
    new.unlink(missing_ok=True)
    try:
        with _own_schema(engine) as connection:
            load_file(connection, file)
            _write(connection, new)
        new.replace(file)
    finally:
        new.unlink(missing_ok=True)


# --- the start of the server ----------------------------------------------------------------------------

# Which file the library in the database comes from.
_TAKEN_OVER = "library_file"


def prepare_database(engine: Engine, settings: Settings) -> None:
    """Whatever has to be done before the first query: tables of this version, and the library of a file."""
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    wait_for_database(engine)
    adopt_old_data(settings)
    file = settings.library_file
    with engine.begin() as connection:
        is_used = _has_library(connection)
        is_waiting = file.is_file()
        if not is_used and not is_waiting and (settings.data_dir / MARK).exists():
            raise ConfigError(
                "The database is empty, but this data folder belongs to a library. Is DATABASE_URL right, "
                "and is the folder of PostgreSQL there? To bring the library back, copy backups/latest.db to "
                f"{file.name}. To begin a new one, delete {MARK} in the data folder"
            )
        if is_waiting and is_used and not _is_taken_over(connection, file):
            raise ConfigError(
                f"There is a library in {file.name}, but the database has one already. Move the file away to "
                "go on with the database, or give the server an empty database to take over the file"
            )
        if is_waiting and not is_used:
            _take_over(connection, file)
        else:
            upgrade_to_head(connection)
        check_media_dir(settings, _has_songs(connection))
    (settings.data_dir / MARK).touch()
    if is_waiting:
        # Not deleted: with it the former version starts again. The other files are only there when somebody
        # still has it open, and then they belong to it.
        kept = _free_name(file.parent)
        for suffix in ("-wal", "-shm", ""):
            part = file.with_name(file.name + suffix)
            if part.exists():
                part.rename(kept.with_name(kept.name + suffix))


def _free_name(folder: Path) -> Path:
    name = f"before-{datetime.now():%Y-%m-%d-%H%M%S}"
    names = itertools.chain([name], (f"{name}-{number}" for number in itertools.count(2)))
    return next(file for file in (folder / f"{each}.db" for each in names) if not file.exists())


@contextmanager
def _readable(file: Path) -> Iterator[Path]:
    """A copy that may be changed. Whatever is wrong with the file is an error for the person who runs it."""
    copy = file.with_name(f"{file.name}.new")
    copy.unlink(missing_ok=True)
    try:
        with closing(sqlite3.connect(file, timeout=30)) as old, closing(sqlite3.connect(copy)) as new:
            # Also what is only in the WAL file.
            old.backup(new)
        problem = check_file(copy)
        if problem != "ok":
            raise ConfigError(f"The library in {file.name} is damaged: {problem}")
        yield copy
    except UnknownVersionError as exc:
        raise ConfigError(f"The library in {file.name} is from a newer Homejam. Update this one") from exc
    except IncompleteError as exc:
        raise ConfigError(f"The library in {file.name} is not complete: {exc}") from exc
    except sqlite3.Error as exc:
        raise ConfigError(f"{file.name} is no library of Homejam: {exc}") from exc
    except sa.exc.DBAPIError as exc:
        raise ConfigError(f"The library in {file.name} cannot be taken over: {exc.orig}") from exc
    finally:
        copy.unlink(missing_ok=True)


def try_file(engine: Engine, file: Path) -> None:
    """Raises `ConfigError` when the file cannot be taken over. Changes nothing."""
    with _readable(file) as copy, _own_schema(engine) as connection:
        load_file(connection, copy)


def _take_over(connection: Connection, file: Path) -> None:
    logger.info("Taking over the library from %s", file.name)
    with _readable(file) as copy:
        load_file(connection, copy)
    with Session(connection) as db:
        set_server_state(db, _TAKEN_OVER, _mark(file))
        db.flush()
    logger.info("The library is in the database now")


def _mark(file: Path) -> str:
    return f"{file.stat().st_size} {file.stat().st_mtime_ns}"


def _is_taken_over(connection: Connection, file: Path) -> bool:
    """The server was stopped after that, before the file got its new name."""
    known = connection.scalar(sa.select(ServerState.value).where(ServerState.key == _TAKEN_OVER))
    return known == _mark(file)


def _has_songs(connection: Connection) -> bool:
    return connection.scalar(sa.select(Track.id).where(Track.status == "ready").limit(1)) is not None


def has_library(engine: Engine) -> bool:
    with engine.connect() as connection:
        return _has_library(connection)


def _has_library(connection: Connection) -> bool:
    """False when the database is empty. One of somebody else is an error: nothing may happen to it."""
    names = set(sa.inspect(connection).get_table_names())
    if not names:
        return False
    if names >= {VERSION_TABLE, "users", "tracks", "server_state"}:
        versions = connection.exec_driver_sql(f"SELECT version_num FROM {VERSION_TABLE}").scalars().all()
        try:
            for version in versions:
                _check_version(alembic_config(connection), str(version))
        except UnknownVersionError as exc:
            raise ConfigError("The database is from a newer Homejam, or belongs to another program") from exc
        if versions:
            return True
    raise ConfigError("The database belongs to another program. Homejam needs one of its own")


def empty_database(engine: Engine) -> None:
    """Delete the library, so that the next start takes over the one in the file."""
    with engine.begin() as connection:
        if not _has_library(connection):
            return
        for name in (*Base.metadata.tables, VERSION_TABLE):
            connection.exec_driver_sql(f'DROP TABLE IF EXISTS "{name}" CASCADE')
