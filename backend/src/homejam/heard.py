"""What users heard in other apps, from the histories they import (`exchange/`).

A history names thousands of songs that are not in the library. They are neither searched for nor loaded, but
they tell what somebody likes (`taste.py`). So each song is kept with how often it was heard in which month,
and nothing else: single plays are not needed for that. Only this user profits from it, and can delete it."""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import delete, insert, select, update
from sqlalchemy.orm import Session

from homejam.matching import comparable_title, normalize_text
from homejam.models import HeardSong
from homejam.visibility import ID_CHUNK

_CHUNK = 1000
_MONTH = re.compile(r"[12]\d{3}-(?:0[1-9]|1[0-2])")
_MAX_PLAYS = 100_000


@dataclass
class Heard:
    title: str
    artist: str
    # How often in which month: {"2024-05": 12}.
    months: dict[str, int]
    album: str | None = None
    youtube_id: str | None = None

    @property
    def key(self) -> str:
        return song_key(self.artist, self.title)


def song_key(artist: str, title: str) -> str:
    """The same for a song in the library and in a history, which often adds `- Remastered 2011`."""
    return f"{normalize_text(artist) or artist.casefold()}\n{comparable_title(title) or title.casefold()}"


def month_of(moment: datetime) -> str:
    return f"{moment.year:04d}-{moment.month:02d}"


def checked_months(value: object) -> dict[str, int]:
    """Only what is a month with a number of plays. It may come from a file."""
    if not isinstance(value, Mapping):
        return {}
    return {
        month: min(count, _MAX_PLAYS)
        for month, count in value.items()
        if isinstance(month, str)
        and _MONTH.fullmatch(month)
        and isinstance(count, int)
        and not isinstance(count, bool)
        and count > 0
    }


def remember(db: Session, user_id: int, songs: Iterable[Heard]) -> int:
    """Add what a file says; returns how many songs are new. The larger number of a month counts: files
    overlap, and the same one can be imported again. The caller has the write lock and commits."""
    wanted: dict[str, Heard] = {}
    for song in songs:
        if not song.months:
            continue
        key = song.key
        if key in wanted:
            song = _joined(wanted[key], song)
        wanted[key] = song
    keys = list(wanted)
    added = 0
    for start in range(0, len(keys), _CHUNK):
        chunk = keys[start : start + _CHUNK]
        rows = db.execute(
            select(
                HeardSong.id, HeardSong.key, HeardSong.months, HeardSong.album, HeardSong.youtube_id
            ).where(HeardSong.user_id == user_id, HeardSong.key.in_(chunk))
        )
        changed = []
        there = set()
        for id_, key, months, album, youtube_id in rows:
            there.add(key)
            song = _joined(Heard("", "", months, album, youtube_id), wanted[key])
            values = {"months": song.months, "album": song.album, "youtube_id": song.youtube_id}
            if values != {"months": months, "album": album, "youtube_id": youtube_id}:
                changed.append({"id": id_, **values})
        if changed:
            db.execute(update(HeardSong), changed)
        new = [
            {
                "user_id": user_id,
                "key": key,
                "title": wanted[key].title,
                "artist": wanted[key].artist,
                "album": wanted[key].album,
                "youtube_id": wanted[key].youtube_id,
                "months": wanted[key].months,
            }
            for key in chunk
            if key not in there
        ]
        if new:
            db.execute(insert(HeardSong), new)
        added += len(new)
    return added


def _joined(one: Heard, other: Heard) -> Heard:
    months = {
        month: max(one.months.get(month, 0), other.months.get(month, 0))
        for month in one.months | other.months
    }
    return Heard(one.title, one.artist, months, one.album or other.album, one.youtube_id or other.youtube_id)


def heard_songs(db: Session, user_id: int) -> list[Heard]:
    rows = db.execute(
        select(HeardSong.title, HeardSong.artist, HeardSong.months, HeardSong.album, HeardSong.youtube_id)
        .where(HeardSong.user_id == user_id)
        .order_by(HeardSong.id)
    )
    return [Heard(*row) for row in rows]


def set_videos(db: Session, user_id: int, videos: Mapping[str, str]) -> None:
    """Songs that were found on YouTube Music, by their keys, so that nobody searches for them again."""
    keys = list(videos)
    for start in range(0, len(keys), ID_CHUNK):
        rows = db.execute(
            select(HeardSong.id, HeardSong.key).where(
                HeardSong.user_id == user_id, HeardSong.key.in_(keys[start : start + ID_CHUNK])
            )
        ).all()
        if rows:
            db.execute(update(HeardSong), [{"id": id_, "youtube_id": videos[key]} for id_, key in rows])


def forget(db: Session, user_id: int) -> None:
    db.execute(delete(HeardSong).where(HeardSong.user_id == user_id))
