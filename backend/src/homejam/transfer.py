"""Merging the library of another Homejam into this one: comparing the two, and the merge itself.

The other server sends a snapshot of its database (`transfer_sender.py`), which is only read here. Nothing is
matched by row ids: accounts are matched as the admin chose, songs by their audio, then by title, artist and
length, playlists by the moment they were created or their name. So a second transfer finds what the first one
brought and only adds what is new. `transfer_receiver.py` runs the steps."""

from __future__ import annotations

import json
import logging
import re
import shutil
import sqlite3
from collections.abc import Iterator, Mapping
from contextlib import closing, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field
from sqlalchemy import Engine, func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, joinedload, selectinload

from homejam import catalog, heard, paths
from homejam.config import Settings
from homejam.db import nocase
from homejam.errors import AppError
from homejam.flac import is_flac
from homejam.importer import detach_items, move_spotify_matches
from homejam.library_file import UnknownVersionError, check_file, open_file, renew_file
from homejam.models import (
    Album,
    AlbumFavorite,
    Artist,
    ArtistFavorite,
    Base,
    DistinctArtists,
    Fingerprint,
    HeardSong,
    Like,
    PlayHistory,
    Playlist,
    PlaylistFollow,
    PlaylistTrack,
    RadioFeedback,
    SpotifyTrackMatch,
    Track,
    TrackDescription,
    User,
    get_server_state,
    set_server_state,
    utcnow,
)
from homejam.security import MAX_USERNAME_LENGTH, validate_username
from homejam.sharing import AUDIO_FIELDS
from homejam.sound import MODELS
from homejam.storage_errors import storage_error
from homejam.uploads import LibrarySongs, Song, is_busy

logger = logging.getLogger(__name__)

# What the sender adds to the snapshot: its files with their sizes, and two rows in `server_state`.
FILES_TABLE = "transfer_files"
CREATE_FILES = f"CREATE TABLE IF NOT EXISTS {FILES_TABLE} (path TEXT PRIMARY KEY, size INTEGER NOT NULL)"
SOURCE_URL = "transfer_source_url"
SOURCE_ADMIN = "transfer_source_admin"
# Which account belonged to which the last time, per server, so that nobody has to choose it again.
_REMEMBERED = "transfer_accounts"
MAX_EXAMPLES = 200
_INSERT_CHUNK = 500
_PLAYLIST_COVER = re.compile(r"covers/playlist_\d{1,18}\.jpg")

_USER_FIELDS = (
    "password_hash",
    "locale",
    "brightness",
    "color",
    "normalize_volume",
    "crossfade_s",
    "import_private",
    "show_radios",
    "smart_shuffle_every",
    "analyze_private",
    "created_at",
)
# What describes the source of a song, besides the measurements in `AUDIO_FIELDS`.
_SOURCE_FIELDS = (
    "youtube_id",
    "source_id",
    "cut_start_ms",
    "cut_end_ms",
    "soundcloud_url",
    "uploaded",
    "source_title",
    "source_channel",
)
_COVER_FIELDS = ("cover_id", "cover_hue", "cover_saturation")


class Choices(BaseModel):
    """What the admin decides before the transfer begins."""

    # Account there -> account here, a new one, or none: then everything that belongs only to it stays behind.
    users: dict[int, int | Literal["new", "skip"]] = Field(default_factory=dict)
    # The same song with another source: take lossless audio over lossy one, never replace, or have both.
    same_song: Literal["better", "here", "both"] = "better"
    same_playlist: Literal["merge", "both"] = "merge"


class NotReadyError(Exception):
    """The library changed since the files were copied, and the merge needs others now."""


# --- the snapshot ---------------------------------------------------------------------------------------


def prepare_snapshot(engine: Engine, file: Path) -> None:
    """Check what another server sent and bring it to the schema of this one."""
    invalid = AppError(400, "transfer_invalid", "This is no library of a Homejam server")
    try:
        _prepare_snapshot(engine, file, invalid)
    except (OSError, sqlite3.Error, SQLAlchemyError) as exc:
        # A full or broken disk here says nothing about the library.
        raise storage_error(exc) or invalid from exc


