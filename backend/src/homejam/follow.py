"""The songs that follow one somebody tapped in a list that is not in the library, or not all of it: a mix, an
album of YouTube Music, the explore page.

The app plays the tapped song itself, with the context `explore` and the id of its track. As long as the queue
of the user is that one, the server borrows the next songs and puts them behind it, like the radio does. Only
two are loaded in advance, because most lists are left after some songs. Nothing of this is stored: after a
restart the music ends with what is in the queue.

`FollowHub` shares the lock of `PlayerHub`."""

from __future__ import annotations

import asyncio
import logging
import random
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from sqlalchemy.orm import Session, sessionmaker

from homejam.errors import AppError
from homejam.models import Track, User
from homejam.player import PlayerHub, PlayerSession
from homejam.queue_rules import MAX_QUEUE
from homejam.radio import RadioHub
from homejam.radio_rules import RadioEntry
from homejam.visibility import is_visible
from homejam.worker import Worker

logger = logging.getLogger(__name__)

CONTEXT = "explore"
TICK_INTERVAL_S = 1.0
# So many songs stand in the queue after the current one. With only one, whoever skips quickly runs out.
AHEAD = 2
# Lists of one user: an older one goes on when another device goes back to it.
MAX_LISTS = 5
# After so many songs in a row that could not be loaded the rest will fail as well.
MAX_FAILURES = 4
# While YouTube blocks the server or there is no room.
RETRY_S = 60.0
# Songs of the library are there at once; so many of them are looked at before others get the lock.
MAX_STEPS = 10


@dataclass
class _List:
    songs: list[RadioEntry]
    # Songs that were put into the queue and have not played yet.
    coming: list[int] = field(default_factory=list)
    # The id and the video of the song that loads.
    loading: tuple[int, str] | None = None
    # Monotonic time before which nothing is loaded.
    load_after: float = 0.0
    failures: int = 0
    is_cleared: bool = False


class FollowHub:
    """`clock` and `random` are attributes tests replace."""

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        player: PlayerHub,
        radio: RadioHub,
        worker: Callable[[], Worker],
    ) -> None:
        self._session_factory = session_factory
        self._player = player
        self._radio = radio
        self._worker = worker
        self._lock = player.lock
        # Per user and first track, the newest at the end.
        self.lists: dict[int, dict[int, _List]] = {}
        self.clock: Callable[[], float] = time.monotonic
        self.random = random.Random()

    def remember(self, user_id: int, track_id: int, songs: Sequence[RadioEntry]) -> None:
        """What comes after the track, if the app plays it."""
        with self._lock:
            mine = self.lists.setdefault(user_id, {})
            mine.pop(track_id, None)
            mine[track_id] = _List(list(songs))
            while len(mine) > MAX_LISTS:
                del mine[next(iter(mine))]

    def user_deleted(self, user_id: int) -> None:
        with self._lock:
            self.lists.pop(user_id, None)

    async def run(self) -> None:
        while True:
            await asyncio.sleep(TICK_INTERVAL_S)
            if self.lists:
                await asyncio.to_thread(self.tick)

    def tick(self) -> None:
        with self._lock:
            user_ids = list(self.lists)
        for user_id in user_ids:
            try:
                with self._lock:
                    self._go_on(user_id)
            except Exception:
                logger.exception("The list of user %s failed", user_id)

    def _current(self, user_id: int) -> tuple[PlayerSession, _List] | None:
        """The list the user listens to. Nothing is loaded for somebody who paused."""
        session = self._player.sessions.get(user_id)
        if session is None or session.context.get("type") != CONTEXT:
            return None
        item = self.lists.get(user_id, {}).get(session.context.get("id") or 0)
        waits = session.ran_dry and session.active is not None
        if item is None or not (session.is_playing or waits):
            return None
        return session, item

    def _go_on(self, user_id: int) -> None:
        for _ in range(MAX_STEPS):
            current = self._current(user_id)
            if current is None:
                return
            session, item = current
            self._look_at_queue(session, item)
            if item.loading is not None:
                if not self._take_loaded(session, item):
                    return
            elif not self._load_next(session, item):
                return

    @staticmethod
    def _look_at_queue(session: PlayerSession, item: _List) -> None:
        """Whoever clears the queue does not want the rest of the list either. Taking one song out
        does not end it, as long as another one of the list is there."""
        if not item.coming:
            return
        played = set(session.queue[: session.index + 1])
        upcoming = set(session.queue[session.index + 1 :])
        left = [track_id for track_id in item.coming if track_id in upcoming]
        if not left and not played.intersection(item.coming):
            item.songs.clear()
            item.is_cleared = True
        item.coming = left

    def _take_loaded(self, session: PlayerSession, item: _List) -> bool:
        """What became of the song that was loading; False when it still is."""
        assert item.loading is not None
        track_id, youtube_id = item.loading
        with self._session_factory() as db:
            track = db.get(Track, track_id)
            # The id of a deleted track may belong to another song by now.
            is_there = (
                track is not None and track.youtube_id == youtube_id and is_visible(track, session.user_id)
            )
            if track is not None and is_there and track.status not in ("ready", "failed"):
                if session.ran_dry:
                    # Nothing plays until it is there.
                    self._worker().hurry(track_id)
                return False
            is_ready = track is not None and is_there and track.status == "ready"
        item.loading = None
        with self._session_factory() as db:
            self._radio.finished(db, session.user_id, track_id, youtube_id)
        if item.is_cleared:
            return False
        if is_ready:
            self._append(session, item, track_id, youtube_id)
        else:
            item.failures += 1
            if item.failures == MAX_FAILURES:
                item.songs.clear()
        return True

    def _load_next(self, session: PlayerSession, item: _List) -> bool:
        """False when there is nothing to do now."""
        coming = len(session.queue) - session.index - 1
        if coming >= AHEAD or not item.songs or self.clock() < item.load_after:
            return False
        place = self.random.randrange(len(item.songs)) if session.shuffle else 0
        song = item.songs[place]
        worker = self._worker()
        with self._session_factory() as db:
            user = db.get(User, session.user_id)
            if user is None:
                return False
            if song.track_id is not None:
                known = db.get(Track, song.track_id)
                is_ready = known is not None and known.status == "ready" and is_visible(known, user.id)
                del item.songs[place]
                if known is not None and is_ready:
                    self._append(session, item, known.id, known.youtube_id)
                return True
            try:
                track = self._radio.lend(db, user, song, None, blocked=worker.brake.code(), again=False)
            except AppError as exc:
                logger.info("The list of user %s waits: %s", session.user_id, exc.code)
                item.load_after = self.clock() + RETRY_S
                return False
            track_id, youtube_id, is_ready = track.id, track.youtube_id, track.status == "ready"
        del item.songs[place]
        if is_ready:
            self._append(session, item, track_id, youtube_id)
        else:
            item.loading = track_id, youtube_id
            worker.wake()
        return True

    def _append(self, session: PlayerSession, item: _List, track_id: int, youtube_id: str) -> None:
        item.failures = 0
        # The user may have queued it meanwhile.
        if track_id in session.queue:
            return
        with self._session_factory() as db:
            track = db.get(Track, track_id)
            if track is None or track.youtube_id != youtube_id or not is_visible(track, session.user_id):
                return
            item.coming.append(track_id)
            # The list has an end, so what was played stays for "repeat all".
            self._player.extend_context(db, session, [track_id], keep_played=MAX_QUEUE)
