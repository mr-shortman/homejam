"""nodes that keep backups and load music, how fast they are, and the runs of the backups

Revision ID: 0034
Revises: 0033
Create Date: 2026-12-28 23:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0034"
down_revision: str | None = "0033"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "nodes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("place", sa.String(length=50), server_default=sa.text("''"), nullable=False),
        sa.Column("added_by", sa.Integer(), nullable=True),
        sa.Column("token_hash", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(), nullable=True),
        sa.Column("paused_at", sa.DateTime(), nullable=True),
        sa.Column("wanted", sa.Boolean(), server_default=sa.text("0"), nullable=False),
        sa.Column("skip_until", sa.DateTime(), nullable=True),
        sa.Column("limit_mbit", sa.Integer(), nullable=True),
        sa.Column("loads_music", sa.Boolean(), server_default=sa.text("1"), nullable=False),
        sa.Column("unclean", sa.Boolean(), server_default=sa.text("0"), nullable=False),
        sa.Column("last_prune_at", sa.DateTime(), nullable=True),
        sa.Column("last_check_at", sa.DateTime(), nullable=True),
        sa.Column("last_check_ok", sa.Boolean(), nullable=True),
        sa.ForeignKeyConstraint(["added_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_table(
        "node_samples",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("node_id", sa.Integer(), nullable=False),
        sa.Column("at", sa.DateTime(), nullable=False),
        sa.Column("rtt_ms", sa.Float(), nullable=True),
        sa.Column("up_mbit", sa.Float(), nullable=True),
        sa.Column("down_mbit", sa.Float(), nullable=True),
        sa.Column("disk_ms", sa.Float(), nullable=True),
        sa.Column("disk_mb_s", sa.Float(), nullable=True),
        sa.Column("free_bytes", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["node_id"], ["nodes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_node_samples_node_at", "node_samples", ["node_id", "at"])
    op.create_table(
        "backup_runs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("node_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
        sa.Column("ending", sa.String(), nullable=True),
        sa.Column("steps", sa.JSON(), server_default=sa.text("'[]'"), nullable=False),
        sa.Column("files", sa.Integer(), nullable=True),
        sa.Column("total_bytes", sa.Integer(), nullable=True),
        sa.Column("added_bytes", sa.Integer(), nullable=True),
        sa.Column("unreadable", sa.Boolean(), server_default=sa.text("0"), nullable=False),
        sa.Column("error_code", sa.String(), nullable=True),
        sa.Column("error_text", sa.String(), nullable=True),
        sa.CheckConstraint(
            "status IN ('running', 'done', 'failed', 'paused', 'cancelled', 'interrupted')",
            name="ck_backup_runs_status",
        ),
        sa.ForeignKeyConstraint(["node_id"], ["nodes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_backup_runs_node_started", "backup_runs", ["node_id", "started_at"])
    op.add_column(
        "music_folders", sa.Column("backup", sa.Boolean(), server_default=sa.text("0"), nullable=False)
    )


def downgrade() -> None:
    op.drop_column("music_folders", "backup")
    op.drop_table("backup_runs")
    op.drop_table("node_samples")
    op.drop_table("nodes")