def _prepare_snapshot(engine: Engine, file: Path, invalid: AppError) -> None:
    problem = check_file(file)
    if problem != "ok":
        logger.warning("The library of the other server is damaged: %s", problem)
        raise invalid
    with closing(sqlite3.connect(file)) as raw:
        # Homejam has neither, and nothing of somebody else should run here.
        code = "SELECT count(*) FROM sqlite_master WHERE type IN ('trigger', 'view')"
        if raw.execute(code).fetchone()[0]:
            raise invalid
        files = raw.execute(f"SELECT path, size FROM {FILES_TABLE}").fetchall()
    try:
        renew_file(engine, file)
    except UnknownVersionError as exc:
        raise AppError(409, "transfer_too_new", "The other server is newer. Update this one first") from exc
    with closing(sqlite3.connect(file)) as raw:
        # Gone when the file had to be written anew.
        raw.execute(CREATE_FILES)
        raw.execute(f"DELETE FROM {FILES_TABLE}")
        raw.executemany(f"INSERT INTO {FILES_TABLE} VALUES (?, ?)", files)
        raw.commit()
    with open_snapshot(file) as source:
        try:
            for ids in source.execute(select(Track.youtube_id, Track.source_id, Track.cover_id)):
                for media_id in ids:
                    if media_id is not None:
                        paths.audio_rel_path(media_id)
        except ValueError as exc:
            raise invalid from exc


@contextmanager
def open_snapshot(file: Path) -> Iterator[Session]:
    engine = open_file(file)
    try:
        with Session(engine) as session:
            yield session
    finally:
        engine.dispose()


def snapshot_files(source: Session) -> dict[str, int]:
    """The files the other server has, by their path below its data folder."""
    rows = source.execute(text(f"SELECT path, size FROM {FILES_TABLE}"))
    return {str(path): max(0, int(size)) for path, size in rows}


# --- accounts -------------------------------------------------------------------------------------------


def suggested_users(db: Session, source: Session, admin_id: int) -> dict[int, int | Literal["new", "skip"]]:
    """The choice of the last transfer from this server, else the account with the same name. The admin who
    sends is most likely the one who receives, whatever the names are."""
    here = {name.casefold(): user_id for user_id, name in db.execute(select(User.id, User.username))}
    ids = set(here.values())
    before = _remembered(db).get(get_server_state(source, SOURCE_URL) or "", {})
    sender = get_server_state(source, SOURCE_ADMIN)
    found: dict[int, int | Literal["new", "skip"]] = {}
    for user_id, name in source.execute(select(User.id, User.username).order_by(User.id)):
        known = before.get(str(user_id))
        if known == "skip" or known in ids:
            found[user_id] = known
        elif name.casefold() in here:
            found[user_id] = here[name.casefold()]
        else:
            found[user_id] = "new"
    # Not when somebody else there has the name of the admin here.
    if sender is not None and found.get(int(sender)) == "new" and admin_id not in found.values():
        found[int(sender)] = admin_id
    return found


def _remembered(db: Session) -> dict[str, dict[str, Any]]:
    value: dict[str, dict[str, Any]] = json.loads(get_server_state(db, _REMEMBERED) or "{}")
    return value


def check_choices(db: Session, source: Session, choices: Choices) -> None:
    here = set(db.scalars(select(User.id)))
    there = set(source.scalars(select(User.id)))
    targets = {choice for choice in choices.users.values() if isinstance(choice, int)}
    if set(choices.users) != there or not targets <= here:
        raise AppError(404, "user_not_found", "User not found")


def new_names(db: Session, source: Session, choices: Choices) -> dict[int, str]:
    """The names of the new accounts: like on the other server, with a number when somebody has it here."""
    taken = {name.casefold() for name in db.scalars(select(User.username))}
    names: dict[int, str] = {}
    for user_id, name in source.execute(select(User.id, User.username).order_by(User.id)):
        if choices.users.get(user_id) != "new":
            continue
        name = validate_username(name)
        free, number = name, 2
        while free.casefold() in taken:
            suffix = f"-{number}"
            free, number = name[: MAX_USERNAME_LENGTH - len(suffix)] + suffix, number + 1
        taken.add(free.casefold())
        names[user_id] = free
    return names


# --- comparing ------------------------------------------------------------------------------------------

Action = Literal["new", "same", "completed", "kept", "replaced"]


@dataclass
class SongPlan:
    """What happens to a song of the other server.

    `same`: the same audio is here. `completed`: the same, but its download failed or its original is missing.
    `kept` and `replaced`: another source of the song is here, and its audio stays or not."""

    song: Track
    action: Action
    track: Track | None = None
    # Two accounts that become one had the same song in private.
    first: SongPlan | None = None

    @property
    def files(self) -> list[str]:
        if self.first is not None or self.action in ("same", "kept"):
            return []
        song = self.song
        whole = song.source_id or song.youtube_id
        audio = [make(whole) for make in (paths.audio_rel_path, paths.flac_rel_path, paths.original_rel_path)]
        if song.source_id is not None:
            audio = [paths.audio_rel_path(song.youtube_id), paths.flac_rel_path(song.youtube_id), *audio]
        covers = {cover for cover in (song.cover_id, song.youtube_id, song.source_id) if cover is not None}
        return audio + [
            paths.cover_rel_path(cover, size) for cover in sorted(covers) for size in paths.COVER_SIZES
        ]


