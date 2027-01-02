"""Makes files of what a user has, in the formats of `exchange`.

An export is made while it is sent, so it needs no space on the server, whatever it contains. What goes into
it is read before the first byte, the audio one song after another. Only what the user sees gets out, also
when that changes meanwhile, and of the audio only what players get: never the tags or the name of a file
somebody uploaded."""

from __future__ import annotations

import itertools
import logging
import secrets
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path, PurePosixPath
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload, selectinload, sessionmaker

from homejam import filing, media, originals, paths
from homejam.config import Settings
from homejam.copies import COPY_KBPS, Copies
from homejam.errors import AppError
from homejam.exchange import dj, listens, playlist_files
from homejam.exchange.archive import ZipStream, write_texts
from homejam.exchange.importing import SETTINGS
from homejam.exchange.model import Collection, Entry, Named, Play, Song, SongList
from homejam.file_view import FileView
from homejam.filing import safe_name
from homejam.heard import heard_songs
from homejam.models import (
    Album,
    AlbumFavorite,
    Artist,
    ArtistFavorite,
    Like,
    PlayHistory,
    Playlist,
    PlaylistTrack,
    RadioFeedback,
    Track,
    User,
    utcnow,
)
from homejam.playlists import get_visible_playlist
from homejam.schemas import utc_zulu
from homejam.visibility import ID_CHUNK, in_library, visible_to

logger = logging.getLogger(__name__)

ExportFormat = Literal[
    "homejam", "m3u", "csv", "xspf", "jspf", "rekordbox", "itunes", "listenbrainz", "lastfm", "scrobbler"
]
_LISTS: dict[str, tuple[str, Callable[[SongList, playlist_files.PathOf], Iterator[bytes]]]] = {
    "m3u": (".m3u8", playlist_files.write_m3u),
    "csv": (".csv", playlist_files.write_csv),
    "xspf": (".xspf", playlist_files.write_xspf),
    "jspf": (".jspf", playlist_files.write_jspf),
}
_LIBRARIES = {"rekordbox": dj.write_rekordbox, "itunes": dj.write_itunes}
_PLAYS = ("listenbrainz", "lastfm", "scrobbler")
_BLOCK = 256 * 1024
_PLAYS_PART = 1000
# The folder for songs in archives for other programs.
_MUSIC = "Music"


class ExportChoice(BaseModel):
    format: ExportFormat
    # Ids of playlists; also those of others that the user can see.
    playlists: list[int] = Field(default_factory=list, max_length=10_000)
    likes: bool = False
    # `lists`: only the songs of the chosen lists, `own`: also what the user added, `all`: the whole library.
    songs: Literal["lists", "own", "all"] = "lists"
    # `best` is lossless for the songs that are.
    audio: Literal["none", "aac", "best"] = "none"
    # Only for the format of Homejam.
    plays: bool = False
    favorites: bool = False
    settings: bool = False
    # Where the user will unpack the archive: rekordbox and iTunes want whole paths.
    folder: str = Field(default="", max_length=500)
    # What the liked songs are called in lists for other programs.
    likes_name: str = Field(default="Liked songs", min_length=1, max_length=100)
    # The same for the songs that are in none of them.
    others_name: str = Field(default="Library", min_length=1, max_length=100)


@dataclass(frozen=True)
class _Audio:
    """What is needed to open the audio of a song after the database connection is gone."""

    track_id: int
    audio_id: str
    flac: bool
    song: filing.Song


@dataclass
class Export:
    user_id: int
    choice: ExportChoice
    file_name: str
    media_type: str
    found: Collection
    # The songs that have audio here.
    audio: dict[Song, _Audio] = field(default_factory=dict)
    # The ids of the tracks.
    ids: dict[Song, int] = field(default_factory=dict)
    # Songs or plays that are in it.
    count: int = 0
    # About how large it becomes.
    bytes: int = 0


# --- what goes into it ------------------------------------------------------------------------------------


