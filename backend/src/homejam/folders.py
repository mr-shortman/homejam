"""Music folders of the operator: their songs are in the library, their files stay where they are.

`MUSIC_FOLDERS` names the folders, an admin puts them into use and decides who sees the songs. Nothing here
writes into them; they may be mounted read-only. The data folder only gets what the players need: the cover,
for lossless audio that is not FLAC a FLAC file, and the AAC file, of lossless songs only when somebody needs
it (`copies.py`).

A scan compares what `folder_files` remembers with what is there. A file is recognized by its content, so it
may move; new tags change the song where they changed, so that a correction in the app stays. A file that is
gone leaves its song behind: it still plays when there is an AAC file."""

import asyncio
import logging
import os
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager, suppress
from dataclasses import asdict, dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any, Literal

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session, sessionmaker

from homejam import catalog, media, originals, paths
from homejam.config import Settings
from homejam.db import begin_write
from homejam.errors import AppError
from homejam.events import EventPublisher, changed, track_event
from homejam.importer import job_event, refresh_job
from homejam.metadata import title_with_guests
from homejam.models import (
    FolderFile,
    ImportJob,
    ImportJobItem,
    LibraryFile,
    Like,
    MusicFolder,
    Playlist,
    PlaylistTrack,
    Track,
    Upload,
    User,
    utcnow,
)
from homejam.scanner import AUDIO_SUFFIXES, MAX_JOB_SONGS
from homejam.schemas import SourceAudio
from homejam.sharing import move
from homejam.uploads import (
    FileMetadata,
    hash_file,
    import_uploads,
    new_upload,
    read_metadata,
    read_path,
)
from homejam.worker import Worker

logger = logging.getLogger(__name__)

# A file that changed this recently may still be written.
SETTLE_S = 5
# Nobody else can write while these are deleted.
DELETE_CHUNK = 200
# Reading one large file from a slow drive.
HOLD_S = 60
Problem = Literal["not_found", "overlap", "empty"]


@dataclass
class FolderState:
    """What only this run of the server knows about a folder."""

    scanning: bool = False
    problem: Problem | None = None


@dataclass
class _Found:
    """A new or changed file that was read."""

    path: str
    signature: str
    source_id: str | None = None
    audio_hash: str | None = None
    info: media.UploadInfo | None = None
    quality: SourceAudio | None = None
    metadata: FileMetadata | None = None
    file: Path = field(default_factory=Path)

    @property
    def tags(self) -> dict[str, Any] | None:
        return asdict(self.metadata) if self.metadata is not None else None


def problem_of(settings: Settings, root: Path | None) -> Problem | None:
    """Why the folder cannot be used now."""
    if root is None:
        return "not_found"
    try:
        real = root.resolve()
        for own in map(Path.resolve, (settings.data_dir, settings.media_root, settings.library_dir)):
            if real.is_relative_to(own) or own.is_relative_to(real):
                return "overlap"
        return None if real.is_dir() and os.access(real, os.R_OK | os.X_OK) else "not_found"
    except OSError:
        return "not_found"


def walk_music(root: Path, onerror: Callable[[OSError], None] | None = None) -> Iterator[Path]:
    """Everything that is music by its name, album by album. Links to folders are not followed: they may lead
    anywhere."""
    for directory, folders, names in os.walk(root, onerror=onerror, followlinks=False):
        folders[:] = sorted(name for name in folders if not name.startswith("."))
        for name in sorted(names):
            file = Path(directory, name)
            if not name.startswith(".") and file.suffix.lower() in AUDIO_SUFFIXES:
                yield file