@dataclass
class PlaylistPlan:
    playlist: Playlist
    target: Playlist | None

    @property
    def cover(self) -> str | None:
        """The path on the other server; here it gets another one, because its name has the id."""
        cover = self.playlist.cover_path
        if cover is None or not _PLAYLIST_COVER.fullmatch(cover):
            return None
        return cover if self.target is None or self.target.cover_path is None else None


@dataclass
class Plan:
    # Account there -> account here; a new one that does not exist yet has its id there as a negative number.
    accounts: dict[int, int]
    songs: list[SongPlan] = field(default_factory=list)
    playlists: list[PlaylistPlan] = field(default_factory=list)
    # Songs whose audio the other server does not have, and private ones of accounts that stay behind.
    without_audio: int = 0
    left_out: int = 0
    playlists_left_out: int = 0

    def count(self, *actions: Action) -> int:
        return sum(plan.action in actions and plan.first is None for plan in self.songs)


def _is_lossless(track: Track) -> bool:
    return bool(track.source_audio and track.source_audio.get("lossless"))


def _has(settings: Settings, files: Mapping[str, int], path: str) -> bool:
    return path in files or paths.absolute(settings, path).is_file()


def _is_playable(settings: Settings, files: Mapping[str, int], song: Track) -> bool:
    """Uncut AAC uploads and lossless songs can play from the original alone (`copies.py`)."""
    if _has(settings, files, paths.audio_rel_path(song.youtube_id)):
        return True
    audio = song.source_audio
    if song.source_id is not None or not audio:
        return False
    can_play = audio.get("flac") or (song.uploaded and audio.get("codec") == "aac")
    return bool(can_play) and _has(settings, files, paths.original_rel_path(song.youtube_id))


def compare(
    db: Session, source: Session, settings: Settings, choices: Choices, files: Mapping[str, int]
) -> Plan:
    """Changes nothing. `files` is what the other server has."""
    plan = Plan(
        {
            user_id: -user_id if choice == "new" else choice
            for user_id, choice in choices.users.items()
            if choice != "skip"
        }
    )
    by_owner: dict[int | None, list[Track]] = {None: []}
    songs = source.scalars(
        select(Track)
        # What a radio borrowed is no part of a library.
        .where(Track.temporary_until.is_(None))
        .options(
            joinedload(Track.artist),
            joinedload(Track.album).joinedload(Album.artist),
            selectinload(Track.guests),
        )
        .order_by(Track.id)
    )
    for song in songs:
        owner = plan.accounts.get(song.private_to) if song.private_to is not None else None
        if song.private_to is not None and owner is None:
            plan.left_out += 1
        elif song.status != "ready" or not _is_playable(settings, files, song):
            plan.without_audio += 1
        else:
            by_owner.setdefault(owner, []).append(song)
    for owner, owned in by_owner.items():
        plan.songs += _compare_songs(db, owner, owned, choices)
    _compare_playlists(db, source, plan, choices)
    return plan


def _compare_songs(db: Session, owner: int | None, songs: list[Track], choices: Choices) -> list[SongPlan]:
    """All songs are shared (`owner` is None) or private to one account."""
    if not songs:
        return []
    # A private song uses the shared one, like an import. The own private one comes first.
    exact: dict[str, Track] = {}
    if owner is not None:
        shared = select(Track).where(Track.private_to.is_(None), Track.status == "ready")
        exact = {track.youtube_id: track for track in db.scalars(shared)}
    own = select(Track).where(Track.private_to.is_(None) if owner is None else Track.private_to == owner)
    exact |= {track.youtube_id: track for track in db.scalars(own)}

    plans: dict[str, SongPlan] = {}
    result: list[SongPlan] = []
    open_songs: list[Track] = []
    for song in songs:
        track = exact.get(song.youtube_id)
        if track is not None:
            is_own_kind = (track.private_to is None) == (owner is None)
            lacks_original = (
                track.status == "ready" and track.source_audio is None and song.source_audio is not None
            )
            action: Action = "same"
            if is_own_kind and (track.status == "failed" or lacks_original):
                action = "completed"
            result.append(SongPlan(song, action, track))
        elif song.youtube_id in plans:
            result.append(SongPlan(song, "new", first=plans[song.youtube_id]))
        else:
            plans[song.youtube_id] = SongPlan(song, "new")
            open_songs.append(song)
    result += plans.values()
    if choices.same_song != "both":
        taken = {plan.track.id for plan in result if plan.track is not None}
        for song, track in _similar(db, owner, open_songs, taken):
            plan = plans[song.youtube_id]
            plan.action = _decide(db, song, track, choices)
            plan.track = track if plan.action != "new" else None
    return result


