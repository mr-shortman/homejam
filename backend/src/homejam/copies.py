"""The AAC audio of every song, and the copies that lossless ones need for it, made when somebody needs them.

A song that is AAC has one file, which is sent without its tags (`originals.playable`). Of a lossless one most
devices play the FLAC file. Offline files, parties, speakers and browsers without FLAC need AAC, but only of
the songs they play. So a song gets its copy with the first request for it, and of all copies only those that
were used last stay. An admin can choose to have all of them in advance instead.

A copy is whole before it is sent: players ask for parts of the file and have to know its size. It lies where
the AAC file of every other song lies, so nobody else has to know about it. Copies are only deleted while the
original can be read, because otherwise the song would be lost."""

import asyncio
import contextlib
import logging
import os
import secrets
import shutil
import threading
import time
from collections.abc import Callable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, sessionmaker

from homejam import media, originals, paths
from homejam.config import Settings, has_audio_dir
from homejam.downloader import Downloader, DownloadError
from homejam.duplicates import remove_duplicates
from homejam.errors import AppError
from homejam.file_view import FileView
from homejam.folder_sizes import folder_bytes
from homejam.models import LibraryFile, Track, get_server_state, set_server_state
from homejam.node_music import DELETING, MAX_SONG_BYTES, NodeMusic, copies_by_place

logger = logging.getLogger(__name__)

COPY_KBPS = 256
# In `server_state`: "1" when an admin wants all copies in advance.
_AHEAD = "music_copies_ahead"
# One that was used this recently may still be playing.
KEEP_S = 3600
_LIMIT = "music_limit_gb"
INTERVAL_S = 3600
# Look for old copies again after so many new bytes, not only every hour: a long playlist may be downloaded.
TRIM_AFTER_BYTES = 512 * 1024**2
# Requests that wait keep a thread of the server busy, and everything else needs those as well.
MAX_WAITING = 12


def is_ahead(db: Session) -> bool:
    return get_server_state(db, _AHEAD) == "1"


def _lossless_songs(db: Session, only: str | None = None) -> dict[str, int]:
    """By the id of their whole audio, with their length in seconds. `only`: this one."""
    whole = func.coalesce(Track.source_id, Track.youtube_id)
    statement = (
        select(whole, Track.source_audio, Track.duration_s)
        .where(Track.source_audio.is_not(None), Track.status == "ready")
        .order_by(Track.id)
    )
    if only is not None:
        statement = statement.where(or_(Track.youtube_id == only, Track.source_id == only))
    rows = db.execute(statement)
    return {audio_id: duration_s or 0 for audio_id, audio, duration_s in rows if audio and audio["flac"]}


def expected_bytes(db: Session) -> int:
    """What the copies of all songs need."""
    return sum(_lossless_songs(db).values()) * COPY_KBPS * 1000 // 8