class FolderScanner:
    def __init__(
        self,
        settings: Settings,
        sessions: sessionmaker[Session],
        events: EventPublisher,
        worker: Worker,
    ) -> None:
        self.settings = settings
        self.sessions = sessions
        self.events = events
        self.worker = worker
        self.stop = threading.Event()
        self.states: dict[int, FolderState] = {}
        # A scan and a change of the folder by an admin never run at the same time.
        self._lock = threading.Lock()
        self._interrupt = threading.Event()
        self._wakeup = asyncio.Event()
        self._loop: asyncio.AbstractEventLoop | None = None

    def state(self, folder_id: int) -> FolderState:
        return self.states.setdefault(folder_id, FolderState())

    async def run(self) -> None:
        self._loop = asyncio.get_running_loop()
        try:
            while True:
                self._wakeup.clear()
                try:
                    await asyncio.to_thread(self.scan)
                except Exception:
                    logger.exception("The scan of the music folders failed")
                with suppress(TimeoutError):
                    await asyncio.wait_for(self._wakeup.wait(), self.settings.music_scan_minutes * 60)
        finally:
            self.stop.set()

    def wake(self) -> None:
        """Scan now. Thread-safe."""
        if self._loop is not None:
            self._loop.call_soon_threadsafe(self._wakeup.set)

    @contextmanager
    def hold(self) -> Iterator[None]:
        """No scan meanwhile. One that runs ends early, because the first can take hours, and starts again."""
        self._interrupt.set()
        try:
            if not self._lock.acquire(timeout=HOLD_S):
                raise AppError(409, "folder_busy", "The music folders are being scanned")
        finally:
            self._interrupt.clear()
        try:
            yield
        finally:
            self._lock.release()
            self.wake()

    def _ends(self) -> bool:
        return self.stop.is_set() or self._interrupt.is_set()

    def scan(self) -> None:
        with self.sessions() as db:
            folders = db.execute(select(MusicFolder.id, MusicFolder.name).order_by(MusicFolder.id)).all()
        for folder_id, name in folders:
            if self._ends():
                return
            with self._lock:
                try:
                    self._scan(folder_id, self.settings.folders.get(name))
                except Exception:
                    logger.exception("The scan of the music folder %s failed", name)

    def _changed(self) -> None:
        self.events.publish(changed("uploads"))

    # --- one folder ---------------------------------------------------------------------------------------

    def _scan(self, folder_id: int, root: Path | None) -> None:
        state = self.state(folder_id)
        state.problem = problem_of(self.settings, root)
        if root is None or state.problem is not None:
            self._changed()
            return
        root = root.resolve()
        state.scanning = True
        self._changed()
        try:
            files, complete = self._walk(root)
            with self.sessions() as db:
                if db.get(MusicFolder, folder_id) is None:
                    return
                known = {
                    row.path: row
                    for row in db.scalars(select(FolderFile).where(FolderFile.folder_id == folder_id))
                }
            if not files and known:
                # Most likely the drive is not mounted. Nothing is known about the files then.
                state.problem = "empty"
                return
            self._compare(folder_id, root, files, known, complete)
            with self.sessions() as db:
                folder = db.get(MusicFolder, folder_id)
                if folder is not None:
                    folder.last_scan_at = utcnow()
                    db.commit()
        finally:
            state.scanning = False
            self._changed()

    def _walk(self, root: Path) -> tuple[dict[str, str], bool]:
        """The music in the folder with the signatures of the files, and whether all of it could be read. In
        the order of the albums."""
        files: dict[str, str] = {}
        errors: list[OSError] = []
        for file in walk_music(root, errors.append):
            rel_path = file.relative_to(root).as_posix()
            try:
                # The database only knows real text, Linux also other names.
                rel_path.encode()
                if file.is_file() and not file.is_symlink():
                    files[rel_path] = originals.signature(file)
            except UnicodeEncodeError:
                logger.warning("The name of a file in %s is not UTF-8, skipped", file.parent.name)
            except OSError as exc:
                errors.append(exc)
        return files, not errors

    def _compare(
        self,
        folder_id: int,
        root: Path,
        files: dict[str, str],
        known: dict[str, FolderFile],
        complete: bool,
    ) -> None:
        gone = {path: row for path, row in known.items() if path not in files}
        back = [row.id for path, row in known.items() if row.missing and files.get(path) == row.signature]
        if back:
            self._mark(back, False)
        by_source = {row.source_id: row for row in gone.values() if row.source_id is not None}
        by_audio = {row.audio_hash: row for row in gone.values() if row.audio_hash is not None}
        batch: list[_Found] = []
        newest = time.time_ns() - SETTLE_S * 10**9
        for path, signature in files.items():
            if self._ends():
                break
            row = known.get(path)
            if row is not None and row.signature == signature:
                continue
            if int(signature.partition(":")[2]) > newest:
                continue
            if not paths.has_space(self.settings):
                logger.warning("Not enough free space to go on with the music folder")
                break
            found = self._read(root, path, signature)
            if found is None:
                continue
            if row is not None:
                self._change(folder_id, row, found)
                continue
            moved = by_source.get(found.source_id or "") or by_audio.get(found.audio_hash or "")
            if moved is not None and gone.pop(moved.path, None) is not None:
                self._update(folder_id, moved, found)
                continue
            batch.append(found)
            if len(batch) >= MAX_JOB_SONGS:
                self._import(folder_id, batch)
                batch = []
        if batch:
            self._import(folder_id, batch)
        lost = [row.id for row in gone.values() if not row.missing]
        # A folder that could not be read is no proof that its files are gone, and after an early end some
        # may only have moved.
        if lost and complete and not self._ends():
            self._mark(lost, True)

    def _mark(self, ids: Sequence[int], missing: bool) -> None:
        with self.sessions() as db:
            for start in range(0, len(ids), catalog.ID_CHUNK):
                chunk = ids[start : start + catalog.ID_CHUNK]
                db.execute(update(FolderFile).where(FolderFile.id.in_(chunk)).values(missing=missing))
            db.commit()

    def _read(self, root: Path, path: str, signature: str) -> _Found | None:
        """None when the file changes or disappears meanwhile."""
        file = root / path
        found = _Found(path, signature, file=file)
        try:
            found.info = media.probe_upload(file)
            found.quality = found.info.audio.source(file)
            found.source_id = hash_file(file)
            found.audio_hash = media.audio_hash(file)
            found.metadata = read_metadata(found.info.tags, file.name, read_path(PurePosixPath(path)))
        except media.MediaError:
            logger.warning("No readable audio in %s, skipped until it changes", path)
            found.info = found.quality = found.source_id = found.audio_hash = found.metadata = None
        except OSError:
            return None
        try:
            return found if originals.signature(file) == signature else None
        except OSError:
            return None

    # --- files that were there before ---------------------------------------------------------------------

    def _change(self, folder_id: int, row: FolderFile, found: _Found) -> None:
        """Somebody wrote to a file. Only other audio makes the worker load it again."""
        if found.source_id is not None and _is_same(row, found):
            self._update(folder_id, row, found)
            return
        if found.source_id is None or row.source_id is None:
            # It was not readable before, or is not any more.
            self._import(folder_id, [found], row)
            return
        with self.sessions() as db:
            folder = db.get(MusicFolder, folder_id)
            track = _track_of(db, folder, row.source_id) if folder is not None else None
            elsewhere = db.scalar(
                select(FolderFile.id)
                .where(FolderFile.source_id == row.source_id, FolderFile.id != row.id, ~FolderFile.missing)
                .limit(1)
            )
            target = track if elsewhere is None else None
        self._import(folder_id, [found], row, target)

    def _update(self, folder_id: int, row: FolderFile, found: _Found) -> None:
        """The same audio with another path or other tags."""
        with self.sessions() as db:
            folder = db.get(MusicFolder, folder_id)
            stored = db.get(FolderFile, row.id)
            if folder is None or stored is None:
                return
            before = stored.tags
            stored.path = found.path
            stored.signature = found.signature
            stored.missing = False
            if found.metadata is not None:
                stored.tags = found.tags
            track = _track_of(db, folder, stored.source_id) if stored.source_id is not None else None
            if track is not None and before is not None and found.metadata is not None:
                _apply(db, track, before, found.metadata)
            db.commit()
            if track is not None:
                self.events.publish(track_event(track))

    # --- new files ----------------------------------------------------------------------------------------

    def _import(
        self,
        folder_id: int,
        batch: Sequence[_Found],
        row: FolderFile | None = None,
        target: Track | None = None,
    ) -> None:
        """Make songs of the files with the same rules as for uploads: one the library has from somewhere else
        waits under "Audio quality". `row` is the entry of a single file that has other audio now, `target`
        its song."""
        with self.sessions() as db:
            begin_write(db)
            folder = db.get(MusicFolder, folder_id)
            owner = _owner(db, folder) if folder is not None else None
            if folder is None or owner is None:
                return
            private = folder.private_to is not None
            before = row.tags if row is not None else None
            uploads: list[Upload] = []
            taken: set[str] = set()
            for found in batch:
                if row is None:
                    entry = FolderFile(folder_id=folder_id, path=found.path)
                    db.add(entry)
                else:
                    entry = db.merge(row)
                entry.signature = found.signature
                entry.source_id = found.source_id
                entry.audio_hash = found.audio_hash
                entry.tags = found.tags
                entry.missing = False
                if not (found.source_id and found.info and found.quality and found.metadata):
                    continue
                if found.source_id in taken or _is_known(db, folder, owner, found.source_id):
                    continue
                taken.add(found.source_id)
                upload = new_upload(
                    owner.id,
                    found.source_id,
                    found.file.name,
                    found.info,
                    found.quality,
                    found.metadata,
                    private,
                )
                db.add(upload)
                uploads.append(upload)
            db.flush()
            if not uploads:
                db.commit()
                return
            targets = {}
            if target is not None:
                song = db.get(Track, target.id)
                if song is not None and song.source_id is None and song.youtube_id != uploads[0].source_id:
                    targets = {uploads[0].source_id: song}
                    if before is not None and batch[0].metadata is not None:
                        _apply(db, song, before, batch[0].metadata)
            result = import_uploads(db, self.settings, owner, only=uploads, private=private, targets=targets)
            if result.job is not None:
                self.events.publish(job_event(result.job))
                for track in result.tracks:
                    self.events.publish(track_event(track))
                self.worker.wake()
            if result.waiting:
                self.events.publish(changed("uploads", owner.id))


