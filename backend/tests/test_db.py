"""The connections of the database."""

import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import cast

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import QueuePool, func, select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

from homejam.config import ConfigError, Settings
from homejam.db import WRITE_LOCK, begin_write, make_engine, wait_for_database
from homejam.models import get_server_state, set_server_state

WAITING = 30


def _wait_until(condition: Callable[[], bool]) -> None:
    deadline = time.monotonic() + 5
    while not condition():
        assert time.monotonic() < deadline, "The requests did not get that far"
        time.sleep(0.01)


def test_requests_that_wait_for_the_player_leave_it_a_connection(admin_client: TestClient) -> None:
    """Every request keeps the connection of its login while it waits for the lock of the player. Whoever has
    the lock needs one as well: with a limit of the pool everything stood still until its timeout."""
    app = cast(FastAPI, admin_client.app)
    pool = cast(QueuePool, app.state.engine.pool)
    lock: threading.RLock = app.state.player.lock

    with ThreadPoolExecutor(WAITING) as others:
        with lock:
            answers = [others.submit(admin_client.get, "/api/player") for _ in range(WAITING)]
            _wait_until(lambda: pool.checkedout() == WAITING)
            started = time.monotonic()
            app.state.player.get(1)
            assert time.monotonic() - started < 5
        assert {answer.result().status_code for answer in answers} == {200}
    # The answers are there a moment before the requests end.
    _wait_until(lambda: pool.checkedout() == 0)


def _sessions(client: TestClient) -> sessionmaker[Session]:
    made: sessionmaker[Session] = cast(FastAPI, client.app).state.sessionmaker
    return made


def test_only_one_writes_at_a_time(client: TestClient) -> None:
    """Whoever reads and then writes can rely on what was read, also against changes without `begin_write`."""
    sessions = _sessions(client)
    with sessions() as db:
        set_server_state(db, "a", "old")
        db.commit()
    order: list[str] = []

    def write() -> None:
        with sessions() as db:
            set_server_state(db, "a", "second")
            db.commit()
            order.append("second")

    with sessions() as db, ThreadPoolExecutor(1) as other:
        begin_write(db)
        waiting = other.submit(write)
        with pytest.raises(TimeoutError):
            waiting.result(timeout=0.3)
        # Reading never waits.
        with sessions() as reader:
            assert get_server_state(reader, "a") == "old"
        set_server_state(db, "a", "first")
        order.append("first")
        db.commit()
        waiting.result(timeout=5)
    assert order == ["first", "second"]
    with sessions() as db:
        assert get_server_state(db, "a") == "second"


@pytest.mark.parametrize("end", ["commit", "rollback", "close", "savepoint"])
def test_the_lock_ends_with_the_transaction(client: TestClient, end: str) -> None:
    sessions = _sessions(client)
    first = sessions()
    if end == "savepoint":
        with pytest.raises(RuntimeError), first.begin_nested():
            set_server_state(first, "a", "1")
            first.flush()
            raise RuntimeError
        # The lock was given back with the savepoint, so it has to be taken again.
        set_server_state(first, "b", "1")
        first.flush()
        assert _is_locked(sessions)
        first.commit()
    else:
        set_server_state(first, "a", "1")
        first.flush()
        assert _is_locked(sessions)
        getattr(first, end)()
    assert not _is_locked(sessions)
    begin_write(first)
    assert _is_locked(sessions)
    first.close()


def test_changes_behind_a_with(client: TestClient) -> None:
    sessions = _sessions(client)
    with sessions() as db:
        db.execute(text("WITH a AS (SELECT 1) UPDATE server_state SET value = '' WHERE key = 'x'"))
        assert _is_locked(sessions)


def test_a_lost_connection_says_so(client: TestClient) -> None:
    sessions = _sessions(client)
    with sessions() as db, sessions() as other:
        process = db.scalar(select(func.pg_backend_pid()))
        other.execute(select(func.pg_terminate_backend(process)))
        with pytest.raises(OperationalError):
            db.scalar(select(func.pg_backend_pid()))
    with sessions() as db:
        set_server_state(db, "a", "works again")
        db.commit()


def _is_locked(sessions: sessionmaker[Session]) -> bool:
    with sessions() as db:
        return not db.scalar(select(func.pg_try_advisory_xact_lock(WRITE_LOCK)))


def test_texts_with_the_character_zero(client: TestClient) -> None:
    with _sessions(client)() as db:
        set_server_state(db, "a", "x\0y")
        db.commit()
    with _sessions(client)() as db:
        assert get_server_state(db, "a") == "xy"


def test_an_unknown_database_is_an_error_at_once(settings: Settings) -> None:
    assert settings.database_url is not None
    settings.database_url = f"{settings.database_url}_missing"
    engine = make_engine(settings)
    with pytest.raises(ConfigError, match="does not exist") as error:
        wait_for_database(engine)
    assert "test@" not in str(error.value)
    settings.database_url = "postgresql+psycopg://localhost:1/name?user=u&password=secret"
    with pytest.raises(ConfigError) as error:
        wait_for_database(make_engine(settings), timeout_s=0)
    assert "secret" not in str(error.value)


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("postgres://u:p@h/n", "postgresql+psycopg://u:p@h/n"),
        ("postgresql://u:p@h:1/n?sslmode=require", "postgresql+psycopg://u:p@h:1/n?sslmode=require"),
        ("", None),
    ],
)
def test_database_urls(given: str, expected: str | None) -> None:
    settings = Settings(database_url=given)
    assert settings.database_url == expected and "u:p" not in repr(settings)


def test_only_postgresql() -> None:
    with pytest.raises(ValidationError):
        Settings(database_url="sqlite:///homejam.db")
