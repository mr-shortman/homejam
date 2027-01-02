"""ZIP archives, and the format of Homejam, which is one (docs/homejam-format.md).

Whoever reads the format may be older or newer than who wrote it. Unknown fields and files are ignored, and
only a higher `version` means that an older server would misunderstand the file."""

from __future__ import annotations

import io
import json
import os
import struct
import zipfile
import zlib
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import IO, Any

from homejam.errors import AppError
from homejam.exchange.model import (
    MAX_DESCRIPTION,
    YOUTUBE_ID,
    Collection,
    Entry,
    Named,
    Play,
    Song,
    SongList,
    clean_isrc,
    clean_recording,
    invalid_file,
    list_name,
    moment,
    names,
    set_links,
    text,
    whole,
    year_of,
)
from homejam.heard import Heard, checked_months
from homejam.uploads import DISC_OFFSET

VERSION = 1
MANIFEST = "homejam.json"
_SONGS = "songs.jsonl"
_PLAYLISTS = "playlists.json"
_LIKES = "likes.json"
_FAVORITES = "favorites.json"
_PLAYS = "plays.jsonl"
_SETTINGS = "settings.json"
_RADIO = "radio.json"
_HEARD = "heard.jsonl"

# Texts of other apps are read as a whole. All of an archive together, because a small one can unpack to
# anything.
MAX_TEXT = 96 * 1024**2
_MAX_TEXTS = 512 * 1024**2
_MAX_LINE = 256 * 1024
MAX_VALUES = 6_000_000
_MAX_MEMBERS = 300_000
# The list of the files, which Python reads into the memory before anybody can count them.
_MAX_DIRECTORY = 64 * 1024**2
_BLOCK = 256 * 1024
# What Python raises for archives that are damaged, encrypted or packed in a way it does not know.
_BROKEN = (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError, RuntimeError)


class Archive:
    def __init__(self, file: zipfile.ZipFile) -> None:
        self._file = file
        self._left = _MAX_TEXTS
        self.members = {
            info.filename: info
            for info in file.infolist()
            # What macOS adds to every archive.
            if not info.is_dir() and not info.filename.startswith("__MACOSX/")
        }

    def text_of(self, name: str) -> bytes:
        info = self.members.get(name)
        if info is None:
            return b""
        limit = min(MAX_TEXT, self._left)
        with self._broken_is_invalid(), self._file.open(info) as member:
            data = member.read(limit + 1)
        if len(data) > limit:
            raise AppError(413, "too_large", "A list in the archive is too large")
        self._left -= len(data)
        return data

    def lines_of(self, name: str) -> Iterator[bytes]:
        """The same line by line, for the texts of Homejam, which grow with the library."""
        info = self.members.get(name)
        if info is None:
            return
        with self._broken_is_invalid(), self._file.open(info) as member:
            for line in short_lines(member):
                self._left -= len(line)
                if self._left < 0:
                    raise AppError(413, "too_large", "A list in the archive is too large")
                yield line

    def picture(self, name: str, limit: int) -> bytes | None:
        """None when it is larger."""
        info = self.members.get(name)
        if info is None:
            return None
        with self._broken_is_invalid(), self._file.open(info) as member:
            data = member.read(limit + 1)
        return data if len(data) <= limit else None

    def unpack(self, name: str, target: Path, limit: int) -> bool:
        """False when the file is not there, larger than `limit` or damaged."""
        info = self.members.get(name)
        if info is None or info.file_size > limit:
            return False
        written = 0
        try:
            with self._file.open(info) as member, target.open("wb") as file:
                while block := member.read(_BLOCK):
                    written += len(block)
                    if written > limit:
                        return False
                    file.write(block)
        except _BROKEN:
            return False
        return written > 0

    @contextmanager
    def _broken_is_invalid(self) -> Iterator[None]:
        try:
            yield
        except _BROKEN as exc:
            raise invalid_file("The archive is damaged or encrypted") from exc