def _similar(
    db: Session, owner: int | None, songs: list[Track], taken: set[int]
) -> list[tuple[Track, Track]]:
    """The same songs with other sources, each one once: when the other server has a song on two albums, both
    stay. Of several the one on the same album counts first."""
    wanted = {
        song.id: Song(
            title=song.title,
            artist=song.artist.name,
            duration_s=song.duration_s,
            source_id=song.youtube_id,
            recording_id=song.recording_id,
        )
        for song in songs
        if song.duration_s is not None
    }
    # Nobody has the id 0: then only shared songs are found.
    library = LibrarySongs(db, owner if owner is not None and owner > 0 else 0, list(wanted.values()))
    pairs: list[tuple[bool, int, int, int, Track, Track]] = []
    for song in songs:
        if song.id not in wanted:
            continue
        album = song.album.title_normalized if song.album is not None else None
        for rank, track in enumerate(library.matches(wanted[song.id])):
            same_album = (track.album.title_normalized if track.album is not None else None) == album
            pairs.append((not same_album, rank, song.id, track.id, song, track))
    pairs.sort(key=lambda pair: pair[:4])
    found: list[tuple[Track, Track]] = []
    done: set[int] = set()
    for *_, song, track in pairs:
        if song.id not in done and track.id not in taken:
            done.add(song.id)
            taken.add(track.id)
            found.append((song, track))
    return found


def _decide(db: Session, song: Track, track: Track, choices: Choices) -> Action:
    is_same_kind = (song.private_to is None) == (track.private_to is None)
    if track.status == "failed":
        is_better = True
    elif track.status != "ready" or is_busy(db, track):
        return "kept"
    else:
        # Somebody cut the one here on purpose.
        is_better = (
            choices.same_song == "better"
            and track.source_id is None
            and _is_lossless(song)
            and not _is_lossless(track)
        )
    if not is_better:
        return "kept"
    # A private song never changes the shared one: it is kept next to it, like an own file.
    return "replaced" if is_same_kind else "new"


def _compare_playlists(db: Session, source: Session, plan: Plan, choices: Choices) -> None:
    here: dict[int, list[Playlist]] = {}
    for playlist in db.scalars(select(Playlist).order_by(Playlist.id)):
        here.setdefault(playlist.owner_id, []).append(playlist)
    taken: set[int] = set()

    def find(playlist: Playlist, owner: int) -> Playlist | None:
        others = [other for other in here.get(owner, ()) if other.id not in taken]
        # Brought by an earlier transfer, whatever it is called now.
        for other in others:
            if other.created_at == playlist.created_at:
                return other
        if choices.same_playlist == "both":
            return None
        name = playlist.name.strip().casefold()
        for other in others:
            # What was private must not appear in a playlist that others see.
            hidden = playlist.visibility == "private" and other.visibility != "private"
            if other.name.strip().casefold() == name and not hidden:
                return other
        return None

    for playlist in source.scalars(select(Playlist).order_by(Playlist.id)):
        owner = plan.accounts.get(playlist.owner_id)
        if owner is None:
            plan.playlists_left_out += 1
            continue
        target = find(playlist, owner)
        if target is not None:
            taken.add(target.id)
        plan.playlists.append(PlaylistPlan(playlist, target))


def wanted_files(plan: Plan, settings: Settings, files: Mapping[str, int]) -> dict[str, int]:
    """What has to be copied, with sizes: what the plan needs, the other server has and this one lacks."""
    wanted: dict[str, int] = {}
    for song in plan.songs:
        for path in song.files:
            if path in files and path not in wanted and not paths.absolute(settings, path).is_file():
                wanted[path] = files[path]
    for playlist in plan.playlists:
        if playlist.cover is not None and playlist.cover in files:
            wanted[playlist.cover] = files[playlist.cover]
    return wanted


# --- preview --------------------------------------------------------------------------------------------


class AccountOut(BaseModel):
    id: int
    username: str
    choice: int | Literal["new", "skip"]
    new_name: str | None
    songs: int
    playlists: int
    likes: int
    plays: int


class SongCounts(BaseModel):
    new: int
    # Those of the new ones that only their account sees.
    new_private: int
    same: int
    kept: int
    replaced: int
    without_audio: int
    left_out: int


class PlaylistCounts(BaseModel):
    new: int
    merged: int
    left_out: int


class ExampleOut(BaseModel):
    """A shared song that both servers have with different sources."""

    title: str
    artist: str
    replaced: bool
    there: str | None
    here: str | None


class PreviewOut(BaseModel):
    accounts: list[AccountOut]
    songs: SongCounts
    playlists: PlaylistCounts
    examples: list[ExampleOut]
    copy_files: int
    copy_bytes: int


def _quality(track: Track) -> str | None:
    if track.source_audio is None:
        return None
    bitrate = track.source_audio.get("bitrate_kbps")
    codec = str(track.source_audio.get("codec", "")).upper()
    return codec if _is_lossless(track) or not bitrate else f"{codec} {bitrate}"


