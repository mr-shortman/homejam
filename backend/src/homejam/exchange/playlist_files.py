"""Playlists as single files: M3U, CSV, XSPF and JSPF."""

import csv
import io
import itertools
import json
import re
from collections.abc import Callable, Iterable, Iterator, Sequence
from pathlib import PurePosixPath
from typing import Any
from urllib.parse import quote, unquote, urlsplit
from xml.etree import ElementTree

from homejam.exchange.archive import MAX_VALUES, bounded, dicts
from homejam.exchange.model import (
    MAX_DESCRIPTION,
    SPOTIFY_ID,
    YOUTUBE_ID,
    Collection,
    Entry,
    Named,
    Song,
    SongList,
    clean_isrc,
    clean_recording,
    invalid_file,
    links_of,
    list_name,
    moment,
    names,
    plain_cell,
    safe_cell,
    set_links,
    split_artists,
    text,
    whole,
    year_of,
)
from homejam.uploads import UNKNOWN_ARTIST, read_metadata, read_path

# Where the file of a song is, as the list should name it.
PathOf = Callable[[Song], str]

# What other apps call the liked songs.
LIKED_NAMES = frozenset(
    ("liked songs", "liked", "likes", "lieblingssongs", "gelikte songs", "favorites", "favourites", "loved")
)


def is_liked(name: str) -> bool:
    return " ".join(re.split(r"[\s_-]+", name.casefold())).strip() in LIKED_NAMES


def _encoding(data: bytes) -> str:
    """UTF-8, or what Windows wrote before."""
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return "utf-16"
    try:
        data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return "cp1252"
    return "utf-8-sig"


def decode(data: bytes) -> str:
    return data.decode(_encoding(data), "replace")


def add_list(found: Collection, name: str, entries: list[Entry]) -> None:
    if not entries:
        return
    if is_liked(name):
        found.likes += entries
    else:
        found.lists.append(SongList(list_name(name), entries))


def song_of_path(path: str) -> Song | None:
    """What the name of a file says, and its folders when they look like `Artist/Album/01 - Title`."""
    place = PurePosixPath(re.sub(r"^[A-Za-z]:", "", path.replace("\\", "/")))
    if not place.stem or place.stem == "..":
        return None
    named = read_metadata({}, place.name)
    if named.artist == UNKNOWN_ARTIST:
        named = read_metadata({}, place.name, read_path(place.relative_to(place.anchor)))
    if named.artist == UNKNOWN_ARTIST:
        return None
    return Song(named.title, (named.artist,), named.album, track_number=named.track_number, year=named.year)


def path_of_location(location: str) -> str:
    """`file://localhost/C:/Music/a%20b.mp3` and a plain path."""
    if location.lower().startswith("file:"):
        return unquote(urlsplit(location).path)
    return location


# --- M3U --------------------------------------------------------------------------------------------------


def read_m3u(found: Collection, data: bytes, name: str) -> None:
    entries: list[Entry] = []
    length: int | None = None
    label = album = ""
    for raw in decode(data).splitlines():
        line = raw.strip()
        if line.startswith("#"):
            tag, _, value = line.partition(":")
            if tag == "#PLAYLIST" and value.strip():
                name = value
            elif tag == "#EXTALB":
                album = value
            elif tag == "#EXTINF":
                # `123,Artist - Title`, sometimes with `key="value"` before the comma.
                info = re.match(r'\s*(-?\d+(?:\.\d+)?)?((?:\s+[\w-]+="[^"]*")*)\s*,?(.*)', value)
                length, label = (whole(info[1]), info[3]) if info else (None, value)
            continue
        if not line:
            continue
        artist, separator, title = label.partition(" - ")
        song: Song | None
        if separator and text(artist) and text(title):
            song = Song(text(title), split_artists(artist))
        else:
            song = (
                Song(text(label)) if line.lower().startswith("http") else song_of_path(path_of_location(line))
            )
        if song is not None:
            song.album = text(album) or song.album
            song.duration_ms = length * 1000 if length else None
            set_links(song, [line])
            if (song.title and song.artists) or song.is_link:
                entries.append(Entry(found.add(song)))
        length, label, album = None, "", ""
    add_list(found, name, entries)


