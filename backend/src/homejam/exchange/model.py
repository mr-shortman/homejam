"""What all formats have in common. Nothing in here comes from the database."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

from homejam.errors import AppError
from homejam.fuzzy import normalize_name
from homejam.heard import Heard
from homejam.soundcloud import parse_soundcloud_url
from homejam.uploads import recording_tags
from homejam.youtube_url import UrlError, parse_youtube_url

# As the API checks them: longer ones come from broken files.
MAX_NAME = 200
MAX_LIST_NAME = 100
MAX_DESCRIPTION = 1000
_MAX_ARTISTS = 50
# What a file may bring, so that a small one cannot fill the memory of a small server: about 200 MB.
MAX_SONGS = 200_000
MAX_RECORDS = 1_000_000

Format = Literal[
    "homejam",
    "m3u",
    "csv",
    "xspf",
    "jspf",
    "rekordbox",
    "itunes",
    "spotify",
    "takeout",
    "listenbrainz",
    "lastfm",
    "mixed",
]

YOUTUBE_ID = re.compile(r"[A-Za-z0-9_-]{11}")
SPOTIFY_ID = re.compile(r"[A-Za-z0-9]{22}")
_SPOTIFY_TRACK = re.compile(
    r"(?:spotify:track:|https?://open\.spotify\.com/(?:intl-\w+/)?track/)([A-Za-z0-9]{22})"
)
_RECORDING = re.compile(r"https?://musicbrainz\.org/recording/([0-9a-f-]{36})", re.IGNORECASE)


def invalid_file(message: str = "The file cannot be read") -> AppError:
    return AppError(400, "exchange_unreadable", message)


@dataclass(eq=False)
class Song:
    """A song as a file names it. It has a title, or at least the id of a video."""

    title: str
    artists: tuple[str, ...] = ()
    album: str | None = None
    # Only when it is not the first artist.
    album_artist: str | None = None
    # Disc and number together, as in `Track.track_number`.
    track_number: int | None = None
    year: int | None = None
    duration_ms: int | None = None
    isrc: str | None = None
    recording_id: str | None = None
    spotify_id: str | None = None
    # The whole audio on YouTube; with `cut` only a part of it is the song.
    youtube_id: str | None = None
    cut: tuple[int, int | None] | None = None
    soundcloud_url: str | None = None
    source_title: str | None = None
    source_channel: str | None = None
    added_at: datetime | None = None
    # Names of files in the archive.
    audio: str | None = None
    cover: str | None = None
    # Part of a collection of music. False: only a list or a play mentions it.
    collected: bool = False

    @property
    def is_link(self) -> bool:
        return self.youtube_id is not None or self.soundcloud_url is not None


@dataclass(eq=False)
class Entry:
    song: Song
    added_at: datetime | None = None


@dataclass(eq=False)
class SongList:
    name: str
    entries: list[Entry] = field(default_factory=list)
    description: str = ""
    created_at: datetime | None = None
    cover: str | None = None
    # As the plays of the same file name it.
    key: str | None = None


@dataclass(eq=False)
class Play:
    song: Song
    played_at: datetime
    played_ms: int | None = None
    list_key: str | None = None


@dataclass(eq=False)
class Named:
    """An album or an artist with a heart."""

    artist: str
    album: str | None = None
    added_at: datetime | None = None


@dataclass(eq=False)
class Collection:
    format: Format
    songs: list[Song] = field(default_factory=list)
    lists: list[SongList] = field(default_factory=list)
    likes: list[Entry] = field(default_factory=list)
    plays: list[Play] = field(default_factory=list)
    albums: list[Named] = field(default_factory=list)
    artists: list[Named] = field(default_factory=list)
    settings: dict[str, Any] = field(default_factory=dict)
    radio: list[dict[str, Any]] = field(default_factory=list)
    # What was heard in other apps before, by months.
    heard: list[Heard] = field(default_factory=list)
    _known: dict[object, Song] = field(default_factory=dict, repr=False)
    _records: int = field(default=0, repr=False)

    def count(self, records: int = 1) -> None:
        """Songs, their places in lists and plays, before they are kept."""
        self._records += records
        if self._records > MAX_RECORDS or len(self.songs) > MAX_SONGS:
            raise AppError(413, "too_large", "There is too much in the file")

    def add(self, song: Song) -> Song:
        """The same song in several lists is one: it is searched and loaded only once."""
        self.count()
        for key in _keys(song):
            known = self._known.get(key)
            if known is not None:
                known.collected = known.collected or song.collected
                _complete(known, song)
                break
        else:
            known = song
            self.songs.append(song)
        for key in (*_keys(known), _name_key(known)):
            self._known.setdefault(key, known)
        return known

    def fingerprint(self) -> str:
        """The same for the same content, whatever the file is called and how it was packed."""
        digest = hashlib.sha256()
        places = {song: place for place, song in enumerate(self.songs)}
        for song in self.songs:
            source = (song.youtube_id, song.soundcloud_url, song.spotify_id, song.cut)
            recording = (song.isrc, song.recording_id, song.duration_ms)
            digest.update(repr((song.title, song.artists, song.album, recording, source)).encode())
        for item in self.lists:
            digest.update(repr((item.name, [places[entry.song] for entry in item.entries])).encode())
        digest.update(repr([places[entry.song] for entry in self.likes]).encode())
        for play in self.plays:
            digest.update(repr((places[play.song], play.played_at)).encode())
        return digest.hexdigest()

    @property
    def is_empty(self) -> bool:
        named = self.songs or self.lists or self.albums or self.artists
        return not (named or self.settings or self.radio or self.heard)


def _keys(song: Song) -> list[object]:
    """What a file says about the source counts more than names: a list may have two versions of a song."""
    sources: list[object] = []
    if song.youtube_id is not None:
        sources.append(("youtube", song.youtube_id, song.cut))
    if song.soundcloud_url is not None:
        sources.append(("soundcloud", song.soundcloud_url, song.cut))
    if song.spotify_id is not None:
        sources.append(("spotify", song.spotify_id))
    if song.audio is not None:
        sources.append(("audio", song.audio))
    if sources:
        return sources
    if song.album is None and song.duration_ms is None:
        return [_name_key(song)]
    length = song.duration_ms // 5000 if song.duration_ms else None
    return [(*_name_key(song), normalize_name(song.album or ""), length)]


def _name_key(song: Song) -> tuple[object, ...]:
    """All that a play in the short history of Spotify has: it means the song elsewhere in the same file."""
    artist = song.artists[0] if song.artists else ""
    return ("name", normalize_name(song.title) or song.title, normalize_name(artist) or artist)


def _complete(song: Song, other: Song) -> None:
    for name in ("album", "year", "duration_ms", "isrc", "recording_id", "added_at"):
        if getattr(song, name) is None:
            setattr(song, name, getattr(other, name))
    if not song.title:
        song.title, song.artists = other.title, other.artists


# --- cleaning what files say ------------------------------------------------------------------------------


def text(value: object, limit: int = MAX_NAME) -> str:
    """One line without control characters."""
    if isinstance(value, bool) or not isinstance(value, str | int | float):
        return ""
    line = "".join(char if char.isprintable() else " " for char in str(value))
    return " ".join(line.split())[:limit].strip()


def names(values: Iterable[object]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(name for value in values if (name := text(value))))[:_MAX_ARTISTS]


def split_artists(value: str) -> tuple[str, ...]:
    """Only at `;`: "Tyler, The Creator" is one artist, and the search finds "A, B" as well."""
    return names(value.split(";"))


def whole(value: object) -> int | None:
    """A positive number, also as text."""
    if isinstance(value, bool) or not isinstance(value, str | int | float):
        return None
    try:
        number = int(float(value))
    except (ValueError, OverflowError):
        return None
    return number if 0 < number < 2**53 else None


def year_of(value: object) -> int | None:
    match = re.match(r"\s*(\d{4})", str(value)) if isinstance(value, str | int) else None
    return int(match[1]) if match and 1900 <= int(match[1]) <= 2100 else None


_OTHER_DATES = ("%Y-%m-%d %H:%M:%S UTC", "%d %b %Y, %H:%M", "%d %b %Y %H:%M", "%d %b %Y %H:%M:%S")


def moment(value: object) -> datetime | None:
    """Naive UTC, like everything in the database. Numbers are seconds since 1970."""
    try:
        if isinstance(value, datetime):
            found = value
        elif isinstance(value, bool):
            return None
        elif isinstance(value, int | float):
            found = datetime.fromtimestamp(value, UTC)
        elif isinstance(value, str) and value.strip():
            line = value.strip()
            if re.fullmatch(r"\d{9,11}", line):
                found = datetime.fromtimestamp(int(line), UTC)
            else:
                found = _parsed(line)
        else:
            return None
        if found.tzinfo is not None:
            found = found.astimezone(UTC).replace(tzinfo=None)
    except (ValueError, OverflowError, OSError):
        return None
    # Players without a clock count from 1970.
    return found if found.year >= 1990 else None


def _parsed(line: str) -> datetime:
    try:
        return datetime.fromisoformat(line)
    except ValueError:
        for pattern in _OTHER_DATES:
            try:
                return datetime.strptime(line, pattern)
            except ValueError:
                continue
        raise


def set_links(song: Song, links: Iterable[object]) -> None:
    """The ids in addresses of YouTube, SoundCloud, Spotify and MusicBrainz; everything else is ignored."""
    for link in links:
        if not isinstance(link, str):
            continue
        link = link.strip()
        if match := _SPOTIFY_TRACK.match(link):
            song.spotify_id = song.spotify_id or match[1]
        elif match := _RECORDING.match(link):
            song.recording_id = song.recording_id or recording_tags({"musicbrainzrecordingid": match[1]})[0]
        elif link.lower().startswith(("http://", "https://")):
            try:
                song.youtube_id = song.youtube_id or parse_youtube_url(link).video_id
            except UrlError:
                try:
                    song.soundcloud_url = song.soundcloud_url or parse_soundcloud_url(link).url
                except UrlError:
                    continue


def clean_isrc(value: object) -> str | None:
    return recording_tags({"isrc": value})[1] if isinstance(value, str) else None


def clean_recording(value: object) -> str | None:
    return recording_tags({"musicbrainzrecordingid": value})[0] if isinstance(value, str) else None


def links_of(song: Song) -> Sequence[str]:
    """The other way round, for formats with addresses."""
    links = []
    if song.youtube_id is not None:
        links.append(f"https://www.youtube.com/watch?v={song.youtube_id}")
    if song.soundcloud_url is not None:
        links.append(song.soundcloud_url)
    if song.recording_id is not None:
        links.append(f"https://musicbrainz.org/recording/{song.recording_id}")
    return links


# What a spreadsheet would run as a formula, also "+A1". "+44" and "- Intro" are only names.
_FORMULA = re.compile(r"'*(?:[=@\t\r]|[+-](?![\w\s]*\Z)|[+-]\s*[A-Za-z]{1,3}\d+\s*\Z)")


def safe_cell(value: object) -> object:
    """For tables: titles come from strangers. `plain_cell` takes the sign away again."""
    return f"'{value}" if isinstance(value, str) and _FORMULA.match(value) else value


def plain_cell(value: str) -> str:
    return value[1:] if value.startswith("'") and _FORMULA.match(value, 1) else value


def list_name(value: object, otherwise: str = "Playlist") -> str:
    return text(value, MAX_LIST_NAME) or otherwise
