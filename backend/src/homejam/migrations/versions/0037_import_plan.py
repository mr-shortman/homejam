"""lists, likes and plays that wait for the review of a file from another app

Revision ID: 0037
Revises: 0036
Create Date: 2026-12-31 12:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0037"
down_revision: str | None = "0036"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NAME = "ck_spotify_imports_source"


def upgrade() -> None:
    op.add_column("spotify_imports", sa.Column("plan", sa.JSON(none_as_null=True)))
    op.drop_constraint(_NAME, "spotify_imports", type_="check")
    op.create_check_constraint(_NAME, "spotify_imports", "source IN ('link', 'csv', 'file')")


def downgrade() -> None:
    op.execute("DELETE FROM spotify_imports WHERE source = 'file'")
    op.drop_constraint(_NAME, "spotify_imports", type_="check")
    op.create_check_constraint(_NAME, "spotify_imports", "source IN ('link', 'csv')")
    op.drop_column("spotify_imports", "plan")
