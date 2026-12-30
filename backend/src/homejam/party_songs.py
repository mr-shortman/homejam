"""Songs that a party plays although the shared library does not have them.

They are borrowed like those of a radio, but belong to nobody: shared tracks with `temporary_until`, which
everybody can play and which are in no library (`visibility.py`). `RadioHub.clean_up` has the counterpart for
the songs of one user. Every method runs while the caller holds the hub's lock, and the caller commits, except
`clean_up`, which does both itself."""

from __future__ import annotations

import threading
from collections import OrderedDict
from collections.abc import Callable, Collection, Sequence
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from homejam import catalog
from homejam.config import Settings
from homejam.db import begin_write
from homejam.errors import AppError
from homejam.events import changed
from homejam.models import (
    RADIO_JOB_URL,
    ImportJob,
    ImportJobItem,
    Like,
    PlayHistory,
    PlaylistTrack,
    Radio,
    Track,
    User,
    utcnow,
)
from homejam.radio import KEEP_FOR, add_items, new_track
from homejam.radio_rules import RadioEntry

if TYPE_CHECKING:
    from homejam.party import PartyHub

# So many borrowed songs of all parties, about 2 GB; then the oldest go first.
MAX_SONGS = 500
MAX_FOUND = 5000
_OWN_COLUMNS = frozenset({"id", "private_to", "temporary_until", "added_by", "added_at"})


class FoundSongs:
    """What the server found for guests. They only name it afterwards: with a link or a title of their own
    anybody with the address of the party could load and show anything."""

    def __init__(self) -> None:
        self._songs: OrderedDict[str, tuple[RadioEntry, str | None]] = OrderedDict()
        self._lock = threading.Lock()

    def remember(self, song: RadioEntry, soundcloud_url: str | None) -> None:
        with self._lock:
            self._songs[song.youtube_id] = (song, soundcloud_url)
            self._songs.move_to_end(song.youtube_id)
            while len(self._songs) > MAX_FOUND:
                self._songs.popitem(last=False)

    def get(self, youtube_id: str) -> tuple[RadioEntry, str | None] | None:
        with self._lock:
            return self._songs.get(youtube_id)


