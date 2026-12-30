"""Download worker and processing pipeline.

A background loop claims queued job items, downloads the audio, converts it to fast-start m4a, measures
loudness, makes covers and marks the track `ready`. Blocking work (yt-dlp, ffmpeg, pipeline DB writes) runs
in threads via `asyncio.to_thread`; each thread uses its own session from the sessionmaker. Transient
download errors re-queue the item with a backoff (`next_attempt_at`), and `recover()` resets items
interrupted by a restart."""

import asyncio
import contextlib
import logging
import shutil
import threading
import time
from collections.abc import Callable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor, wait
from datetime import datetime, timedelta
from functools import partial
from pathlib import Path
from typing import Any, Literal, Protocol, cast

from sqlalchemy import func, or_, select, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.exc import InvalidRequestError
from sqlalchemy.orm import Session, object_session, sessionmaker

from homejam import m4a, media, originals, paths
from homejam.catalog import (
    delete_fingerprints,
    delete_orphans,
    get_or_create_album,
    get_or_create_artist,
    own_files,
    reindex_tracks,
    set_guests,
)
from homejam.config import Settings
from homejam.copies import COPY_KBPS, is_ahead
from homejam.cover_color import set_cover_color
from homejam.cuts import Cut, set_cut
from homejam.downloader import (
    BLOCK_CODES,
    NEEDS_SERVER,
    TRANSIENT_CODES,
    Downloader,
    DownloadError,
    DownloadResult,
    ProgressCallback,
    ServerBlocked,
)
from homejam.events import Event, EventPublisher, track_event
from homejam.file_view import FileView
from homejam.importer import JobItemOut, job_event, move_spotify_matches, refresh_job
from homejam.metadata import extract_metadata
from homejam.models import (
    KEPT_RADIO_URL,
    RADIO_JOB_URL,
    ImportJob,
    ImportJobItem,
    Track,
    set_server_state,
    utcnow,
)
from homejam.schemas import SourceAudio
from homejam.uploads import UPLOAD_JOB_URL, delete_unneeded, recording_tags, restores_original
from homejam.ytdlp_admin import RestartController

logger = logging.getLogger(__name__)

# Appendix B "Events": progress updates of an item are sent at most once per second per item.
PROGRESS_PUBLISH_INTERVAL_S = 1.0
# Own music files that are not AAC.
UPLOAD_BITRATE_KBPS = 256
# More items at once wait for a thread.
MAX_THREADS = 24
# Transient errors are retried up to 3 attempts in total.
MAX_ATTEMPTS = 3
# An item that YouTube blocks again and again fails in the end, about three hours after the first time. Only
# what the server itself tried counts: a line of a node may come and go every minute.
MAX_BLOCKED_ATTEMPTS = 5
# Songs that somebody waits for have slots of their own.
MAX_URGENT = 2
# So many parts of their work run at once, besides the one of each slot.
MAX_HELPERS = 3

# What a slot is for: a song that somebody waits for, any other download, or an own file.
Slot = Literal["urgent", "download", "upload"]


class Starter(Protocol):
    """Starts work and returns the function that gives its result."""

    def __call__[T](self, work: Callable[[], T], /) -> Callable[[], T]: ...


class _CancelledError(Exception):
    """The user cancelled the item, or even deleted it, while it was loading."""


def _is_replacement(item: ImportJobItem, track: Track) -> bool:
    """An own file that takes over a track. The track keeps its old audio until that worked."""
    return track.file_path is not None and (
        item.youtube_id != track.youtube_id or restores_original(track, item.youtube_id)
    )