class _Collector:
    def __init__(self, db: Session, user: User, choice: ExportChoice) -> None:
        self.db = db
        self.user = user
        self.choice = choice
        self.found = Collection("homejam")
        self.songs: dict[int, Song] = {}
        self.audio: dict[Song, _Audio] = {}
        self.bytes = 0

    def tracks(self, ids: Iterable[int], *, collected: bool) -> None:
        """Read these tracks, those that the user does not see are left out."""
        wanted = list(dict.fromkeys(ids))
        for start in range(0, len(wanted), ID_CHUNK):
            tracks = self.db.scalars(
                select(Track)
                .where(Track.id.in_(wanted[start : start + ID_CHUNK]), visible_to(self.user.id))
                .options(
                    joinedload(Track.artist),
                    joinedload(Track.album).joinedload(Album.artist),
                    selectinload(Track.guests),
                )
            )
            found = {track.id: track for track in tracks}
            for track_id in wanted[start : start + ID_CHUNK]:
                if track_id in self.songs:
                    self.songs[track_id].collected = self.songs[track_id].collected or collected
                elif track_id in found:
                    self._add(found[track_id], collected)

    def _add(self, track: Track, collected: bool) -> None:
        album = track.album
        song = Song(
            title=track.title,
            artists=(track.artist.name, *(guest.name for guest in track.guests)),
            album=album.title if album is not None else None,
            album_artist=album.artist.name
            if album is not None and album.artist_id != track.artist_id
            else None,
            track_number=track.track_number,
            year=track.year,
            duration_ms=track.duration_s * 1000 if track.duration_s else None,
            isrc=track.isrc,
            recording_id=track.recording_id,
            soundcloud_url=track.soundcloud_url,
            # Of an own file it is what the user called it.
            source_title=track.source_title if not track.uploaded else None,
            source_channel=track.source_channel if not track.uploaded else None,
            added_at=track.added_at,
            collected=collected,
        )
        if not track.uploaded and track.soundcloud_url is None:
            song.youtube_id = track.source_id or track.youtube_id
        if not track.uploaded and track.source_id is not None:
            song.cut = (track.cut_start_ms or 0, track.cut_end_ms)
        own_cover = track.cover_id is not None and track.cover_id not in (track.youtube_id, track.source_id)
        if track.cover_id is not None and (own_cover or track.uploaded or self.choice.audio != "none"):
            song.cover = f"covers/{track.cover_id}.jpg"
        self.songs[track.id] = song
        self.found.songs.append(song)
        if track.status == "ready":
            source = track.source_audio or {}
            flac = bool(source.get("flac")) and self.choice.audio == "best"
            self.audio[song] = _Audio(track.id, track.youtube_id, flac, filing.song_of(track))
            kbps = track.bitrate or COPY_KBPS
            whole = track.file_size
            if flac:
                whole = source.get("size_bytes") if track.source_id is None else None
            self.bytes += whole or (track.duration_s or 0) * kbps * 125

    def _entries(self, rows: Sequence[tuple[int, object]]) -> list[Entry]:
        self.tracks((track_id for track_id, _ in rows), collected=True)
        return [Entry(self.songs[track_id], date) for track_id, date in rows if track_id in self.songs]  # type: ignore[arg-type]

    def lists(self) -> None:
        for playlist_id in dict.fromkeys(self.choice.playlists):
            playlist = get_visible_playlist(self.db, playlist_id, self.user)
            rows = self.db.execute(
                select(PlaylistTrack.track_id, PlaylistTrack.added_at)
                .where(PlaylistTrack.playlist_id == playlist.id)
                .order_by(PlaylistTrack.position, PlaylistTrack.track_id)
            )
            self.found.lists.append(
                SongList(
                    name=playlist.name,
                    entries=self._entries(rows.all()),
                    description=playlist.description,
                    # One of somebody else becomes an own one.
                    created_at=playlist.created_at if playlist.owner_id == self.user.id else None,
                    cover=f"covers/playlist-{playlist.id}.jpg" if playlist.cover_path is not None else None,
                    key=str(playlist.id),
                )
            )
        if self.choice.likes:
            rows = self.db.execute(
                select(Like.track_id, Like.created_at)
                .where(Like.user_id == self.user.id)
                .order_by(Like.created_at.desc(), Like.track_id.desc())
            )
            self.found.likes = self._entries(rows.all())

    def library(self) -> None:
        if self.choice.songs == "lists":
            return
        where = [in_library(self.user.id)]
        if self.choice.songs == "own":
            where.append(Track.added_by == self.user.id)
        self.tracks(self.db.scalars(select(Track.id).where(*where).order_by(Track.id)).all(), collected=True)

    def plays(self) -> None:
        rows = self.db.execute(
            select(
                PlayHistory.track_id,
                PlayHistory.played_at,
                PlayHistory.played_ms,
                PlayHistory.context_type,
                PlayHistory.context_id,
            )
            .where(PlayHistory.user_id == self.user.id)
            .order_by(PlayHistory.played_at, PlayHistory.id)
        ).all()
        self.tracks((row.track_id for row in rows), collected=False)
        for track_id, played_at, played_ms, kind, context in rows:
            if track_id in self.songs:
                key = str(context) if kind == "playlist" else None
                self.found.plays.append(Play(self.songs[track_id], played_at, played_ms, key))

    def favorites(self) -> None:
        albums = self.db.execute(
            select(Artist.name, Album.title, AlbumFavorite.created_at)
            .select_from(AlbumFavorite)
            .join(Album, Album.id == AlbumFavorite.album_id)
            .join(Artist, Artist.id == Album.artist_id)
            .where(AlbumFavorite.user_id == self.user.id)
            .order_by(AlbumFavorite.created_at)
        )
        self.found.albums = [Named(artist, title, date) for artist, title, date in albums]
        artists = self.db.execute(
            select(Artist.name, ArtistFavorite.created_at)
            .join(Artist, Artist.id == ArtistFavorite.artist_id)
            .where(ArtistFavorite.user_id == self.user.id)
            .order_by(ArtistFavorite.created_at)
        )
        self.found.artists = [Named(name, None, date) for name, date in artists]

    def settings(self) -> None:
        self.found.settings = {name: getattr(self.user, name) for name in SETTINGS}
        self.found.radio = [
            {
                "youtube_id": row.youtube_id,
                "seed_id": row.seed_id,
                "result": row.result,
                "played_ms": row.played_ms,
                "updated_at": utc_zulu(row.updated_at),
            }
            for row in self.db.scalars(select(RadioFeedback).where(RadioFeedback.user_id == self.user.id))
        ]


