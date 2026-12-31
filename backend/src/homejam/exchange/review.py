"""Songs of a file that had to be searched for, once the user has confirmed them.

`SpotifyImport.plan` remembers where they go, because the rest of the file was added before:
`{"lists": [{"playlist_id", "order"}], "likes": [[row, date]], "plays": [[row, date, ms]]}`. A row is the
position of the song in the import. `order` is the whole list of the file, with the id of a track that is
there already or `[row, date]`."""

from collections.abc import Collection, Mapping
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from homejam.models import Like, PlayHistory, Playlist, PlaylistTrack, Track, utcnow
from homejam.visibility import ID_CHUNK

_CHUNK = 1000


def place(db: Session, user_id: int, plan: Mapping[str, Any], tracks: Mapping[int, Track]) -> list[int]:
    """`tracks` by their rows; rows without one were left out by the user. Returns the ids of the playlists
    that changed. The caller has the write lock and commits."""
    changed = []
    for item in plan.get("lists", ()):
        playlist = db.get(Playlist, item["playlist_id"])
        # Deleted or given to nobody else meanwhile.
        if (
            playlist is not None
            and playlist.owner_id == user_id
            and _place(db, playlist, item["order"], tracks)
        ):
            changed.append(playlist.id)
    likes = {
        tracks[row].id: {
            "user_id": user_id,
            "track_id": tracks[row].id,
            "created_at": datetime.fromisoformat(date),
        }
        for row, date in plan.get("likes", ())
        if row in tracks
    }
    done = _heard(db, user_id, {tracks[row].id for row, _, _ in plan.get("plays", ()) if row in tracks})
    plays = {
        (tracks[row].id, date): {
            "user_id": user_id,
            "track_id": tracks[row].id,
            "played_at": datetime.fromisoformat(date),
            "played_ms": played_ms or (tracks[row].duration_s or 0) * 1000,
        }
        for row, date, played_ms in plan.get("plays", ())
        if row in tracks and (tracks[row].id, date) not in done
    }
    for model, rows in ((Like, list(likes.values())), (PlayHistory, list(plays.values()))):
        for start in range(0, len(rows), _CHUNK):
            db.execute(insert(model).values(rows[start : start + _CHUNK]).on_conflict_do_nothing())
    return changed


def _heard(db: Session, user_id: int, track_ids: Collection[int]) -> set[tuple[int, str]]:
    ids = list(track_ids)
    found: set[tuple[int, str]] = set()
    for start in range(0, len(ids), ID_CHUNK):
        rows = db.execute(
            select(PlayHistory.track_id, PlayHistory.played_at).where(
                PlayHistory.user_id == user_id, PlayHistory.track_id.in_(ids[start : start + ID_CHUNK])
            )
        )
        found |= {(track_id, played_at.isoformat()) for track_id, played_at in rows}
    return found


def _place(db: Session, playlist: Playlist, order: list[Any], tracks: Mapping[int, Track]) -> bool:
    """Each new song goes behind the one before it in the file, wherever the user has moved that one."""
    entries = list(
        db.scalars(
            select(PlaylistTrack)
            .where(PlaylistTrack.playlist_id == playlist.id)
            .order_by(PlaylistTrack.position, PlaylistTrack.track_id)
        )
    )
    present = {entry.track_id for entry in entries}
    behind: dict[int | None, list[PlaylistTrack]] = {}
    known = set(present)
    first = last = None
    for item in order:
        if isinstance(item, int):
            if item in present:
                first, last = first or item, item
            continue
        row, date = item
        track = tracks.get(row)
        if track is None or track.id in known:
            continue
        known.add(track.id)
        behind.setdefault(last, []).append(
            PlaylistTrack(
                playlist_id=playlist.id,
                track_id=track.id,
                position=0,
                added_by=playlist.owner_id,
                added_at=datetime.fromisoformat(date),
            )
        )
    if not behind:
        return False
    # Nothing of the file is before these. The playlist may have had other songs already.
    leading = behind.pop(None, [])
    merged: list[PlaylistTrack] = []
    for entry in entries:
        if entry.track_id == first:
            merged += leading
            leading = []
        merged += [entry, *behind.get(entry.track_id, ())]
    merged += leading
    for position, entry in enumerate(merged):
        entry.position = position
    db.add_all(merged)
    playlist.updated_at = utcnow()
    return True
