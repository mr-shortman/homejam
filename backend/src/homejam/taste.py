"""What a user likes: their plays and likes here, and what they heard in other apps before (`heard.py`).

Only the own ones count, never those of others. Recent plays count more, but what somebody heard for years is
not forgotten: that is what an imported history is for."""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.orm import Session

from homejam.heard import heard_songs, song_key
from homejam.matching import normalize_text
from homejam.models import Artist, HeardSong, Like, PlayHistory, Track
from homejam.radio_rules import RadioEntry
from homejam.suggestions import Picker, limited
from homejam.visibility import in_library

# After so many months a play counts half, and never less than the smallest part.
HALF_LIFE = 6
OLDEST = 0.15
LIKE = 2.0


@dataclass(frozen=True)
class LibrarySong:
    id: int
    # Of the whole audio.
    youtube_id: str
    title: str
    artist: str
    artist_key: str
    # How much the user likes it.
    weight: float
    # YouTube Music knows it, also what goes with it.
    official: bool
    # Its title may be sent to YouTube Music to search for it.
    searchable: bool


@dataclass(frozen=True)
class Seed:
    """A song of the user that YouTube Music is asked about."""

    entry: RadioEntry
    # It has to be searched for, and the id of the entry is made up.
    unknown: bool
    # In `heard_songs`.
    heard_key: str | None = None


@dataclass(frozen=True)
class Taste:
    user_id: int
    day: datetime
    library: list[LibrarySong]
    # Songs heard elsewhere that are not in the library, with their weights, by their keys.
    elsewhere: dict[str, float]
    elsewhere_entries: dict[str, RadioEntry]
    # How much the user likes an artist, by the normalized name.
    artists: dict[str, float]

    @property
    def picker(self) -> Picker:
        return Picker(self.user_id, self.day)

    def seeds(self, limit: int) -> list[Seed]:
        """Songs that tell what the user likes, one of each artist, others today than yesterday. Without any
        they come from the whole library."""
        library = [song for song in self.library if song.official or song.searchable]
        found: list[tuple[str | int, str, float, Seed]] = [
            (song.id, song.artist_key, song.weight, _library_seed(song)) for song in library if song.weight
        ]
        for key, weight in self.elsewhere.items():
            entry = self.elsewhere_entries[key]
            seed = Seed(entry, unknown=entry.youtube_id.startswith(_MADE_UP), heard_key=key)
            found.append((key, key.partition("\n")[0], weight, seed))
        if not found:
            found = [(song.id, song.artist_key, 1.0, _library_seed(song)) for song in library]
        ordered = self.picker.order("explore", found, lambda row: row[0], lambda row: row[2])
        return [row[3] for row in limited(ordered, lambda row: row[1], 1, limit)]


# Before the ids of songs that have none on YouTube yet.
_MADE_UP = "?"


def _library_seed(song: LibrarySong) -> Seed:
    entry = RadioEntry(
        youtube_id=song.youtube_id if song.official else f"{_MADE_UP}{song.id}",
        title=song.title,
        artists=[song.artist],
        known=True,
        track_id=song.id,
    )
    return Seed(entry, unknown=not song.official)


def _recency(month: str, now: datetime) -> float:
    age = (now.year - int(month[:4])) * 12 + now.month - int(month[5:])
    return float(max(OLDEST, 0.5 ** (max(0, age) / HALF_LIFE)))


def _weight(months: dict[str, int], now: datetime) -> float:
    """A song that was heard a hundred times is not worth a hundred others."""
    return math.sqrt(sum(count * _recency(month, now) for month, count in months.items()))


def has_taste(db: Session, user_id: int) -> bool:
    """Whether there is anything to go by."""
    library = select(Track.id).where(Track.status == "ready", in_library(user_id), _askable()).limit(1)
    heard = select(HeardSong.id).where(HeardSong.user_id == user_id).limit(1)
    return db.scalar(library) is not None or db.scalar(heard) is not None


def _askable() -> ColumnElement[bool]:
    """Songs YouTube Music can say something about. The titles of private files never leave the server."""
    official = Track.uploaded.is_(False) & Track.soundcloud_url.is_(None) & Track.album_id.is_not(None)
    return or_(official, Track.uploaded.is_(True) & Track.private_to.is_(None))


def taste_of(db: Session, user_id: int, now: datetime) -> Taste:
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    month = func.to_char(PlayHistory.played_at, "YYYY-MM")
    plays: dict[int, dict[str, int]] = {}
    for track_id, name, count in db.execute(
        select(PlayHistory.track_id, month, func.count())
        .where(PlayHistory.user_id == user_id)
        .group_by(PlayHistory.track_id, month)
    ):
        plays.setdefault(track_id, {})[name] = count
    likes = set(db.scalars(select(Like.track_id).where(Like.user_id == user_id)))
    heard = {song.key: song for song in heard_songs(db, user_id)}
    names = {id_: (name, _artist_key(name)) for id_, name in db.execute(select(Artist.id, Artist.name))}
    heard_artists = {key.partition("\n")[0] for key in heard}

    library: list[LibrarySong] = []
    here: set[str] = set()
    artists: defaultdict[str, float] = defaultdict(float)
    rows = db.execute(
        select(
            Track.id,
            Track.youtube_id,
            Track.source_id,
            Track.title,
            Track.artist_id,
            Track.uploaded,
            Track.private_to,
            Track.soundcloud_url,
            Track.album_id,
        )
        .where(Track.status == "ready", in_library(user_id))
        .order_by(Track.id)
    )
    for row in rows:
        artist, artist_key = names[row.artist_id]
        months = dict(plays.get(row.id, {}))
        # Normalizing a title takes time, and most songs were never heard elsewhere.
        if artist_key in heard_artists:
            key = song_key(artist, row.title)
            here.add(key)
            if (same := heard.get(key)) is not None:
                # What was imported into the library is in both.
                for name, count in same.months.items():
                    months[name] = max(months.get(name, 0), count)
        weight = _weight(months, now) + LIKE * (row.id in likes)
        artists[artist_key] += weight
        library.append(
            LibrarySong(
                id=row.id,
                youtube_id=row.source_id or row.youtube_id,
                title=row.title,
                artist=artist,
                artist_key=artist_key,
                weight=weight,
                # About videos and songs of SoundCloud YouTube Music hardly knows anything.
                official=not row.uploaded and row.soundcloud_url is None and row.album_id is not None,
                searchable=row.uploaded and row.private_to is None,
            )
        )
    elsewhere = {key: _weight(song.months, now) for key, song in heard.items() if key not in here}
    for key, weight in elsewhere.items():
        artists[key.partition("\n")[0]] += weight
    entries = {
        key: RadioEntry(
            youtube_id=heard[key].youtube_id or f"{_MADE_UP}{key}",
            title=heard[key].title,
            artists=[heard[key].artist],
            album=heard[key].album,
        )
        for key in elsewhere
    }
    return Taste(user_id, day, library, elsewhere, entries, dict(artists))


def _artist_key(name: str) -> str:
    return normalize_text(name) or name.casefold()
