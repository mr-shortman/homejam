"""the first one for PostgreSQL: everything as it was after 0035 of `sqlite_migrations`

Revision ID: 0036
Revises:
Create Date: 2026-12-29 20:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0036"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "artists",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.String(collation="C"), nullable=False),
        sa.Column("name_normalized", sa.String(collation="C"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name_normalized"),
    )
    op.create_table(
        "fingerprint_failures",
        sa.Column("audio_id", sa.String(collation="C"), nullable=False),
        sa.Column("model", sa.String(collation="C"), nullable=False),
        sa.Column("count", sa.BigInteger(), nullable=False),
        sa.PrimaryKeyConstraint("audio_id", "model"),
    )
    op.create_table(
        "fingerprints",
        sa.Column("audio_id", sa.String(collation="C"), nullable=False),
        sa.Column("model", sa.String(collation="C"), nullable=False),
        sa.Column("vector", sa.LargeBinary(), nullable=False),
        sa.Column("description", sa.String(collation="C"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("audio_id", "model"),
    )
    op.create_table(
        "library_files",
        sa.Column("source_id", sa.String(collation="C"), nullable=False),
        sa.Column("path", sa.String(collation="C"), nullable=False),
        sa.Column("tags", sa.String(collation="C"), nullable=True),
        sa.PrimaryKeyConstraint("source_id"),
        sa.UniqueConstraint("path"),
    )
    op.create_table(
        "parties",
        sa.Column("id", sa.String(collation="C"), nullable=False),
        sa.Column("state", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "server_state",
        sa.Column("key", sa.String(collation="C"), nullable=False),
        sa.Column("value", sa.String(collation="C"), nullable=False),
        sa.PrimaryKeyConstraint("key"),
    )
    op.create_table(
        "spotify_track_matches",
        sa.Column("spotify_track_id", sa.String(collation="C"), nullable=False),
        sa.Column("youtube_id", sa.String(collation="C"), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("spotify_track_id"),
    )
    op.create_table(
        "users",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("username", sa.String(collation="C"), nullable=False),
        sa.Column("password_hash", sa.String(collation="C"), nullable=False),
        sa.Column("role", sa.String(collation="C"), nullable=False),
        sa.Column("locale", sa.String(collation="C"), nullable=True),
        sa.Column("theme", sa.String(collation="C"), server_default=sa.text("'dark'"), nullable=False),
        sa.Column("brightness", sa.String(collation="C"), server_default=sa.text("'system'"), nullable=False),
        sa.Column("color", sa.String(collation="C"), server_default=sa.text("'cover'"), nullable=False),
        sa.Column("normalize_volume", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("crossfade_s", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("import_private", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("show_radios", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("smart_shuffle_every", sa.BigInteger(), server_default=sa.text("3"), nullable=False),
        sa.Column("analyze_private", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("brightness IN ('system', 'dark', 'light')", name="ck_users_brightness"),
        sa.CheckConstraint(
            "color IN ('cover', 'ocean', 'honey', 'coral', 'fir', 'lilac', 'graphite')", name="ck_users_color"
        ),
        sa.CheckConstraint("locale IN ('en', 'de')", name="ck_users_locale"),
        sa.CheckConstraint("role IN ('admin', 'user')", name="ck_users_role"),
        sa.CheckConstraint("theme IN ('dark', 'light')", name="ck_users_theme"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("uq_users_username", "users", [sa.literal_column("lower(username)")], unique=True)
    op.create_table(
        "ytmusic_artists",
        sa.Column("name", sa.String(collation="C"), nullable=False),
        sa.Column("channel_id", sa.String(collation="C"), nullable=True),
        sa.Column("checked_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("name"),
    )
    op.create_table(
        "ytmusic_releases",
        sa.Column("browse_id", sa.String(collation="C"), nullable=False),
        sa.Column("tracks", sa.JSON(), nullable=False),
        sa.Column("fetched_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("browse_id"),
    )
    op.create_table(
        "albums",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("title", sa.String(collation="C"), nullable=False),
        sa.Column("title_normalized", sa.String(collation="C"), nullable=False),
        sa.Column("artist_id", sa.BigInteger(), nullable=False),
        sa.Column("year", sa.BigInteger(), nullable=True),
        sa.ForeignKeyConstraint(["artist_id"], ["artists.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("artist_id", "title_normalized", name="uq_albums_artist_title"),
    )
    op.create_table(
        "analyzers",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("owner_id", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.String(collation="C"), nullable=False),
        sa.Column("token_hash", sa.String(collation="C"), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index(op.f("ix_analyzers_owner_id"), "analyzers", ["owner_id"], unique=False)
    op.create_table(
        "api_tokens",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.String(collation="C"), nullable=False),
        sa.Column("token_hash", sa.String(collation="C"), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("last_used_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index("ix_api_tokens_user_id", "api_tokens", ["user_id"], unique=False)
    op.create_table(
        "artist_favorites",
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("artist_id", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("imported", sa.JSON(), server_default=sa.text("'{}'"), nullable=False),
        sa.ForeignKeyConstraint(["artist_id"], ["artists.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", "artist_id"),
    )
    op.create_table(
        "bridges",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("owner_id", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.String(collation="C"), nullable=False),
        sa.Column("token_hash", sa.String(collation="C"), nullable=False),
        sa.Column("shared", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index("ix_bridges_owner_id", "bridges", ["owner_id"], unique=False)
    op.create_table(
        "devices",
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("device_id", sa.String(collation="C"), nullable=False),
        sa.Column("name", sa.String(collation="C"), nullable=False),
        sa.Column("type", sa.String(collation="C"), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", "device_id"),
    )
    op.create_table(
        "distinct_artists",
        sa.Column("first_id", sa.BigInteger(), nullable=False),
        sa.Column("second_id", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(["first_id"], ["artists.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["second_id"], ["artists.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("first_id", "second_id"),
    )
    op.create_table(
        "explore_pages",
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("made_at", sa.DateTime(), nullable=False),
        sa.Column("opened_at", sa.DateTime(), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.Column("shown", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
    )
    op.create_table(
        "invites",
        sa.Column("token", sa.String(collation="C"), nullable=False),
        sa.Column("created_by", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("used_by", sa.BigInteger(), nullable=True),
        sa.Column("used_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["used_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("token"),
    )
    op.create_table(
        "music_folders",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.String(collation="C"), nullable=False),
        sa.Column("private_to", sa.BigInteger(), nullable=True),
        sa.Column("added_by", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("last_scan_at", sa.DateTime(), nullable=True),
        sa.Column("backup", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.ForeignKeyConstraint(["added_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["private_to"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_table(
        "nodes",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.String(collation="C"), nullable=False),
        sa.Column("place", sa.String(collation="C"), server_default=sa.text("''"), nullable=False),
        sa.Column("added_by", sa.BigInteger(), nullable=True),
        sa.Column("token_hash", sa.String(collation="C"), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(), nullable=True),
        sa.Column("paused_at", sa.DateTime(), nullable=True),
        sa.Column("wanted", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("skip_until", sa.DateTime(), nullable=True),
        sa.Column("limit_mbit", sa.BigInteger(), nullable=True),
        sa.Column("loads_music", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("keeps_music", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("delivers", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("delivery_key", sa.String(collation="C"), nullable=True),
        sa.Column("songs_in_backup", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("leaving", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("unclean", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("last_prune_at", sa.DateTime(), nullable=True),
        sa.Column("last_check_at", sa.DateTime(), nullable=True),
        sa.Column("last_check_ok", sa.Boolean(), nullable=True),
        sa.ForeignKeyConstraint(["added_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_table(
        "player_state",
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("state", sa.JSON(), nullable=False),
        sa.Column("revision", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
    )
    op.create_table(
        "playlists",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("owner_id", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.String(collation="C"), nullable=False),
        sa.Column("description", sa.String(collation="C"), server_default=sa.text("''"), nullable=False),
        sa.Column(
            "visibility", sa.String(collation="C"), server_default=sa.text("'private'"), nullable=False
        ),
        sa.Column("cover_path", sa.String(collation="C"), nullable=True),
        sa.Column("source_youtube_playlist_id", sa.String(collation="C"), nullable=True),
        sa.Column("source_spotify_playlist_id", sa.String(collation="C"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "visibility IN ('private', 'shared', 'collaborative')", name="ck_playlists_visibility"
        ),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "radio_feedback",
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("youtube_id", sa.String(collation="C"), nullable=False),
        sa.Column("seed_id", sa.String(collation="C"), nullable=True),
        sa.Column("result", sa.String(collation="C"), nullable=False),
        sa.Column("played_ms", sa.BigInteger(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("result IN ('heard', 'skipped', 'kept')", name="ck_radio_feedback_result"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", "youtube_id"),
    )
    op.create_table(
        "radios",
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("seed_track_id", sa.BigInteger(), autoincrement=False, nullable=False),
        sa.Column("state", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", "seed_track_id"),
    )
    op.create_table(
        "scan_entries",
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("key", sa.String(collation="C"), nullable=False),
        sa.Column("signature", sa.String(collation="C"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", "key"),
    )
    op.create_table(
        "sessions",
        sa.Column("id", sa.String(collation="C"), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("user_agent", sa.String(collation="C"), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "uploads",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("source_id", sa.String(collation="C"), nullable=False),
        sa.Column("source_audio", sa.JSON(none_as_null=True), nullable=True),
        sa.Column("recording_id", sa.String(collation="C"), nullable=True),
        sa.Column("isrc", sa.String(collation="C"), nullable=True),
        sa.Column("auto_private", sa.Boolean(), nullable=True),
        sa.Column("file_name", sa.String(collation="C"), nullable=False),
        sa.Column("file_size", sa.BigInteger(), nullable=False),
        sa.Column("title", sa.String(collation="C"), nullable=False),
        sa.Column("artist", sa.String(collation="C"), nullable=False),
        sa.Column("guests", sa.JSON(), server_default=sa.text("'[]'"), nullable=False),
        sa.Column("album", sa.String(collation="C"), nullable=True),
        sa.Column("album_artist", sa.String(collation="C"), nullable=True),
        sa.Column("track_number", sa.BigInteger(), nullable=True),
        sa.Column("year", sa.BigInteger(), nullable=True),
        sa.Column("duration_s", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "source_id", name="uq_uploads_user_source"),
    )
    op.create_table(
        "ytmusic_artist_releases",
        sa.Column("name", sa.String(collation="C"), nullable=False),
        sa.Column("browse_id", sa.String(collation="C"), nullable=False),
        sa.Column("title", sa.String(collation="C"), nullable=False),
        sa.Column("artists", sa.JSON(), nullable=False),
        sa.Column("kind", sa.String(collation="C"), nullable=False),
        sa.Column("year", sa.BigInteger(), nullable=True),
        sa.Column("thumbnail_url", sa.String(collation="C"), nullable=True),
        sa.Column("released_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["name"], ["ytmusic_artists.name"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("name", "browse_id"),
    )
    op.create_table(
        "album_favorites",
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("album_id", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["album_id"], ["albums.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", "album_id"),
    )
    op.create_table(
        "backup_runs",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("node_id", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(collation="C"), nullable=False),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
        sa.Column("ending", sa.String(collation="C"), nullable=True),
        sa.Column("steps", sa.JSON(), server_default=sa.text("'[]'"), nullable=False),
        sa.Column("files", sa.BigInteger(), nullable=True),
        sa.Column("total_bytes", sa.BigInteger(), nullable=True),
        sa.Column("added_bytes", sa.BigInteger(), nullable=True),
        sa.Column("unreadable", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("error_code", sa.String(collation="C"), nullable=True),
        sa.Column("error_text", sa.String(collation="C"), nullable=True),
        sa.CheckConstraint(
            "status IN ('running', 'done', 'failed', 'paused', 'cancelled', 'interrupted')",
            name="ck_backup_runs_status",
        ),
        sa.ForeignKeyConstraint(["node_id"], ["nodes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_backup_runs_node_started", "backup_runs", ["node_id", "started_at"], unique=False)
    op.create_table(
        "folder_files",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("folder_id", sa.BigInteger(), nullable=False),
        sa.Column("path", sa.String(collation="C"), nullable=False),
        sa.Column("signature", sa.String(collation="C"), nullable=False),
        sa.Column("source_id", sa.String(collation="C"), nullable=True),
        sa.Column("audio_hash", sa.String(collation="C"), nullable=True),
        sa.Column("tags", sa.JSON(none_as_null=True), nullable=True),
        sa.Column("missing", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.ForeignKeyConstraint(["folder_id"], ["music_folders.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("folder_id", "path", name="uq_folder_files_path"),
    )
    op.create_index("ix_folder_files_source_id", "folder_files", ["source_id"], unique=False)
    op.create_table(
        "import_jobs",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("url", sa.String(collation="C"), nullable=False),
        sa.Column("type", sa.String(collation="C"), nullable=False),
        sa.Column("title", sa.String(collation="C"), nullable=False),
        sa.Column("status", sa.String(collation="C"), nullable=False),
        sa.Column("total", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("done", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("failed", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("skipped", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("playlist_id", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
        sa.Column("archived_at", sa.DateTime(), nullable=True),
        sa.Column("private", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.CheckConstraint("status IN ('queued', 'running', 'done', 'failed')", name="ck_import_jobs_status"),
        sa.CheckConstraint("type IN ('video', 'playlist')", name="ck_import_jobs_type"),
        sa.ForeignKeyConstraint(["playlist_id"], ["playlists.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "node_samples",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("node_id", sa.BigInteger(), nullable=False),
        sa.Column("at", sa.DateTime(), nullable=False),
        sa.Column("rtt_ms", sa.Float(), nullable=True),
        sa.Column("up_mbit", sa.Float(), nullable=True),
        sa.Column("down_mbit", sa.Float(), nullable=True),
        sa.Column("disk_ms", sa.Float(), nullable=True),
        sa.Column("disk_mb_s", sa.Float(), nullable=True),
        sa.Column("free_bytes", sa.BigInteger(), nullable=True),
        sa.ForeignKeyConstraint(["node_id"], ["nodes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_node_samples_node_at", "node_samples", ["node_id", "at"], unique=False)
    op.create_table(
        "node_songs",
        sa.Column("node_id", sa.BigInteger(), nullable=False),
        sa.Column("audio_id", sa.String(collation="C"), nullable=False),
        sa.Column("kind", sa.String(collation="C"), nullable=False),
        sa.Column("size", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.String(collation="C"), nullable=True),
        sa.Column("foreign", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.ForeignKeyConstraint(["node_id"], ["nodes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("node_id", "audio_id", "kind"),
    )
    op.create_index("ix_node_songs_audio_id", "node_songs", ["audio_id"], unique=False)
    op.create_table(
        "outputs",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("bridge_id", sa.BigInteger(), nullable=False),
        sa.Column("external_id", sa.String(collation="C"), nullable=False),
        sa.Column("kind", sa.String(collation="C"), nullable=False),
        sa.Column("name", sa.String(collation="C"), nullable=False),
        sa.Column("model", sa.String(collation="C"), nullable=True),
        sa.Column("is_group", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("kind IN ('local', 'cast', 'sonos', 'dlna', 'snapcast')", name="ck_outputs_kind"),
        sa.ForeignKeyConstraint(["bridge_id"], ["bridges.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("bridge_id", "external_id", name="uq_outputs_bridge_external"),
    )
    op.create_table(
        "playlist_follows",
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("playlist_id", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["playlist_id"], ["playlists.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", "playlist_id"),
    )
    op.create_table(
        "tracks",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("youtube_id", sa.String(collation="C"), nullable=False),
        sa.Column("soundcloud_url", sa.String(collation="C"), nullable=True),
        sa.Column("source_id", sa.String(collation="C"), nullable=True),
        sa.Column("cut_start_ms", sa.BigInteger(), nullable=True),
        sa.Column("cut_end_ms", sa.BigInteger(), nullable=True),
        sa.Column("title", sa.String(collation="C"), nullable=False),
        sa.Column("artist_id", sa.BigInteger(), nullable=False),
        sa.Column("album_id", sa.BigInteger(), nullable=True),
        sa.Column("track_number", sa.BigInteger(), nullable=True),
        sa.Column("year", sa.BigInteger(), nullable=True),
        sa.Column("duration_s", sa.BigInteger(), nullable=True),
        sa.Column("status", sa.String(collation="C"), nullable=False),
        sa.Column("error_code", sa.String(collation="C"), nullable=True),
        sa.Column("error", sa.String(collation="C"), nullable=True),
        sa.Column("file_path", sa.String(collation="C"), nullable=True),
        sa.Column("file_size", sa.BigInteger(), nullable=True),
        sa.Column("source_audio", sa.JSON(none_as_null=True), nullable=True),
        sa.Column("recording_id", sa.String(collation="C"), nullable=True),
        sa.Column("isrc", sa.String(collation="C"), nullable=True),
        sa.Column("codec", sa.String(collation="C"), nullable=True),
        sa.Column("bitrate", sa.BigInteger(), nullable=True),
        sa.Column("loudness_lufs", sa.Float(), nullable=True),
        sa.Column("gain_db", sa.Float(), nullable=True),
        sa.Column("cover_id", sa.String(collation="C"), nullable=True),
        sa.Column("cover_hue", sa.BigInteger(), nullable=True),
        sa.Column("cover_saturation", sa.Float(), nullable=True),
        sa.Column("needs_metadata", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("uploaded", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("source_title", sa.String(collation="C"), nullable=False),
        sa.Column("source_channel", sa.String(collation="C"), nullable=False),
        sa.Column("added_by", sa.BigInteger(), nullable=True),
        sa.Column("added_at", sa.DateTime(), nullable=False),
        sa.Column("private_to", sa.BigInteger(), nullable=True),
        sa.Column("temporary_until", sa.DateTime(), nullable=True),
        sa.Column("needs_guests", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.CheckConstraint(
            "status IN ('pending', 'downloading', 'processing', 'ready', 'failed')", name="ck_tracks_status"
        ),
        sa.ForeignKeyConstraint(["added_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["album_id"], ["albums.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["artist_id"],
            ["artists.id"],
        ),
        sa.ForeignKeyConstraint(["private_to"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_tracks_added_at", "tracks", ["added_at"], unique=False)
    op.create_index("ix_tracks_album_id", "tracks", ["album_id"], unique=False)
    op.create_index("ix_tracks_artist_id", "tracks", ["artist_id"], unique=False)
    op.create_index("ix_tracks_cover_id", "tracks", ["cover_id"], unique=False)
    op.create_index("ix_tracks_recording_id", "tracks", ["recording_id"], unique=False)
    op.create_index("ix_tracks_soundcloud_url", "tracks", ["soundcloud_url"], unique=False)
    op.create_index("ix_tracks_source_id", "tracks", ["source_id"], unique=False)
    op.create_index("ix_tracks_temporary_until", "tracks", ["temporary_until"], unique=False)
    op.create_index("uq_tracks_private_source", "tracks", ["youtube_id", "private_to"], unique=True)
    op.create_index(
        "uq_tracks_shared_source",
        "tracks",
        ["youtube_id"],
        unique=True,
        postgresql_where=sa.text("private_to IS NULL"),
    )
    op.create_table(
        "import_job_items",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("job_id", sa.BigInteger(), nullable=False),
        sa.Column("position", sa.BigInteger(), nullable=False),
        sa.Column("youtube_id", sa.String(collation="C"), nullable=False),
        sa.Column("title", sa.String(collation="C"), nullable=False),
        sa.Column("track_id", sa.BigInteger(), nullable=True),
        sa.Column("status", sa.String(collation="C"), nullable=False),
        sa.Column("progress", sa.Float(), server_default=sa.text("0"), nullable=False),
        sa.Column("attempts", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(), nullable=True),
        sa.Column("error_code", sa.String(collation="C"), nullable=True),
        sa.Column("error", sa.String(collation="C"), nullable=True),
        sa.CheckConstraint(
            "status IN ('queued', 'downloading', 'processing', 'done', 'reused', 'failed', 'skipped')",
            name="ck_import_job_items_status",
        ),
        sa.ForeignKeyConstraint(["job_id"], ["import_jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["track_id"], ["tracks.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_import_job_items_status_next_attempt_at",
        "import_job_items",
        ["status", "next_attempt_at"],
        unique=False,
    )
    op.create_table(
        "likes",
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("track_id", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["track_id"], ["tracks.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", "track_id"),
    )
    op.create_table(
        "play_history",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("track_id", sa.BigInteger(), nullable=False),
        sa.Column("played_at", sa.DateTime(), nullable=False),
        sa.Column("played_ms", sa.BigInteger(), nullable=False),
        sa.Column("context_type", sa.String(collation="C"), nullable=True),
        sa.Column("context_id", sa.BigInteger(), nullable=True),
        sa.ForeignKeyConstraint(["track_id"], ["tracks.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_play_history_user_played_at", "play_history", ["user_id", "played_at"], unique=False)
    op.create_table(
        "playlist_tracks",
        sa.Column("playlist_id", sa.BigInteger(), nullable=False),
        sa.Column("track_id", sa.BigInteger(), nullable=False),
        sa.Column("position", sa.BigInteger(), nullable=False),
        sa.Column("added_by", sa.BigInteger(), nullable=True),
        sa.Column("added_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["added_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["playlist_id"], ["playlists.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["track_id"], ["tracks.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("playlist_id", "track_id"),
    )
    op.create_index(
        "ix_playlist_tracks_playlist_position", "playlist_tracks", ["playlist_id", "position"], unique=False
    )
    op.create_table(
        "spotify_imports",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("source", sa.String(collation="C"), nullable=False),
        sa.Column("url", sa.String(collation="C"), nullable=False),
        sa.Column("name", sa.String(collation="C"), nullable=False),
        sa.Column("spotify_playlist_id", sa.String(collation="C"), nullable=True),
        sa.Column("cover_url", sa.String(collation="C"), nullable=True),
        sa.Column("status", sa.String(collation="C"), nullable=False),
        sa.Column("total", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("searched", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("truncated", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("job_id", sa.BigInteger(), nullable=True),
        sa.Column("playlist_id", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("source IN ('link', 'csv')", name="ck_spotify_imports_source"),
        sa.CheckConstraint("status IN ('searching', 'review', 'imported')", name="ck_spotify_imports_status"),
        sa.ForeignKeyConstraint(["job_id"], ["import_jobs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["playlist_id"], ["playlists.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_spotify_imports_user_id", "spotify_imports", ["user_id"], unique=False)
    op.create_table(
        "track_descriptions",
        sa.Column("track_id", sa.BigInteger(), nullable=False),
        sa.Column("text", sa.String(collation="C"), nullable=False),
        sa.Column("model", sa.String(collation="C"), nullable=True),
        sa.Column("vector", sa.LargeBinary(), nullable=True),
        sa.ForeignKeyConstraint(["track_id"], ["tracks.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("track_id"),
    )
    op.create_table(
        "track_guests",
        sa.Column("track_id", sa.BigInteger(), nullable=False),
        sa.Column("artist_id", sa.BigInteger(), nullable=False),
        sa.Column("position", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(["artist_id"], ["artists.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["track_id"], ["tracks.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("track_id", "artist_id"),
    )
    op.create_index("ix_track_guests_artist_id", "track_guests", ["artist_id"], unique=False)
    op.create_table(
        "track_search",
        sa.Column("track_id", sa.BigInteger(), nullable=False),
        sa.Column("words", postgresql.TSVECTOR(), nullable=False),
        sa.ForeignKeyConstraint(["track_id"], ["tracks.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("track_id"),
    )
    op.create_index("ix_track_search_words", "track_search", ["words"], unique=False, postgresql_using="gin")
    op.create_table(
        "user_outputs",
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("output_id", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["output_id"], ["outputs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", "output_id"),
    )
    op.create_table(
        "spotify_import_tracks",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("import_id", sa.BigInteger(), nullable=False),
        sa.Column("position", sa.BigInteger(), nullable=False),
        sa.Column("spotify_track_id", sa.String(collation="C"), nullable=True),
        sa.Column("title", sa.String(collation="C"), nullable=False),
        sa.Column("artists", sa.JSON(), nullable=False),
        sa.Column("album", sa.String(collation="C"), nullable=True),
        sa.Column("year", sa.BigInteger(), nullable=True),
        sa.Column("duration_ms", sa.BigInteger(), nullable=True),
        sa.Column("source_added_at", sa.DateTime(), nullable=True),
        sa.Column(
            "search_status", sa.String(collation="C"), server_default=sa.text("'pending'"), nullable=False
        ),
        sa.Column("error_code", sa.String(collation="C"), nullable=True),
        sa.Column("query", sa.String(collation="C"), nullable=True),
        sa.Column("candidates", sa.JSON(), server_default=sa.text("'[]'"), nullable=False),
        sa.Column("selected_youtube_id", sa.String(collation="C"), nullable=True),
        sa.CheckConstraint(
            "search_status IN ('pending', 'done', 'failed')", name="ck_spotify_import_tracks_search_status"
        ),
        sa.ForeignKeyConstraint(["import_id"], ["spotify_imports.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_spotify_import_tracks_import_position",
        "spotify_import_tracks",
        ["import_id", "position"],
        unique=False,
    )
    op.create_index(
        "ix_spotify_import_tracks_search_status", "spotify_import_tracks", ["search_status"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_spotify_import_tracks_search_status", table_name="spotify_import_tracks")
    op.drop_index("ix_spotify_import_tracks_import_position", table_name="spotify_import_tracks")
    op.drop_table("spotify_import_tracks")
    op.drop_table("user_outputs")
    op.drop_index("ix_track_search_words", table_name="track_search", postgresql_using="gin")
    op.drop_table("track_search")
    op.drop_index("ix_track_guests_artist_id", table_name="track_guests")
    op.drop_table("track_guests")
    op.drop_table("track_descriptions")
    op.drop_index("ix_spotify_imports_user_id", table_name="spotify_imports")
    op.drop_table("spotify_imports")
    op.drop_index("ix_playlist_tracks_playlist_position", table_name="playlist_tracks")
    op.drop_table("playlist_tracks")
    op.drop_index("ix_play_history_user_played_at", table_name="play_history")
    op.drop_table("play_history")
    op.drop_table("likes")
    op.drop_index("ix_import_job_items_status_next_attempt_at", table_name="import_job_items")
    op.drop_table("import_job_items")
    op.drop_index(
        "uq_tracks_shared_source", table_name="tracks", postgresql_where=sa.text("private_to IS NULL")
    )
    op.drop_index("uq_tracks_private_source", table_name="tracks")
    op.drop_index("ix_tracks_temporary_until", table_name="tracks")
    op.drop_index("ix_tracks_source_id", table_name="tracks")
    op.drop_index("ix_tracks_soundcloud_url", table_name="tracks")
    op.drop_index("ix_tracks_recording_id", table_name="tracks")
    op.drop_index("ix_tracks_cover_id", table_name="tracks")
    op.drop_index("ix_tracks_artist_id", table_name="tracks")
    op.drop_index("ix_tracks_album_id", table_name="tracks")
    op.drop_index("ix_tracks_added_at", table_name="tracks")
    op.drop_table("tracks")
    op.drop_table("playlist_follows")
    op.drop_table("outputs")
    op.drop_index("ix_node_songs_audio_id", table_name="node_songs")
    op.drop_table("node_songs")
    op.drop_index("ix_node_samples_node_at", table_name="node_samples")
    op.drop_table("node_samples")
    op.drop_table("import_jobs")
    op.drop_index("ix_folder_files_source_id", table_name="folder_files")
    op.drop_table("folder_files")
    op.drop_index("ix_backup_runs_node_started", table_name="backup_runs")
    op.drop_table("backup_runs")
    op.drop_table("album_favorites")
    op.drop_table("ytmusic_artist_releases")
    op.drop_table("uploads")
    op.drop_table("sessions")
    op.drop_table("scan_entries")
    op.drop_table("radios")
    op.drop_table("radio_feedback")
    op.drop_table("playlists")
    op.drop_table("player_state")
    op.drop_table("nodes")
    op.drop_table("music_folders")
    op.drop_table("invites")
    op.drop_table("explore_pages")
    op.drop_table("distinct_artists")
    op.drop_table("devices")
    op.drop_index("ix_bridges_owner_id", table_name="bridges")
    op.drop_table("bridges")
    op.drop_table("artist_favorites")
    op.drop_index("ix_api_tokens_user_id", table_name="api_tokens")
    op.drop_table("api_tokens")
    op.drop_index(op.f("ix_analyzers_owner_id"), table_name="analyzers")
    op.drop_table("analyzers")
    op.drop_table("albums")
    op.drop_table("ytmusic_releases")
    op.drop_table("ytmusic_artists")
    op.drop_index("uq_users_username", table_name="users")
    op.drop_table("users")
    op.drop_table("spotify_track_matches")
    op.drop_table("server_state")
    op.drop_table("parties")
    op.drop_table("library_files")
    op.drop_table("fingerprints")
    op.drop_table("fingerprint_failures")
    op.drop_table("artists")
