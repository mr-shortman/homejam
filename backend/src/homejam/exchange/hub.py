"""The files users import: received in pieces, read, looked at, added.

One for each user, in memory and in the temporary folder, so a restart forgets it. That costs an upload and
nothing else, because an import can run again. Reading and adding happens in one thread for all: a small
server has neither the memory nor the disk for several at once."""

from __future__ import annotations

import contextlib
import logging
import secrets
import shutil
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from homejam import paths
from homejam.config import Settings
from homejam.downloader import Downloader
from homejam.errors import AppError
from homejam.events import EventBus, Topic, changed
from homejam.exchange.archive import Archive, open_archive
from homejam.exchange.importing import Added, Choice, Importer, Preview, Result, preview
from homejam.exchange.model import Format, text
from homejam.exchange.reading import read_file
from homejam.importer import job_event
from homejam.models import ImportJob, Playlist
from homejam.storage_errors import storage_error

logger = logging.getLogger(__name__)

# A lost connection costs one piece, and proxies limit how large a request is.
PART_BYTES = 4 * 1024**2
MAX_BYTES = 2 * 1024**4
# Nobody has done anything with it for this long.
_FORGET_S = 24 * 3600

Status = Literal["receiving", "reading", "ready", "adding", "done", "failed"]


class IncomingOut(BaseModel):
    id: str
    name: str
    status: Status
    size: int
    received: int
    part_bytes: int = PART_BYTES
    format: Format | None = None
    preview: Preview | None = None
    # While it is added.
    done: int = 0
    total: int = 0
    result: Result | None = None
    error_code: str | None = None


@dataclass
class _Incoming:
    user_id: int
    out: IncomingOut
    folder: Path
    used_at: float = field(default_factory=time.monotonic)
    # Only one piece is written at a time.
    lock: threading.Lock = field(default_factory=threading.Lock)

    @property
    def file(self) -> Path:
        return self.folder / "file"