class PartySongs:
    """`hurry`: loads a track before everything else. `blocked`: why YouTube loads nothing at the moment."""

    def __init__(
        self,
        settings: Settings,
        party_hub: PartyHub,
        *,
        hurry: Callable[[int], None],
        blocked: Callable[[], str | None],
    ) -> None:
        self._settings = settings
        self._party_hub = party_hub
        self.hurry = hurry
        self.blocked = blocked
        self.now: Callable[[], datetime] = utcnow

    def get(
        self,
        db: Session,
        user_id: int,
        song: RadioEntry,
        soundcloud_url: str | None,
        *,
        own: bool,
        keep_for: timedelta = KEEP_FOR,
    ) -> Track:
        """The track of a song for everybody, which may still be loading. `own`: the user asks and not a guest
        of theirs, so what they have themselves counts."""
        track = self._shared(db, song.youtube_id)
        if own and (track is None or track.status == "failed"):
            mine = db.scalar(
                select(Track).where(
                    Track.youtube_id == song.youtube_id,
                    Track.private_to == user_id,
                    Track.status == "ready",
                    Track.uploaded.is_(False),
                )
            )
            if mine is not None:
                return self.copy(db, mine)
        if track is not None and track.temporary_until is not None:
            track.temporary_until = max(track.temporary_until, self.now() + keep_for)
        if track is not None and track.status != "failed":
            return track
        code = self.blocked()
        if code is not None and soundcloud_url is None:
            raise AppError(503, code, "YouTube blocks the server at the moment")
        if track is None:
            self._make_room(db)
            track = new_track(
                db, user_id, song, self.now(), private_to=None, temporary_until=self.now() + keep_for
            )
            track.soundcloud_url = soundcloud_url
        else:
            self._delete_jobs(db, [track.id])
            track.status, track.error_code, track.error = "pending", None, None
        job = ImportJob(
            user_id=user_id,
            url=RADIO_JOB_URL,
            # The worker takes those of the type `video` first.
            type="video",
            title=song.title,
            status="queued",
            private=True,
            created_at=self.now(),
        )
        add_items(db, job, [(song, track)])
        catalog.reindex_tracks(db, [track.id])
        return track

    def copy(self, db: Session, track: Track) -> Track:
        """A ready private song for everybody in the party, without loading it again: both use the same files.
        The private one stays as it is."""
        shared = self._shared(db, track.youtube_id)
        until = self.now() + KEEP_FOR
        if shared is not None and shared.status != "failed":
            if shared.temporary_until is not None:
                shared.temporary_until = max(shared.temporary_until, until)
            return shared
        values = {
            column.key: getattr(track, column.key)
            for column in Track.__table__.columns
            if column.key not in _OWN_COLUMNS
        }
        if shared is None:
            self._make_room(db)
            shared = Track(
                **values,
                private_to=None,
                temporary_until=until,
                added_by=track.private_to,
                added_at=self.now(),
            )
            db.add(shared)
        else:
            for name, value in values.items():
                setattr(shared, name, value)
        catalog.set_guests(db, shared, [artist.name for artist in track.guests])
        catalog.reindex_tracks(db, [shared.id])
        return shared

    def _shared(self, db: Session, youtube_id: str) -> Track | None:
        return db.scalar(select(Track).where(Track.youtube_id == youtube_id, Track.private_to.is_(None)))

    def finished(self, db: Session, track_ids: Collection[int]) -> None:
        """They were loaded or failed. Of one that failed nothing stays."""
        begin_write(db)
        self._delete_jobs(db, track_ids)
        failed = db.scalars(
            select(Track).where(
                Track.id.in_(track_ids),
                Track.status == "failed",
                Track.temporary_until.is_not(None),
                Track.private_to.is_(None),
            )
        ).all()
        self._delete(db, failed)

    def forget(self, db: Session, track_ids: Collection[int]) -> None:
        """Nobody wants them any more: those the worker has not begun yet are not loaded."""
        begin_write(db)
        waiting = db.scalars(
            select(Track).where(
                Track.id.in_(track_ids),
                Track.status == "pending",
                Track.temporary_until.is_not(None),
                Track.private_to.is_(None),
            )
        ).all()
        self._delete(db, [track for track in waiting if track.id not in self._in_parties()])

    # --- cleaning up --------------------------------------------------------------------------------------

    def clean_up(self) -> int:
        """Deletes the songs nobody kept. Returns how many."""
        hub = self._party_hub.hub
        with hub.lock, hub.session_factory() as db:
            old = self._unused(db, before=self.now())
            if not old:
                return 0
            ids = [track.id for track in old]
            heard = select(PlayHistory.user_id).where(PlayHistory.track_id.in_(ids)).distinct()
            users = db.scalars(heard).all()
            self._delete(db, old)
            db.commit()
        for user_id in users:
            # The plays of the songs are gone with them.
            hub.bus.publish(changed("history", user_id))
        return len(ids)

    def _in_parties(self) -> set[int]:
        parties = self._party_hub.parties.values()
        return {entry.track_id for party in parties for entry in party.queue}

    def _unused(self, db: Session, before: datetime | None = None) -> list[Track]:
        """The oldest first: not what is in a party, in the queue of somebody, liked, in a playlist or the
        beginning of a radio, nor what is loading. The caller deletes them, so nobody may keep one from here
        on."""
        begin_write(db)
        statement = (
            select(Track)
            .where(
                Track.private_to.is_(None),
                Track.temporary_until.is_not(None),
                Track.status.in_(("ready", "failed")),
                Track.id.not_in(select(Like.track_id)),
                Track.id.not_in(select(PlaylistTrack.track_id)),
                Track.id.not_in(select(Radio.seed_track_id)),
            )
            .order_by(Track.temporary_until, Track.id)
        )
        if before is not None:
            statement = statement.where(Track.temporary_until < before)
        tracks = db.scalars(statement).all()
        if not tracks:
            return []
        needed = self._in_parties()
        for user_id in db.scalars(select(User.id)):
            session = self._party_hub.hub.session(db, user_id)
            needed.update(session.queue, session.original_queue or [])
        return [track for track in tracks if track.id not in needed]

    def _make_room(self, db: Session) -> None:
        count = db.scalar(
            select(func.count(Track.id)).where(Track.private_to.is_(None), Track.temporary_until.is_not(None))
        )
        too_many = (count or 0) - MAX_SONGS + 1
        if too_many <= 0:
            return
        old = self._unused(db)[:too_many]
        if len(old) < too_many:
            raise AppError(409, "too_many_borrowed", "Every borrowed song is in a queue")
        self._delete(db, old)

    def _delete(self, db: Session, tracks: Sequence[Track]) -> None:
        if tracks:
            self._delete_jobs(db, [track.id for track in tracks])
            catalog.delete_tracks(db, self._settings, tracks)
            db.flush()

    def _delete_jobs(self, db: Session, track_ids: Collection[int]) -> None:
        jobs = select(ImportJobItem.job_id).where(ImportJobItem.track_id.in_(track_ids))
        db.execute(delete(ImportJob).where(ImportJob.url == RADIO_JOB_URL, ImportJob.id.in_(jobs)))
