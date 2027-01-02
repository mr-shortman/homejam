"""mixes of the day, the list of the week, and what users heard in other apps

Revision ID: 0038
Revises: 0037
Create Date: 2026-12-31 18:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0038"
down_revision: str | None = "0037"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TEXT = sa.String(collation="C")


def upgrade() -> None:
    op.add_column("explore_pages", sa.Column("lists_made_at", sa.DateTime()))
    op.create_table(
        "explore_lists",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("kind", _TEXT, nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("number", sa.BigInteger(), nullable=False),
        sa.Column("artists", sa.JSON(), nullable=False),
        sa.Column("songs", sa.JSON(), nullable=False),
        sa.CheckConstraint("kind IN ('day', 'week')", name="ck_explore_lists_kind"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("user_id", "kind", "day", "number", name="uq_explore_lists_place"),
    )
    op.create_table(
        "heard_songs",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("key", _TEXT, nullable=False),
        sa.Column("title", _TEXT, nullable=False),
        sa.Column("artist", _TEXT, nullable=False),
        sa.Column("album", _TEXT),
        sa.Column("youtube_id", _TEXT),
        sa.Column("months", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("user_id", "key", name="uq_heard_songs_key"),
    )


def downgrade() -> None:
    op.drop_table("heard_songs")
    op.drop_table("explore_lists")
    op.drop_column("explore_pages", "lists_made_at")
