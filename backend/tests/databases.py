"""A PostgreSQL for the tests: the one of `TEST_DATABASE_URL`, whose user may create databases, or a container
that only lives as long as they do."""

import atexit
import itertools
import os
import platform
import subprocess
import tempfile
import time
from functools import cache
from pathlib import Path

import psycopg
from sqlalchemy import make_url

from homejam.config import Settings
from homejam.db import make_engine
from homejam.library_file import prepare_database

IMAGE = "postgres:18-alpine"
_PREFIX = f"homejam_test_{os.getpid()}"
_numbers = itertools.count(1)
_made: list[str] = []


def _docker(*arguments: str) -> str:
    return subprocess.run(["docker", *arguments], check=True, capture_output=True, text=True).stdout.strip()


@cache
def _server() -> str:
    """The address of the server, with a database that is there already."""
    given = os.environ.get("TEST_DATABASE_URL")
    if given:
        atexit.register(_drop, f"{_PREFIX}_template")
        # Also clean up the demo server's database. Docker removes its databases with the container.
        atexit.register(drop_databases)
        return given
    options = ["--rm", "--detach", "--env", "POSTGRES_PASSWORD=test", "--tmpfs", "/var/lib/postgresql"]
    fast = ["-c", "fsync=off", "-c", "full_page_writes=off", "-c", "max_connections=300"]
    container = _docker("run", *options, "--publish", "127.0.0.1::5432", IMAGE, *fast)
    atexit.register(_docker, "rm", "--force", container)
    if platform.system() == "Linux":
        network = "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}"
        address = _docker("inspect", "--format", network, container)
    else:
        address = _docker("port", container, "5432").splitlines()[0]
    url = f"postgresql://postgres:test@{address}/postgres"
    deadline = time.monotonic() + 60
    while True:
        try:
            psycopg.connect(url, connect_timeout=2).close()
            return url
        except psycopg.OperationalError:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.1)


def _run(statement: str) -> None:
    with psycopg.connect(_server(), autocommit=True) as connection:
        connection.execute(statement.encode())


def _url(name: str) -> str:
    return make_url(_server()).set(database=name).render_as_string(hide_password=False)


def _drop(name: str) -> None:
    _run(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@cache
def _template() -> str:
    name = f"{_PREFIX}_template"
    _run(f'CREATE DATABASE "{name}"')
    with tempfile.TemporaryDirectory() as folder:
        settings = Settings(database_url=_url(name), data_dir=Path(folder))
        engine = make_engine(settings)
        prepare_database(engine, settings)
        engine.dispose()
    return name


def new_database(*, empty: bool = False) -> str:
    """The address of a database for one test. It has the tables already unless it is `empty`: a server finds
    them in the version it wants, which saves a second."""
    name = f"{_PREFIX}_{next(_numbers)}"
    template = "" if empty else f' TEMPLATE "{_template()}"'
    _run(f'CREATE DATABASE "{name}"{template}')
    _made.append(name)
    return _url(name)


def drop_databases() -> None:
    while _made:
        _drop(_made.pop())