def preview(
    db: Session, source: Session, settings: Settings, choices: Choices, files: Mapping[str, int]
) -> PreviewOut:
    """Private songs and playlists are only counted: the admin must not learn their names."""
    plan = compare(db, source, settings, choices, files)
    wanted = wanted_files(plan, settings, files)

    def per_user(column: Any, *where: Any) -> dict[int, int]:
        rows = source.execute(select(column, func.count()).where(*where).group_by(column))
        return {user_id: total for user_id, total in rows}

    added = per_user(Track.added_by, Track.added_by.is_not(None), Track.temporary_until.is_(None))
    playlists = per_user(Playlist.owner_id)
    likes = per_user(Like.user_id)
    plays = per_user(PlayHistory.user_id)
    names = new_names(db, source, choices)
    merged = sum(playlist.target is not None for playlist in plan.playlists)
    different = [plan for plan in plan.songs if plan.action in ("kept", "replaced")]
    shared = [plan for plan in different if plan.song.private_to is None]
    return PreviewOut(
        accounts=[
            AccountOut(
                id=user_id,
                username=name,
                choice=choices.users[user_id],
                new_name=names.get(user_id),
                songs=added.get(user_id, 0),
                playlists=playlists.get(user_id, 0),
                likes=likes.get(user_id, 0),
                plays=plays.get(user_id, 0),
            )
            for user_id, name in source.execute(
                select(User.id, User.username).order_by(nocase(User.username))
            )
        ],
        songs=SongCounts(
            new=plan.count("new"),
            new_private=sum(
                item.action == "new" and item.first is None and item.song.private_to is not None
                for item in plan.songs
            ),
            same=plan.count("same", "completed"),
            kept=plan.count("kept"),
            replaced=plan.count("replaced"),
            without_audio=plan.without_audio,
            left_out=plan.left_out,
        ),
        playlists=PlaylistCounts(
            new=len(plan.playlists) - merged, merged=merged, left_out=plan.playlists_left_out
        ),
        examples=[
            ExampleOut(
                title=item.song.title,
                artist=item.song.artist.name,
                replaced=item.action == "replaced",
                there=_quality(item.song),
                here=_quality(item.track) if item.track is not None else None,
            )
            for item in sorted(shared, key=lambda item: (item.action != "replaced", item.song.id))[
                :MAX_EXAMPLES
            ]
        ],
        copy_files=len(wanted),
        copy_bytes=sum(wanted.values()),
    )


# --- merging --------------------------------------------------------------------------------------------


class ResultOut(BaseModel):
    songs: int = 0
    replaced: int = 0
    playlists: int = 0
    # Songs added to playlists that were here.
    playlist_songs: int = 0
    likes: int = 0
    plays: int = 0
    accounts: list[str] = Field(default_factory=list)
    # Songs whose audio the other server did not have, or had no longer.
    without_audio: int = 0


@dataclass
class Merged:
    result: ResultOut
    # Songs that were here and changed, and files nobody needs any more once the changes are committed.
    changed: list[Track]
    unused: list[Path]


def install_files(plan: Plan, settings: Settings, staged: Path) -> None:
    """Put the copied files in their places. They have the id of their audio in the name, so one that is there
    already is the same; without the merge they are only useless, never wrong."""
    for song in plan.songs:
        for path in song.files:
            target = paths.absolute(settings, path)
            if not target.is_file() and (staged / path).is_file():
                paths.move(staged / path, target)


def merge(
    db: Session,
    source: Session,
    settings: Settings,
    choices: Choices,
    files: Mapping[str, int],
    staged: Path,
) -> Merged:
    """All changes in one transaction, which the caller began (`begin_write`) and commits: either everything
    is here afterwards or nothing. Raises `NotReadyError` when a file is missing."""
    check_choices(db, source, choices)
    plan = compare(db, source, settings, choices, files)
    for song in plan.songs:
        if song.files and not _is_playable(settings, {}, song.song):
            raise NotReadyError
    return _Merge(db, source, settings, plan, staged).run(choices)


