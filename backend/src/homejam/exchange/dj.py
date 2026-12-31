"""Libraries of rekordbox and iTunes (or Music on a Mac): XML files that name songs by where they are."""

import plistlib
from collections.abc import Iterator, Sequence
from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote
from xml.etree import ElementTree
from xml.parsers.expat import ExpatError

from homejam.exchange.archive import MAX_VALUES, bounded, dicts
from homejam.exchange.model import (
    Collection,
    Entry,
    Song,
    SongList,
    invalid_file,
    list_name,
    moment,
    split_artists,
    text,
    whole,
    year_of,
)
from homejam.exchange.playlist_files import PathOf, add_list, path_of_location, song_of_path, xml_text
from homejam.uploads import DISC_OFFSET


def location(folder: str, path: str) -> str:
    """The address both programs want: `file://localhost/C:/Music/a%20b.m4a`."""
    base = folder.strip().replace("\\", "/").strip("/")
    return "file://localhost/" + quote(f"{base}/{path}" if base else path, safe="/:")


def _number(disc: object, track: object) -> int | None:
    number = whole(track)
    if number is None or number >= DISC_OFFSET:
        return None
    return (min(whole(disc) or 1, 100) - 1) * DISC_OFFSET + number


def _named(song: Song, place: str) -> Song | None:
    """Without title and artist the name of the file has to do."""
    if song.title and song.artists:
        return song
    found = song_of_path(path_of_location(place)) if place else None
    if found is not None:
        found.duration_ms, found.added_at, found.collected = song.duration_ms, song.added_at, True
    return found


# --- rekordbox --------------------------------------------------------------------------------------------


def read_rekordbox(found: Collection, root: ElementTree.Element) -> None:
    by_id: dict[str, Song] = {}
    by_place: dict[str, Song] = {}
    for track in root.iterfind("COLLECTION/TRACK"):
        place = track.get("Location", "")
        seconds = whole(track.get("TotalTime"))
        song = _named(
            Song(
                title=text(track.get("Name")),
                artists=split_artists(track.get("Artist", "")),
                album=text(track.get("Album")) or None,
                track_number=_number(track.get("DiscNumber"), track.get("TrackNumber")),
                year=year_of(track.get("Year")),
                duration_ms=seconds * 1000 if seconds else None,
                added_at=moment(track.get("DateAdded")),
                collected=True,
            ),
            place,
        )
        if song is not None:
            song = found.add(song)
            by_id[track.get("TrackID", "")] = by_place[place] = song

    def walk(node: ElementTree.Element, folders: tuple[str, ...], depth: int) -> None:
        for child in node.iterfind("NODE"):
            name = child.get("Name", "")
            if child.get("Type") == "1":
                songs = by_place if child.get("KeyType") == "1" else by_id
                keys = [track.get("Key", "") for track in child.iterfind("TRACK")]
                entries = [Entry(songs[key]) for key in dict.fromkeys(keys) if key in songs]
                add_list(found, " / ".join((*folders, name)), entries)
            elif depth < 50:
                walk(child, (*folders, name), depth + 1)

    for tree in root.iterfind("PLAYLISTS/NODE"):
        walk(tree, (), 0)


def write_rekordbox(
    songs: Sequence[Song], lists: Sequence[SongList], path_of: PathOf, folder: str
) -> Iterator[bytes]:
    ids = {song: str(number) for number, song in enumerate(songs, 1)}
    root = ElementTree.Element("DJ_PLAYLISTS", Version="1.0.0")
    ElementTree.SubElement(root, "PRODUCT", Name="Homejam", Version="1.0.0", Company="")
    collection = ElementTree.SubElement(root, "COLLECTION", Entries=str(len(ids)))
    for song, number in ids.items():
        disc, track = divmod(song.track_number or 0, DISC_OFFSET)
        path = path_of(song)
        values = {
            "TrackID": number,
            "Name": song.title,
            "Artist": "; ".join(song.artists),
            "Album": song.album or "",
            "Kind": "FLAC File" if path.endswith(".flac") else "M4A File",
            "TotalTime": str(round((song.duration_ms or 0) / 1000)),
            "DiscNumber": str(disc + 1 if track else 0),
            "TrackNumber": str(track),
            "Year": str(song.year or 0),
            "DateAdded": song.added_at.date().isoformat() if song.added_at else "",
            "Location": location(folder, path),
        }
        ElementTree.SubElement(collection, "TRACK", {name: xml_text(value) for name, value in values.items()})
    playlists = ElementTree.SubElement(root, "PLAYLISTS")
    tree = ElementTree.SubElement(playlists, "NODE", Type="0", Name="ROOT", Count=str(len(lists)))
    for item in lists:
        node = ElementTree.SubElement(
            tree, "NODE", Name=xml_text(item.name), Type="1", KeyType="0", Entries=str(len(item.entries))
        )
        for entry in item.entries:
            ElementTree.SubElement(node, "TRACK", Key=ids[entry.song])
    ElementTree.indent(root)
    yield ElementTree.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n"