def _artists(song: Song) -> str:
    return "; ".join(song.artists)


def write_m3u(item: SongList, path_of: PathOf) -> Iterator[bytes]:
    yield f"#EXTM3U\n#PLAYLIST:{item.name}\n".encode()
    for entry in item.entries:
        song = entry.song
        lines = [f"#EXTINF:{round((song.duration_ms or -1000) / 1000)},{_artists(song)} - {song.title}"]
        if song.album is not None:
            lines.append(f"#EXTALB:{song.album}")
        yield "\n".join([*lines, path_of(song), ""]).encode()


# --- CSV --------------------------------------------------------------------------------------------------

# Header names in order of priority, from Exportify, TuneMyMusic, Soundiiz, Last.fm exports and our own files.
_COLUMNS: dict[str, tuple[str, ...]] = {
    "title": ("track name", "title", "track", "song title", "song", "name", "titel"),
    "artist": ("artist name(s)", "artist name", "artists", "artist", "interpret"),
    "album": ("album name", "album", "album title", "release"),
    "duration_ms": ("duration (ms)", "track duration (ms)", "duration_ms"),
    "duration": ("duration", "length", "time"),
    "year": ("release date", "album release date", "year"),
    "added_at": ("added at", "date added", "added date", "addeddate"),
    "isrc": ("isrc",),
    "youtube": ("youtube id", "youtube - id", "youtube music - id", "video id", "youtubemusic - id"),
    "spotify": ("track uri", "spotify - id", "spotify id", "spotify uri", "uri", "track id", "trackid"),
    "url": ("url", "link", "track url"),
    "recording": ("track_mbid", "recording mbid", "mbid"),
    "list": ("playlist name", "playlist"),
    "type": ("type",),
}


def table(data: bytes) -> Iterator[list[str]]:
    """The rows of a CSV file with whatever separator it has."""
    # Line by line, because a text takes up to four times as much memory as the file.
    text_file = io.TextIOWrapper(io.BytesIO(data), _encoding(data), "replace", newline="")
    lines = (line.replace("\0", "") for line in text_file)
    head = next((line for line in lines if line.strip()), "")
    separator = max(",;\t", key=head.count)
    csv.field_size_limit(1024**2)
    try:
        yield from (
            row for row in csv.reader(itertools.chain((head,), lines), delimiter=separator) if any(row)
        )
    except csv.Error as exc:
        raise invalid_file("The CSV file cannot be read") from exc


def columns_of(header: Sequence[str]) -> dict[str, int]:
    places = {name.strip().casefold(): place for place, name in reversed(list(enumerate(header)))}
    return {
        field: places[name]
        for field, aliases in _COLUMNS.items()
        if (name := next((alias for alias in aliases if alias in places), None)) is not None
    }


def _seconds(value: str) -> int | None:
    """`215`, `3:35` or `1:02:03`."""
    parts = value.strip().split(":")
    if not all(part.isdecimal() for part in parts) or len(parts) > 3:
        return None
    total = 0
    for part in parts:
        total = total * 60 + int(part)
    # Some write milliseconds without saying so.
    return total // 1000 if len(parts) == 1 and total > 20_000 else total


def song_of_row(row: Sequence[str], columns: dict[str, int]) -> Song:
    def cell(name: str) -> str:
        place = columns.get(name)
        return plain_cell(row[place].strip()) if place is not None and place < len(row) else ""

    artist = cell("artist")
    seconds = _seconds(cell("duration"))
    song = Song(
        title=text(cell("title")),
        # Exportify wrote commas between the artists until it changed to semicolons.
        artists=split_artists(artist) if ";" in artist or not cell("spotify") else names(artist.split(",")),
        album=text(cell("album")) or None,
        year=year_of(cell("year")),
        duration_ms=whole(cell("duration_ms")) or (seconds * 1000 if seconds else None),
        isrc=clean_isrc(cell("isrc")),
        recording_id=clean_recording(cell("recording")),
        added_at=moment(cell("added_at")),
    )
    if YOUTUBE_ID.fullmatch(cell("youtube")):
        song.youtube_id = cell("youtube")
    if SPOTIFY_ID.fullmatch(cell("spotify")):
        song.spotify_id = cell("spotify")
    set_links(song, [cell("spotify"), cell("url")])
    return song


