"""songs on nodes that can be played, and nodes that send them to listeners

Revision ID: 0035
Revises: 0034
Create Date: 2026-12-29 18:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0035"
down_revision: str | None = "0034"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "node_songs",
        sa.Column("node_id", sa.Integer(), nullable=False),
        sa.Column("audio_id", sa.String(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(), nullable=True),
        sa.Column("foreign", sa.Boolean(), server_default=sa.text("0"), nullable=False),
        sa.ForeignKeyConstraint(["node_id"], ["nodes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("node_id", "audio_id", "kind"),
    )
    op.create_index("ix_node_songs_audio_id", "node_songs", ["audio_id"])
    for name in ("keeps_music", "delivers", "songs_in_backup"):
        op.add_column("nodes", sa.Column(name, sa.Boolean(), server_default=sa.text("1"), nullable=False))
    op.add_column("nodes", sa.Column("leaving", sa.Boolean(), server_default=sa.text("0"), nullable=False))
    op.add_column("nodes", sa.Column("delivery_key", sa.String(), nullable=True))


def downgrade() -> None:
    for name in ("delivery_key", "leaving", "songs_in_backup", "delivers", "keeps_music"):
        op.drop_column("nodes", name)
    op.drop_index("ix_node_songs_audio_id", table_name="node_songs")
    op.drop_table("node_songs")
