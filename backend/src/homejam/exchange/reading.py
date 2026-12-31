"""Finds out what a file is, by its content: names say little, and Google translates them."""

import io
import itertools
import re
import zipfile
from collections.abc import Iterator
from pathlib import Path, PurePosixPath
from typing import Any
from xml.etree import ElementTree

from homejam.errors import AppError
from homejam.exchange import dj, listens, playlist_files, services
from homejam.exchange.archive import (
    MANIFEST,
    MAX_TEXT,
    Archive,
    json_lines,
    open_archive,
    read_homejam,
    read_json,
    short_lines,
)
from homejam.exchange.model import Collection, Format, Song, invalid_file

_PLAYLIST_SUFFIXES = (
    ".m3u",
    ".m3u8",
    ".csv",
    ".tsv",
    ".txt",
    ".xspf",
    ".jspf",
    ".xml",
    ".json",
    ".jsonl",
    ".log",
)
_YT_FOLDER = "youtube"


def read_file(path: Path, name: str) -> Collection:
    """`name` is what the file is called where it comes from. Raises an `AppError` for everything else."""
    if zipfile.is_zipfile(path):
        with open_archive(path) as archive:
            found = _read_archive(archive)
    else:
        if path.stat().st_size > MAX_TEXT:
            raise invalid_file("The file is no archive and too large for a playlist")
        found = Collection("mixed")
        kind = _read_text(found, path.read_bytes(), PurePosixPath(name.replace("\\", "/")).name, {})
        if kind is None:
            raise AppError(400, "exchange_unknown_format", "No app that Homejam knows writes such a file")
        found.format = kind
    if found.is_empty:
        raise AppError(422, "exchange_empty", "There is no music in the file")
    return found


def _read_archive(archive: Archive) -> Collection:
    if MANIFEST in archive.members:
        return read_homejam(archive)
    found = Collection("mixed")
    kinds: set[Format] = set()
    # What Spotify calls its files says what they are. The rest of the archive may be something else.
    spotify = services.read_spotify(found, archive)
    if spotify:
        kinds.add("spotify")
    recordings: dict[str, Song] = {}
    # The likes of ListenBrainz only have ids that the listens explain.
    for name in sorted(archive.members, key=lambda name: (name.endswith("feedback.jsonl"), name)):
        file = PurePosixPath(name)
        if name in spotify:
            continue
        if file.suffix.lower() not in _PLAYLIST_SUFFIXES or file.name.startswith("."):
            continue
        try:
            kind = _read_text(found, archive.text_of(name), file.name, recordings)
        except AppError as exc:
            # One broken file in a large archive. Limits and damaged archives count for all of it.
            if exc.code != "exchange_unreadable" or len(archive.members) == 1:
                raise
            continue
        if kind is not None:
            kinds.add(kind)
    if not kinds:
        raise AppError(400, "exchange_unknown_format", "No app that Homejam knows writes such an archive")
    if len(kinds) == 1:
        found.format = kinds.pop()
    elif "takeout" in kinds and "spotify" not in kinds:
        found.format = "takeout"
    return found


def _read_text(found: Collection, data: bytes, file_name: str, recordings: dict[str, Song]) -> Format | None:
    """What the file was, None when it has nothing for a library."""
    name = PurePosixPath(file_name).stem
    suffix = PurePosixPath(file_name).suffix.lower()
    begin = data[:4096].lstrip(b"\xef\xbb\xbf \t\r\n")
    if listens.is_scrobbler_log(data):
        listens.read_scrobbler_log(found, data)
        return "lastfm"
    if suffix in (".m3u", ".m3u8") or begin.startswith(b"#EXTM3U"):
        playlist_files.read_m3u(found, data, name)
        return "m3u"
    if begin.startswith(b"<"):
        return _read_xml(found, data, name)
    if suffix == ".jsonl":
        lines = json_lines(short_lines(io.BytesIO(data)))
        if file_name == "feedback.jsonl":
            listens.read_feedback(found, lines, recordings)
            return "listenbrainz"
        listen = next((line for line in lines if listens.is_listen(line)), None)
        if listen is None:
            return None
        listens.read_listens(found, itertools.chain((listen,), lines), recordings)
        return "listenbrainz"
    if begin.startswith((b"{", b"[")) and suffix != ".csv":
        return _read_json(found, read_json(data), name, recordings)
    if b"\0" in begin and not data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return None
    return _read_table(found, data, name)


def _read_xml(found: Collection, data: bytes, name: str) -> Format | None:
    if b"<!DOCTYPE plist" in data[:1000] or b"<plist" in data[:1000]:
        dj.read_itunes(found, data)
        return "itunes"
    root: ElementTree.Element = playlist_files.parse_xml(data)
    if root.tag == "DJ_PLAYLISTS":
        dj.read_rekordbox(found, root)
        return "rekordbox"
    if re.fullmatch(r"(?:\{[^}]*\})?playlist", root.tag) and root.find("{*}trackList") is not None:
        playlist_files.read_xspf(found, root, name)
        return "xspf"
    return None


def _read_json(found: Collection, content: Any, name: str, recordings: dict[str, Song]) -> Format | None:
    if isinstance(content, dict) and isinstance(content.get("playlist"), dict):
        playlist_files.read_jspf(found, content["playlist"], name)
        return "jspf"
    if services.read_spotify_json(found, content):
        return "spotify"
    if services.read_watch_history(found, content):
        return "takeout"
    plays = listens.plays_of(content)
    if plays:
        listens.read_listens(found, plays, recordings)
        return "listenbrainz"
    return "lastfm" if listens.read_scrobble_json(found, content) else None


def _read_table(found: Collection, data: bytes, name: str) -> Format | None:
    rest = playlist_files.table(data)
    first = list(itertools.islice(rest, 200))
    if not first:
        return None
    rows: Iterator[list[str]] = itertools.chain(first, rest)
    columns = playlist_files.columns_of(first[0])
    if "title" in columns and "artist" in columns:
        if "uts" in (cell.strip().casefold() for cell in first[0]):
            listens.read_scrobble_rows(found, rows, columns, name)
            return "lastfm"
        next(rows)
        playlist_files.read_csv(found, rows, columns, name)
        return "csv"
    if services.is_takeout_rows(first):
        services.read_takeout_rows(found, rows, name)
        return "takeout"
    if listens.is_bare_scrobbles(first):
        listens.read_bare_scrobbles(found, rows)
        return "lastfm"
    return None
