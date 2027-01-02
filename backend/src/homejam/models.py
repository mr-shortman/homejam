"""ORM models for the full schema. Tables are created only by Alembic migrations."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any, ClassVar

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    LargeBinary,
    String,
    UniqueConstraint,
    false,
    func,
    text,
    true,
)
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship


def utcnow() -> datetime:
    """Current time as naive UTC; the API serializes it with a trailing Z (schemas.UtcDateTime)."""
    return datetime.now(UTC).replace(tzinfo=None)


ROLES = ("admin", "user")
THEMES = ("dark", "light")
BRIGHTNESSES = ("system", "dark", "light")
COLORS = ("cover", "ocean", "honey", "coral", "fir", "lilac", "graphite")
LOCALES = ("en", "de")
TRACK_STATUSES = ("pending", "downloading", "processing", "ready", "failed")
VISIBILITIES = ("private", "shared", "collaborative")
JOB_TYPES = ("video", "playlist")
JOB_STATUSES = ("queued", "running", "done", "failed")
ITEM_STATUSES = ("queued", "downloading", "processing", "done", "reused", "failed", "skipped")
SPOTIFY_SOURCES = ("link", "csv", "file")
SPOTIFY_IMPORT_STATUSES = ("searching", "review", "imported")
SEARCH_STATUSES = ("pending", "done", "failed")
RADIO_RESULTS = ("heard", "skipped", "kept")
EXPLORE_LISTS = ("day", "week")
OUTPUT_KINDS = ("local", "cast", "sonos", "dlna", "snapcast")
BACKUP_STATUSES = ("running", "done", "failed", "paused", "cancelled", "interrupted")


def _in_check(column: str, values: tuple[str, ...], name: str) -> CheckConstraint:
    allowed = ", ".join(f"'{value}'" for value in values)
    return CheckConstraint(f"{column} IN ({allowed})", name=name)


# The order and `lower` then do not depend on how the database was created. There are no maximum lengths: the
# API checks them, and what comes from files and other sites must not fail because of them.
TEXT = String(collation="C")


class Base(DeclarativeBase):
    type_annotation_map: ClassVar[dict[Any, Any]] = {int: BigInteger, str: TEXT}


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        # Nobody can have a name that differs only in upper and lower case.
        Index("uq_users_username", func.lower(text("username")), unique=True),
        _in_check("role", ROLES, "ck_users_role"),
        _in_check("locale", LOCALES, "ck_users_locale"),
        _in_check("theme", THEMES, "ck_users_theme"),
        _in_check("brightness", BRIGHTNESSES, "ck_users_brightness"),
        _in_check("color", COLORS, "ck_users_color"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(TEXT)
    password_hash: Mapped[str] = mapped_column(TEXT)
    role: Mapped[str] = mapped_column(TEXT)
    locale: Mapped[str | None] = mapped_column(TEXT)
    # Unused since migration 0011, which explains why the column is still there.
    theme: Mapped[str] = mapped_column(TEXT, default="dark", server_default=text("'dark'"))
    brightness: Mapped[str] = mapped_column(TEXT, default="system", server_default=text("'system'"))
    color: Mapped[str] = mapped_column(TEXT, default="cover", server_default=text("'cover'"))
    normalize_volume: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    crossfade_s: Mapped[int] = mapped_column(default=0, server_default=text("0"))
    # What imports do when nobody says whether they are private.
    import_private: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # The radios of the user stand among the playlists.
    show_radios: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    # The smart shuffle adds one song after this many of the list.
    smart_shuffle_every: Mapped[int] = mapped_column(default=3, server_default=text("3"))
    # Whether analyzers of others get the private songs as well (sound.py).
    analyze_private: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    created_at: Mapped[datetime] = mapped_column(DateTime)


class Invite(Base):
    __tablename__ = "invites"

    token: Mapped[str] = mapped_column(TEXT, primary_key=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    used_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    used_at: Mapped[datetime | None] = mapped_column(DateTime)


class UserSession(Base):
    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(TEXT, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    user_agent: Mapped[str | None] = mapped_column(TEXT)


class ApiToken(Base):
    __tablename__ = "api_tokens"
    __table_args__ = (Index("ix_api_tokens_user_id", "user_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(TEXT)
    token_hash: Mapped[str] = mapped_column(TEXT, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime)


class Device(Base):
    """A browser or app the user has used as a playback device."""

    __tablename__ = "devices"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    device_id: Mapped[str] = mapped_column(TEXT, primary_key=True)
    name: Mapped[str] = mapped_column(TEXT)
    type: Mapped[str] = mapped_column(TEXT)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime)


class Artist(Base):
    __tablename__ = "artists"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(TEXT)
    name_normalized: Mapped[str] = mapped_column(TEXT, unique=True)


class DistinctArtists(Base):
    """Two artists with similar names that somebody called different (`artist_duplicates.py`)."""

    __tablename__ = "distinct_artists"

    # The smaller id comes first.
    first_id: Mapped[int] = mapped_column(ForeignKey("artists.id", ondelete="CASCADE"), primary_key=True)
    second_id: Mapped[int] = mapped_column(ForeignKey("artists.id", ondelete="CASCADE"), primary_key=True)


class Album(Base):
    __tablename__ = "albums"
    __table_args__ = (UniqueConstraint("artist_id", "title_normalized", name="uq_albums_artist_title"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(TEXT)
    title_normalized: Mapped[str] = mapped_column(TEXT)
    artist_id: Mapped[int] = mapped_column(ForeignKey("artists.id", ondelete="CASCADE"))
    year: Mapped[int | None] = mapped_column(BigInteger)

    artist: Mapped[Artist] = relationship()


class Track(Base):
    __tablename__ = "tracks"
    __table_args__ = (
        Index("ix_tracks_added_at", "added_at"),
        Index("ix_tracks_artist_id", "artist_id"),
        Index("ix_tracks_album_id", "album_id"),
        Index("ix_tracks_soundcloud_url", "soundcloud_url"),
        Index("ix_tracks_source_id", "source_id"),
        Index("ix_tracks_recording_id", "recording_id"),
        Index("ix_tracks_cover_id", "cover_id"),
        Index("ix_tracks_temporary_until", "temporary_until"),
        # Once in the shared library and once per user: nobody notices what others have in private.
        Index(
            "uq_tracks_shared_source", "youtube_id", unique=True, postgresql_where=text("private_to IS NULL")
        ),
        Index("uq_tracks_private_source", "youtube_id", "private_to", unique=True),
        _in_check("status", TRACK_STATUSES, "ck_tracks_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    youtube_id: Mapped[str] = mapped_column(TEXT)
    soundcloud_url: Mapped[str | None] = mapped_column(TEXT)
    # Only for cut tracks (`cuts.py`): the id of the whole audio and the part of it that is played.
    source_id: Mapped[str | None] = mapped_column(TEXT)
    cut_start_ms: Mapped[int | None] = mapped_column(BigInteger)
    cut_end_ms: Mapped[int | None] = mapped_column(BigInteger)
    title: Mapped[str] = mapped_column(TEXT)
    artist_id: Mapped[int] = mapped_column(ForeignKey("artists.id"))
    album_id: Mapped[int | None] = mapped_column(ForeignKey("albums.id", ondelete="SET NULL"))
    track_number: Mapped[int | None] = mapped_column(BigInteger)
    year: Mapped[int | None] = mapped_column(BigInteger)
    duration_s: Mapped[int | None] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(TEXT)
    error_code: Mapped[str | None] = mapped_column(TEXT)
    error: Mapped[str | None] = mapped_column(TEXT)
    file_path: Mapped[str | None] = mapped_column(TEXT)
    file_size: Mapped[int | None] = mapped_column(BigInteger)
    source_audio: Mapped[dict[str, Any] | None] = mapped_column(JSON(none_as_null=True))
    recording_id: Mapped[str | None] = mapped_column(TEXT)
    isrc: Mapped[str | None] = mapped_column(TEXT)
    codec: Mapped[str | None] = mapped_column(TEXT)
    bitrate: Mapped[int | None] = mapped_column(BigInteger)
    loudness_lufs: Mapped[float | None] = mapped_column(Float)
    gain_db: Mapped[float | None] = mapped_column(Float)
    # The picture it shows (`track_covers.py`), null = none. Normally the one of its audio: `youtube_id`.
    cover_id: Mapped[str | None] = mapped_column(TEXT)
    cover_hue: Mapped[int | None] = mapped_column(BigInteger)
    cover_saturation: Mapped[float | None] = mapped_column(Float)
    needs_metadata: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # Made from a file of a user; `youtube_id` is then the id of the file.
    uploaded: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    source_title: Mapped[str] = mapped_column(TEXT)
    source_channel: Mapped[str] = mapped_column(TEXT)
    added_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    added_at: Mapped[datetime] = mapped_column(DateTime)
    # The only user who sees the track (visibility.py); null = everybody.
    private_to: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # Loaded by the radio of `private_to`, or by a party when that is null, and not part of the library:
    # deleted some time after this, unless somebody keeps it (`visibility.keep_track`).
    temporary_until: Mapped[datetime | None] = mapped_column(DateTime)

    # Nobody asked the source yet whether the song has more artists (`guests.py`).
    needs_guests: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())

    artist: Mapped[Artist] = relationship()
    # The other artists of the song, in the order of the source; `catalog.set_guests` changes them.
    guests: Mapped[list[Artist]] = relationship(
        secondary="track_guests", order_by="TrackGuest.position", viewonly=True
    )
    album: Mapped[Album | None] = relationship()
    added_by_user: Mapped[User | None] = relationship(foreign_keys=added_by)

    @property
    def lacks_original(self) -> bool:
        """An uncut upload from before originals were kept."""
        return self.uploaded and self.file_path is not None and self.source_audio is None

    @property
    def artist_names(self) -> str:
        return ", ".join(artist.name for artist in (self.artist, *self.guests))


class TrackGuest(Base):
    """An artist of a track besides `Track.artist`, who is never one of them."""

    __tablename__ = "track_guests"
    __table_args__ = (Index("ix_track_guests_artist_id", "artist_id"),)

    track_id: Mapped[int] = mapped_column(ForeignKey("tracks.id", ondelete="CASCADE"), primary_key=True)
    artist_id: Mapped[int] = mapped_column(ForeignKey("artists.id", ondelete="CASCADE"), primary_key=True)
    position: Mapped[int] = mapped_column(BigInteger)


class TrackSearch(Base):
    """The words of a track (`catalog.reindex_tracks`). No backup has it: it is made from the other tables."""

    __tablename__ = "track_search"
    __table_args__ = (Index("ix_track_search_words", "words", postgresql_using="gin"),)

    track_id: Mapped[int] = mapped_column(ForeignKey("tracks.id", ondelete="CASCADE"), primary_key=True)
    words: Mapped[str] = mapped_column(TSVECTOR)


class Playlist(Base):
    __tablename__ = "playlists"
    __table_args__ = (_in_check("visibility", VISIBILITIES, "ck_playlists_visibility"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(TEXT)
    description: Mapped[str] = mapped_column(TEXT, default="", server_default=text("''"))
    visibility: Mapped[str] = mapped_column(TEXT, default="private", server_default=text("'private'"))
    cover_path: Mapped[str | None] = mapped_column(TEXT)
    source_youtube_playlist_id: Mapped[str | None] = mapped_column(TEXT)
    source_spotify_playlist_id: Mapped[str | None] = mapped_column(TEXT)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    updated_at: Mapped[datetime] = mapped_column(DateTime)

    owner: Mapped[User] = relationship()


class PlaylistTrack(Base):
    __tablename__ = "playlist_tracks"
    __table_args__ = (Index("ix_playlist_tracks_playlist_position", "playlist_id", "position"),)

    playlist_id: Mapped[int] = mapped_column(ForeignKey("playlists.id", ondelete="CASCADE"), primary_key=True)
    track_id: Mapped[int] = mapped_column(ForeignKey("tracks.id", ondelete="CASCADE"), primary_key=True)
    position: Mapped[int] = mapped_column(BigInteger)
    added_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    added_at: Mapped[datetime] = mapped_column(DateTime)

    track: Mapped[Track] = relationship()
    added_by_user: Mapped[User | None] = relationship()


class PlaylistFollow(Base):
    __tablename__ = "playlist_follows"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    playlist_id: Mapped[int] = mapped_column(ForeignKey("playlists.id", ondelete="CASCADE"), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class Like(Base):
    __tablename__ = "likes"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    track_id: Mapped[int] = mapped_column(ForeignKey("tracks.id", ondelete="CASCADE"), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class AlbumFavorite(Base):
    __tablename__ = "album_favorites"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    album_id: Mapped[int] = mapped_column(ForeignKey("albums.id", ondelete="CASCADE"), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class ArtistFavorite(Base):
    """An artist with a heart: new releases are imported for the user (`releases.py`)."""

    __tablename__ = "artist_favorites"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    artist_id: Mapped[int] = mapped_column(ForeignKey("artists.id", ondelete="CASCADE"), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    # The releases that were imported, by browse id, with the number of songs that were available then.
    imported: Mapped[dict[str, int]] = mapped_column(JSON, default=dict, server_default=text("'{}'"))


class PlayHistory(Base):
    __tablename__ = "play_history"
    __table_args__ = (Index("ix_play_history_user_played_at", "user_id", "played_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    track_id: Mapped[int] = mapped_column(ForeignKey("tracks.id", ondelete="CASCADE"))
    played_at: Mapped[datetime] = mapped_column(DateTime)
    played_ms: Mapped[int] = mapped_column(BigInteger)
    # Where it came from, like the context of the player session (without a foreign key: the playlist may be
    # deleted). Empty for what the user queued, for parties and for plays from before 2026-12-25.
    context_type: Mapped[str | None] = mapped_column(TEXT)
    context_id: Mapped[int | None] = mapped_column(BigInteger)


class PlayerState(Base):
    __tablename__ = "player_state"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    state: Mapped[dict[str, Any]] = mapped_column(JSON)
    revision: Mapped[int] = mapped_column(BigInteger, default=0, server_default=text("0"))
    updated_at: Mapped[datetime] = mapped_column(DateTime)


class Party(Base):
    """Copy of a running party (`party.py` holds the real one), so that it survives a restart."""

    __tablename__ = "parties"

    id: Mapped[str] = mapped_column(TEXT, primary_key=True)
    state: Mapped[dict[str, Any]] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(DateTime)


class Radio(Base):
    """Copy of a radio of a user (`radio.py` holds the real one), so that it survives a restart."""

    __tablename__ = "radios"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    # Not a foreign key: a radio that plays goes on when its first song is deleted.
    seed_track_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    state: Mapped[dict[str, Any]] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(DateTime)


class RadioFeedback(Base):
    """What a user did with a song of the radio, only for this user. It names the video and not the track,
    because most of these tracks are deleted soon."""

    __tablename__ = "radio_feedback"
    __table_args__ = (_in_check("result", RADIO_RESULTS, "ck_radio_feedback_result"),)

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    youtube_id: Mapped[str] = mapped_column(TEXT, primary_key=True)
    # The video the radio began with.
    seed_id: Mapped[str | None] = mapped_column(TEXT)
    result: Mapped[str] = mapped_column(TEXT)
    played_ms: Mapped[int] = mapped_column(BigInteger)
    updated_at: Mapped[datetime] = mapped_column(DateTime)


class ExplorePage(Base):
    """What a user can discover today (`explore.py`)."""

    __tablename__ = "explore_pages"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    made_at: Mapped[datetime] = mapped_column(DateTime)
    # The last time the user looked at a new one: for others nothing is prepared.
    opened_at: Mapped[datetime] = mapped_column(DateTime)
    data: Mapped[dict[str, Any]] = mapped_column(JSON)
    # Videos and channels of this page and of those before it, also of the lists, the newest last.
    shown: Mapped[list[str]] = mapped_column(JSON)
    # When the mixes of the day were made, also when there was nothing to make them of.
    lists_made_at: Mapped[datetime | None] = mapped_column(DateTime)


class ExploreList(Base):
    """A mix of the day or the list of the week (`explore_lists.py`)."""

    __tablename__ = "explore_lists"
    __table_args__ = (
        UniqueConstraint("user_id", "kind", "day", "number", name="uq_explore_lists_place"),
        _in_check("kind", EXPLORE_LISTS, "ck_explore_lists_kind"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(TEXT)
    # The Monday for the list of a week.
    day: Mapped[date] = mapped_column(Date)
    # The first mix is about what the user hears most.
    number: Mapped[int]
    # Names of artists it is about.
    artists: Mapped[list[str]] = mapped_column(JSON)
    # Either the id and the source of a track, or a song of YouTube Music.
    songs: Mapped[list[dict[str, Any]]] = mapped_column(JSON)


class HeardSong(Base):
    """What a user heard in other apps, from a file they imported (`heard.py`), whether it is in the
    library or not. Only for this user, and only to know what they like."""

    __tablename__ = "heard_songs"
    __table_args__ = (UniqueConstraint("user_id", "key", name="uq_heard_songs_key"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # Artist and title, normalized.
    key: Mapped[str] = mapped_column(TEXT)
    title: Mapped[str] = mapped_column(TEXT)
    artist: Mapped[str] = mapped_column(TEXT)
    album: Mapped[str | None] = mapped_column(TEXT)
    # As the file says, or as it was found for the explore page.
    youtube_id: Mapped[str | None] = mapped_column(TEXT)
    # How often in which month: {"2024-05": 12}.
    months: Mapped[dict[str, int]] = mapped_column(JSON)


class Bridge(Base):
    __tablename__ = "bridges"
    __table_args__ = (Index("ix_bridges_owner_id", "owner_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(TEXT)
    token_hash: Mapped[str] = mapped_column(TEXT, unique=True)
    shared: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    created_at: Mapped[datetime] = mapped_column(DateTime)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime)


class Output(Base):
    __tablename__ = "outputs"
    __table_args__ = (
        UniqueConstraint("bridge_id", "external_id", name="uq_outputs_bridge_external"),
        _in_check("kind", OUTPUT_KINDS, "ck_outputs_kind"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    bridge_id: Mapped[int] = mapped_column(ForeignKey("bridges.id", ondelete="CASCADE"))
    external_id: Mapped[str] = mapped_column(TEXT)
    kind: Mapped[str] = mapped_column(TEXT)
    name: Mapped[str] = mapped_column(TEXT)
    model: Mapped[str | None] = mapped_column(TEXT)
    is_group: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    last_seen_at: Mapped[datetime] = mapped_column(DateTime)

    bridge: Mapped[Bridge] = relationship()


class UserOutput(Base):
    __tablename__ = "user_outputs"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    output_id: Mapped[int] = mapped_column(ForeignKey("outputs.id", ondelete="CASCADE"), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class Analyzer(Base):
    """A program on a stronger computer that computes fingerprints of songs (sound.py)."""

    __tablename__ = "analyzers"

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(TEXT)
    token_hash: Mapped[str] = mapped_column(TEXT, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime)


class Node(Base):
    """A small program somewhere else that keeps encrypted backups (`nodes.py`, `node_backup.py`) and loads
    music (`sources.py`)."""

    __tablename__ = "nodes"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(TEXT)
    # Where it stands. Empty = at the same place as the server, so a fire or a thief gets both.
    place: Mapped[str] = mapped_column(TEXT, default="", server_default=text("''"))
    added_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    token_hash: Mapped[str] = mapped_column(TEXT, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime)
    # What an admin wants is here and not in memory, so a restart cannot forget it.
    # Held back until somebody goes on; null = not paused.
    paused_at: Mapped[datetime | None] = mapped_column(DateTime)
    # A backup was asked for and has not begun yet.
    wanted: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # After "Cancel": no backup by itself before this moment.
    skip_until: Mapped[datetime | None] = mapped_column(DateTime)
    # So that a backup leaves room for the music; null = as fast as it goes.
    limit_mbit: Mapped[int | None] = mapped_column(BigInteger)
    # Whether songs and searches go over its line. Whoever runs the node has to want it as well.
    loads_music: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    # Whether it gets copies of the songs (`node_music.py`), and sends them to listeners who can reach it.
    keeps_music: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    delivers: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    # What signs the addresses for listeners. Only this server and the node know it.
    delivery_key: Mapped[str | None] = mapped_column(TEXT)
    # Whether the encrypted backups have the songs as well that some node keeps anyway.
    songs_in_backup: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    # It will be removed: what only it has comes back first.
    leaving: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # A run ended early: what it uploaded has to be put into the index first.
    unclean: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    last_prune_at: Mapped[datetime | None] = mapped_column(DateTime)
    last_check_at: Mapped[datetime | None] = mapped_column(DateTime)
    last_check_ok: Mapped[bool | None] = mapped_column(Boolean)


class NodeSong(Base):
    """A song on a node that can be played. The files say it as well: the node is asked now and then."""

    __tablename__ = "node_songs"
    __table_args__ = (Index("ix_node_songs_audio_id", "audio_id"),)

    node_id: Mapped[int] = mapped_column(ForeignKey("nodes.id", ondelete="CASCADE"), primary_key=True)
    audio_id: Mapped[str] = mapped_column(TEXT, primary_key=True)
    # "aac" or "flac": what `/stream` and `/stream.flac` send, byte by byte.
    kind: Mapped[str] = mapped_column(TEXT, primary_key=True)
    size: Mapped[int] = mapped_column(BigInteger)
    # null = nobody has compared it.
    sha256: Mapped[str | None] = mapped_column(TEXT)
    # In the folder of another Homejam server, which the node only reads.
    foreign: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())


class NodeSample(Base):
    """How fast a node was. Values are null while it was busy, so a backup does not look like a slow node."""

    __tablename__ = "node_samples"
    __table_args__ = (Index("ix_node_samples_node_at", "node_id", "at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    node_id: Mapped[int] = mapped_column(ForeignKey("nodes.id", ondelete="CASCADE"))
    at: Mapped[datetime] = mapped_column(DateTime)
    rtt_ms: Mapped[float | None] = mapped_column(Float)
    # From the node to the server, and the other way.
    up_mbit: Mapped[float | None] = mapped_column(Float)
    down_mbit: Mapped[float | None] = mapped_column(Float)
    # Until the disk answers, and how fast it reads then.
    disk_ms: Mapped[float | None] = mapped_column(Float)
    disk_mb_s: Mapped[float | None] = mapped_column(Float)
    free_bytes: Mapped[int | None] = mapped_column(BigInteger)


class BackupRun(Base):
    """One attempt to back up to a node."""

    __tablename__ = "backup_runs"
    __table_args__ = (
        Index("ix_backup_runs_node_started", "node_id", "started_at"),
        _in_check("status", BACKUP_STATUSES, "ck_backup_runs_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    node_id: Mapped[int] = mapped_column(ForeignKey("nodes.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(TEXT)
    started_at: Mapped[datetime] = mapped_column(DateTime)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime)
    # What it becomes when it stops, while it still runs: "paused" or "cancelled".
    ending: Mapped[str | None] = mapped_column(TEXT)
    # `{"phase", "started_at"}` of every step.
    steps: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, server_default=text("'[]'"))
    files: Mapped[int | None] = mapped_column(BigInteger)
    # The size of everything, and what was new and had to be sent.
    total_bytes: Mapped[int | None] = mapped_column(BigInteger)
    added_bytes: Mapped[int | None] = mapped_column(BigInteger)
    # Some files could not be read, so it is not a complete one.
    unreadable: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    error_code: Mapped[str | None] = mapped_column(TEXT)
    # What restic said, for the admin.
    error_text: Mapped[str | None] = mapped_column(TEXT)


class Fingerprint(Base):
    """What a model says about some audio. It belongs to the audio (`Track.youtube_id`) and not to a track: a
    new source or a cut gives the track another id, so it is analyzed again."""

    __tablename__ = "fingerprints"

    audio_id: Mapped[str] = mapped_column(TEXT, primary_key=True)
    model: Mapped[str] = mapped_column(TEXT, primary_key=True)
    # float32, little endian, of length 1.
    vector: Mapped[bytes] = mapped_column(LargeBinary)
    # Only from models that write one. It takes hours to make, so it is kept for other text models.
    description: Mapped[str | None] = mapped_column(TEXT)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class TrackDescription(Base):
    """What a user wrote about the sound of a track, instead of the description of a fingerprint
    (descriptions.py)."""

    __tablename__ = "track_descriptions"

    track_id: Mapped[int] = mapped_column(ForeignKey("tracks.id", ondelete="CASCADE"), primary_key=True)
    text: Mapped[str] = mapped_column(TEXT)
    # The text as a vector like the one of a fingerprint, and the model it is for; empty until it is computed.
    model: Mapped[str | None] = mapped_column(TEXT)
    vector: Mapped[bytes | None] = mapped_column(LargeBinary)


class FingerprintFailure(Base):
    __tablename__ = "fingerprint_failures"

    audio_id: Mapped[str] = mapped_column(TEXT, primary_key=True)
    model: Mapped[str] = mapped_column(TEXT, primary_key=True)
    count: Mapped[int] = mapped_column(BigInteger)


class ScanEntry(Base):
    """Last version accepted from a local path or CD slot. Deleting a song does not re-import it."""

    __tablename__ = "scan_entries"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    key: Mapped[str] = mapped_column(TEXT, primary_key=True)
    signature: Mapped[str] = mapped_column(TEXT)


class MusicFolder(Base):
    """A folder of the operator that an admin has put into use (`folders.py`). Its files stay there."""

    __tablename__ = "music_folders"

    id: Mapped[int] = mapped_column(primary_key=True)
    # As `MUSIC_FOLDERS` calls it. Where it is now stands only in the configuration.
    name: Mapped[str] = mapped_column(TEXT, unique=True)
    # The only user who sees its songs; null = everybody.
    private_to: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    added_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime)
    last_scan_at: Mapped[datetime | None] = mapped_column(DateTime)
    # Whether the backups on the nodes contain its files. Off: a collection can be larger than all the rest.
    backup: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())


class FolderFile(Base):
    """A file in a `MusicFolder` as the last scan saw it. It stays when its song is deleted, so that the song
    does not come back."""

    __tablename__ = "folder_files"
    __table_args__ = (
        UniqueConstraint("folder_id", "path", name="uq_folder_files_path"),
        Index("ix_folder_files_source_id", "source_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    folder_id: Mapped[int] = mapped_column(ForeignKey("music_folders.id", ondelete="CASCADE"))
    # Below the folder, with `/`.
    path: Mapped[str] = mapped_column(TEXT)
    # Size and time of the last change.
    signature: Mapped[str] = mapped_column(TEXT)
    # The id of its audio, null = not readable. It stays while only the tags of the file change.
    source_id: Mapped[str | None] = mapped_column(TEXT)
    # Of the audio alone, to recognize a file after its tags were changed.
    audio_hash: Mapped[str | None] = mapped_column(TEXT)
    # What its tags and its path said (`uploads.FileMetadata`): only what changes in them changes the song.
    tags: Mapped[dict[str, Any] | None] = mapped_column(JSON(none_as_null=True))
    missing: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())


class LibraryFile(Base):
    """An original that has a readable name in the library folder (`filing.py`)."""

    __tablename__ = "library_files"

    source_id: Mapped[str] = mapped_column(TEXT, primary_key=True)
    path: Mapped[str] = mapped_column(TEXT, unique=True)
    # Hash of the tags that were written into it; null = the file is as it came.
    tags: Mapped[str | None] = mapped_column(TEXT)


class Upload(Base):
    """An own music file that waits for its import."""

    __tablename__ = "uploads"
    __table_args__ = (UniqueConstraint("user_id", "source_id", name="uq_uploads_user_source"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    source_id: Mapped[str] = mapped_column(TEXT)
    source_audio: Mapped[dict[str, Any] | None] = mapped_column(JSON(none_as_null=True))
    recording_id: Mapped[str | None] = mapped_column(TEXT)
    isrc: Mapped[str | None] = mapped_column(TEXT)
    # None for uploads from a client. A private automatic import may never change shared audio.
    auto_private: Mapped[bool | None] = mapped_column(Boolean)
    file_name: Mapped[str] = mapped_column(TEXT)
    file_size: Mapped[int] = mapped_column(BigInteger)
    title: Mapped[str] = mapped_column(TEXT)
    artist: Mapped[str] = mapped_column(TEXT)
    guests: Mapped[list[str]] = mapped_column(JSON, default=list, server_default=text("'[]'"))
    album: Mapped[str | None] = mapped_column(TEXT)
    album_artist: Mapped[str | None] = mapped_column(TEXT)
    track_number: Mapped[int | None] = mapped_column(BigInteger)
    year: Mapped[int | None] = mapped_column(BigInteger)
    duration_s: Mapped[int] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime)


# `error_code` of job items that the user cancelled; their status is `skipped`.
CANCELLED = "cancelled"
# `url` of the jobs that load songs for a radio. No list of imports shows them.
RADIO_JOB_URL = "radio:"
# The same for songs from a file of another app or server. Never the name of the file, which could be one of
# these. Its playlists may be older than the job, so nothing deletes them with it.
FILE_JOB_URL = "file:"
CSV_JOB_URL = "csv:"
# How the links of imports begin that keep a whole radio. The player waits for these songs, so they come
# before those of other lists.
KEPT_RADIO_URL = "https://music.youtube.com/watch?list=RDAMVM"


class ImportJob(Base):
    __tablename__ = "import_jobs"
    __table_args__ = (
        _in_check("type", JOB_TYPES, "ck_import_jobs_type"),
        _in_check("status", JOB_STATUSES, "ck_import_jobs_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    url: Mapped[str] = mapped_column(TEXT)
    type: Mapped[str] = mapped_column(TEXT)
    title: Mapped[str] = mapped_column(TEXT)
    status: Mapped[str] = mapped_column(TEXT)
    total: Mapped[int] = mapped_column(BigInteger, default=0, server_default=text("0"))
    done: Mapped[int] = mapped_column(BigInteger, default=0, server_default=text("0"))
    failed: Mapped[int] = mapped_column(BigInteger, default=0, server_default=text("0"))
    skipped: Mapped[int] = mapped_column(BigInteger, default=0, server_default=text("0"))
    playlist_id: Mapped[int | None] = mapped_column(ForeignKey("playlists.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime)
    # Only for its user: not in the overview of the admins.
    private: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())

    user: Mapped[User] = relationship()
    items: Mapped[list[ImportJobItem]] = relationship(
        order_by="ImportJobItem.position", cascade="all, delete-orphan"
    )

    @property
    def cancelled(self) -> int:
        """How many of the `skipped` items the user cancelled."""
        return sum(item.error_code == CANCELLED for item in self.items) if self.skipped > 0 else 0

    @property
    def unresolved(self) -> int:
        """How many of the `failed` items still wait for the user."""
        return sum(item.unresolved for item in self.items) if self.failed > 0 else 0


class ImportJobItem(Base):
    __tablename__ = "import_job_items"
    __table_args__ = (
        Index("ix_import_job_items_status_next_attempt_at", "status", "next_attempt_at"),
        _in_check("status", ITEM_STATUSES, "ck_import_job_items_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("import_jobs.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(BigInteger)
    youtube_id: Mapped[str] = mapped_column(TEXT)
    title: Mapped[str] = mapped_column(TEXT)
    track_id: Mapped[int | None] = mapped_column(ForeignKey("tracks.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(TEXT)
    progress: Mapped[float] = mapped_column(Float, default=0.0, server_default=text("0"))
    attempts: Mapped[int] = mapped_column(BigInteger, default=0, server_default=text("0"))
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime)
    error_code: Mapped[str | None] = mapped_column(TEXT)
    error: Mapped[str | None] = mapped_column(TEXT)

    track: Mapped[Track | None] = relationship()

    @property
    def unresolved(self) -> bool:
        """Failed, and trying again could still help: the track is not deleted, did not get another source and
        was not loaded by another job. An own file has another id than the track it should replace, or the
        same one when it should bring back the original."""
        if self.status != "failed" or self.track is None:
            return False
        return (
            self.track.status == "failed"
            or self.track.youtube_id != self.youtube_id
            or self.track.lacks_original
        )


class YtMusicReleaseTracks(Base):
    """The songs of a release on YouTube Music as they were read last (`ytmusic_library.py`)."""

    __tablename__ = "ytmusic_releases"

    browse_id: Mapped[str] = mapped_column(TEXT, primary_key=True)
    # [YouTube id or null when it is not available, title, seconds or null]
    tracks: Mapped[list[Any]] = mapped_column(JSON)
    fetched_at: Mapped[datetime] = mapped_column(DateTime)


class YtMusicArtist(Base):
    """Where an artist that somebody likes is on YouTube Music, and when it was looked at (`releases.py`)."""

    __tablename__ = "ytmusic_artists"

    # `Artist.name_normalized` instead of the id: a renamed artist is another one there.
    name: Mapped[str] = mapped_column(TEXT, primary_key=True)
    # None: YouTube Music does not have the artist.
    channel_id: Mapped[str | None] = mapped_column(TEXT)
    checked_at: Mapped[datetime] = mapped_column(DateTime)


class YtMusicArtistRelease(Base):
    """The last releases of such an artist, also older ones, so that nobody asks for their date again."""

    __tablename__ = "ytmusic_artist_releases"

    name: Mapped[str] = mapped_column(
        ForeignKey("ytmusic_artists.name", ondelete="CASCADE"), primary_key=True
    )
    browse_id: Mapped[str] = mapped_column(TEXT, primary_key=True)
    title: Mapped[str] = mapped_column(TEXT)
    artists: Mapped[list[str]] = mapped_column(JSON)
    kind: Mapped[str] = mapped_column(TEXT)
    year: Mapped[int | None] = mapped_column(BigInteger)
    thumbnail_url: Mapped[str | None] = mapped_column(TEXT)
    # None: YouTube Music does not say it.
    released_at: Mapped[datetime | None] = mapped_column(DateTime)


class SpotifyImport(Base):
    __tablename__ = "spotify_imports"
    __table_args__ = (
        Index("ix_spotify_imports_user_id", "user_id"),
        _in_check("source", SPOTIFY_SOURCES, "ck_spotify_imports_source"),
        _in_check("status", SPOTIFY_IMPORT_STATUSES, "ck_spotify_imports_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    source: Mapped[str] = mapped_column(TEXT)
    url: Mapped[str] = mapped_column(TEXT)
    name: Mapped[str] = mapped_column(TEXT)
    spotify_playlist_id: Mapped[str | None] = mapped_column(TEXT)
    cover_url: Mapped[str | None] = mapped_column(TEXT)
    status: Mapped[str] = mapped_column(TEXT)
    total: Mapped[int] = mapped_column(BigInteger, default=0, server_default=text("0"))
    searched: Mapped[int] = mapped_column(BigInteger, default=0, server_default=text("0"))
    truncated: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    job_id: Mapped[int | None] = mapped_column(ForeignKey("import_jobs.id", ondelete="SET NULL"))
    playlist_id: Mapped[int | None] = mapped_column(ForeignKey("playlists.id", ondelete="SET NULL"))
    # Only for songs from a file of another app (`exchange/review.py`): where they go once they are confirmed.
    # Without it they become a new playlist. Can be large, so lists of imports do not load it.
    plan: Mapped[dict[str, Any] | None] = mapped_column(JSON(none_as_null=True), deferred=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)

    user: Mapped[User] = relationship()
    tracks: Mapped[list[SpotifyImportTrack]] = relationship(
        order_by="SpotifyImportTrack.position", cascade="all, delete-orphan"
    )


class SpotifyImportTrack(Base):
    __tablename__ = "spotify_import_tracks"
    __table_args__ = (
        Index("ix_spotify_import_tracks_import_position", "import_id", "position"),
        Index("ix_spotify_import_tracks_search_status", "search_status"),
        _in_check("search_status", SEARCH_STATUSES, "ck_spotify_import_tracks_search_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    import_id: Mapped[int] = mapped_column(ForeignKey("spotify_imports.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(BigInteger)
    spotify_track_id: Mapped[str | None] = mapped_column(TEXT)
    title: Mapped[str] = mapped_column(TEXT)
    artists: Mapped[list[str]] = mapped_column(JSON)
    album: Mapped[str | None] = mapped_column(TEXT)
    year: Mapped[int | None] = mapped_column(BigInteger)
    duration_ms: Mapped[int | None] = mapped_column(BigInteger)
    source_added_at: Mapped[datetime | None] = mapped_column(DateTime)
    search_status: Mapped[str] = mapped_column(TEXT, default="pending", server_default=text("'pending'"))
    error_code: Mapped[str | None] = mapped_column(TEXT)
    query: Mapped[str | None] = mapped_column(TEXT)
    candidates: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, server_default=text("'[]'"))
    selected_youtube_id: Mapped[str | None] = mapped_column(TEXT)


class SpotifyTrackMatch(Base):
    __tablename__ = "spotify_track_matches"

    spotify_track_id: Mapped[str] = mapped_column(TEXT, primary_key=True)
    youtube_id: Mapped[str] = mapped_column(TEXT)
    updated_at: Mapped[datetime] = mapped_column(DateTime)


class ServerState(Base):
    __tablename__ = "server_state"

    key: Mapped[str] = mapped_column(TEXT, primary_key=True)
    value: Mapped[str] = mapped_column(TEXT)


def get_server_state(db: Session, key: str) -> str | None:
    row = db.get(ServerState, key)
    return row.value if row is not None else None


def set_server_state(db: Session, key: str, value: str) -> None:
    row = db.get(ServerState, key)
    if row is None:
        db.add(ServerState(key=key, value=value))
    else:
        row.value = value
