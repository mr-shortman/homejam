"""The database as a file: the way into PostgreSQL, out of it, and back."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
import uvicorn
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import Engine, inspect, select, text
from sqlalchemy.orm import Session

from homejam import __main__ as server
from homejam import catalog, library_file
from homejam.config import ConfigError, Settings
from homejam.db import make_engine
from homejam.library_file import (
    empty_database,
    open_file,
    prepare_database,
    renew_file,
    version_of,
    write_file,
)
from homejam.main import create_app
from homejam.migrate import sqlite_config
from homejam.models import Base, NodeSample, Track, TrackSearch, User, utcnow
from homejam.restore import set_aside
from tests.databases import new_database
from tests.helpers import create_track, create_user

NOW = "2026-01-02 03:04:05.000678"


@pytest.fixture
def empty(tmp_path: Path) -> Settings:
    (tmp_path / "data").mkdir()
    return Settings(data_dir=tmp_path / "data", database_url=new_database(empty=True))


@pytest.fixture
def engine(empty: Settings) -> Iterator[Engine]:
    made = make_engine(empty)
    yield made
    made.dispose()


def old_library(file: Path, version: str = "head") -> None:
    """A database as a server from before PostgreSQL left it."""
    old = open_file(file)
    command.upgrade(sqlite_config(old), version)
    with old.begin() as db:
        for statement in (
            "INSERT INTO users (id, username, password_hash, role, theme, created_at) "
            "VALUES (3, 'Ada', 'x', 'admin', 'dark', :now)",
            "INSERT INTO artists (id, name, name_normalized) VALUES (5, 'Beyoncé', 'beyonce')",
            "INSERT INTO tracks (id, youtube_id, title, artist_id, status, source_title, source_channel, "
            "added_by, added_at, file_size) VALUES (41, 'aaaaaaaaaaa', :title, 5, 'ready', '', '', 3, :now, "
            "5000000000)",
            "INSERT INTO player_state (user_id, state, updated_at) VALUES (3, :state, :now)",
        ):
            values = {"now": NOW, "title": "Ha\0lo", "state": '{"queue": [41], "name": "\\u0000 é"}'}
            db.execute(text(statement), values)
    old.dispose()


@pytest.mark.parametrize("version", ["0001", "0020", "head"])
def test_an_old_library_is_taken_over(empty: Settings, engine: Engine, version: str) -> None:
    old_library(empty.library_file, version)
    before = empty.library_file.read_bytes()
    prepare_database(engine, empty)
    with Session(engine) as db:
        user = db.scalars(select(User)).one()
        assert (user.id, user.username, user.normalize_volume, user.crossfade_s) == (3, "Ada", True, 0)
        track = db.scalars(select(Track)).one()
        assert (track.id, track.title, track.file_size) == (41, "Halo", 5_000_000_000)
        assert track.added_at == datetime(2026, 1, 2, 3, 4, 5, 678)
        assert db.scalar(text("SELECT state FROM player_state")) == {"queue": [41], "name": "\0 é"}
        assert catalog.search_track_ids(db, 3, "beyonce hal", 10) == [41]
        # New rows get ids of their own.
        assert create_user(db, "bob").id == 4
    # The old server can still use its file.
    kept = list(empty.data_dir.glob("[!.]*"))
    assert [file.name[:7] for file in kept] == ["before-"] and kept[0].read_bytes() == before
    # And the next start changes nothing.
    prepare_database(engine, empty)
    with Session(engine) as db:
        assert len(db.scalars(select(User)).all()) == 2


def test_the_server_starts_with_a_library_from_before_the_new_name(
    empty: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The whole start: first the check of the command, then the one of the app."""
    old_library(empty.data_dir / "betterspotify.db", "0014")
    empty.run_background_tasks = False
    monkeypatch.setattr(server, "get_settings", lambda: empty)
    monkeypatch.setattr(server.os, "umask", lambda _: None)
    monkeypatch.setattr(uvicorn, "run", lambda *_args, **_more: None)
    server.main()
    with TestClient(create_app(empty)) as client:
        assert client.get("/api/auth/status").json() == {"setup_required": False}


