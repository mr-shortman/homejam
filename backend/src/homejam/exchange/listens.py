"""What somebody heard, as Last.fm, ListenBrainz and older players keep it."""

import csv
import io
import json
from collections.abc import Callable, Iterable, Iterator, Sequence
from datetime import UTC, datetime
from typing import Any

from homejam.exchange.archive import dicts
from homejam.exchange.model import (
    Collection,
    Entry,
    Play,
    Song,
    clean_isrc,
    clean_recording,
    links_of,
    moment,
    plain_cell,
    safe_cell,
    set_links,
    text,
    whole,
)
from homejam.exchange.playlist_files import decode, song_of_row
from homejam.uploads import DISC_OFFSET


def _seconds(value: datetime) -> int:
    return int(value.replace(tzinfo=UTC).timestamp())


# --- ListenBrainz -----------------------------------------------------------------------------------------


def is_listen(item: dict[str, Any]) -> bool:
    return "listened_at" in item and isinstance(item.get("track_metadata"), dict)


def read_listens(found: Collection, items: Iterable[dict[str, Any]], recordings: dict[str, Song]) -> None:
    """`recordings` collects the songs by their id on MusicBrainz, which is all that `read_feedback` has."""
    for item in items:
        if not is_listen(item):
            continue
        track = item["track_metadata"]
        info = track.get("additional_info")
        info = info if isinstance(info, dict) else {}
        mapping = track.get("mbid_mapping")
        mapping = mapping if isinstance(mapping, dict) else {}
        name, artist = text(track.get("track_name")), text(track.get("artist_name"))
        played_at = moment(item["listened_at"])
        if not name or not artist or played_at is None:
            continue
        seconds = whole(info.get("duration"))
        song = Song(
            title=name,
            artists=(artist,),
            album=text(track.get("release_name")) or None,
            duration_ms=whole(info.get("duration_ms")) or (seconds * 1000 if seconds else None),
            isrc=clean_isrc(info.get("isrc")),
            recording_id=clean_recording(info.get("recording_mbid") or mapping.get("recording_mbid")),
        )
        set_links(song, [info.get("origin_url"), info.get("spotify_id")])
        song = found.add(song)
        if song.recording_id is not None:
            recordings.setdefault(song.recording_id, song)
        found.plays.append(Play(song, played_at, whole(info.get("ms_played"))))


def read_feedback(found: Collection, items: Iterable[dict[str, Any]], recordings: dict[str, Song]) -> None:
    for item in items:
        song = recordings.get(str(item.get("recording_mbid")))
        if song is not None and item.get("score") == 1:
            found.count()
            found.likes.append(Entry(song, moment(item.get("created"))))


def write_listens(
    plays: Sequence[Play], seen: Callable[[Sequence[Play]], Iterator[Play]] = iter
) -> Iterator[tuple[str, Iterator[bytes]]]:
    """Files by month, as the export of ListenBrainz has them. Its import reads the same archive. `seen`
    leaves out what the user must not get any longer, right before it is written."""
    months: dict[tuple[int, int], list[Play]] = {}
    for play in plays:
        months.setdefault((play.played_at.year, play.played_at.month), []).append(play)

    def lines(month: list[Play]) -> Iterator[bytes]:
        for play in seen(month):
            song = play.song
            info: dict[str, Any] = {"submission_client": "Homejam", "media_player": "Homejam"}
            if song.duration_ms is not None:
                info["duration_ms"] = song.duration_ms
            if song.recording_id is not None:
                info["recording_mbid"] = song.recording_id
            if song.isrc is not None:
                info["isrc"] = song.isrc
            if link := next((link for link in links_of(song) if "musicbrainz.org" not in link), None):
                info["origin_url"] = link
            track = {
                "artist_name": ", ".join(song.artists),
                "track_name": song.title,
                "additional_info": info,
            }
            if song.album is not None:
                track["release_name"] = song.album
            line = {"listened_at": _seconds(play.played_at), "track_metadata": track}
            yield json.dumps(line, ensure_ascii=False).encode() + b"\n"

    for (year, number), month in sorted(months.items()):
        yield f"listens/{year}/{number}.jsonl", lines(month)


# --- Last.fm ----------------------------------------------------------------------------------------------


def read_scrobble_rows(
    found: Collection, rows: Iterator[list[str]], columns: dict[str, int], name: str
) -> None:
    """The table with `uts` that the exporters for Last.fm write; loved songs come in the same one."""
    header = [cell.strip().casefold() for cell in next(rows)]
    place = header.index("uts")
    is_loved = name.casefold().startswith("lovedtracks")
    for row in rows:
        song = song_of_row(row, columns)
        when = moment(row[place]) if place < len(row) else None
        if not song.title or not song.artists or when is None:
            continue
        song = found.add(song)
        if is_loved:
            found.likes.append(Entry(song, when))
        else:
            found.plays.append(Play(song, when))