def read_csv(found: Collection, rows: Iterable[list[str]], columns: dict[str, int], name: str) -> None:
    """One playlist, or several with their names in a column (TuneMyMusic)."""
    lists: dict[str, list[Entry]] = {}

    def cell(row: list[str], column: str) -> str:
        place = columns.get(column)
        return text(plain_cell(row[place])) if place is not None and place < len(row) else ""

    for row in rows:
        song = song_of_row(row, columns)
        kind = cell(row, "type").casefold()
        if not song.title and song.artists and not song.is_link:
            found.count()
            if kind == "album" and song.album:
                found.albums.append(Named(song.artists[0], song.album))
            elif kind == "artist":
                found.artists.append(Named(song.artists[0]))
            continue
        if not (song.title and song.artists) and not song.is_link:
            continue
        liked = kind in ("favorite", "favourite", "favorites", "liked")
        target = cell(row, "list") or ("liked songs" if liked else name)
        lists.setdefault(target, []).append(Entry(found.add(song), song.added_at))
    for title, entries in lists.items():
        add_list(found, title, entries)


_HEADER = (
    "Track Name",
    "Artist Name(s)",
    "Album Name",
    "Release Date",
    "Duration (ms)",
    "Added At",
    "ISRC",
    "YouTube ID",
    "URL",
)


def write_csv(item: SongList, _path_of: PathOf) -> Iterator[bytes]:
    def line(values: Sequence[object]) -> bytes:
        file = io.StringIO()
        cells = ["" if value is None else safe_cell(value) for value in values]
        csv.writer(file, lineterminator="\n").writerow(cells)
        return file.getvalue().encode()

    yield line(_HEADER)
    for entry in item.entries:
        song = entry.song
        added = entry.added_at.isoformat(timespec="seconds") + "Z" if entry.added_at else None
        yield line(
            [
                song.title,
                _artists(song),
                song.album,
                song.year,
                song.duration_ms,
                added,
                song.isrc,
                song.youtube_id if song.cut is None else None,
                next(iter(links_of(song)), None),
            ]
        )


# --- XSPF -------------------------------------------------------------------------------------------------

_XSPF = "http://xspf.org/ns/0/"