# --- iTunes -----------------------------------------------------------------------------------------------


def read_itunes(found: Collection, data: bytes) -> None:
    # Four for each field, and every song has about thirty of them.
    bounded(data, (b"<",), 2 * MAX_VALUES)
    try:
        library = plistlib.loads(data, fmt=plistlib.FMT_XML)
    except (plistlib.InvalidFileException, ExpatError, ValueError, TypeError, OverflowError) as exc:
        raise invalid_file("The library of iTunes is damaged") from exc
    tracks = library.get("Tracks") if isinstance(library, dict) else None
    if not isinstance(tracks, dict):
        raise invalid_file("The file is no library of iTunes")
    songs: dict[object, Song] = {}
    for track in tracks.values():
        if not isinstance(track, dict) or track.get("Podcast") or track.get("Has Video"):
            continue
        artist, album_artist = str(track.get("Artist") or ""), text(track.get("Album Artist"))
        place = track.get("Location")
        song = _named(
            Song(
                title=text(track.get("Name")),
                artists=split_artists(artist),
                album=text(track.get("Album")) or None,
                album_artist=album_artist if album_artist and album_artist != text(artist) else None,
                track_number=_number(track.get("Disc Number"), track.get("Track Number")),
                year=year_of(track.get("Year")),
                duration_ms=whole(track.get("Total Time")),
                added_at=moment(track.get("Date Added")),
                collected=True,
            ),
            place if isinstance(place, str) else "",
        )
        if song is None:
            continue
        song = songs[track.get("Track ID")] = found.add(song)
        if track.get("Loved") is True or track.get("Favorited") is True:
            found.likes.append(Entry(song, song.added_at))
    playlists = library.get("Playlists")
    for item in dicts(playlists):
        # The whole library, the folders and what iTunes makes by itself.
        if item.get("Master") or item.get("Folder") or "Distinguished Kind" in item:
            continue
        keys = dict.fromkeys(entry.get("Track ID") for entry in dicts(item.get("Playlist Items")))
        entries = [Entry(songs[key]) for key in keys if key in songs]
        if entries:
            found.lists.append(SongList(list_name(item.get("Name")), entries))


def write_itunes(
    songs: Sequence[Song], lists: Sequence[SongList], path_of: PathOf, folder: str
) -> Iterator[bytes]:
    ids = {song: 1000 + number for number, song in enumerate(songs)}
    tracks: dict[str, dict[str, Any]] = {}
    for song, number in ids.items():
        disc, track = divmod(song.track_number or 0, DISC_OFFSET)
        path = path_of(song)
        values: dict[str, Any] = {
            "Track ID": number,
            "Name": song.title,
            "Artist": "; ".join(song.artists),
            "Album Artist": song.album_artist,
            "Album": song.album,
            "Kind": "FLAC audio file" if path.endswith(".flac") else "AAC audio file",
            "Total Time": song.duration_ms,
            "Disc Number": disc + 1 if track else None,
            "Track Number": track or None,
            "Year": song.year,
            "Date Added": song.added_at.replace(microsecond=0) if song.added_at else None,
            "Track Type": "File",
            "Location": location(folder, path),
        }
        tracks[str(number)] = {name: _plain(value) for name, value in values.items() if value is not None}
    playlists = [
        {
            "Name": xml_text(item.name),
            "Playlist ID": 1_000_000 + place,
            "Playlist Persistent ID": f"{place + 1:016X}",
            "All Items": True,
            "Playlist Items": [{"Track ID": ids[entry.song]} for entry in item.entries],
        }
        for place, item in enumerate(lists)
    ]
    library = {
        "Major Version": 1,
        "Minor Version": 1,
        "Date": datetime.now(UTC).replace(tzinfo=None, microsecond=0),
        "Application Version": "12.0",
        "Tracks": tracks,
        "Playlists": playlists,
    }
    yield plistlib.dumps(library, fmt=plistlib.FMT_XML, sort_keys=False)


def _plain(value: Any) -> Any:
    return xml_text(value) if isinstance(value, str) else value