class ExchangeHub:
    def __init__(
        self,
        settings: Settings,
        sessions: sessionmaker[Session],
        events: EventBus,
        downloader: Callable[[], Downloader],
        wake: Callable[[], None],
    ) -> None:
        self._settings = settings
        self._sessions = sessions
        self._events = events
        self._downloader = downloader
        # New jobs for the worker and new songs for the search.
        self._wake = wake
        self._lock = threading.Lock()
        self._incoming: dict[int, _Incoming] = {}
        self._stopping = False
        self._pool = ThreadPoolExecutor(1, thread_name_prefix="exchange")

    def stop(self) -> None:
        self._stopping = True
        self._pool.shutdown(wait=False, cancel_futures=True)

    # --- for the API --------------------------------------------------------------------------------------

    def get(self, user_id: int) -> IncomingOut | None:
        with self._lock:
            incoming = self._incoming.get(user_id)
            return incoming.out.model_copy() if incoming is not None else None

    def begin(self, user_id: int, name: str, size: int) -> IncomingOut:
        """A new file. The one before is forgotten, unless it is being added right now."""
        if size > MAX_BYTES or not paths.has_space(self._settings, size):
            raise AppError(507, "storage_full", "No space left on the server")
        key = secrets.token_hex(8)
        folder = paths.tmp_dir(self._settings) / f"exchange-{key}"
        out = IncomingOut(id=key, name=text(name, 100) or "import", status="receiving", size=size, received=0)
        with self._lock:
            self._forget_old()
            self._remove(user_id)
            folder.mkdir(parents=True)
            incoming = _Incoming(user_id, out, folder)
            incoming.file.touch()
            self._incoming[user_id] = incoming
            return out.model_copy()

    def discard(self, user_id: int) -> None:
        with self._lock:
            self._remove(user_id)

    def _remove(self, user_id: int) -> None:
        incoming = self._incoming.get(user_id)
        if incoming is None:
            return
        if incoming.out.status in ("reading", "adding"):
            raise AppError(409, "exchange_busy", "The file is being read or added right now")
        del self._incoming[user_id]
        shutil.rmtree(incoming.folder, ignore_errors=True)

    def _forget_old(self) -> None:
        for user_id, incoming in list(self._incoming.items()):
            if incoming.used_at < time.monotonic() - _FORGET_S:
                with contextlib.suppress(AppError):
                    self._remove(user_id)

    def clean_up(self) -> None:
        with self._lock:
            self._forget_old()

    def _own(self, user_id: int, key: str) -> _Incoming:
        """The caller has the lock."""
        incoming = self._incoming.get(user_id)
        if incoming is None or incoming.out.id != key:
            raise AppError(404, "exchange_not_found", "The server does not have this file any more")
        incoming.used_at = time.monotonic()
        return incoming

    def expects(self, user_id: int, key: str) -> None:
        with self._lock:
            self._own(user_id, key)

    def take_part(self, user_id: int, key: str, offset: int, part: Path) -> IncomingOut:
        """Puts a piece behind the others. One that came before, because its answer got lost, changes
        nothing: the answer says where to go on. That can also be the last one."""
        with self._lock:
            incoming = self._own(user_id, key)
        with incoming.lock:
            out = incoming.out
            size = part.stat().st_size
            if offset == out.received and out.status == "receiving":
                if out.received + size > out.size:
                    raise AppError(413, "too_large", "The file is larger than announced")
                try:
                    with part.open("rb") as source, incoming.file.open("r+b") as target:
                        # A piece that was only half written before counts for nothing.
                        target.seek(offset)
                        target.truncate()
                        shutil.copyfileobj(source, target, 1024**2)
                except OSError as exc:
                    raise storage_error(exc) or exc from exc
                out.received += size
                if out.received == out.size:
                    out.status = "reading"
                    self._pool.submit(self._run, incoming, self._read)
            return out.model_copy()

    def add(self, user_id: int, key: str, choice: Choice) -> IncomingOut:
        with self._lock:
            incoming = self._own(user_id, key)
            if incoming.out.status != "ready":
                raise AppError(409, "exchange_busy", "The file is not waiting for that")
            incoming.out.status = "adding"
            self._pool.submit(self._run, incoming, lambda one: self._add(one, choice))
            return incoming.out.model_copy()

    # --- in the thread ------------------------------------------------------------------------------------

    def _run(self, incoming: _Incoming, work: Callable[[_Incoming], None]) -> None:
        code = "unknown_error"
        try:
            work(incoming)
            return
        except AppError as exc:
            code = exc.code
        except (OSError, SQLAlchemyError) as exc:
            known = storage_error(exc)
            code = known.code if known is not None else code
            logger.exception("An import from a file failed")
        except Exception:
            logger.exception("An import from a file failed")
        incoming.out.error_code = code
        incoming.out.status = "failed"
        shutil.rmtree(incoming.folder, ignore_errors=True)

    def _read(self, incoming: _Incoming) -> None:
        found = read_file(incoming.file, incoming.out.name)
        with self._sessions() as db:
            incoming.out.preview = preview(db, incoming.user_id, found)
        # Nobody knows whether the user goes on, so it is read again then instead of waiting in the memory.
        incoming.out.format = found.format
        incoming.out.status = "ready"

    def _add(self, incoming: _Incoming, choice: Choice) -> None:
        found = read_file(incoming.file, incoming.out.name)
        shown = incoming.out.preview.lists if incoming.out.preview is not None else []
        targets = {item.index: item.target_id for item in shown if item.target_id is not None}

        def progress(done: int, total: int) -> None:
            if self._stopping:
                raise AppError(503, "exchange_not_found", "The server is stopping")
            incoming.out.done, incoming.out.total = done, total

        def add(archive: Archive | None) -> Added:
            importer = Importer(
                self._settings,
                self._sessions,
                self._downloader(),
                incoming.folder,
                incoming.user_id,
                incoming.out.name,
                found,
                choice,
                archive,
                targets,
                progress,
            )
            try:
                return importer.run()
            finally:
                # Also what is there when it did not get to its end.
                self._publish(incoming.user_id, importer.added)

        if found.format == "homejam":
            with open_archive(incoming.file) as archive:
                added = add(archive)
        else:
            added = add(None)
        incoming.out.result = added.result
        incoming.out.status = "done"
        shutil.rmtree(incoming.folder, ignore_errors=True)

    def _publish(self, user_id: int, added: Added) -> None:
        """One event for all songs: there can be thousands, and each stream only holds some of them."""
        with self._sessions() as db:
            private = True
            for job_id in added.jobs:
                job = db.get(ImportJob, job_id)
                if job is not None:
                    private = private and job.private
                    self._events.publish(job_event(job))
            self._events.publish(changed("library", user_id if private else None))
            for playlist_id in added.playlists:
                playlist = db.get(Playlist, playlist_id)
                if playlist is not None:
                    reader = user_id if playlist.visibility == "private" else None
                    self._events.publish(changed("playlists", reader, playlist_id=playlist_id))
        own: tuple[Topic, ...] = ("likes", "history", "me", "spotify_imports", "radio")
        for topic in own:
            self._events.publish(changed(topic, user_id))
        self._wake()