def _is_same(row: FolderFile, found: _Found) -> bool:
    if found.source_id is None:
        return False
    return row.source_id == found.source_id or (
        row.audio_hash is not None and row.audio_hash == found.audio_hash
    )


def _owner(db: Session, folder: MusicFolder) -> User | None:
    """Whose import the songs are: the only one who sees them, else the admin who added the folder."""
    user_id = folder.private_to or folder.added_by
    user = db.get(User, user_id) if user_id is not None else None
    return user or db.scalar(select(User).where(User.role == "admin").order_by(User.id).limit(1))


def _is_known(db: Session, folder: MusicFolder, owner: User, source_id: str) -> bool:
    """The song of this file is there for everybody who should see it, or waits for a decision."""
    tracks = select(Track.id).where(
        or_(Track.youtube_id == source_id, Track.source_id == source_id),
        Track.status != "failed",
        or_(Track.private_to.is_(None), Track.private_to == folder.private_to)
        if folder.private_to is not None
        else Track.private_to.is_(None),
    )
    waiting = select(Upload.id).where(Upload.user_id == owner.id, Upload.source_id == source_id)
    return any(db.scalar(statement.limit(1)) is not None for statement in (tracks, waiting))


def _track_of(db: Session, folder: MusicFolder | None, source_id: str) -> Track | None:
    if folder is None:
        return None
    return db.scalar(
        select(Track)
        .where(
            or_(Track.youtube_id == source_id, Track.source_id == source_id),
            Track.private_to == folder.private_to,
        )
        .order_by(Track.source_id.is_not(None), Track.id)
        .limit(1)
    )


