"""Programmatic Alembic upgrade. Migrations live in homejam/migrations/versions."""

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, Engine

MIGRATIONS_DIR = Path(__file__).parent / "migrations"
SQLITE_MIGRATIONS_DIR = Path(__file__).parent / "sqlite_migrations"


def alembic_config(connection: Connection | None = None) -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", str(MIGRATIONS_DIR))
    cfg.attributes["connection"] = connection
    return cfg


def sqlite_config(engine: Engine) -> Config:
    """For files from before PostgreSQL, see `sqlite_migrations/env.py`."""
    cfg = Config()
    cfg.set_main_option("script_location", str(SQLITE_MIGRATIONS_DIR))
    cfg.attributes["engine"] = engine
    return cfg


def upgrade_to_head(connection: Connection) -> None:
    command.upgrade(alembic_config(connection), "head")