class Brake:
    """Stops the downloads from YouTube while it blocks the server: requests would only make the block longer.
    Every block in a row lasts longer, until a download works again. Thread-safe."""

    def __init__(self, delays: tuple[float, ...], who: str = "the server") -> None:
        self.delays = delays
        self._who = who
        self._lock = threading.Lock()
        self._blocks = 0
        self._until: datetime | None = None
        self._code = ""

    def code(self) -> str | None:
        """The error code of the block that lasts now."""
        with self._lock:
            return self._code if self._active() else None

    @property
    def testing(self) -> bool:
        """The last block is over, but nothing was loaded since."""
        with self._lock:
            return self._blocks > 0

    def pull(self, code: str, until: datetime | None = None) -> datetime:
        """YouTube blocks. Returns until when to wait; downloads that ran side by side count once. `until` is
        for a block that somebody else measures. When that is already over, nothing waits."""
        with self._lock:
            if self._until is None or not self._active():
                now = utcnow()
                if until is not None and until <= now:
                    return until
                delay = self.delays[min(self._blocks, len(self.delays) - 1)]
                if until is not None:
                    delay = (until - now).total_seconds()
                self._blocks += 1
                self._code = code
                self._until = now + timedelta(seconds=delay)
                logger.warning("YouTube blocks %s (%s), its downloads wait %.0f s", self._who, code, delay)
            return self._until

    def loaded(self) -> None:
        """A download worked. One that began before the block says nothing."""
        with self._lock:
            if not self._active():
                self._blocks = 0

    def until(self) -> datetime | None:
        """When the block that lasts now is over."""
        with self._lock:
            return self._until if self._active() else None

    def release(self) -> None:
        with self._lock:
            self._blocks = 0
            self._until = None

    def _active(self) -> bool:
        return self._until is not None and utcnow() < self._until