def test_changes_in_the_wal_come_along(empty: Settings, engine: Engine) -> None:
    old_library(empty.library_file)
    with closing(sqlite3.connect(empty.library_file)) as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA wal_autocheckpoint=0")
        db.execute("UPDATE users SET username = 'Eve'")
        db.commit()
        prepare_database(engine, empty)
    with Session(engine) as session:
        assert session.scalars(select(User.username)).all() == ["Eve"]


def test_a_stop_before_the_file_has_its_new_name(
    empty: Settings, engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    old_library(empty.library_file)

    def stopped(*_: Any) -> None:
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(Path, "rename", stopped)
        with pytest.raises(KeyboardInterrupt):
            prepare_database(engine, empty)
    assert empty.library_file.exists()
    prepare_database(engine, empty)
    assert not empty.library_file.exists()


def test_an_empty_database_beside_a_library_is_refused(empty: Settings, engine: Engine) -> None:
    prepare_database(engine, empty)
    write_file(engine, empty.data_dir / "copy.db")
    empty_database(engine)
    with pytest.raises(ConfigError, match="belongs to a library"):
        prepare_database(engine, empty)
    (empty.data_dir / "copy.db").rename(empty.library_file)
    prepare_database(engine, empty)


def test_the_ids_of_deleted_rows_are_not_given_again(empty: Settings, engine: Engine) -> None:
    prepare_database(engine, empty)
    with Session(engine) as db:
        create_user(db, "ada")
        last = create_user(db, "bob")
        assert last.id == 2
        db.delete(last)
        db.commit()
    write_file(engine, empty.library_file)
    empty_database(engine)
    prepare_database(engine, empty)
    with Session(engine) as db:
        assert create_user(db, "eve").id == 3


def test_a_file_that_somebody_still_has_open_is_kept_whole(empty: Settings, engine: Engine) -> None:
    old_library(empty.library_file)
    with closing(sqlite3.connect(empty.library_file)) as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA wal_autocheckpoint=0")
        db.execute("UPDATE users SET username = 'Eve'")
        db.commit()
        prepare_database(engine, empty)
        copies = {file.name: file.read_bytes() for file in empty.data_dir.glob("before-*")}
    folder = empty.data_dir / "crashed"
    folder.mkdir()
    for name, content in copies.items():
        (folder / name).write_bytes(content)
    with closing(sqlite3.connect(next(folder.glob("*.db")))) as db:
        assert db.execute("SELECT username FROM users").fetchall() == [("Eve",)]


def test_a_failed_copy_leaves_nothing(
    empty: Settings, engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = empty.data_dir / "copy.db"
    with pytest.raises(ConfigError, match="no library"):
        write_file(engine, target)
    prepare_database(engine, empty)
    write_file(engine, target)
    before = target.read_bytes()

    def broken(*_: Any) -> None:
        raise OSError("No space")

    with monkeypatch.context() as patch:
        patch.setattr(library_file, "_sequence", broken)
        with pytest.raises(OSError, match="No space"):
            write_file(engine, target)
    assert target.read_bytes() == before
    assert sorted(file.name for file in empty.data_dir.iterdir()) == [".homejam-library", "copy.db"]


def test_a_second_library_replaces_nothing(empty: Settings, engine: Engine) -> None:
    prepare_database(engine, empty)
    old_library(empty.library_file)
    with pytest.raises(ConfigError, match="has one already"):
        prepare_database(engine, empty)
    empty_database(engine)
    prepare_database(engine, empty)
    with Session(engine) as db:
        assert db.scalars(select(User.username)).all() == ["Ada"]


@pytest.mark.parametrize("damage", ["newer", "alias", "broken", "strange", "orphan", "table", "column"])
def test_what_cannot_be_taken_over_leaves_everything_as_it_was(
    empty: Settings, engine: Engine, damage: str
) -> None:
    file = empty.library_file
    old_library(file)
    if damage == "broken":
        file.write_bytes(b"SQLite format 3\0" + b"x" * 5000)
    else:
        statement = {
            "newer": "UPDATE alembic_version SET version_num = '9999'",
            "alias": "UPDATE alembic_version SET version_num = 'head'",
            "strange": "DROP TABLE alembic_version",
            "orphan": "UPDATE tracks SET artist_id = 77",
            "table": "DROP TABLE likes",
            "column": "ALTER TABLE player_state DROP COLUMN revision",
        }[damage]
        with closing(sqlite3.connect(file)) as db:
            db.execute(statement)
            db.commit()
    before = file.read_bytes()
    with pytest.raises(ConfigError, match=r"homejam\.db"):
        prepare_database(engine, empty)
    assert file.read_bytes() == before
    assert [path.name for path in empty.data_dir.iterdir()] == ["homejam.db"]
    assert inspect(engine).get_table_names() == []


def test_restore_checks_the_snapshot_before_emptying_an_external_database(
    empty: Settings, engine: Engine
) -> None:
    prepare_database(engine, empty)
    with Session(engine) as db:
        create_user(db, "here")
    empty.backups_dir.mkdir()
    latest = empty.backups_dir / "latest.db"
    old_library(latest)
    with closing(sqlite3.connect(latest)) as file, file:
        file.execute("UPDATE tracks SET artist_id = 77")
    with pytest.raises(ConfigError, match="cannot be taken over"):
        set_aside(empty, datetime.now())
    with Session(engine) as db:
        assert db.scalars(select(User.username)).all() == ["here"]

    with closing(sqlite3.connect(latest)) as file, file:
        file.execute("UPDATE tracks SET artist_id = 5")
    saved = set_aside(empty, datetime.now())
    assert saved is not None and inspect(engine).get_table_names() == []
    with closing(sqlite3.connect(saved)) as file:
        assert file.execute("SELECT username FROM users").fetchall() == [("here",)]
    latest.rename(empty.library_file)
    prepare_database(engine, empty)
    with Session(engine) as db:
        assert db.scalars(select(User.username)).all() == ["Ada"]


def test_the_database_of_another_program(empty: Settings, engine: Engine) -> None:
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE something (id int)"))
    for work in (lambda: prepare_database(engine, empty), lambda: empty_database(engine)):
        with pytest.raises(ConfigError, match="another program"):
            work()
    assert inspect(engine).get_table_names() == ["something"]


def test_out_and_in_again(empty: Settings, engine: Engine, tmp_path: Path) -> None:
    prepare_database(engine, empty)
    with Session(engine) as db:
        user = create_user(db, "ada")
        track = create_track(db, empty, "aaaaaaaaaaa", "Halo", "Beyoncé", "Album", added_by=user.id)
        track.source_audio = {"lossless": True, "flac": False, "bitrate_kbps": 900}
        db.commit()

    def rows() -> dict[str, list[Any]]:
        with engine.connect() as connection:
            return {
                table.name: [tuple(map(str, row)) for row in connection.execute(select(table))]
                for table in Base.metadata.sorted_tables
            }

    before = rows()
    write_file(engine, empty.library_file)
    with closing(sqlite3.connect(empty.library_file)) as copy:
        names = {name for (name,) in copy.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert names == {*Base.metadata.tables, "alembic_version", "id_sequences"} - {TrackSearch.__tablename__}
    empty_database(engine)
    prepare_database(engine, empty)
    after = rows()
    assert after.pop("server_state") != before.pop("server_state")
    assert after == before


def test_an_old_file_becomes_a_new_one_beside_the_library(
    empty: Settings, engine: Engine, tmp_path: Path
) -> None:
    prepare_database(engine, empty)
    file = tmp_path / "sent.db"
    old_library(file, "0020")
    # Another transaction writes meanwhile, and nobody waits for the other one.
    with Session(engine) as db:
        db.add(User(username="here", password_hash="x", role="user", created_at=utcnow()))
        db.flush()
        renew_file(engine, file)
        db.commit()
    assert version_of(file) == "0037"
    reading = open_file(file)
    with Session(reading) as there, Session(engine) as here:
        assert there.scalars(select(Track)).one().artist.name == "Beyoncé"
        assert here.scalars(select(User.username)).all() == ["here"]
        assert here.scalars(select(Track)).all() == []
        schemas = here.scalars(text("SELECT nspname FROM pg_namespace WHERE nspname LIKE 'homejam%'"))
        assert schemas.all() == []
    reading.dispose()


def test_large_numbers(empty: Settings, engine: Engine) -> None:
    prepare_database(engine, empty)
    assert NodeSample.__table__.c.free_bytes.type.compile(engine.dialect) == "BIGINT"