def _directory_bytes(path: Path) -> int:
    """How long the list of the files is, as the end of the archive says."""
    with path.open("rb") as file:
        size = file.seek(0, os.SEEK_END)
        # The end has up to 64 KB of comment behind it, and before it the longer one for large archives.
        file.seek(max(0, size - 66_000))
        tail = file.read()
        end = tail.rfind(b"PK\5\6")
        if end < 0 or len(tail) < end + 22:
            raise invalid_file("The archive is damaged")
        length: int = struct.unpack_from("<L", tail, end + 12)[0]
        if end >= 20 and tail.startswith(b"PK\6\7", end - 20):
            # Right before that, or where it says. The second is wrong when something is before the archive.
            places = (max(0, size - len(tail) + end - 76), struct.unpack_from("<Q", tail, end - 12)[0])
            lengths = []
            for place in places:
                file.seek(min(place, size))
                large = file.read(56)
                if len(large) == 56 and large.startswith(b"PK\6\6"):
                    lengths.append(struct.unpack_from("<Q", large, 40)[0])
            if not lengths:
                raise invalid_file("The archive is damaged")
            length = max(length if length != 0xFFFFFFFF else 0, *lengths)
        return length


@contextmanager
def open_archive(path: Path) -> Iterator[Archive]:
    try:
        if _directory_bytes(path) > _MAX_DIRECTORY:
            raise invalid_file("The archive has too many files")
        file = zipfile.ZipFile(path)
    except _BROKEN as exc:
        raise invalid_file("The archive is damaged") from exc
    with file:
        if len(file.infolist()) > _MAX_MEMBERS:
            raise invalid_file("The archive has too many files")
        yield Archive(file)


class _Pipe(io.RawIOBase):
    """Takes what `ZipFile` writes until somebody fetches it. It cannot go back to change something."""

    def __init__(self) -> None:
        self._data = bytearray()

    def writable(self) -> bool:
        return True

    def write(self, data: Any) -> int:
        self._data += data
        return len(data)

    def take(self) -> bytes:
        data = bytes(self._data)
        self._data.clear()
        return data


class ZipStream:
    """An archive that is sent while it is made, so that it needs no space, whatever its size. The caller
    yields what `add` and `close` give."""

    def __init__(self) -> None:
        self._pipe = _Pipe()
        self._zip = zipfile.ZipFile(self._pipe, "w", zipfile.ZIP_STORED, allowZip64=True)
        self._names: set[str] = set()

    def free_name(self, name: str) -> str:
        """Drives of Windows and macOS see no difference between upper and lower case."""
        stem, dot, suffix = name.rpartition(".")
        free, number = name, 2
        while free.casefold() in self._names:
            free, number = f"{stem} ({number}){dot}{suffix}" if dot else f"{name} ({number})", number + 1
        self._names.add(free.casefold())
        return free

    def add(self, name: str, blocks: Iterable[bytes], *, pack: bool = True) -> Iterator[bytes]:
        info = zipfile.ZipInfo(name, datetime.now().timetuple()[:6])
        info.compress_type = zipfile.ZIP_DEFLATED if pack else zipfile.ZIP_STORED
        info.external_attr = 0o644 << 16
        self._names.add(name.casefold())
        with self._zip.open(info, "w", force_zip64=True) as member:
            for block in blocks:
                member.write(block)
                if data := self._pipe.take():
                    yield data
        yield self._pipe.take()

    def close(self) -> Iterator[bytes]:
        self._zip.close()
        yield self._pipe.take()


# --- writing ----------------------------------------------------------------------------------------------


def _date(value: datetime | None) -> str | None:
    return value.isoformat() + "Z" if value is not None else None


def _filled(values: dict[str, Any]) -> dict[str, Any]:
    return {name: value for name, value in values.items() if value not in (None, "", [], ())}