def parse_xml(data: bytes) -> ElementTree.Element:
    # An element needs much more memory than an attribute. A song of rekordbox has about ten, with its cues.
    bounded(data, (b"<",), MAX_VALUES // 5)
    bounded(data, (b"<", b"="), MAX_VALUES)
    try:
        return ElementTree.fromstring(data)
    except (ElementTree.ParseError, ValueError, LookupError) as exc:
        raise invalid_file("The XML file is damaged") from exc


def read_xspf(found: Collection, root: ElementTree.Element, name: str) -> None:
    def value(parent: ElementTree.Element, tag: str) -> str:
        return parent.findtext(f"{{*}}{tag}") or ""

    entries: list[Entry] = []
    for track in root.iterfind("{*}trackList/{*}track"):
        links = [
            (item.text or "").strip()
            for tag in ("identifier", "location", "info")
            for item in track.iterfind(f"{{*}}{tag}")
        ]
        song = Song(
            title=text(value(track, "title")),
            artists=split_artists(value(track, "creator")),
            album=text(value(track, "album")) or None,
            duration_ms=whole(value(track, "duration")),
        )
        if not (song.title and song.artists):
            file = next((link for link in links if link and not link.lower().startswith("http")), None)
            path = file if file is None or file.lower().startswith("file:") else unquote(file)
            song = (song_of_path(path_of_location(path)) if path else None) or song
        set_links(song, links)
        if (song.title and song.artists) or song.is_link:
            entries.append(Entry(found.add(song)))
    before = len(found.lists)
    add_list(found, value(root, "title") or name, entries)
    for item in found.lists[before:]:
        item.description = value(root, "annotation").strip()[:MAX_DESCRIPTION]


def xml_text(value: str) -> str:
    """XML has no way to write most control characters."""
    return re.sub(r"[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]", "", value)


def write_xspf(item: SongList, path_of: PathOf) -> Iterator[bytes]:
    ElementTree.register_namespace("", _XSPF)
    root = ElementTree.Element(f"{{{_XSPF}}}playlist", version="1")

    def add(parent: ElementTree.Element, tag: str, value: object) -> None:
        if value not in (None, ""):
            ElementTree.SubElement(parent, f"{{{_XSPF}}}{tag}").text = xml_text(str(value))

    add(root, "title", item.name)
    add(root, "annotation", item.description)
    tracks = ElementTree.SubElement(root, f"{{{_XSPF}}}trackList")
    for entry in item.entries:
        song, track = entry.song, ElementTree.SubElement(tracks, f"{{{_XSPF}}}track")
        add(track, "location", quote(path_of(song)))
        for link in links_of(song):
            add(track, "identifier", link)
        add(track, "title", song.title)
        add(track, "creator", _artists(song))
        add(track, "album", song.album)
        add(track, "duration", song.duration_ms)
    ElementTree.indent(root)
    yield ElementTree.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n"


# --- JSPF -------------------------------------------------------------------------------------------------


def _strings(value: object) -> list[object]:
    return value if isinstance(value, list) else [value]


def read_jspf(found: Collection, playlist: dict[str, Any], name: str) -> None:
    entries: list[Entry] = []
    for track in dicts(playlist.get("track")):
        song = Song(
            title=text(track.get("title")),
            artists=split_artists(str(track.get("creator") or "")),
            album=text(track.get("album")) or None,
            duration_ms=whole(track.get("duration")),
        )
        set_links(song, [*_strings(track.get("identifier")), *_strings(track.get("location"))])
        extension = track.get("extension")
        added = None
        for value in extension.values() if isinstance(extension, dict) else ():
            if isinstance(value, dict):
                added = added or moment(value.get("added_at"))
        if (song.title and song.artists) or song.is_link:
            entries.append(Entry(found.add(song), added))
    before = len(found.lists)
    add_list(found, text(playlist.get("title")) or name, entries)
    for item in found.lists[before:]:
        item.description = str(playlist.get("annotation") or "")[:MAX_DESCRIPTION]


def write_jspf(item: SongList, _path_of: PathOf) -> Iterator[bytes]:
    """As ListenBrainz writes and reads it: `identifier` names the recording on MusicBrainz."""
    tracks = []
    for entry in item.entries:
        song = entry.song
        links = links_of(song)
        track: dict[str, Any] = {"title": song.title, "creator": _artists(song)}
        if song.album is not None:
            track["album"] = song.album
        if song.duration_ms is not None:
            track["duration"] = song.duration_ms
        track["identifier"] = [link for link in links if "musicbrainz.org" in link]
        track["location"] = [link for link in links if "musicbrainz.org" not in link]
        if entry.added_at is not None:
            added = entry.added_at.isoformat(timespec="seconds") + "Z"
            track["extension"] = {"https://musicbrainz.org/doc/jspf#track": {"added_at": added}}
        tracks.append({name: value for name, value in track.items() if value != []})
    playlist: dict[str, Any] = {"title": item.name}
    if item.description:
        playlist["annotation"] = item.description
    if item.created_at is not None:
        playlist["date"] = item.created_at.isoformat(timespec="seconds") + "Z"
    yield (
        json.dumps({"playlist": {**playlist, "track": tracks}}, ensure_ascii=False, indent=1).encode() + b"\n"
    )
