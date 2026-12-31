"""What Spotify and Google give people who ask for their data. Both are archives with many files."""

import re
from collections.abc import Iterable
from pathlib import PurePosixPath
from typing import Any

from homejam.exchange.archive import Archive, dicts, read_json
from homejam.exchange.model import (
    YOUTUBE_ID,
    Collection,
    Entry,
    Named,
    Play,
    Song,
    moment,
    names,
    set_links,
    text,
    whole,
)
from homejam.exchange.playlist_files import add_list

# Spotify also lists what somebody skipped.
MIN_PLAY_MS = 30_000

# --- Spotify ----------------------------------------------------------------------------------------------


def _spotify_song(title: object, artist: object, album: object, uri: object) -> Song | None:
    name, by = text(title), text(artist)
    if not name or not by:
        return None
    song = Song(name, (by,), text(album) or None)
    set_links(song, [uri])
    return song


def read_spotify_library(found: Collection, library: dict[str, Any]) -> None:
    for item in dicts(library.get("tracks")):
        song = _spotify_song(item.get("track"), item.get("artist"), item.get("album"), item.get("uri"))
        if song is not None:
            found.likes.append(Entry(found.add(song), moment(item.get("addedDate"))))
    for item in dicts(library.get("albums")):
        artist, album = text(item.get("artist")), text(item.get("album"))
        if artist and album:
            found.count()
            found.albums.append(Named(artist, album))
    for item in dicts(library.get("artists")):
        if name := text(item.get("name")):
            found.count()
            found.artists.append(Named(name))


def read_spotify_playlists(found: Collection, playlists: object) -> None:
    for playlist in dicts(playlists):
        entries = []
        for item in dicts(playlist.get("items")):
            track = item.get("track")
            if not isinstance(track, dict):
                continue
            song = _spotify_song(
                track.get("trackName"), track.get("artistName"), track.get("albumName"), track.get("trackUri")
            )
            if song is not None:
                entries.append(Entry(found.add(song), moment(item.get("addedDate"))))
        before = len(found.lists)
        add_list(found, text(playlist.get("name")), entries)
        for made in found.lists[before:]:
            made.description = text(playlist.get("description"), 1000)


def read_spotify_plays(found: Collection, plays: object) -> None:
    """The history of a year (`endTime`), or the long one that has to be asked for on its own (`ts`). Both
    say when a play ended."""
    for item in dicts(plays):
        if "ts" in item:
            song = _spotify_song(
                item.get("master_metadata_track_name"),
                item.get("master_metadata_album_artist_name"),
                item.get("master_metadata_album_album_name"),
                item.get("spotify_track_uri"),
            )
            played, played_at = whole(item.get("ms_played")), moment(item.get("ts"))
        else:
            song = _spotify_song(item.get("trackName"), item.get("artistName"), None, None)
            played, played_at = whole(item.get("msPlayed")), moment(item.get("endTime"))
        if song is not None and played_at is not None and played is not None and played >= MIN_PLAY_MS:
            found.plays.append(Play(found.add(song), played_at, played))


def read_spotify_json(found: Collection, content: object) -> bool:
    """False: the file is something else, like the payments and searches in the same archive."""
    if isinstance(content, dict):
        if isinstance(content.get("playlists"), list):
            read_spotify_playlists(found, content["playlists"])
            return True
        if isinstance(content.get("tracks"), list) and "artists" in content:
            read_spotify_library(found, content)
            return True
        return False
    first = next(iter(dicts(content)), {})
    if ("ts" in first and "ms_played" in first) or ("endTime" in first and "msPlayed" in first):
        read_spotify_plays(found, content)
        return True
    return False


_SPOTIFY_FILE = re.compile(
    r"(?:YourLibrary|Playlist\d*|StreamingHistory\w*|Streaming_History_Audio\w*|endsong\w*)"
    r"(?:[ -][\w-]*)?\.json",
    re.IGNORECASE,
)


def is_spotify(name: str) -> bool:
    return _SPOTIFY_FILE.fullmatch(PurePosixPath(name).name) is not None


# --- Google Takeout ---------------------------------------------------------------------------------------

# The end of the names of the lists, which Google translates: "Party videos.csv", "Party-Videos.csv".
_LIST_END = re.compile(r"[\s-]+(?:videos|vidéos|vídeos|video|video's|filmy|videoklipy)$", re.IGNORECASE)
_WATCHED = re.compile(r"^(?:Watched|Listened to)\s+|\s+(?:angesehen|angehört)$")


def is_takeout_rows(rows: list[list[str]]) -> bool:
    """Lists of videos have the id first and nothing but a date. The names of the columns are translated."""
    videos = [row for row in rows[1:] if row and YOUTUBE_ID.fullmatch(row[0].strip())]
    return bool(videos) and len(videos) >= (len(rows) - 1) * 0.5


def read_takeout_rows(found: Collection, rows: Iterable[list[str]], name: str) -> None:
    entries = []
    is_library = False
    for row in rows:
        cells = [cell.strip() for cell in row]
        if not YOUTUBE_ID.fullmatch(cells[0]):
            continue
        rest = [cell for cell in cells[1:] if cell]
        added = moment(rest[0]) if rest else None
        song = Song("", youtube_id=cells[0])
        if added is None and len(cells) > 2:
            # The songs somebody added to the library of YouTube Music: title, album and the artists.
            is_library = True
            song = Song(text(cells[1]), names(cells[3:]), text(cells[2]) or None, youtube_id=cells[0])
        song.collected = is_library
        entries.append(Entry(found.add(song), added))
    if not is_library:
        add_list(found, _LIST_END.sub("", name), entries)


def read_watch_history(found: Collection, content: object) -> bool:
    """Only what was heard in YouTube Music: the rest are videos."""
    items = dicts(content)
    if not any("titleUrl" in item and "time" in item for item in items[:100]):
        return False
    for item in items:
        if item.get("header") != "YouTube Music":
            continue
        song = Song("")
        set_links(song, [item.get("titleUrl")])
        played_at = moment(item.get("time"))
        if song.youtube_id is None or played_at is None:
            continue
        song.title = text(_WATCHED.sub("", str(item.get("title") or "")))
        channel = next(iter(dicts(item.get("subtitles"))), {}).get("name")
        song.artists = names([str(channel or "").removesuffix(" - Topic")])
        found.plays.append(Play(found.add(song), played_at))
    return True


def read_spotify(found: Collection, archive: Archive) -> set[str]:
    """Returns the files that are from Spotify. Another app may call its files the same."""
    # The lists first: they say more about a song than the plays.
    names = sorted(archive.members, key=lambda name: ("history" in name.lower(), name))
    return {
        name
        for name in names
        if is_spotify(name) and read_spotify_json(found, read_json(archive.text_of(name)))
    }