def is_bare_scrobbles(rows: list[list[str]]) -> bool:
    """Artist, album, title and a date, without names of columns."""
    return all(len(row) == 4 and moment(row[3]) is not None for row in rows[:20])


def read_bare_scrobbles(found: Collection, rows: Iterable[list[str]]) -> None:
    for row in rows:
        if len(row) != 4:
            continue
        artist, album, title = (text(plain_cell(cell)) for cell in row[:3])
        when = moment(row[3])
        if artist and title and when is not None:
            found.plays.append(Play(found.add(Song(title, (artist,), album or None)), when))


def read_scrobble_json(found: Collection, content: object) -> bool:
    """The answers of the API of Last.fm, one after another."""
    waiting, before = [content], len(found.plays)
    while waiting:
        item = waiting.pop()
        if isinstance(item, list):
            waiting += reversed(item)
        elif isinstance(item, dict):
            date = item.get("date")
            when = moment(whole(date.get("uts"))) if isinstance(date, dict) else None
            if when is None or "artist" not in item:
                waiting += [value for value in item.values() if isinstance(value, list | dict)]
                continue
            title, artist = text(item.get("name")), text(_name(item["artist"]))
            if title and artist:
                song = Song(title, (artist,), text(_name(item.get("album"))) or None)
                found.plays.append(Play(found.add(song), when))
    return len(found.plays) > before


def _name(value: object) -> object:
    return value.get("#text") or value.get("name") if isinstance(value, dict) else value


def write_scrobbles(plays: Iterable[Play]) -> Iterator[bytes]:
    """The columns that programs for the history of Last.fm know."""

    def line(values: Sequence[object]) -> bytes:
        file = io.StringIO()
        cells = ["" if value is None else safe_cell(value) for value in values]
        csv.writer(file, lineterminator="\r\n").writerow(cells)
        return file.getvalue().encode()

    yield line(("uts", "utc_time", "artist", "artist_mbid", "album", "album_mbid", "track", "track_mbid"))
    for play in plays:
        when, song = play.played_at, play.song
        yield line(
            (
                _seconds(when),
                # Not `%b`, which depends on the language of the server.
                f"{when.day:02d} {_MONTHS[when.month - 1]} {when:%Y, %H:%M}",
                ", ".join(song.artists),
                None,
                song.album,
                None,
                song.title,
                song.recording_id,
            )
        )


_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")

# --- .scrobbler.log ---------------------------------------------------------------------------------------

_LOG_HEAD = "#AUDIOSCROBBLER/"


def is_scrobbler_log(data: bytes) -> bool:
    return data.lstrip(b"\xef\xbb\xbf").startswith(_LOG_HEAD.encode())


def read_scrobbler_log(found: Collection, data: bytes) -> None:
    """Artist, album, title, number, seconds, `L` for heard or `S` for skipped, time, id on MusicBrainz."""
    for line in decode(data).splitlines():
        cells = line.split("\t")
        if line.startswith("#") or len(cells) < 7 or cells[5] != "L":
            continue
        when = moment(whole(cells[6]))
        seconds = whole(cells[4])
        artist, title = text(cells[0]), text(cells[2])
        if not artist or not title or when is None:
            continue
        song = Song(
            title,
            (artist,),
            text(cells[1]) or None,
            duration_ms=seconds * 1000 if seconds else None,
            recording_id=clean_recording(cells[7]) if len(cells) > 7 else None,
        )
        found.plays.append(Play(found.add(song), when))


def write_scrobbler_log(plays: Iterable[Play]) -> Iterator[bytes]:
    yield f"{_LOG_HEAD}1.1\n#TZ/UTC\n#CLIENT/Homejam 1.0\n".encode()
    for play in plays:
        song = play.song
        track = (song.track_number or 0) % DISC_OFFSET
        cells = (
            ", ".join(song.artists),
            song.album or "",
            song.title,
            str(track or ""),
            str(round((song.duration_ms or 30_000) / 1000)),
            "L",
            str(_seconds(play.played_at)),
            song.recording_id or "",
        )
        yield ("\t".join(cell.replace("\t", " ") for cell in cells) + "\n").encode()


def plays_of(content: object) -> list[dict[str, Any]]:
    """Listens as the API of ListenBrainz gives them, or a plain list of them."""
    if isinstance(content, dict) and isinstance(content.get("payload"), dict):
        content = content["payload"].get("listens")
    return [item for item in dicts(content) if is_listen(item)]