class Worker:
    """Claims queued items and processes them with at most `max_parallel_downloads` downloads and
    `max_parallel_uploads` own files in flight.

    `get_downloader` is called per item so tests can swap `app.state.downloader` after startup.
    `retry_delays` is public so tests can shorten the backoff between transient-error retries."""

    def __init__(
        self,
        sessionmaker: sessionmaker[Session],
        settings: Settings,
        get_downloader: Callable[[], Downloader],
        events: EventPublisher,
        *,
        restart: RestartController | None = None,
        more_downloads: Callable[[], int] = lambda: 0,
        retry_delays: tuple[float, ...] = (10, 60),
        block_delays: tuple[float, ...] = (15 * 60, 30 * 60, 60 * 60),
        poll_interval: float = 1.0,
    ) -> None:
        self._sessionmaker = sessionmaker
        self._settings = settings
        self._get_downloader = get_downloader
        self._events = events
        self._restart = restart
        self._more_downloads = more_downloads
        # Of its own: most of the time an item waits, and the threads of the event loop are few on a small
        # computer.
        self._threads = ThreadPoolExecutor(MAX_THREADS, thread_name_prefix="worker")
        self._poll_interval = poll_interval
        self._loop: asyncio.AbstractEventLoop | None = None
        self._wakeup = asyncio.Event()
        self.retry_delays = retry_delays
        self.brake = Brake(block_delays)
        # Hears of every track the worker is done with, also of borrowed ones, which have no event. Another
        # thread may look at it at the same time.
        self.on_loaded: Callable[[int], None] = lambda _track_id: None
        self.error_pause = 5.0
        # Claimed items that a thread works on.
        self._running: set[int] = set()
        # Tracks that somebody waits for right now. After a restart nobody does.
        self._urgent: set[int] = set()
        # A song that a node has from another server (`node_music.py`); set by the app.
        self.already_there: Callable[[str, Path], DownloadResult | None] = lambda _id, _folder: None
        self._pool = ThreadPoolExecutor(MAX_HELPERS, thread_name_prefix="media")

    async def run(self) -> None:
        """Process items until cancelled: fill the free slots, then wait for a finished item, `wake()` or
        `poll_interval` seconds. An error, such as a database that is busy for too long, only costs a pause:
        without this loop no import would go on until the next restart."""
        self._loop = asyncio.get_running_loop()
        tasks: dict[asyncio.Task[None], Slot] = {}
        stranded = False
        try:
            while True:
                self._wakeup.clear()
                try:
                    if stranded:
                        await asyncio.to_thread(self.release_stranded)
                        stranded = False
                    await self._start_items(tasks)
                except Exception:
                    logger.exception("The worker could not start items")
                    stranded = True
                    await asyncio.sleep(self.error_pause)
                self._maybe_exit(len(tasks))
                wakeup = asyncio.create_task(self._wakeup.wait())
                try:
                    await asyncio.wait(
                        [*tasks, wakeup], timeout=self._poll_interval, return_when=asyncio.FIRST_COMPLETED
                    )
                finally:
                    wakeup.cancel()
                for task in [task for task in tasks if task.done()]:
                    del tasks[task]
                    exception = task.exception()
                    if exception is not None:
                        logger.error("Worker item task failed", exc_info=exception)
                        stranded = True
                self._maybe_exit(len(tasks))
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    async def run_until_idle(self) -> None:
        """Process until nothing is claimable and nothing runs, with the same limits as `run` (tests)."""
        self._loop = asyncio.get_running_loop()
        tasks: dict[asyncio.Task[None], Slot] = {}
        while True:
            await self._start_items(tasks)
            self._maybe_exit(len(tasks))
            if not tasks:
                return
            finished, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in finished:
                del tasks[task]
                task.result()

    def wake(self) -> None:
        """Thread-safe and never raises: hand the wakeup to the loop; a no-op before `run` bound one or
        once the bound loop is closed."""
        loop = self._loop
        if loop is not None:
            with contextlib.suppress(RuntimeError):
                loop.call_soon_threadsafe(self._wakeup.set)

    def hurry(self, track_id: int) -> None:
        """Somebody waits for this track: it is loaded before everything else, whatever import it is from."""
        self._urgent.add(track_id)
        self.wake()

    def release_brake(self, *, only_nodes: bool = False) -> None:
        """Try YouTube again at once, because something changed, such as the cookies. `only_nodes`: the server
        is still blocked, so what the nodes could not load goes on waiting for it."""
        self.brake.release()
        waiting = update(ImportJobItem).where(
            ImportJobItem.status == "queued", ImportJobItem.error_code.in_(BLOCK_CODES)
        )
        if only_nodes:
            waiting = waiting.where(ImportJobItem.error.is_distinct_from(NEEDS_SERVER))
        with self._sessionmaker() as db:
            db.execute(waiting.values(next_attempt_at=None))
            db.commit()
        self.wake()

    def recover(self) -> int:
        """Restart recovery: items left `downloading`/`processing` go back to
        `queued` with no scheduled attempt and progress 0, their tracks to `pending`, and the affected jobs
        refreshed. The attempt that the restart ended does not count: it says nothing about the song. Returns
        the number of items reset; called at startup before the worker runs."""
        with self._sessionmaker() as db:
            items = db.scalars(
                select(ImportJobItem).where(ImportJobItem.status.in_(("downloading", "processing")))
            ).all()
            for item in items:
                item.status = "queued"
                item.attempts = max(item.attempts - 1, 0)
                item.next_attempt_at = None
                item.progress = 0.0
                if item.track_id is not None:
                    track = db.get(Track, item.track_id)
                    if track is not None:
                        track.status = "ready" if _is_replacement(item, track) else "pending"
                job = db.get(ImportJob, item.job_id)
                if job is not None:
                    refresh_job(job)
            db.commit()
        if items:
            logger.info("Recovered %s interrupted job items after restart", len(items))
        return len(items)

    def release_stranded(self) -> None:
        """Items that were claimed, but that nobody works on after an error: they are tried again later like
        after a transient error, or fail for good after the last attempt."""
        with self._sessionmaker() as db:
            items = db.scalars(
                select(ImportJobItem).where(
                    ImportJobItem.status.in_(("downloading", "processing")),
                    ImportJobItem.id.not_in(self._running),
                )
            ).all()
            for item in items:
                job = db.get(ImportJob, item.job_id)
                track = db.get(Track, item.track_id) if item.track_id is not None else None
                if job is not None:
                    self._fail(db, item, track, job, "unknown_error", "Unexpected worker error")

    def claim_next(self, own_files: bool | None = None, *, urgent: bool = False) -> int | None:
        """Claim the next queued item in one transaction: item `downloading`, attempts + 1,
        progress 0, its track `downloading`, job `running`. Items of single-track jobs, also the next songs of
        a radio that plays, come before the other songs of radios, these before kept radios, and these before
        albums, artists and playlists, so a large import never blocks a single song or a radio that plays.
        `own_files` limits the claim to own files or to downloads, `urgent` to what `hurry` named. The guarded
        UPDATE keeps two claims from getting the same item; returns the item id, or None when nothing is
        claimable. While YouTube blocks the server only what does not need it is claimed, and songs of radios:
        they fail at once, so that the radio says what is wrong and tries again by itself."""
        with self._sessionmaker() as db:
            now = utcnow()
            hurried = ImportJobItem.track_id.in_(tuple(self._urgent))
            statement = (
                select(ImportJobItem.id)
                .join(ImportJob, ImportJob.id == ImportJobItem.job_id)
                .where(
                    ImportJobItem.status == "queued",
                    or_(ImportJobItem.next_attempt_at.is_(None), ImportJobItem.next_attempt_at <= now),
                )
                .order_by(
                    # These have their own slots, and must not take the others from everybody else.
                    func.coalesce(hurried, False),
                    ImportJob.type != "video",
                    ImportJob.url != RADIO_JOB_URL,
                    ~ImportJob.url.startswith(KEPT_RADIO_URL, autoescape=True),
                    ImportJobItem.id,
                )
                .limit(1)
            )
            if urgent:
                statement = statement.where(hurried)
            if own_files is not None:
                is_own_file = ImportJob.url == UPLOAD_JOB_URL
                statement = statement.where(is_own_file if own_files else ~is_own_file)
            if self.brake.code() is not None:
                statement = statement.where(
                    or_(
                        ImportJob.url.in_((UPLOAD_JOB_URL, RADIO_JOB_URL)),
                        ImportJobItem.track_id.in_(select(Track.id).where(Track.soundcloud_url.is_not(None))),
                    )
                )
            item_id = db.scalar(statement)
            if item_id is None:
                if urgent:
                    self._forget_urgent(db)
                return None
            claimed = db.execute(
                update(ImportJobItem)
                .where(ImportJobItem.id == item_id, ImportJobItem.status == "queued")
                .values(status="downloading", attempts=ImportJobItem.attempts + 1, progress=0.0)
            )
            if not cast(CursorResult[Any], claimed).rowcount:
                return None
            item = db.get(ImportJobItem, item_id)
            job = db.get(ImportJob, item.job_id) if item is not None else None
            if item is None or job is None:
                return None
            if item.track_id is not None:
                track = db.get(Track, item.track_id)
                if track is not None:
                    track.status = "downloading"
            refresh_job(job)
            db.commit()
            self._publish_item(job, item)
            self._publish_job(job)
            return item_id

    def _forget_urgent(self, db: Session) -> None:
        """Tracks that were deleted or cancelled."""
        known = tuple(self._urgent)
        coming = ImportJobItem.status.in_(("queued", "downloading", "processing"))
        rows = db.scalars(
            select(ImportJobItem.track_id).where(ImportJobItem.track_id.in_(known), coming)
        ).all()
        self._urgent -= set(known) - set(rows)

    async def _in_thread(self, item_id: int) -> None:
        await asyncio.get_running_loop().run_in_executor(self._threads, self._process, item_id)

    def _process(self, item_id: int) -> None:
        try:
            self.process_item(item_id)
        finally:
            self._running.discard(item_id)

    def process_item(self, item_id: int) -> None:
        """Download and process one claimed item: m4a, loudness, covers, track `ready`. Items
        of own files take the uploaded file instead of a download. Always deletes
        the work directory; transient errors re-queue the item with a backoff."""
        work_dir = paths.tmp_dir(self._settings) / str(item_id)
        with self._sessionmaker() as db:
            item = db.get(ImportJobItem, item_id)
            job = db.get(ImportJob, item.job_id) if item is not None else None
            if item is None or job is None:
                return
            track_id = item.track_id
            track = db.get(Track, track_id) if track_id is not None else None
            try:
                with self._helpers(track) as start:
                    self._load(db, item, job, track, work_dir, start)
            except _CancelledError:
                logger.info("Item %s was cancelled", item_id)
            except DownloadError as exc:
                blocked = exc if isinstance(exc, ServerBlocked) else None
                self._fail(db, item, track, job, exc.code, exc.detail, blocked)
            except media.MediaError:
                # ffmpeg diagnostics can contain local paths and embedded tags.
                logger.warning("Media processing failed for item %s", item_id)
                self._fail(db, item, track, job, "processing_failed", "Could not process the media file")
            except Exception:
                logger.exception("Worker failed to process item %s", item_id)
                # After an error of the database nothing else works in the same transaction.
                db.rollback()
                self._fail(db, item, track, job, "unknown_error", "Unexpected worker error")
            finally:
                shutil.rmtree(work_dir, ignore_errors=True)
        if track_id is not None:
            self.on_loaded(track_id)

    @contextlib.contextmanager
    def _helpers(self, track: Track | None) -> Iterator[Starter]:
        """Starts parts of the work next to each other when somebody waits for the track. Otherwise each part
        runs when its result is wanted: a small server has little memory for many programs at once. At the end
        nothing runs any more, so no helper writes files of a song that is gone."""
        started: list[Future[Any]] = []

        def start[T](work: Callable[[], T]) -> Callable[[], T]:
            if track is None or track.id not in self._urgent:
                return work
            future = self._pool.submit(work)
            started.append(future)
            return future.result

        try:
            yield start
        finally:
            wait(started)

    def _load(
        self,
        db: Session,
        item: ImportJobItem,
        job: ImportJob,
        track: Track | None,
        work_dir: Path,
        start: Starter,
    ) -> None:
        if not paths.has_space(self._settings):
            raise DownloadError("storage_full", "Not enough free space for another file")
        work_dir.mkdir(parents=True, exist_ok=True)
        result: DownloadResult | None = None
        if job.url == UPLOAD_JOB_URL:
            source, thumbnail, uploaded = self._open_upload(db, item, work_dir)
            source_info = uploaded.audio
            recording_id, isrc = recording_tags(uploaded.tags)
        else:
            result = self._download(item, track, work_dir)
            source, thumbnail = result.audio_path, result.thumbnail_path
            source_info = media.probe_audio(source)
            recording_id, isrc = None, None
        if not self._advance(db, item, "processing"):
            raise _CancelledError
        if track is not None:
            track.status = "processing"
        db.commit()
        self._publish_item(job, item)
        if track is not None:
            self._publish_track(track)

        quality = start(partial(source_info.source, source))
        # A file of a user that can be sent as it is, only without its tags, needs no other one. Of a lossless
        # one `copies.py` makes the AAC file when somebody needs it.
        later = False
        aac: FileView | None = None
        source_audio: SourceAudio | None = None
        if result is None:
            source_audio = quality()
            aac = m4a.view(source) if source_audio.codec == "aac" else None
            later = aac is not None or (source_audio.flac and not is_ahead(db))
        covers = start(partial(self._make_covers, item.youtube_id, thumbnail))
        loudness: Callable[[], float] | None = None
        known_loudness: float | None = None
        audio_rel = paths.audio_rel_path(item.youtube_id)
        final_audio = paths.absolute(self._settings, audio_rel)
        audio_path = final_audio
        restoring = track is not None and restores_original(track, item.youtube_id)
        known: Path | None = None
        if restoring or self._is_in_use(db, item, track, cuts=True):
            known = self._find_aac(db, item.youtube_id)
        if known is not None:
            # Keep a playable AAC file and its stable URL during a restoration or shared import.
            later, aac = False, None
            audio_path = known
        elif later:
            audio_path = source
        elif result is None:
            audio_path = work_dir / "compatibility.m4a"
            media.to_m4a(source, audio_path, UPLOAD_BITRATE_KBPS, info=source_info)
        elif track is not None and track.source_id is not None:
            whole = self._find_aac(db, track.source_id)
            if whole is None:
                whole = paths.absolute(self._settings, paths.audio_rel_path(track.source_id))
                media.to_m4a(source, whole, info=source_info)
            media.cut_audio(whole, audio_path, track.cut_start_ms or 0, track.cut_end_ms)
        else:
            if source_info.codec == "aac":
                # Its packets are only copied, so the result is as loud. A node has measured it already.
                known_loudness = result.loudness
                if known_loudness is None:
                    loudness = start(partial(media.measure_loudness, source))
            media.to_m4a(source, audio_path, info=source_info)
        info = source_info if later else media.probe_audio(audio_path)
        if known_loudness is not None:
            lufs = known_loudness
        else:
            lufs = loudness() if loudness is not None else media.measure_loudness(audio_path)
        old_files: list[Path] = []
        source_id = item.youtube_id
        cut = None
        if result is not None and track is not None and track.source_id:
            source_id = track.source_id
            cut = Cut(start_ms=track.cut_start_ms or 0, end_ms=track.cut_end_ms)
        source_audio = source_audio or quality()
        if result is not None and source_audio.codec == "aac":
            # Its packets were only copied, so there is nothing more in the file that was loaded.
            prepared = originals.PreparedSource(source_audio, [])
        else:
            prepared = originals.prepare(
                db,
                self._settings,
                source,
                source_id,
                source_audio,
                work_dir,
                item.youtube_id,
                cut,
                keeps_bytes=result is None,
            )
        if audio_path not in (final_audio, known) and not later:
            prepared.files.append((audio_path, final_audio))
        has_cover = covers()
        # Recheck after the conversions. Only install complete files while we own the job.
        if not self._advance(db, item, "processing"):
            raise _CancelledError
        prepared.install()
        if track is not None and track.youtube_id != item.youtube_id:
            old_files = own_files(db, self._settings, [track])
            self._take_over(db, item, track)
        if track is not None:
            track.status = "ready"
            track.file_path = audio_rel
            track.file_size = aac.size if aac is not None else None if later else info.size_bytes
            track.source_audio = prepared.audio.model_dump()
            track.recording_id = recording_id or track.recording_id
            track.isrc = isrc or track.isrc
            # What `/stream` sends, also when that file does not exist yet.
            track.codec = "aac" if later else info.codec
            track.bitrate = COPY_KBPS if later and aac is None else info.bitrate_kbps
            track.duration_s = info.duration_s
            track.loudness_lufs = lufs
            track.gain_db = media.gain_for(lufs)
            # One that somebody chose meanwhile, or that the track had before, stays.
            db.refresh(track, ["cover_id"])
            if track.cover_id is None and has_cover:
                track.cover_id = item.youtube_id
            set_cover_color(self._settings, track)
            track.error_code = None
            track.error = None
            if track.needs_metadata and result is not None:
                self._apply_full_metadata(db, track, result)
        item.status = "done"
        item.progress = 1.0
        item.error_code = None
        item.error = None
        if result is not None:
            set_server_state(db, "last_download_success_at", utcnow().isoformat())
        refresh_job(job)
        db.commit()
        kept = own_files(db, self._settings, [track]) if track is not None and old_files else []
        for path in set(old_files) - set(kept):
            path.unlink(missing_ok=True)
        if result is None:
            delete_unneeded(db, self._settings, [item.youtube_id])
        if track is not None:
            self._publish_track(track)
        self._publish_item(job, item)
        self._publish_job(job)

    def _advance(self, db: Session, item: ImportJobItem, status: str) -> bool:
        """The next status of a claimed item, or False when it was cancelled meanwhile. The guarded UPDATE
        keeps a cancellation from being overwritten; the caller commits."""
        advanced = db.execute(
            update(ImportJobItem)
            .where(ImportJobItem.id == item.id, ImportJobItem.status.in_(("downloading", "processing")))
            .values(status=status)
        )
        return bool(cast(CursorResult[Any], advanced).rowcount)

    def _download(self, item: ImportJobItem, track: Track | None, work_dir: Path) -> DownloadResult:
        downloader = self._get_downloader()
        report = self._progress_callback(item.id)
        urgent = item.track_id in self._urgent
        if track is not None and track.soundcloud_url is not None:
            return downloader.download_url(track.soundcloud_url, work_dir, report, urgent=urgent)

        def progress(value: float) -> None:
            if value == 0.0:  # The block may have begun during the pause before the download.
                self._check_brake()
            report(value)

        video_id = track.source_id if track is not None and track.source_id is not None else item.youtube_id
        if track is not None and track.private_to is None and not track.needs_metadata:
            found = self.already_there(video_id, work_dir)
            if found is not None:
                return found
        self._check_brake()
        result = downloader.download(video_id, work_dir, progress, urgent=urgent)
        self.brake.loaded()
        return result

    def _check_brake(self) -> None:
        code, until = self.brake.code(), self.brake.until()
        if code is not None:
            # It may have ended between the two.
            raise ServerBlocked(code, until=until or utcnow())

    def _open_upload(
        self, db: Session, item: ImportJobItem, work_dir: Path
    ) -> tuple[Path, Path | None, media.UploadInfo]:
        """The uploaded file, or the one in a music folder, and its cover: the embedded one, else the picture
        next to a file in a folder."""
        source = paths.absolute(self._settings, paths.upload_rel_path(item.youtube_id))
        beside: Path | None = None
        if not source.is_file():
            foreign = originals.locate_foreign(db, self._settings, item.youtube_id)
            if foreign is None:
                raise media.MediaError("The uploaded file no longer exists")
            source = foreign
            beside = originals.find_cover(foreign)
        uploaded = media.probe_upload(source)
        stream = uploaded.cover_stream
        if stream is None:
            return source, beside, uploaded
        cover = work_dir / "cover.png"
        try:
            media.extract_cover(source, stream, cover)
        except media.MediaError:
            logger.warning("Unreadable cover in the file of item %s", item.id, exc_info=True)
            return source, beside, uploaded
        return source, cover, uploaded

    def _find_aac(self, db: Session, audio_id: str) -> Path | None:
        """The file of the AAC audio, maybe with tags."""
        found = originals.playable(db, self._settings, audio_id)
        return found.path if isinstance(found, FileView) else found

    def _is_in_use(
        self, db: Session, item: ImportJobItem, track: Track | None, *, cuts: bool = False
    ) -> bool:
        """Another track plays from the file of this source, with `cuts` also a part of it. The source is
        loaded all the same: an import that is done at once would tell that somebody else has the song."""
        same = Track.youtube_id == item.youtube_id
        if cuts:
            same = same | (Track.source_id == item.youtube_id)
        other = select(Track.id).where(same, Track.status == "ready")
        if track is not None:
            other = other.where(Track.id != track.id)
        return db.scalar(other.limit(1)) is not None

    def _take_over(self, db: Session, item: ImportJobItem, track: Track) -> None:
        """The own file of `item` becomes the source of an existing track. Metadata and cover stay, but
        what identified the old recording does not belong to the new one."""
        if track.private_to is None:
            move_spotify_matches(db, track.youtube_id, item.youtube_id)
        set_cut(track, item.youtube_id, None)
        delete_fingerprints(db)
        track.soundcloud_url = None
        track.recording_id = None
        track.isrc = None
        track.uploaded = True
        track.needs_metadata = False
        track.source_title = item.title

    def _maybe_exit(self, active_items: int) -> None:
        """Exit gracefully once a requested restart is pending and nothing is running."""
        if self._restart is not None:
            self._restart.maybe_exit(active_items)

    async def _start_items(self, tasks: dict[asyncio.Task[None], Slot]) -> None:
        """Fill the free slots. `tasks` maps each running item to its slot: own files, downloads and
        songs that somebody waits for never wait for each other."""
        if self._restart is not None and self._restart.pending:
            return
        if self.brake.code() is not None and self._more_downloads() > 0:
            # Every line was blocked, and now one is free again.
            await asyncio.to_thread(self.release_brake, only_nodes=True)
        # After a block one download shows whether it is over.
        testing = self.brake.testing
        limits: dict[Slot, int] = {
            "urgent": MAX_URGENT if self._urgent else 0,
            "download": self._settings.max_parallel_downloads + self._more_downloads(),
            "upload": self._settings.max_parallel_uploads,
        }
        for slot, limit in limits.items():
            while (running := list(tasks.values())).count(slot) < limit:
                if testing and slot != "upload" and len(running) > running.count("upload"):
                    break
                item_id = await asyncio.to_thread(self.claim_next, slot == "upload", urgent=slot == "urgent")
                if item_id is None:
                    break
                self._running.add(item_id)
                task = asyncio.create_task(self._in_thread(item_id))
                tasks[task] = slot

    def _progress_callback(self, item_id: int) -> ProgressCallback:
        """Writes `item.progress` and publishes a `job_item` event at most once per second per item,
        always at 1.0. Each call uses its own short-lived session. Raises
        `_CancelledError` through the downloader when the item was cancelled."""
        last_publish = 0.0

        def on_progress(progress: float) -> None:
            nonlocal last_publish
            now = time.monotonic()
            if progress < 1.0 and now - last_publish < PROGRESS_PUBLISH_INTERVAL_S:
                return
            last_publish = now
            if not paths.has_space(self._settings):
                raise DownloadError("storage_full", "Not enough free space for another file")
            with self._sessionmaker() as db:
                updated = db.execute(
                    update(ImportJobItem)
                    .where(ImportJobItem.id == item_id, ImportJobItem.status == "downloading")
                    .values(progress=progress)
                )
                db.commit()
                if not cast(CursorResult[Any], updated).rowcount:
                    raise _CancelledError
                item = db.get(ImportJobItem, item_id)
                job = db.get(ImportJob, item.job_id) if item is not None else None
                if item is None or job is None:
                    return
                self._publish_item(job, item)

        return on_progress

    def _make_covers(self, youtube_id: str, thumbnail_path: Path | None) -> bool:
        """600 px and 120 px square JPEG covers; False without a picture. A failure is only logged."""
        if thumbnail_path is None or not thumbnail_path.exists():
            return False
        try:
            media.make_covers(
                thumbnail_path,
                paths.absolute(self._settings, paths.cover_rel_path(youtube_id, 600)),
                paths.absolute(self._settings, paths.cover_rel_path(youtube_id, 120)),
            )
        except Exception:
            logger.warning("Cover creation failed for %s", youtube_id, exc_info=True)
            return False
        return True

    def _apply_full_metadata(self, db: Session, track: Track, result: DownloadResult) -> None:
        """Re-derive title, artist, album and year from the full info after the download and clear the
        flag; tracks without the flag keep their metadata, so user edits are
        never overwritten."""
        metadata = extract_metadata(result.info.raw)
        track.title = metadata.title
        artist = get_or_create_artist(db, metadata.artist)
        track.artist = artist
        track.album = (
            get_or_create_album(db, artist, metadata.album, metadata.year) if metadata.album else None
        )
        track.year = metadata.year
        track.needs_metadata = False
        # What the source did not say may be known from the list that the song came from.
        guests = metadata.guests if metadata.guests is not None else [artist.name for artist in track.guests]
        set_guests(db, track, guests)
        track.needs_guests = metadata.guests is None and not guests
        delete_orphans(db)
        reindex_tracks(db, [track.id])

    def _fail(
        self,
        db: Session,
        item: ImportJobItem,
        track: Track | None,
        job: ImportJob,
        code: str,
        message: str,
        blocked: ServerBlocked | None = None,
    ) -> None:
        is_radio = job.url == RADIO_JOB_URL
        is_soundcloud = track is not None and track.soundcloud_url is not None
        if is_radio and blocked is not None and blocked.node_code is not None:
            # It takes another song at once instead of waiting for this one or trying it again.
            code = blocked.node_code
        elif code in BLOCK_CODES and not is_soundcloud:
            until = blocked.until if blocked is not None else None
            if blocked is None or self._more_downloads() <= 0:
                # Nobody else can go on either. The server is asked again as soon as its own pause is over.
                pause = self.brake.pull(code, until)
                until = until or pause
            uncounted = blocked is not None and not blocked.asked
            # A radio says what is wrong and tries again by itself.
            if not is_radio and (uncounted or item.attempts < MAX_BLOCKED_ATTEMPTS):
                if uncounted:
                    item.attempts -= 1
                # A bit later than the others, in case YouTube blocks only this video.
                now = utcnow()
                next_attempt = max(until or now, now) + timedelta(minutes=1)
                self._requeue_for_retry(db, item, track, job, code, message, next_attempt)
                return
        elif code in TRANSIENT_CODES | BLOCK_CODES and item.attempts < MAX_ATTEMPTS:
            next_attempt = utcnow() + timedelta(seconds=self.retry_delays[item.attempts - 1])
            self._requeue_for_retry(db, item, track, job, code, message, next_attempt)
            return
        if not self._advance(db, item, "failed"):
            return
        item.error_code = code
        item.error = message
        if track is not None and _is_replacement(item, track):
            track.status = "ready"
        elif track is not None:
            track.status = "failed"
            track.error_code = code
            track.error = message
        refresh_job(job)
        db.commit()
        if track is not None:
            self._publish_track(track)
        self._publish_item(job, item)
        self._publish_job(job)

    def _requeue_for_retry(
        self,
        db: Session,
        item: ImportJobItem,
        track: Track | None,
        job: ImportJob,
        code: str,
        message: str,
        next_attempt: datetime,
    ) -> None:
        """A transient error with attempts left: item back to `queued` until `next_attempt`,
        its error kept for display, track back to `pending`. The job stays active, so no `job` event."""
        if not self._advance(db, item, "queued"):
            return
        item.next_attempt_at = next_attempt
        item.error_code = code
        item.error = message
        if track is not None:
            track.status = "ready" if _is_replacement(item, track) else "pending"
        db.commit()
        self._publish_item(job, item)
        if track is not None:
            self._publish_track(track)

    def _publish_item(self, job: ImportJob, item: ImportJobItem) -> None:
        if job.url == RADIO_JOB_URL:
            return  # `radio.py` tells the user about its songs.
        self._events.publish(
            Event(
                type="job_item",
                data={"job_id": job.id, "item": JobItemOut.model_validate(item).model_dump(mode="json")},
                user_id=job.user_id,
                private=job.private,
            )
        )

    def _publish_job(self, job: ImportJob) -> None:
        if job.url != RADIO_JOB_URL:
            self._events.publish(job_event(job))

    def _publish_track(self, track: Track) -> None:
        if track.status in ("ready", "failed"):
            self._urgent.discard(track.id)
            db = object_session(track)
            try:
                if db is not None:
                    # Somebody may have kept a borrowed song while it was loading.
                    db.refresh(track, ["temporary_until", "private_to"])
            except InvalidRequestError:
                return  # deleted
        if track.temporary_until is None:
            self._events.publish(track_event(track))