def _line(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode() + b"\n"


def _page(value: object) -> list[bytes]:
    return [json.dumps(value, ensure_ascii=False, indent=1).encode() + b"\n"]


def _song_line(song: Song, number: int) -> dict[str, Any]:
    disc, track = divmod(song.track_number or 0, DISC_OFFSET)
    source: dict[str, Any] = {"type": "file"}
    if song.soundcloud_url is not None:
        source = {"type": "soundcloud", "url": song.soundcloud_url}
    elif song.youtube_id is not None:
        source = {"type": "youtube", "id": song.youtube_id}
    if song.cut is not None and song.is_link:
        source["cut_ms"] = list(song.cut)
    return _filled(
        {
            "id": number,
            "title": song.title,
            "artists": list(song.artists),
            "album": song.album,
            "album_artist": song.album_artist,
            "disc": disc + 1 if disc else None,
            "track": track or None,
            "year": song.year,
            "duration_ms": song.duration_ms,
            "isrc": song.isrc,
            "recording_id": song.recording_id,
            "added_at": _date(song.added_at),
            "source": source | _filled({"title": song.source_title, "channel": song.source_channel}),
            "audio": song.audio,
            "cover": song.cover,
            # Left out when it is true: most songs are.
            "collected": False if not song.collected else None,
        }
    )


def write_texts(stream: ZipStream, found: Collection, created_at: datetime) -> Iterator[bytes]:
    """Everything but audio and pictures."""
    ids = {song: number for number, song in enumerate(found.songs, 1)}

    def entries(values: Iterable[Entry]) -> list[dict[str, Any]]:
        return [_filled({"song": ids[entry.song], "added_at": _date(entry.added_at)}) for entry in values]

    yield from stream.add(_SONGS, (_line(_song_line(song, number)) for song, number in ids.items()))
    playlists = [
        _filled(
            {
                "id": item.key,
                "name": item.name,
                "description": item.description,
                "created_at": _date(item.created_at),
                "cover": item.cover,
            }
        )
        | {"songs": entries(item.entries)}
        for item in found.lists
    ]
    parts: list[tuple[str, object]] = [
        (_PLAYLISTS, playlists),
        (_LIKES, entries(found.likes)),
        (_SETTINGS, found.settings),
        (_RADIO, found.radio),
    ]
    if found.albums or found.artists:
        favorites = {
            "albums": [
                _filled({"artist": one.artist, "title": one.album, "added_at": _date(one.added_at)})
                for one in found.albums
            ],
            "artists": [
                _filled({"name": one.artist, "added_at": _date(one.added_at)}) for one in found.artists
            ],
        }
        parts.append((_FAVORITES, favorites))
    for name, value in parts:
        if value:
            yield from stream.add(name, _page(value))
    if found.plays:
        lines = (
            _line(
                _filled(
                    {
                        "song": ids[play.song],
                        "played_at": _date(play.played_at),
                        "played_ms": play.played_ms,
                        "playlist": play.list_key,
                    }
                )
            )
            for play in found.plays
        )
        yield from stream.add(_PLAYS, lines)
    if found.heard:
        songs = (
            _line(
                _filled(
                    {
                        "title": song.title,
                        "artist": song.artist,
                        "album": song.album,
                        "youtube_id": song.youtube_id,
                        "months": song.months,
                    }
                )
            )
            for song in found.heard
        )
        yield from stream.add(_HEARD, songs)
    manifest = {
        "format": "homejam",
        "version": VERSION,
        "created_at": _date(created_at),
        "songs": len(found.songs),
        "playlists": len(found.lists),
    }
    yield from stream.add(MANIFEST, _page(manifest))


# --- reading ----------------------------------------------------------------------------------------------


def bounded(data: bytes, marks: Sequence[bytes], limit: int) -> None:
    """Before a whole document is read into the memory: `[[],[],…` takes forty times as much there. Real files
    have a value every 20 bytes or less often."""
    if sum(data.count(mark) for mark in marks) > limit:
        raise AppError(413, "too_large", "There is too much in the file")


def read_json(data: bytes) -> Any:
    bounded(data, (b"{", b"[", b","), MAX_VALUES)
    try:
        return json.loads(data.decode("utf-8-sig"))
    except (ValueError, RecursionError) as exc:
        raise invalid_file("The file has broken JSON in it") from exc


def short_lines(file: IO[bytes]) -> Iterator[bytes]:
    """A line that is too long comes in pieces, which are no JSON."""
    return iter(lambda: file.readline(_MAX_LINE), b"")


def json_lines(lines: Iterable[bytes]) -> Iterator[dict[str, Any]]:
    """A broken line only costs itself."""
    for line in lines:
        if not line.strip():
            continue
        try:
            value = json.loads(line.decode("utf-8-sig"))
        except (ValueError, RecursionError):
            continue
        if isinstance(value, dict):
            yield value


def dicts(value: object) -> list[dict[str, Any]]:
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _member(archive: Archive, value: object, folder: str) -> str | None:
    return value if isinstance(value, str) and value.startswith(folder) and value in archive.members else None


def _read_song(archive: Archive, line: dict[str, Any]) -> Song:
    artists = line.get("artists")
    disc, track = whole(line.get("disc")) or 1, whole(line.get("track"))
    song = Song(
        title=text(line.get("title")),
        artists=names(artists) if isinstance(artists, list) else (),
        album=text(line.get("album")) or None,
        album_artist=text(line.get("album_artist")) or None,
        track_number=(disc - 1) * DISC_OFFSET + track
        if track and track < DISC_OFFSET and disc < 100
        else None,
        year=year_of(line.get("year")),
        duration_ms=whole(line.get("duration_ms")),
        isrc=clean_isrc(line.get("isrc")),
        recording_id=clean_recording(line.get("recording_id")),
        added_at=moment(line.get("added_at")),
        audio=_member(archive, line.get("audio"), "audio/"),
        cover=_member(archive, line.get("cover"), "covers/"),
        collected=line.get("collected") is not False,
    )
    source = line.get("source")
    if isinstance(source, dict):
        video = source.get("id")
        if source.get("type") == "youtube" and isinstance(video, str) and YOUTUBE_ID.fullmatch(video):
            song.youtube_id = video
        elif source.get("type") == "soundcloud":
            set_links(song, [source.get("url")])
        cut = source.get("cut_ms")
        if song.is_link and isinstance(cut, list) and len(cut) == 2:
            song.cut = (whole(cut[0]) or 0, whole(cut[1]))
        song.source_title = text(source.get("title")) or None
        song.source_channel = text(source.get("channel")) or None
    return song


def read_homejam(archive: Archive) -> Collection:
    manifest = read_json(archive.text_of(MANIFEST))
    if not isinstance(manifest, dict) or manifest.get("format") != "homejam":
        raise invalid_file("The archive is not from Homejam")
    version = manifest.get("version")
    if not isinstance(version, int) or version > VERSION:
        raise AppError(409, "exchange_too_new", "The file comes from a newer version of Homejam")

    found = Collection("homejam")
    songs: dict[object, Song] = {}
    for line in json_lines(archive.lines_of(_SONGS)):
        song = _read_song(archive, line)
        number = line.get("id")
        if isinstance(number, int) and ((song.title and song.artists) or song.is_link):
            songs[number] = found.add(song)

    def entries(value: object) -> list[Entry]:
        items = dicts(value)
        found.count(len(items) + 1)
        return [
            Entry(song, moment(item.get("added_at")))
            for item in items
            if (song := _song_of(songs, item)) is not None
        ]

    def page(name: str) -> Any:
        return read_json(archive.text_of(name)) if name in archive.members else None

    for item in dicts(page(_PLAYLISTS)):
        key = item.get("id")
        found.lists.append(
            SongList(
                name=list_name(item.get("name")),
                entries=entries(item.get("songs")),
                description=str(item.get("description") or "")[:MAX_DESCRIPTION],
                created_at=moment(item.get("created_at")),
                cover=_member(archive, item.get("cover"), "covers/"),
                key=key if isinstance(key, str) else None,
            )
        )
    found.likes = entries(page(_LIKES))
    favorites = page(_FAVORITES)
    if isinstance(favorites, dict):
        found.albums = _named(favorites.get("albums"), lambda item: (item.get("artist"), item.get("title")))
        found.artists = _named(favorites.get("artists"), lambda item: (item.get("name"), None))
        found.count(len(found.albums) + len(found.artists))
    for line in json_lines(archive.lines_of(_PLAYS)):
        played, played_at = _song_of(songs, line), moment(line.get("played_at"))
        if played is not None and played_at is not None:
            found.count()
            key = line.get("playlist")
            found.plays.append(
                Play(played, played_at, whole(line.get("played_ms")), key if isinstance(key, str) else None)
            )
    for line in json_lines(archive.lines_of(_HEARD)):
        title, artist = text(line.get("title")), text(line.get("artist"))
        months = checked_months(line.get("months"))
        if title and artist and months:
            found.count()
            video = line.get("youtube_id")
            is_video = isinstance(video, str) and YOUTUBE_ID.fullmatch(video)
            found.heard.append(
                Heard(title, artist, months, text(line.get("album")) or None, video if is_video else None)
            )
    settings = page(_SETTINGS)
    found.settings = settings if isinstance(settings, dict) else {}
    found.radio = dicts(page(_RADIO))
    return found


def _song_of(songs: dict[object, Song], item: dict[str, Any]) -> Song | None:
    number = item.get("song")
    return songs.get(number) if isinstance(number, int) else None


def _named(value: object, read: Callable[[dict[str, Any]], tuple[object, object]]) -> list[Named]:
    result = []
    for item in dicts(value):
        artist, album = read(item)
        name, title = text(artist), text(album)
        if name and (title or album is None):
            result.append(Named(name, title or None, moment(item.get("added_at"))))
    return result
