"""a track can have more artists than one

Revision ID: 0031
Revises: 0030
Create Date: 2026-12-28 12:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0031"
down_revision: str | None = "0030"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "track_guests",
        sa.Column("track_id", sa.Integer(), nullable=False),
        sa.Column("artist_id", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["track_id"], ["tracks.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["artist_id"], ["artists.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("track_id", "artist_id"),
    )
    op.create_index("ix_track_guests_artist_id", "track_guests", ["artist_id"])
    op.add_column(
        "tracks", sa.Column("needs_guests", sa.Boolean(), server_default=sa.text("0"), nullable=False)
    )
    op.add_column("uploads", sa.Column("guests", sa.JSON(), server_default=sa.text("'[]'"), nullable=False))
    # So far only the first artist was kept. The server asks the sources of these songs again.
    op.execute("UPDATE tracks SET needs_guests = 1")


def downgrade() -> None:
    op.drop_column("uploads", "guests")
    op.drop_column("tracks", "needs_guests")
    op.drop_table("track_guests")
