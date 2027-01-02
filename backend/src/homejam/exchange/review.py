"""Songs of a file that had to be searched for, once the user has confirmed them.

`SpotifyImport.plan` remembers where they go, because the rest of the file was added before:
`{"file": id of the file, "lists": [{"playlist_id", "order"}], "likes": [[row, date]],
"plays": [[row, date, ms, playlist_id]]}`. A row is the position of the song in the import. `order` is the
whole list of the file, with the id of a track that is there already or `[row, date]`."""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from homejam.models import (
    FILE_JOB_URL,
    Base,
    Like,
    PlayHistory,
    Playlist,
    PlaylistTrack,
    SpotifyImport,
    SpotifyImportTrack,
    Track,
    utcnow,
)
from homejam.visibility import ID_CHUNK

_CHUNK = 1000


@dataclass
class Placed:
    # The ids of the playlists that changed.
    playlists: list[int] = field(default_factory=list)
    likes: int = 0
    plays: int = 0


def _open(db: Session, user_id: int, file: str) -> SpotifyImport | None:
    """The review of this file that nobody has confirmed yet."""
    waiting = select(SpotifyImport).where(
        SpotifyImport.user_id == user_id, SpotifyImport.source == "file", SpotifyImport.status != "imported"
    )
    return next((one for one in db.scalars(waiting) if one.plan and one.plan.get("file") == file), None)


def _places(db: Session, found: SpotifyImport) -> dict[tuple[object, ...], int]:
    rows = db.execute(
        select(
            SpotifyImportTrack.position,
            SpotifyImportTrack.spotify_track_id,
            SpotifyImportTrack.title,
            SpotifyImportTrack.artists,
            SpotifyImportTrack.album,
            SpotifyImportTrack.duration_ms,
        ).where(SpotifyImportTrack.import_id == found.id)
    )
    return {identity(**row._mapping): row.position for row in rows}


def settle(db: Session, user_id: int, file: str, known: Mapping[tuple[object, ...], int]) -> Placed:
    """Songs that waited in the review of this `file` and are in the library now, by `identity`: they go to
    their places and leave the review. Comes before anything else of an import, because only the plan knows
    the places. The caller has the write lock and commits."""
    found = _open(db, user_id, file)
    if found is None:
        return Placed()
    places, plan = _places(db, found), found.plan or {}
    settled = {row: known[one] for one, row in places.items() if one in known}
    if not settled:
        return Placed()
    by_id: dict[int, Track] = {}
    ids, gone = list(set(settled.values())), list(settled)
    for start in range(0, len(ids), ID_CHUNK):
        tracks = db.scalars(select(Track).where(Track.id.in_(ids[start : start + ID_CHUNK])))
        by_id |= {track.id: track for track in tracks}
    by_row = {row: by_id[track_id] for row, track_id in settled.items() if track_id in by_id}
    placed = place(db, user_id, plan, by_row)
    for start in range(0, len(gone), ID_CHUNK):
        db.execute(
            delete(SpotifyImportTrack).where(
                SpotifyImportTrack.import_id == found.id,
                SpotifyImportTrack.position.in_(gone[start : start + ID_CHUNK]),
            )
        )
    if len(settled) == len(places):
        db.execute(delete(SpotifyImport).where(SpotifyImport.id == found.id))
        return placed
    lists = [
        {
            **item,
            "order": [one if isinstance(one, int) else settled.get(one[0], one) for one in item["order"]],
        }
        for item in plan["lists"]
    ]
    left = {
        "lists": lists,
        "likes": [one for one in plan["likes"] if one[0] not in settled],
        "plays": [one for one in plan["plays"] if one[0] not in settled],
    }
    _keep(db, found, file, left)
    return placed


def join(
    db: Session,
    user_id: int,
    name: str,
    file: str,
    rows: Sequence[Mapping[str, Any]],
    plan: Mapping[str, Any],
    now: datetime,
) -> SpotifyImport:
    """What waits for the search and then for the user. The same `file` again joins the review that is still
    open, so nobody has to check a song twice. The caller has the write lock and commits."""
    found = _open(db, user_id, file)
    places = _places(db, found) if found is not None else {}
    if found is None:
        found = SpotifyImport(
            user_id=user_id,
            source="file",
            url=FILE_JOB_URL,
            name=name,
            status="searching",
            total=0,
            searched=0,
            truncated=False,
            created_at=now,
        )
        db.add(found)
        db.flush()
    new = []
    wanted = [identity(**row) for row in rows]
    position = max(places.values(), default=-1) + 1
    for row, one in zip(rows, wanted, strict=True):
        if one not in places:
            places[one] = position
            new.append({**row, "import_id": found.id, "position": position, "search_status": "pending"})
            position += 1
    for start in range(0, len(new), _CHUNK):
        db.execute(insert(SpotifyImportTrack), new[start : start + _CHUNK])
    _keep(db, found, file, _joined(found.plan or {}, plan, [places[one] for one in wanted]))
    return found