def collect(db: Session, user: User, choice: ExportChoice) -> Export:
    """Raises `exchange_empty` when nothing is left of the choice."""
    collector = _Collector(db, user, choice)
    is_own = choice.format == "homejam"
    today = utcnow().date().isoformat()
    if choice.format in _PLAYS:
        collector.plays()
    else:
        collector.lists()
        collector.library()
        if is_own and choice.plays:
            collector.plays()
            collector.found.heard = heard_songs(db, user.id)
        if is_own and choice.favorites:
            collector.favorites()
        if is_own and choice.settings:
            collector.settings()
    found = collector.found
    ids = {song: track_id for track_id, song in collector.songs.items()}
    if choice.format in _PLAYS:
        if not found.plays:
            raise AppError(422, "exchange_empty", "Nothing was heard yet")
        suffix = {"listenbrainz": ".zip", "lastfm": ".csv", "scrobbler": ".scrobbler.log"}[choice.format]
        types = {"listenbrainz": "application/zip", "lastfm": "text/csv"}
        kind = types.get(choice.format, "text/plain")
        name = f"scrobbles-{today}{suffix}" if choice.format == "lastfm" else f"homejam-{today}{suffix}"
        return Export(user.id, choice, name, kind, found, ids=ids, count=len(found.plays))
    if found.is_empty:
        raise AppError(422, "exchange_empty", "There is nothing to export")

    if not is_own:
        _make_lists(found, choice)
    is_list = choice.songs == "lists" or choice.format in _LISTS
    audio = collector.audio if choice.audio != "none" else {}
    title = found.lists[0].name if len(found.lists) == 1 and is_list else f"homejam {today}"
    if is_own:
        suffix, kind = ".homejam", "application/zip"
    elif audio or (choice.format in _LISTS and len(found.lists) > 1):
        suffix, kind = ".zip", "application/zip"
    elif choice.format in _LISTS:
        suffix, kind = _LISTS[choice.format][0], "application/octet-stream"
    else:
        suffix, kind = ".xml", "application/xml"
    export = Export(user.id, choice, safe_name(title) + suffix, kind, found, audio, ids, len(found.songs))
    # Texts and covers.
    export.bytes = len(found.songs) * 600 + len(found.heard) * 60 + (collector.bytes if audio else 0)
    return export