def _apply(db: Session, track: Track, before: dict[str, Any], now: FileMetadata) -> None:
    """Take over what is different in the file now. The rest stays as somebody may have corrected it."""
    after = asdict(now)
    different = {name for name, value in after.items() if before.get(name) != value}
    if not different:
        return
    if different & {"title", "artist"}:
        track.title = title_with_guests(now.title, now.artist)
    if "artist" in different:
        track.artist = catalog.get_or_create_artist(db, now.artist)
    if different & {"artist", "guests"}:
        catalog.set_guests(db, track, now.guests)
    if different & {"album", "album_artist", "artist"}:
        if now.album is None:
            track.album = None
        else:
            owner = catalog.get_or_create_artist(db, now.album_artist or now.artist)
            track.album = catalog.get_or_create_album(db, owner, now.album, now.year)
    if "track_number" in different:
        track.track_number = now.track_number
    if "year" in different:
        track.year = now.year
    db.flush()
    catalog.delete_orphans(db)
    catalog.reindex_tracks(db, [track.id])


# --- for the admin ----------------------------------------------------------------------------------------


@dataclass(frozen=True)
class FolderCounts:
    songs: int
    missing: int
    unreadable: int


def tracks_of(db: Session, settings: Settings, folder: MusicFolder, *, missing: bool = False) -> list[Track]:
    """The songs that only this folder has; with `missing` those whose file it has no longer. Somebody may
    have uploaded the same file as well."""
    here = select(FolderFile.source_id).where(FolderFile.folder_id == folder.id)
    if missing:
        here = here.where(FolderFile.missing)
    elsewhere = select(FolderFile.source_id).where(FolderFile.source_id.is_not(None))
    if missing:
        elsewhere = elsewhere.where(~FolderFile.missing)
    else:
        elsewhere = elsewhere.join(MusicFolder, MusicFolder.id == FolderFile.folder_id).where(
            FolderFile.folder_id != folder.id, MusicFolder.private_to.is_not_distinct_from(folder.private_to)
        )
    whole = func.coalesce(Track.source_id, Track.youtube_id)
    filed = select(LibraryFile.source_id)
    tracks = db.scalars(
        select(Track).where(
            whole.in_(here),
            whole.not_in(elsewhere),
            whole.not_in(filed),
            Track.private_to == folder.private_to,
        )
    )

    def is_own(track: Track) -> bool:
        rel_path = paths.original_rel_path(track.source_id or track.youtube_id)
        return paths.absolute(settings, rel_path).is_file()

    return [track for track in tracks if not is_own(track)]