class Copies:
    def __init__(self, settings: Settings, sessions: sessionmaker[Session]) -> None:
        self.settings = settings
        self._sessions = sessions
        self._lock = threading.Lock()
        self._making: dict[str, Future[Path | FileView]] = {}
        self._places = threading.BoundedSemaphore(MAX_WAITING)
        self._pool = ThreadPoolExecutor(max(1, settings.max_parallel_uploads), thread_name_prefix="copies")
        self._new_bytes = 0
        # Songs that nodes keep (`node_music.py`), and the way to load one again; set by the app.
        self.nodes: NodeMusic | None = None
        self.downloader: Callable[[], Downloader] | None = None
        self._stop = threading.Event()
        self._wakeup = asyncio.Event()
        self._loop: asyncio.AbstractEventLoop | None = None

    # --- for the players ----------------------------------------------------------------------------------

    def audio(self, audio_id: str) -> Path | FileView:
        """The AAC audio as a listener may get it. Makes a copy when there is none, which takes seconds: the
        caller gives its database connection back before."""
        return self._wait_for(audio_id, self._target(audio_id))

    def path(self, audio_id: str) -> Path:
        """The same for ffmpeg. The file may have tags, so nobody gets it."""
        found = self.audio(audio_id)
        return found if isinstance(found, Path) else found.path

    def flac(self, audio_id: str) -> Path | FileView:
        """The lossless file, brought back from a node. Only for a song whose file is not here any more."""
        return self._wait_for(audio_id, paths.absolute(self.settings, paths.flac_rel_path(audio_id)))

    def bring_home(self, audio_id: str) -> None:
        """Fetch what only nodes have of a song. Refuses while none of them can bring it."""
        # The lossless file first: the other one can be made of it.
        for kind, make in (("flac", paths.flac_rel_path), ("aac", paths.audio_rel_path)):
            with self._sessions() as db:
                if self.nodes is None or not self.nodes.is_only_there(db, audio_id, kind):
                    continue
            try:
                self._wait_for(audio_id, paths.absolute(self.settings, make(audio_id)))
            except AppError as exc:
                if exc.code != "track_not_found":
                    raise
                raise AppError(503, "track_on_nodes", "No node can bring this song at the moment") from exc

    def _look(self, audio_id: str, target: Path) -> Path | FileView | None:
        """What is here."""
        look = originals.lossless if target.suffix == ".flac" else originals.playable
        with self._sessions() as db:
            found = look(db, self.settings, audio_id)
        if found is None:
            # It may just have got another name.
            with originals.MOVING, self._sessions() as db:
                found = look(db, self.settings, audio_id)
        if found is not None:
            self._note_use(found if isinstance(found, Path) else found.path)
        return found

    def _note_use(self, file: Path) -> None:
        """Most systems do not note every reading. Nothing is written in the music folders."""
        if any(file.is_relative_to(own) for own in (self.settings.audio_dir, self.settings.library_dir)):
            # It may belong to another user, or be on a disk that is only readable now.
            with contextlib.suppress(OSError):
                os.utime(file, ns=(time.time_ns(), file.stat().st_mtime_ns))

    def _wait_for(self, audio_id: str, target: Path) -> Path | FileView:
        found = self._look(audio_id, target)
        if found is not None:
            return found
        with self._place():
            try:
                made = self._start(audio_id, target).result()
                return self._look(audio_id, target) or made
            except media.MediaError as exc:
                logger.warning("No AAC copy of %s: ffmpeg failed", audio_id)
                raise AppError(422, "processing_failed", "Could not process the media file") from exc

    def prepare(self, audio_id: str) -> None:
        """Somebody will need it soon. Does not wait."""
        with contextlib.suppress(RuntimeError):  # The server is stopping.
            self._start(audio_id, self._target(audio_id))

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

    def _start(self, audio_id: str, target: Path) -> Future[Path | FileView]:
        with self._lock:
            running = self._making.get(target.name)
            if running is None:
                running = self._pool.submit(self._make, audio_id, target)
                self._making[target.name] = running
            return running

    def _make(self, audio_id: str, target: Path) -> Path | FileView:
        try:
            found = self._look(audio_id, target)
            if found is not None:
                return found
            with self._sessions() as db:
                original = originals.locate(db, self.settings, audio_id)
            if original is None or target.suffix == ".flac":
                self._bring_back(audio_id, target)
            elif not self._fetch_lossy(audio_id, target):
                self._require_space(original.path.stat().st_size)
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
                self._making.pop(target.name, None)

    def _fetch_lossy(self, audio_id: str, target: Path) -> bool:
        """Of an MP3 file or the like the nodes may have the AAC file, which `make_room` has deleted here.
        Another one made of the original would not have the same bytes, and a player may get a part of a song
        from here and the next one from a node."""
        with self._sessions() as db:
            if self.nodes is None or audio_id in _lossless_songs(db, audio_id):
                return False
            if not self.nodes.has(db, audio_id, "aac"):
                return False
        self._require_space(MAX_SONG_BYTES // 2)
        return self.nodes.fetch(audio_id, "aac", target)

    def _require_space(self, size: int) -> None:
        if not paths.has_space(self.settings, size):
            self.trim(0)
            if not paths.has_space(self.settings, size):
                raise AppError(507, "storage_full", "No space for the audio file")

    def _bring_back(self, audio_id: str, target: Path) -> None:
        """The server has nothing of this song any more: a node may have it, or it can be loaded again."""
        if not has_audio_dir(self.settings):
            logger.error("The folder of the audio is gone. Is the disk connected?")
            raise AppError(404, "track_not_found", "Track file not found")
        with self._sessions() as db:
            is_filed = db.get(LibraryFile, audio_id) is not None
        if is_filed and originals.is_library_away(self.settings):
            # Everything in it would be loaded again, song by song.
            logger.error("The library folder is empty. Is the disk connected?")
            raise AppError(404, "track_not_found", "Track file not found")
        self._require_space(MAX_SONG_BYTES // 2)
        if self.nodes is not None:
            if self.nodes.fetch(audio_id, "flac" if target.suffix == ".flac" else "aac", target):
                return
            lossless = paths.absolute(self.settings, paths.flac_rel_path(audio_id))
            if target != lossless and (lossless.is_file() or self.nodes.fetch(audio_id, "flac", lossless)):
                media.to_m4a(lossless, target, COPY_KBPS, fast=True)
                return
        if target.suffix == ".flac" or not self._load_again(audio_id, target):
            logger.error("The audio file %s is missing", audio_id)
            raise AppError(404, "track_not_found", "Track file not found")

    def _load_again(self, audio_id: str, target: Path) -> bool:
        with self._sessions() as db:
            track = db.scalar(
                select(Track)
                .where(Track.youtube_id == audio_id, Track.source_id.is_(None), ~Track.uploaded)
                .limit(1)
            )
            url = track.soundcloud_url if track is not None else None
        if track is None or self.downloader is None:
            return False
        logger.warning("The audio file %s is missing and is loaded again", audio_id)
        work_dir = paths.tmp_dir(self.settings) / f"again-{secrets.token_hex(8)}"
        work_dir.mkdir(parents=True)
        try:
            downloader = self.downloader()
            if url is not None:
                result = downloader.download_url(url, work_dir, lambda _: None, urgent=True)
            else:
                result = downloader.download(audio_id, work_dir, lambda _: None, urgent=True)
            media.to_m4a(result.audio_path, target)
            return True
        except DownloadError as exc:
            logger.warning("It could not be loaded: %s", exc.code)
            return False
        finally:
            shutil.rmtree(work_dir, ignore_errors=True)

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
        with self._sessions() as db:
            limit = music_limit(db)
        if limit is not None:
            self.make_room(limit * 1024**3)
        remove_duplicates(self.settings, self._sessions, self._stop.is_set, unused_for_s=KEEP_S)

    def _make_all(self) -> None:
        with self._sessions() as db:
            songs = list(_lossless_songs(db))
        for audio_id in songs:
            if self._target(audio_id).is_file():
                continue
            with self._sessions() as db:
                if self._stop.is_set() or not is_ahead(db):
                    return
                if not self._has_lossless(db, audio_id):
                    # `make_room` has moved it to the nodes, and it would have to go again.
                    continue
            if not paths.has_space(self.settings):
                logger.warning("Not enough free space to go on with the AAC copies")
                return
            try:
                self._start(audio_id, self._target(audio_id)).result()
            except (AppError, media.MediaError):
                logger.warning("No AAC copy of %s in advance", audio_id)

    def _has_lossless(self, db: Session, audio_id: str) -> bool:
        made = paths.absolute(self.settings, paths.flac_rel_path(audio_id))
        return made.is_file() or originals.locate(db, self.settings, audio_id) is not None

    def trim(self, limit: float) -> None:
        """Delete the copies that nobody used for the longest time until the others fit in `limit` bytes."""
        with self._lock:
            self._new_bytes = 0
        with self._sessions() as db:
            songs = list(_lossless_songs(db))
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

    def make_room(self, limit: float) -> int:
        """Delete songs that nodes keep, those that nobody played for the longest time first, until all music
        fits in `limit` bytes. A file of a user has to be in two other places, anything else in one: it can
        be loaded again. Nodes have only an AAC copy of an MP3 file and the like, so of those that belong to a
        user the original stays. Music folders are not a part of this: nothing in them is counted or deleted,
        however seldom it is played. Returns how many bytes were freed."""
        settings = self.settings
        folders = [root.resolve() for root in settings.folders.values()]
        size = start = folder_bytes(settings.audio_dir) + folder_bytes(settings.library_dir)
        if size <= limit:
            return 0
        with self._sessions() as db:
            copies = copies_by_place(db)
            filed = {row.source_id: row.path for row in db.scalars(select(LibraryFile))}
            cut = set(db.scalars(select(Track.source_id).where(Track.source_id.is_not(None))))
            private = set(db.scalars(select(Track.youtube_id).where(Track.private_to.is_not(None))))
            rows = db.execute(
                select(Track.youtube_id, Track.uploaded, Track.source_audio).where(
                    Track.private_to.is_(None),
                    Track.temporary_until.is_(None),
                    Track.source_id.is_(None),
                    Track.status == "ready",
                )
            ).all()
        found: list[tuple[float, int, str, list[Path]]] = []
        needed: dict[str, tuple[str, int]] = {}
        for audio_id, uploaded, audio in rows:
            kind = "flac" if audio and audio["flac"] else "aac"
            needed[audio_id] = kind, 2 if uploaded else 1
            if copies.get((audio_id, kind), 0) < needed[audio_id][1] or audio_id in cut | private:
                continue
            files = [
                paths.absolute(settings, make(audio_id))
                for make in (paths.audio_rel_path, paths.flac_rel_path)
            ]
            if not uploaded or kind == "flac" or (audio and audio["codec"] == "aac"):
                files.append(paths.absolute(settings, paths.original_rel_path(audio_id)))
                if audio_id in filed:
                    files.append(settings.library_dir / filed[audio_id])
            infos = []
            for file in files:
                if any(file.resolve().is_relative_to(folder) for folder in folders):
                    continue
                with contextlib.suppress(FileNotFoundError):
                    infos.append((file, file.stat()))
            if infos:
                used_at = max(max(info.st_atime, info.st_mtime) for _, info in infos)
                own_size = sum(info.st_size for _, info in infos)
                found.append((used_at, own_size, audio_id, [file for file, _ in infos]))
        newest = time.time() - KEEP_S
        for used_at, own_size, audio_id, files in sorted(found, key=lambda entry: entry[:3]):
            if size <= limit or used_at > newest or self._stop.is_set():
                break
            kind, places = needed[audio_id]
            with DELETING, self._sessions() as db:
                # A node may just have dropped it.
                if copies_by_place(db, audio_id).get((audio_id, kind), 0) < places:
                    continue
                for file in files:
                    file.unlink(missing_ok=True)
            size -= own_size
        return start - size


def music_limit(db: Session) -> float | None:
    """So many GB of music stay on the server; None = all."""
    value = get_server_state(db, _LIMIT)
    return float(value) if value else None


def set_music_limit(db: Session, limit: float | None) -> None:
    set_server_state(db, _LIMIT, str(limit) if limit is not None else "")