def _make_lists(found: Collection, choice: ExportChoice) -> None:
    """Other formats only know playlists: the likes are one, and so are songs in no list where the format has
    no place for them."""
    listed = {entry.song for item in found.lists for entry in item.entries}
    if found.likes:
        found.lists.insert(0, SongList(choice.likes_name, found.likes))
        listed |= {entry.song for entry in found.likes}
    if choice.format in _LISTS and choice.songs != "lists":
        others = [Entry(song, song.added_at) for song in found.songs if song not in listed]
        if others:
            found.lists.append(SongList(choice.others_name, others))


# --- the file ---------------------------------------------------------------------------------------------


class Exporter:
    def __init__(self, settings: Settings, sessions: sessionmaker[Session], copies: Copies) -> None:
        self._settings = settings
        self._sessions = sessions
        self._copies = copies

    def write(self, export: Export) -> Iterator[bytes]:
        choice, found = export.choice, export.found
        if choice.format == "homejam":
            yield from self._homejam(export)
        elif choice.format == "lastfm":
            yield from listens.write_scrobbles(self._seen(export, found.plays[::-1]))
        elif choice.format == "scrobbler":
            yield from listens.write_scrobbler_log(self._seen(export, found.plays))
        elif choice.format == "listenbrainz":
            stream = ZipStream()
            for name, lines in listens.write_listens(found.plays, partial(self._seen, export)):
                yield from stream.add(name, lines)
            yield from stream.close()
        else:
            yield from self._for_others(export)

    # --- the format of Homejam ----------------------------------------------------------------------------

    def _homejam(self, export: Export) -> Iterator[bytes]:
        """The songs are written last: only then it is known which of their files could be read."""
        stream = ZipStream()
        covers: dict[str, bool] = {}
        pictured: list[Song | SongList] = [*export.found.songs, *export.found.lists]
        for item in pictured:
            if item.cover is None:
                continue
            if item.cover not in covers:
                if self._hidden(export, [item]):
                    # Another song may have the same one.
                    item.cover = None
                    continue
                data = self._cover(item.cover)
                covers[item.cover] = data is not None
                if data is not None:
                    yield from stream.add(item.cover, [data], pack=False)
            if not covers[item.cover]:
                item.cover = None
        for song, audio in export.audio.items():
            opened = self._open(export.user_id, audio)
            if opened is None:
                continue
            file, suffix = opened
            song.audio = stream.free_name(f"audio/{audio.song.stem}{suffix}")
            yield from stream.add(song.audio, _blocks(file), pack=False)
        self._drop_hidden(export)
        # All at once: whoever receives it slowly must not get what became private meanwhile.
        yield from list(write_texts(stream, export.found, utcnow()))
        yield from stream.close()

    def _hidden(self, export: Export, items: Sequence[Song | SongList]) -> set[Song | SongList]:
        """Those that somebody made private since the export began."""
        ids = {export.ids[item]: item for item in items if isinstance(item, Song)}
        lists = {int(item.key): item for item in items if isinstance(item, SongList) and item.key}
        with self._sessions() as db:
            seen = db.scalars(select(Track.id).where(Track.id.in_(ids), visible_to(export.user_id)))
            for track_id in seen:
                del ids[track_id]
            shown = db.scalars(
                select(Playlist.id).where(
                    Playlist.id.in_(lists),
                    or_(Playlist.owner_id == export.user_id, Playlist.visibility != "private"),
                )
            )
            for playlist_id in shown:
                del lists[playlist_id]
        return {*ids.values(), *lists.values()}

    def _seen(self, export: Export, plays: Sequence[Play]) -> Iterator[Play]:
        for start in range(0, len(plays), _PLAYS_PART):
            part = plays[start : start + _PLAYS_PART]
            hidden = self._hidden(export, list({play.song for play in part}))
            yield from (play for play in part if play.song not in hidden)

    def _drop_hidden(self, export: Export) -> None:
        """Before the texts are written, which name every song. The audio before them can take hours."""
        found = export.found
        items: list[Song | SongList] = [*found.songs, *found.lists]
        hidden: set[Song | SongList] = set()
        for start in range(0, len(items), ID_CHUNK):
            hidden |= self._hidden(export, items[start : start + ID_CHUNK])
        if not hidden:
            return
        found.songs = [song for song in found.songs if song not in hidden]
        found.lists = [item for item in found.lists if item not in hidden]
        for item in found.lists:
            item.entries = [entry for entry in item.entries if entry.song not in hidden]
        found.likes = [entry for entry in found.likes if entry.song not in hidden]
        found.plays = [play for play in found.plays if play.song not in hidden]

    def _cover(self, name: str) -> bytes | None:
        stem = PurePosixPath(name).stem
        if stem.startswith("playlist-"):
            path = paths.playlist_cover_rel_path(int(stem.removeprefix("playlist-")))
        else:
            path = paths.cover_rel_path(stem, 600)
        try:
            return paths.absolute(self._settings, path).read_bytes()
        except OSError:
            return None

    def _open(self, user_id: int, audio: _Audio) -> tuple[Path | FileView, str] | None:
        """The audio as players get it. None when it is not there: one song must not cost all others."""
        try:
            with self._sessions() as db:
                is_visible = select(Track.id).where(Track.id == audio.track_id, visible_to(user_id))
                if db.scalar(is_visible) is None:
                    return None
            if audio.flac:
                with self._sessions() as db:
                    lossless = originals.lossless(db, self._settings, audio.audio_id)
                return lossless or self._copies.flac(audio.audio_id), ".flac"
            return self._copies.audio(audio.audio_id), ".m4a"
        except (AppError, OSError) as exc:
            logger.warning("An export goes on without the song %s: %s", audio.audio_id, type(exc).__name__)
            return None

    # --- the formats of others ----------------------------------------------------------------------------

    def _for_others(self, export: Export) -> Iterator[bytes]:
        choice, found = export.choice, export.found
        stream = ZipStream()
        places: dict[Song, str] = {}
        for song, audio in export.audio.items():
            made = self._tagged(export.user_id, audio)
            if made is None:
                continue
            try:
                name = places[song] = stream.free_name(f"{_MUSIC}/{audio.song.stem}{made.suffix}")
                yield from stream.add(name, _blocks(made), pack=False)
            finally:
                made.unlink(missing_ok=True)

        self._drop_hidden(export)

        def path_of(song: Song) -> str:
            """Without audio the place the song would have, which is the one in the library folder."""
            if song not in places:
                places[song] = _expected_place(song)
            return places[song]

        files: list[tuple[str, Iterator[bytes]]]
        if choice.format in _LISTS:
            suffix, write = _LISTS[choice.format]
            files = [(safe_name(item.name) + suffix, write(item, path_of)) for item in found.lists]
        else:
            write_library = _LIBRARIES[choice.format]
            blocks = write_library(found.songs, found.lists, path_of, choice.folder)
            files = [(f"{choice.format}.xml", blocks)]
        if not export.file_name.endswith(".zip"):
            yield from list(itertools.chain.from_iterable(blocks for _, blocks in files))
            return
        files = [(name, iter(list(blocks))) for name, blocks in files]
        for name, blocks in files:
            yield from stream.add(stream.free_name(name), blocks)
        yield from stream.close()

    def _tagged(self, user_id: int, audio: _Audio) -> Path | None:
        """Other programs know a song by its tags. The file only exists until it is sent."""
        opened = self._open(user_id, audio)
        if opened is None:
            return None
        file, suffix = opened
        source = file if isinstance(file, Path) else file.path
        target = paths.tmp_dir(self._settings) / f"export-{secrets.token_hex(8)}{suffix}"
        cover_id = audio.song.cover_id
        cover = paths.absolute(self._settings, paths.cover_rel_path(cover_id, 600)) if cover_id else None
        try:
            if not paths.has_space(self._settings, 2 * source.stat().st_size):
                raise OSError("No space left")
            media.write_tagged(
                source,
                target,
                "flac" if audio.flac else "aac",
                audio.song.tags,
                cover if cover is not None and cover.is_file() else None,
            )
        except (OSError, media.MediaError) as exc:
            logger.warning("An export goes on without the song %s: %s", audio.audio_id, type(exc).__name__)
            target.unlink(missing_ok=True)
            return None
        return target


def _expected_place(song: Song) -> str:
    folders = [song.album_artist or (song.artists[0] if song.artists else "")]
    if song.album is not None:
        folders.append(song.album)
    return str(PurePosixPath(*map(safe_name, folders), safe_name(song.title) + ".m4a"))


def _blocks(file: Path | FileView) -> Iterator[bytes]:
    if isinstance(file, FileView):
        yield from file.read(0, file.size)
        return
    with file.open("rb") as opened:
        while block := opened.read(_BLOCK):
            yield block