def counts(db: Session, settings: Settings, folder: MusicFolder) -> FolderCounts:
    here = select(FolderFile.source_id).where(FolderFile.folder_id == folder.id)
    songs = select(func.count(Track.id)).where(
        func.coalesce(Track.source_id, Track.youtube_id).in_(here), Track.private_to == folder.private_to
    )
    files = select(func.count(FolderFile.id)).where(FolderFile.folder_id == folder.id)
    return FolderCounts(
        songs=db.scalar(songs) or 0,
        missing=len(tracks_of(db, settings, folder, missing=True)),
        unreadable=db.scalar(files.where(FolderFile.source_id.is_(None))) or 0,
    )


_ACTIVE = ("queued", "downloading", "processing")


def _require_idle(db: Session, tracks: Sequence[Track]) -> None:
    active = set(
        db.scalars(
            select(ImportJobItem.track_id).where(
                ImportJobItem.status.in_(_ACTIVE), ImportJobItem.track_id.is_not(None)
            )
        )
    )
    if any(track.id in active for track in tracks):
        raise AppError(409, "folder_busy", "Songs of this folder are being loaded")


def delete_songs(
    db: Session, settings: Settings, folder: MusicFolder, *, missing: bool
) -> list[tuple[int, str, int | None]]:
    """Take the songs of the folder out of the library, its files stay. Commits; returns id, source and
    owner of the deleted ones."""
    begin_write(db)
    tracks = tracks_of(db, settings, folder, missing=missing)
    ids = {track.id for track in tracks}
    # The worker notices that it lost an item before it puts the files in their place.
    jobs = set()
    for item in db.scalars(select(ImportJobItem).where(ImportJobItem.status.in_(_ACTIVE))):
        if item.track_id in ids:
            item.status = "skipped"
            jobs.add(item.job_id)
    db.flush()
    for job in db.scalars(select(ImportJob).where(ImportJob.id.in_(jobs))):
        refresh_job(job)
    here = select(FolderFile.source_id).where(FolderFile.folder_id == folder.id)
    if not missing:
        db.execute(delete(Upload).where(Upload.auto_private.is_not(None), Upload.source_id.in_(here)))
    db.commit()
    gone = [(track.id, track.youtube_id, track.private_to) for track in tracks]
    for start in range(0, len(tracks), DELETE_CHUNK):
        catalog.delete_tracks(db, settings, tracks[start : start + DELETE_CHUNK])
        db.commit()
    return gone


