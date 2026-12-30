from typing import Any

from alembic import context
from sqlalchemy import Connection, create_engine

from homejam.config import get_settings
from homejam.models import Base

config = context.config


def _run(connection: Connection) -> None:
    """In the transaction of the caller, so that a new schema and its content come together or not at all."""
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


def _given() -> Any:
    return config.attributes.get("connection")


if _given() is not None:
    _run(_given())
else:
    # CLI use (`alembic revision --autogenerate`).
    url = get_settings().database_url
    if url is None:
        raise RuntimeError("DATABASE_URL is missing")
    with create_engine(url).begin() as own:
        _run(own)