class _Merge:
    def __init__(self, db: Session, source: Session, settings: Settings, plan: Plan, staged: Path) -> None:
        self.db = db
        self.source = source
        self.settings = settings
        self.plan = plan
        self.staged = staged
        self.result = ResultOut(without_audio=plan.without_audio)
        self.users: dict[int, int] = {}
        self.artists: dict[str, Artist] = {}
        self.albums: dict[tuple[str, str], Album] = {}
        # Ids there -> ids here.
        self.tracks: dict[int, int] = {}
        self.playlists: dict[int, int] = {}
        self.changed: list[Track] = []
        self.replaced_ids: set[str] = set()

    def run(self, choices: Choices) -> Merged:
        self._add_users(choices)
        self._add_songs()
        self._add_playlists()
        self._add_user_data()
        self._add_knowledge()
        self._remember(choices)
        self.db.flush()
        unused = catalog.unused_files(self.db, self.settings, self.replaced_ids) if self.replaced_ids else []
        return Merged(self.result, self.changed, unused)

    def _insert(self, model: type[Base], rows: list[dict[str, Any]]) -> int:
        """What is here already stays; returns how many rows are new."""
        added = 0
        for start in range(0, len(rows), _INSERT_CHUNK):
            chunk = rows[start : start + _INSERT_CHUNK]
            statement = insert(model).values(chunk).on_conflict_do_nothing()
            # Without the option nobody knows how many rows an INSERT made.
            added += (
                self.db.connection()
                .execute(statement, execution_options={"preserve_rowcount": True})
                .rowcount
            )
        return added

    def _user(self, user_id: int | None) -> int | None:
        return self.users.get(user_id) if user_id is not None else None

    # --- accounts and songs -------------------------------------------------------------------------------

    def _add_users(self, choices: Choices) -> None:
        names = new_names(self.db, self.source, choices)
        new: dict[int, User] = {}
        for user in self.source.scalars(select(User).where(User.id.in_(names))):
            # Never an admin: whoever runs this server decides that.
            fields = {name: getattr(user, name) for name in _USER_FIELDS}
            new[user.id] = User(username=names[user.id], role="user", **fields)
        self.db.add_all(new.values())
        self.db.flush()
        self.users = {
            there: here if here > 0 else new[there].id for there, here in self.plan.accounts.items()
        }
        self.result.accounts = sorted(names.values())

    def _artist(self, artist: Artist) -> Artist:
        found = self.artists.get(artist.name_normalized)
        if found is None:
            found = catalog.get_or_create_artist(self.db, artist.name)
            self.artists[artist.name_normalized] = found
        return found

    def _album(self, album: Album) -> Album:
        key = (album.artist.name_normalized, album.title_normalized)
        found = self.albums.get(key)
        if found is None:
            found = catalog.get_or_create_album(self.db, self._artist(album.artist), album.title, album.year)
            self.albums[key] = found
        return found

    def _add_songs(self) -> None:
        new: list[tuple[SongPlan, Track]] = []
        with self.db.no_autoflush:
            for plan in self.plan.songs:
                if plan.action == "new" and plan.first is None:
                    new.append((plan, self._new_track(plan.song)))
                elif plan.track is not None:
                    self._update_track(plan, plan.track)
        self.db.add_all(track for _, track in new)
        self.db.flush()
        for plan, track in new:
            plan.track = track
            if plan.song.guests:
                catalog.set_guests(self.db, track, [guest.name for guest in plan.song.guests])
        for plan in self.plan.songs:
            here = plan.first.track if plan.first is not None else plan.track
            assert here is not None
            self.tracks[plan.song.id] = here.id
        catalog.reindex_tracks(self.db, [track.id for _, track in new])
        self.result.songs = len(new)

    def _new_track(self, song: Track) -> Track:
        track = Track(
            title=song.title,
            artist=self._artist(song.artist),
            album=self._album(song.album) if song.album is not None else None,
            track_number=song.track_number,
            year=song.year,
            added_by=self._user(song.added_by),
            added_at=song.added_at,
            private_to=self._user(song.private_to),
            needs_guests=song.needs_guests,
            **{name: getattr(song, name) for name in (*_SOURCE_FIELDS, *AUDIO_FIELDS)},
        )
        self._set_files(track)
        return track

    def _update_track(self, plan: SongPlan, track: Track) -> None:
        song = plan.song
        if track.temporary_until is not None:
            # A radio borrowed here what was a song of the library there.
            track.temporary_until = None
            track.added_at = song.added_at
        if plan.action not in ("completed", "replaced"):
            return
        self.changed.append(track)
        if track.status == "ready" and plan.action == "completed":
            track.source_audio = song.source_audio
            track.recording_id = track.recording_id or song.recording_id
            track.isrc = track.isrc or song.isrc
            self._set_files(track)
            return
        detach_items(self.db, track)
        keep = _COVER_FIELDS if track.cover_id is not None else ()
        if plan.action == "replaced":
            self.replaced_ids |= {id for id in (track.youtube_id, track.source_id) if id is not None}
            if track.private_to is None:
                move_spotify_matches(self.db, track.youtube_id, song.youtube_id)
            for name in _SOURCE_FIELDS:
                setattr(track, name, getattr(song, name))
            self.result.replaced += 1
        for name in AUDIO_FIELDS:
            if name not in keep:
                setattr(track, name, getattr(song, name))
        self._set_files(track)

    def _set_files(self, track: Track) -> None:
        """Paths of this server, and no promise about files that did not come along."""

        def exists(path: str) -> bool:
            return paths.absolute(self.settings, path).is_file()

        track.file_path = paths.audio_rel_path(track.youtube_id)
        track.file_size = (
            paths.absolute(self.settings, track.file_path).stat().st_size if exists(track.file_path) else None
        )
        audio = track.source_audio
        # One from a music folder comes only as the original, which is enough for the streams.
        original = paths.absolute(self.settings, paths.original_rel_path(track.youtube_id))
        has_flac = exists(paths.flac_rel_path(track.youtube_id)) or (original.is_file() and is_flac(original))
        if audio and audio.get("flac") and not has_flac:
            track.source_audio = {**audio, "flac": False}
        if track.cover_id is not None and not exists(paths.cover_rel_path(track.cover_id, 600)):
            track.cover_id = track.cover_hue = track.cover_saturation = None

    # --- playlists ----------------------------------------------------------------------------------------

    def _add_playlists(self) -> None:
        entries: dict[int, list[PlaylistTrack]] = {}
        order = (PlaylistTrack.playlist_id, PlaylistTrack.position, PlaylistTrack.track_id)
        for entry in self.source.scalars(select(PlaylistTrack).order_by(*order)):
            entries.setdefault(entry.playlist_id, []).append(entry)
        for plan in self.plan.playlists:
            there = plan.playlist
            here = plan.target
            is_new = here is None
            if here is None:
                here = Playlist(
                    owner_id=self.users[there.owner_id],
                    name=there.name,
                    description=there.description,
                    visibility=there.visibility,
                    source_youtube_playlist_id=there.source_youtube_playlist_id,
                    source_spotify_playlist_id=there.source_spotify_playlist_id,
                    created_at=there.created_at,
                    updated_at=there.updated_at,
                )
                self.db.add(here)
                self.db.flush()
                self.result.playlists += 1
            self.playlists[there.id] = here.id
            if not here.description:
                here.description = there.description
            cover = plan.cover
            if cover is not None and (self.staged / cover).is_file():
                here.cover_path = paths.playlist_cover_rel_path(here.id)
                target = paths.absolute(self.settings, here.cover_path)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(self.staged / cover, target)
            added = self._add_entries(here, entries.get(there.id, []))
            if added and not is_new:
                self.result.playlist_songs += added
                here.updated_at = utcnow()

    def _add_entries(self, playlist: Playlist, entries: list[PlaylistTrack]) -> int:
        """At the end, in their order and with their dates."""
        existing = self.db.execute(
            select(PlaylistTrack.track_id, PlaylistTrack.position).where(
                PlaylistTrack.playlist_id == playlist.id
            )
        ).all()
        known = {track_id for track_id, _ in existing}
        position = max((position for _, position in existing), default=-1) + 1
        rows: list[dict[str, Any]] = []
        for entry in entries:
            track_id = self.tracks.get(entry.track_id)
            if track_id is None or track_id in known:
                continue
            known.add(track_id)
            rows.append(
                {
                    "playlist_id": playlist.id,
                    "track_id": track_id,
                    "position": position + len(rows),
                    "added_by": self._user(entry.added_by),
                    "added_at": entry.added_at,
                }
            )
        return self._insert(PlaylistTrack, rows)

    # --- what belongs to accounts ---------------------------------------------------------------------------

    def _add_user_data(self) -> None:
        self.result.likes = self._insert(
            Like,
            [
                {"user_id": user_id, "track_id": track_id, "created_at": like.created_at}
                for like in self.source.scalars(select(Like))
                if (user_id := self._user(like.user_id)) and (track_id := self.tracks.get(like.track_id))
            ],
        )
        owners = {playlist.id: playlist.owner_id for playlist in self.db.scalars(select(Playlist))}
        self._insert(
            PlaylistFollow,
            [
                {"user_id": user_id, "playlist_id": playlist_id, "created_at": follow.created_at}
                for follow in self.source.scalars(select(PlaylistFollow))
                if (user_id := self._user(follow.user_id))
                and (playlist_id := self.playlists.get(follow.playlist_id))
                and owners[playlist_id] != user_id
            ],
        )
        self.artist_ids, self.album_ids = self._catalog_ids()
        self._insert(
            AlbumFavorite,
            [
                {"user_id": user_id, "album_id": album_id, "created_at": favorite.created_at}
                for favorite in self.source.scalars(select(AlbumFavorite))
                if (user_id := self._user(favorite.user_id))
                and (album_id := self.album_ids.get(favorite.album_id))
            ],
        )
        self._insert(
            ArtistFavorite,
            [
                {**_row(favorite), "user_id": user_id, "artist_id": self._artist(artist).id}
                for favorite, artist in self.source.execute(
                    select(ArtistFavorite, Artist).join(Artist, Artist.id == ArtistFavorite.artist_id)
                )
                if (user_id := self._user(favorite.user_id))
            ],
        )
        self._add_plays()
        self._insert(
            RadioFeedback,
            [
                {**_row(feedback), "user_id": user_id}
                for feedback in self.source.scalars(select(RadioFeedback))
                if (user_id := self._user(feedback.user_id))
            ],
        )
        for there in self.source.scalars(select(HeardSong.user_id).distinct()).all():
            if user_id := self._user(there):
                heard.remember(self.db, user_id, heard.heard_songs(self.source, there))

    def _catalog_ids(self) -> tuple[dict[int, int], dict[int, int]]:
        """Artists and albums of the other server that are here now."""
        names = select(Artist.name_normalized, Artist.id)
        artists_here = {name: artist_id for name, artist_id in self.db.execute(names)}
        titles = select(Artist.name_normalized, Album.title_normalized, Album.id).join(Album.artist)
        albums_here = {(artist, title): album_id for artist, title, album_id in self.db.execute(titles)}
        artists = {
            there: artists_here[name] for name, there in self.source.execute(names) if name in artists_here
        }
        albums = {
            there: albums_here[artist, title]
            for artist, title, there in self.source.execute(titles)
            if (artist, title) in albums_here
        }
        return artists, albums

    def _add_plays(self) -> None:
        # Radios stay behind, so a play of one has no context here, and neither has one of the explore page.
        contexts: dict[str, dict[int, int]] = {
            "playlist": self.playlists,
            "album": self.album_ids,
            "artist": self.artist_ids,
        }
        known = {
            (user_id, track_id, played_at)
            for user_id, track_id, played_at in self.db.execute(
                select(PlayHistory.user_id, PlayHistory.track_id, PlayHistory.played_at).where(
                    PlayHistory.user_id.in_(set(self.users.values()))
                )
            )
        }
        rows: list[dict[str, Any]] = []
        for play in self.source.scalars(select(PlayHistory).order_by(PlayHistory.id)):
            user_id, track_id = self._user(play.user_id), self.tracks.get(play.track_id)
            if user_id is None or track_id is None or (user_id, track_id, play.played_at) in known:
                continue
            known.add((user_id, track_id, play.played_at))
            kind, context_id = play.context_type, None
            if kind in contexts and play.context_id is not None:
                context_id = contexts[kind].get(play.context_id)
            if kind in ("radio", "explore") or (kind in contexts and context_id is None):
                kind = None
            rows.append(
                {
                    "user_id": user_id,
                    "track_id": track_id,
                    "played_at": play.played_at,
                    "played_ms": play.played_ms,
                    "context_type": kind,
                    "context_id": context_id,
                }
            )
        self.result.plays = self._insert(PlayHistory, rows)

    # --- what the server knows about the songs --------------------------------------------------------------

    def _add_knowledge(self) -> None:
        self._insert(
            TrackDescription,
            [
                {**_row(description), "track_id": track_id}
                for description in self.source.scalars(select(TrackDescription))
                if (track_id := self.tracks.get(description.track_id))
            ],
        )
        # An analyzer needs hours for them.
        catalog.delete_fingerprints(self.db)
        audio_ids = set(self.db.scalars(select(Track.youtube_id)))
        models = [model.key for model in MODELS]
        self._insert(
            Fingerprint,
            [
                _row(fingerprint)
                for fingerprint in self.source.scalars(
                    select(Fingerprint).where(Fingerprint.model.in_(models))
                )
                if fingerprint.audio_id in audio_ids
            ],
        )
        pairs = [
            sorted((self.artist_ids[pair.first_id], self.artist_ids[pair.second_id]))
            for pair in self.source.scalars(select(DistinctArtists))
            if pair.first_id in self.artist_ids and pair.second_id in self.artist_ids
        ]
        self._insert(DistinctArtists, [{"first_id": first, "second_id": second} for first, second in pairs])
        # Only what is shared may be remembered for everybody.
        shared = {
            plan.song.youtube_id: plan.track.youtube_id
            for plan in self.plan.songs
            if plan.song.private_to is None and plan.track is not None
        }
        self._insert(
            SpotifyTrackMatch,
            [
                {**_row(match), "youtube_id": shared[match.youtube_id]}
                for match in self.source.scalars(select(SpotifyTrackMatch))
                if match.youtube_id in shared
            ],
        )

    def _remember(self, choices: Choices) -> None:
        remembered = _remembered(self.db)
        url = get_server_state(self.source, SOURCE_URL) or ""
        remembered[url] = {str(user_id): self.users.get(user_id, "skip") for user_id in choices.users}
        set_server_state(self.db, _REMEMBERED, json.dumps(remembered))


def _row(item: Base) -> dict[str, Any]:
    return {column.key: getattr(item, column.key) for column in item.__table__.columns}