def change_visibility(
    db: Session, settings: Settings, folder: MusicFolder, user: User | None
) -> tuple[list[int], list[int]]:
    """The songs belong to `user` alone, or to everybody, from now on. That must not take them away from
    anybody. Commits; returns the ids of those that became one with another track, and of those that others
    no longer see."""
    target = user.id if user is not None else None
    if folder.private_to == target:
        return [], []
    tracks = tracks_of(db, settings, folder)
    _require_idle(db, tracks)
    ids = {track.id for track in tracks}
    if user is not None:
        liked = select(Like.track_id).where(Like.user_id != user.id)
        listed = (
            select(PlaylistTrack.track_id)
            .join(Playlist, Playlist.id == PlaylistTrack.playlist_id)
            .where(or_(Playlist.owner_id != user.id, PlaylistTrack.added_by != user.id))
        )
        if any(not ids.isdisjoint(db.scalars(statement)) for statement in (liked, listed)):
            raise AppError(409, "folder_used_by_others", "Others have songs of this folder in their lists")
    twins = set(db.scalars(select(Track.youtube_id).where(Track.private_to == target)))
    merged: list[int] = []
    for track in tracks:
        if track.youtube_id in twins:
            old_id = track.id
            move(db, settings, track, target)
            merged.append(old_id)
    rest = [track for track in tracks if track.youtube_id not in twins]
    for start in range(0, len(rest), catalog.ID_CHUNK):
        chunk = [track.id for track in rest[start : start + catalog.ID_CHUNK]]
        values: dict[str, int | None] = {"private_to": target}
        if target is not None:
            values["added_by"] = target
            # The imports of others forget them, so they neither show them nor load them again.
            foreign = select(ImportJob.id).where(ImportJob.user_id != target)
            db.execute(
                update(ImportJobItem)
                .where(ImportJobItem.track_id.in_(chunk), ImportJobItem.job_id.in_(foreign))
                .values(track_id=None)
            )
        db.execute(update(Track).where(Track.id.in_(chunk)).values(**values))
    # What waits for a decision is proposed again to whom it belongs now.
    here = select(FolderFile.source_id).where(FolderFile.folder_id == folder.id)
    waiting = select(Upload.source_id).where(Upload.auto_private.is_not(None), Upload.source_id.in_(here))
    again = list(db.scalars(waiting))
    for start in range(0, len(again), catalog.ID_CHUNK):
        chunk_ids = again[start : start + catalog.ID_CHUNK]
        db.execute(delete(Upload).where(Upload.auto_private.is_not(None), Upload.source_id.in_(chunk_ids)))
        db.execute(
            delete(FolderFile).where(FolderFile.folder_id == folder.id, FolderFile.source_id.in_(chunk_ids))
        )
    folder.private_to = target
    db.commit()
    return merged, [track.id for track in rest] if target is not None else []
