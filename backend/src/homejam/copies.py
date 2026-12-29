"""AAC copies of lossless songs in music folders, made when somebody needs them.

Most devices play the FLAC file of the folder. Offline files, parties, speakers and browsers without FLAC need
AAC, but only of the songs they play. So a song gets its copy with the first request for it, and of all copies
only those that were used last stay. An admin can choose to have all of them in advance instead.

A copy is whole before it is sent: players ask for parts of the file and have to know its size. It lies where
the AAC file of every other song lies, so nobody else has to know about it. Copies are only deleted while the
original can be read, because otherwise the song would be lost."""

import asyncio
import contextlib
import logging
import os
import threading
import time
from collections.abc import Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, sessionmaker

from homejam import media, originals, paths
from homejam.config import Settings
from homejam.errors import AppError
from homejam.models import FolderFile, Track, get_server_state, set_server_state

logger = logging.getLogger(__name__)

COPY_KBPS = 256
# In `server_state`: "1" when an admin wants all copies in advance.
_AHEAD = "music_copies_ahead"
# One that was used this recently may still be playing.
KEEP_S = 3600
INTERVAL_S = 3600
# Look for old copies again after so many new bytes, not only every hour: a long playlist may be downloaded.
TRIM_AFTER_BYTES = 512 * 1024**2
# Requests that wait keep a thread of the server busy, and everything else needs those as well.
MAX_WAITING = 12


def is_ahead(db: Session) -> bool:
    return get_server_state(db, _AHEAD) == "1"


def _folder_songs(db: Session) -> dict[str, int]:
    """The lossless songs from music folders by the id of their whole audio, with their length in seconds."""
    whole = func.coalesce(Track.source_id, Track.youtube_id)
    in_folders = select(FolderFile.source_id).where(FolderFile.source_id.is_not(None), ~FolderFile.missing)
    rows = db.execute(
        select(whole, Track.source_audio, Track.duration_s)
        .where(whole.in_(in_folders), Track.status == "ready")
        .order_by(Track.id)
    )
    return {audio_id: duration_s or 0 for audio_id, audio, duration_s in rows if audio and audio["flac"]}


def expected_bytes(db: Session) -> int:
    """What the copies of all songs need."""
    return sum(_folder_songs(db).values()) * COPY_KBPS * 1000 // 8