def _keep(db: Session, found: SpotifyImport, file: str, plan: Mapping[str, Any]) -> None:
    lists = [item for item in plan["lists"] if any(isinstance(one, list) for one in item["order"])]
    found.plan = {"file": file, **plan, "lists": lists}
    count = select(func.count(), func.count().filter(SpotifyImportTrack.search_status == "pending"))
    total, left = db.execute(count.where(SpotifyImportTrack.import_id == found.id)).one()
    found.total, found.searched = total, total - left
    found.status = "searching" if left else "review"
    ids = {item["playlist_id"] for item in lists}
    found.playlist_id = ids.pop() if len(ids) == 1 else None
    db.flush()


def identity(
    title: str,
    artists: Sequence[str],
    album: str | None,
    duration_ms: int | None,
    spotify_track_id: str | None,
    **_: object,
) -> tuple[object, ...]:
    return title, tuple(artists), album, duration_ms, spotify_track_id


def _joined(before: Mapping[str, Any], plan: Mapping[str, Any], places: Sequence[int]) -> dict[str, Any]:
    """Both plans, which come from the same file. `places` are the rows of the import by those of the new
    one."""
    lists = [
        {
            **item,
            "order": [one if isinstance(one, int) else [places[one[0]], one[1]] for one in item["order"]],
        }
        for item in plan["lists"]
    ]
    # Whoever imports a list again gets all of it.
    again = {item["playlist_id"] for item in lists}
    kept = [item for item in before.get("lists", ()) if item["playlist_id"] not in again]
    likes = {row: date for row, date in before.get("likes", ())}
    for row, date in plan["likes"]:
        likes.setdefault(places[row], date)
    plays = {(row, date): rest for row, date, *rest in before.get("plays", ())}
    for row, date, *rest in plan["plays"]:
        key = (places[row], date)
        # This time it may be known from which playlist it was.
        if key not in plays or rest[-1] is not None:
            plays[key] = rest
    return {
        "lists": [*kept, *lists],
        "likes": [list(one) for one in likes.items()],
        "plays": [[*key, *rest] for key, rest in plays.items()],
    }


def place(db: Session, user_id: int, plan: Mapping[str, Any], tracks: Mapping[int, Track]) -> Placed:
    """`tracks` by their rows; rows without one were left out by the user. The caller has the
    write lock and commits."""
    result = Placed()
    for item in plan.get("lists", ()):
        playlist = db.get(Playlist, item["playlist_id"])
        # Deleted or given to nobody else meanwhile.
        if (
            playlist is not None
            and playlist.owner_id == user_id
            and _place(db, playlist, item["order"], tracks)
        ):
            result.playlists.append(playlist.id)
    likes = {
        tracks[row].id: {
            "user_id": user_id,
            "track_id": tracks[row].id,
            "created_at": datetime.fromisoformat(date),
        }
        for row, date in plan.get("likes", ())
        if row in tracks
    }
    done = _heard(db, user_id, {tracks[row].id for row, *_ in plan.get("plays", ()) if row in tracks})
    plays = {
        (tracks[row].id, date): {
            "user_id": user_id,
            "track_id": tracks[row].id,
            "played_at": datetime.fromisoformat(date),
            "played_ms": played_ms or (tracks[row].duration_s or 0) * 1000,
            "context_type": "playlist" if playlist_id is not None else None,
            "context_id": playlist_id,
        }
        for row, date, played_ms, playlist_id in plan.get("plays", ())
        if row in tracks and (tracks[row].id, date) not in done
    }
    result.likes = _insert(db, Like, list(likes.values()))
    result.plays = _insert(db, PlayHistory, list(plays.values()))
    return result


def _insert(db: Session, model: type[Base], rows: list[dict[str, Any]]) -> int:
    """What is here already stays; returns how many rows are new."""
    added = 0
    for start in range(0, len(rows), _CHUNK):
        statement = insert(model).values(rows[start : start + _CHUNK]).on_conflict_do_nothing()
        options = {"preserve_rowcount": True}
        added += db.connection().execute(statement, execution_options=options).rowcount
    return added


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