class Copies:
    def __init__(self, settings: Settings, sessions: sessionmaker[Session]) -> None:
        self.settings = settings
        self._sessions = sessions
        self._lock = threading.Lock()
        self._making: dict[str, Future[Path]] = {}
        self._places = threading.BoundedSemaphore(MAX_WAITING)
        self._pool = ThreadPoolExecutor(max(1, settings.max_parallel_uploads), thread_name_prefix="copies")
        self._new_bytes = 0
        self._stop = threading.Event()
        self._wakeup = asyncio.Event()
        self._loop: asyncio.AbstractEventLoop | None = None

    # --- for the players ----------------------------------------------------------------------------------

    def path(self, audio_id: str) -> Path:
        """The AAC file of this audio. Makes it when it is not there, which takes seconds: the caller gives
        its database connection back before."""
        target = self._target(audio_id)
        if _use(target):
            return target
        with self._place():
            try:
                return self._start(audio_id).result()
            except media.MediaError as exc:
                logger.warning("No AAC copy of %s: ffmpeg failed", audio_id)
                raise AppError(422, "processing_failed", "Could not process the media file") from exc

    def prepare(self, audio_id: str) -> None:
        """Somebody will need it soon. Does not wait."""
        with contextlib.suppress(RuntimeError):  # The server is stopping.
            self._start(audio_id)

    @contextmanager
    def _place(self) -> Iterator[None]:
        if not self._places.acquire(blocking=False):
            raise AppError(503, "track_not_ready", "Too many songs are being converted")
        try:
            yield
        finally:
            self._places.release()

    def _target(self, audio_id: str) -> Path:
        return paths.absolute(self.settings, paths.audio_rel_path(audio_id))

    def _start(self, audio_id: str) -> Future[Path]:
        with self._lock:
            running = self._making.get(audio_id)
            if running is None:
                running = self._pool.submit(self._make, audio_id)
                self._making[audio_id] = running
            return running

    def _make(self, audio_id: str) -> Path:
        try:
            target = self._target(audio_id)
            if _use(target):
                return target
            with self._sessions() as db:
                original = originals.locate(db, self.settings, audio_id)
            if original is None:
                logger.error("The audio file %s is missing", audio_id)
                raise AppError(404, "track_not_found", "Track file not found")
            if not paths.has_space(self.settings, original.path.stat().st_size):
                self.trim(0)
                if not paths.has_space(self.settings, original.path.stat().st_size):
                    raise AppError(507, "storage_full", "No space for the AAC file")
            media.to_m4a(original.path, target, COPY_KBPS, fast=True)
            with self._sessions() as db:
                needed = select(Track.id).where(
                    or_(Track.youtube_id == audio_id, Track.source_id == audio_id)
                )
                if db.scalar(needed.limit(1)) is None:
                    target.unlink(missing_ok=True)
                    raise AppError(404, "track_not_found", "The track was deleted")
            self._count(target.stat().st_size)
            return target
        except OSError as exc:
            raise AppError(404, "track_not_found", "Track file not found") from exc
        finally:
            with self._lock:
                self._making.pop(audio_id, None)

    def _count(self, size: int) -> None:
        with self._lock:
            self._new_bytes += size
            due = self._new_bytes >= TRIM_AFTER_BYTES
        if due:
            self.wake()

    # --- all of them --------------------------------------------------------------------------------------

    def set_ahead(self, db: Session, ahead: bool) -> None:
        set_server_state(db, _AHEAD, "1" if ahead else "0")
        db.commit()
        self.wake()

    async def run(self) -> None:
        self._loop = asyncio.get_running_loop()
        try:
            while True:
                self._wakeup.clear()
                try:
                    await asyncio.to_thread(self.tidy)
                except Exception:
                    logger.exception("Looking after the AAC copies failed")
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(self._wakeup.wait(), INTERVAL_S)
        finally:
            self.stop()

    def stop(self) -> None:
        self._stop.set()
        self._pool.shutdown(wait=False, cancel_futures=True)

    def wake(self) -> None:
        """Thread-safe."""
        if self._loop is not None:
            with contextlib.suppress(RuntimeError):
                self._loop.call_soon_threadsafe(self._wakeup.set)

    def tidy(self) -> None:
        """Make what is missing when an admin wants all copies, otherwise delete what is too much."""
        with self._sessions() as db:
            ahead = is_ahead(db)
        if ahead:
            self._make_all()
        else:
            self.trim(self.settings.music_copies_gb * 1024**3)

    def _make_all(self) -> None:
        with self._sessions() as db:
            songs = list(_folder_songs(db))
        for audio_id in songs:
            if self._target(audio_id).is_file():
                continue
            with self._sessions() as db:
                if self._stop.is_set() or not is_ahead(db):
                    return
            if not paths.has_space(self.settings):
                logger.warning("Not enough free space to go on with the AAC copies")
                return
            try:
                self._start(audio_id).result()
            except (AppError, media.MediaError):
                logger.warning("No AAC copy of %s in advance", audio_id)

    def trim(self, limit: float) -> None:
        """Delete the copies that nobody used for the longest time until the others fit in `limit` bytes."""
        with self._lock:
            self._new_bytes = 0
        with self._sessions() as db:
            songs = list(_folder_songs(db))
        found: list[tuple[float, int, str]] = []
        for audio_id in songs:
            with contextlib.suppress(FileNotFoundError):
                info = self._target(audio_id).stat()
                found.append((max(info.st_atime, info.st_mtime), info.st_size, audio_id))
        size = sum(entry[1] for entry in found)
        newest = time.time() - KEEP_S
        for used_at, own_size, audio_id in sorted(found):
            if size <= limit or used_at > newest or self._stop.is_set():
                return
            with self._sessions() as db:
                if originals.locate(db, self.settings, audio_id) is None:
                    continue
            self._target(audio_id).unlink(missing_ok=True)
            size -= own_size


def _use(file: Path) -> bool:
    """Whether it is there. Notes that it is used: most systems do not do that with every reading."""
    try:
        modified = file.stat().st_mtime_ns
        os.utime(file, ns=(time.time_ns(), modified))
    except FileNotFoundError:
        return False
    except OSError:
        # Of another user, or on a disk that is only readable now. It can be played all the same.
        return file.is_file()
    return True
