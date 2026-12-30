"""The receiving side of a transfer between two servers (`transfer.py`): its steps and what it remembers.

`waiting` for the other server, `review` of what it sent, `copying` of the files, `merging`, `done`. The other
server always calls, this one never does: it may stand behind a proxy that only lets visitors in. Until the
merge the files lie in `transfer/` next to the audio and the database of the other server in
`transfer-library/` next to the own one, so a restart loses nothing and cancelling changes nothing in the
library."""

from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
import shutil
import threading
from collections.abc import Callable, Sequence
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from homejam import paths
from homejam.config import Settings
from homejam.db import begin_write, database_bytes
from homejam.errors import AppError
from homejam.events import EventBus, Topic, changed, track_event
from homejam.library_file import write_file
from homejam.models import User, get_server_state, set_server_state, utcnow
from homejam.security import session_id_for
from homejam.sound import SoundHub
from homejam.storage_errors import storage_error
from homejam.transfer import (
    SOURCE_URL,
    Choices,
    NotReadyError,
    PreviewOut,
    ResultOut,
    check_choices,
    compare,
    install_files,
    merge,
    open_snapshot,
    prepare_snapshot,
    preview,
    snapshot_files,
    suggested_users,
    wanted_files,
)

logger = logging.getLogger(__name__)

STATE_KEY = "transfer_incoming"
TOKEN_PREFIX = "bt_"
# A code that nobody uses stops working.
CODE_LIFETIME = timedelta(hours=24)
# Larger files come in pieces of this size: a lost connection costs only one of them, and proxies limit how
# large a request is and how long it takes.
PART_BYTES = 4 * 1024**2
# The database as it was before the last merge.
BACKUP_NAME = "before-transfer.db"

Status = Literal["waiting", "review", "copying", "merging", "done", "failed"]


class IncomingState(BaseModel):
    status: Status = "waiting"
    token_hash: str
    admin_id: int
    created_at: datetime
    source_url: str | None = None
    choices: Choices = Field(default_factory=Choices)
    # Files the other server no longer had when it should send them.
    missing: list[str] = Field(default_factory=list)
    total_files: int = 0
    total_bytes: int = 0
    result: ResultOut | None = None
    error_code: str | None = None


class ProgressOut(BaseModel):
    """What the other server sees."""

    status: Status
    done_files: int
    total_files: int
    done_bytes: int
    total_bytes: int
    result: ResultOut | None
    error_code: str | None
    # 0 in the answer of a server that only takes whole files.
    part_bytes: int = 0


class WantedFile(BaseModel):
    path: str
    size: int


def is_expired(state: IncomingState) -> bool:
    return state.status == "waiting" and state.created_at < utcnow() - CODE_LIFETIME


def _received(part: Path, size: int) -> int:
    try:
        received = part.stat().st_size
    except FileNotFoundError:
        return 0
    if received < size:
        return received
    # The server stopped just before it took the whole file. The last piece has to bring it again.
    part.unlink()
    return 0


class TransferReceiver:
    def __init__(
        self,
        settings: Settings,
        engine: Engine,
        sessions: sessionmaker[Session],
        events: EventBus,
        sound: SoundHub,
    ) -> None:
        self._settings = settings
        self._engine = engine
        self._sessions = sessions
        self._events = events
        self._sound = sound
        # Everything that reads or changes the state; comparing two libraries takes seconds.
        self._lock = threading.RLock()
        self._parts_lock = threading.Lock()
        self._state: IncomingState | None = None
        self._loaded = False
        # What still has to be copied; None until it was computed after a start.
        self._remaining: dict[str, int] | None = None
        self._preview: PreviewOut | None = None

    @property
    def _folder(self) -> Path:
        return self._settings.media_root / "transfer"

    @property
    def _database(self) -> Path:
        return self.library_folder / "library.db"

    @property
    def library_folder(self) -> Path:
        return paths.transfer_library_dir(self._settings) / "incoming"

    @property
    def _staged(self) -> Path:
        return self._folder / "files"

    # --- state --------------------------------------------------------------------------------------------

    @property
    def state(self) -> IncomingState | None:
        with self._lock:
            if not self._loaded:
                with self._sessions() as db:
                    value = get_server_state(db, STATE_KEY)
                state = IncomingState.model_validate_json(value) if value else None
                if state is not None and state.status not in ("waiting", "done"):
                    # A restored backup has the state, but not the library it is about.
                    state = state if self._database.is_file() else None
                self._state = state
                self._loaded = True
            return self._state

    def _require(self, *statuses: Status) -> IncomingState:
        state = self.state
        if state is None or state.status not in statuses:
            raise AppError(409, "transfer_changed", "The transfer is at another step")
        return state

    def _save(self, state: IncomingState, db: Session | None = None) -> None:
        """With `db` as a part of its transaction."""
        if db is not None:
            set_server_state(db, STATE_KEY, state.model_dump_json())
            return
        with self._sessions() as own:
            set_server_state(own, STATE_KEY, state.model_dump_json())
            own.commit()

    def _fail(self, state: IncomingState, code: str) -> None:
        state.status = "failed"
        state.error_code = code
        self._save(state)

    # --- the admin of this server ---------------------------------------------------------------------------

    def create(self, admin: User) -> str:
        """Begin again; returns the code for the other server, which nobody can read later."""
        token = TOKEN_PREFIX + secrets.token_urlsafe(32)
        with self._lock:
            state = self.state
            if state is not None and state.status in ("copying", "merging"):
                raise AppError(409, "transfer_active", "A transfer is running")
            self._forget_files()
            self._state = IncomingState(
                token_hash=session_id_for(token, self._settings.session_secret),
                admin_id=admin.id,
                created_at=utcnow(),
            )
            self._save(self._state)
        return f"{self._settings.public_url}/#{token}"

    def choose(self, choices: Choices) -> None:
        with self._lock:
            state = self._require("review")
            with self._sessions() as db, open_snapshot(self._database) as source:
                check_choices(db, source, choices)
                self._make_preview(db, source, choices)
            state.choices = choices
            self._save(state)

    def start(self) -> None:
        """Also after a failure: what was copied stays."""
        with self._lock:
            state = self._require("review", "failed")
            if not self._database.is_file():
                raise AppError(409, "transfer_changed", "The library of the other server did not arrive")
            self._count_remaining(state)
            state.total_files = len(self._remaining or {})
            state.total_bytes = sum((self._remaining or {}).values())
            covers = sum(size for path, size in (self._remaining or {}).items() if path.startswith("covers/"))
            # The merge begins with a copy of the database.
            with self._sessions() as db:
                database = database_bytes(db)
            if not paths.has_space(self._settings, state.total_bytes, covers=covers + database):
                self._remaining = None
                raise AppError(507, "storage_full", "No space left on the server")
            state.status = "copying"
            state.error_code = None
            self._save(state)
        self._merge_when_complete()

    def discard(self) -> None:
        """Cancel, or hide what is over. The library is only touched by the merge, which cannot be stopped."""
        with self._lock:
            if self.state is not None and self.state.status == "merging":
                raise AppError(409, "transfer_active", "A transfer is running")
            self._state = None
            with self._sessions() as db:
                set_server_state(db, STATE_KEY, "")
                db.commit()
            self._forget_files()

    def _forget_files(self) -> None:
        self._remaining = None
        self._preview = None
        shutil.rmtree(self._folder, ignore_errors=True)
        paths.remove_transfer_library(self.library_folder)

    def preview(self) -> PreviewOut | None:
        with self._lock:
            state = self.state
            if state is None or state.status != "review":
                return None
            if self._preview is None:
                with self._sessions() as db, open_snapshot(self._database) as source:
                    self._make_preview(db, source, state.choices)
            return self._preview

    def _make_preview(self, db: Session, source: Session, choices: Choices) -> None:
        self._preview = preview(db, source, self._settings, choices, snapshot_files(source))

    # --- the other server -----------------------------------------------------------------------------------

    def admin_of(self, token: str) -> int | None:
        """The admin who created this code, None when it is not valid."""
        state = self.state
        if state is None or is_expired(state):
            return None
        token_hash = session_id_for(token, self._settings.session_secret)
        return state.admin_id if hmac.compare_digest(token_hash, state.token_hash) else None

    def progress(self) -> ProgressOut:
        with self._lock:
            state = self.state
            if state is None:
                raise AppError(401, "invalid_transfer_token", "The transfer is over")
            remaining = self._remaining
            if remaining is None and state.status == "copying":
                remaining = self._count_remaining(state)
            left = remaining or {}
            is_copying = state.status == "copying"
            return ProgressOut(
                status=state.status,
                done_files=max(0, state.total_files - len(left)) if is_copying else state.total_files,
                total_files=state.total_files,
                done_bytes=max(0, state.total_bytes - sum(left.values()))
                if is_copying
                else state.total_bytes,
                total_bytes=state.total_bytes,
                result=state.result,
                error_code=state.error_code,
                part_bytes=PART_BYTES,
            )

    def take_library(self, file: Path) -> None:
        """The snapshot of the other server arrived."""
        with self._lock:
            state = self._require("waiting")
            try:
                prepare_snapshot(self._engine, file)
            except AppError as exc:
                logger.warning("The library of the other server was refused: %s", exc.message, exc_info=exc)
                # Here as well, not only on the other server. The code stays valid for the next try.
                state.error_code = exc.code
                self._save(state)
                raise
            self.library_folder.mkdir(parents=True, exist_ok=True)
            file.replace(self._database)
            with self._sessions() as db, open_snapshot(self._database) as source:
                state.source_url = get_server_state(source, SOURCE_URL)
                state.choices = Choices(users=suggested_users(db, source, state.admin_id))
                self._make_preview(db, source, state.choices)
            state.status = "review"
            state.error_code = None
            self._save(state)

    def _part(self, path: str | None, sha256: str) -> Path:
        name = hashlib.sha256(f"{path or ''}\0{sha256}".encode()).hexdigest()
        folder = self.library_folder if path is None else self._folder / "parts"
        return folder / f"{name}.part"

    def received(self, path: str | None, sha256: str, size: int) -> int:
        """How much of a file is here already; without a path it is the library."""
        with self._parts_lock:
            return _received(self._part(path, sha256), size)

    def take_part(self, path: str | None, sha256: str, size: int, offset: int, piece: Path) -> int:
        """Returns where the other server has to go on: that can be elsewhere when an answer got lost."""
        part = self._part(path, sha256)
        with self._parts_lock:
            received = _received(part, size)
            if offset != received:
                return received
            part.parent.mkdir(parents=True, exist_ok=True)
            with piece.open("rb") as source, part.open("ab") as target:
                shutil.copyfileobj(source, target)
            received += piece.stat().st_size
            if received < size:
                return received
            whole = part.with_name(f"{part.name}.{secrets.token_hex(4)}")
            part.replace(whole)
        try:
            with whole.open("rb") as file:
                is_right = hashlib.file_digest(file, "sha256").hexdigest() == sha256
            if received != size or not is_right:
                raise AppError(408, "upload_incomplete", "The file did not arrive completely")
            if path is None:
                self.take_library(whole)
            else:
                self.take_file(path, whole)
        finally:
            whole.unlink(missing_ok=True)
        return size

    def wanted(self) -> list[WantedFile]:
        with self._lock:
            state = self._require("copying")
            remaining = self._remaining if self._remaining is not None else self._count_remaining(state)
            result = [WantedFile(path=path, size=size) for path, size in remaining.items()]
        if not result:
            self._merge_when_complete()
        return result

    def expects(self, path: str) -> bool:
        """The only paths that are ever written: this server named them."""
        with self._lock:
            return self._remaining is not None and path in self._remaining

    def take_file(self, path: str, file: Path) -> None:
        with self._lock:
            self._require("copying")
            if self._remaining is None or path not in self._remaining:
                return
            target = self._staged / path
            target.parent.mkdir(parents=True, exist_ok=True)
            file.replace(target)
            del self._remaining[path]
        self._merge_when_complete()

    def lacks(self, missing: Sequence[str]) -> None:
        """The other server deleted files since its snapshot. Songs without audio stay behind."""
        with self._lock:
            state = self._require("copying")
            gone = [path for path in missing if self.expects(path)]
            if gone:
                state.missing += gone
                self._save(state)
                self._count_remaining(state)
        self._merge_when_complete()

    def _files_there(self, source: Session, state: IncomingState) -> dict[str, int]:
        missing = set(state.missing)
        return {path: size for path, size in snapshot_files(source).items() if path not in missing}

    def _count_remaining(self, state: IncomingState) -> dict[str, int]:
        with self._sessions() as db, open_snapshot(self._database) as source:
            files = self._files_there(source, state)
            plan = compare(db, source, self._settings, state.choices, files)
            wanted = wanted_files(plan, self._settings, files)
        self._remaining = {path: size for path, size in wanted.items() if not (self._staged / path).is_file()}
        return self._remaining

    # --- the merge ------------------------------------------------------------------------------------------

    def _merge_when_complete(self) -> None:
        with self._lock:
            state = self.state
            if state is None or state.status != "copying" or self._remaining is None or self._remaining:
                return
            # Not saved: when the server stops before the commit, nothing happened yet.
            state.status = "merging"
        self._run(self._merge)

    def _run(self, work: Callable[[], None]) -> None:
        """In a thread: the request that brought the last file must not wait for it."""
        if self._settings.run_background_tasks:
            threading.Thread(target=work, name="transfer-merge", daemon=True).start()
        else:
            work()

    def _merge(self) -> None:
        state = self.state
        if state is None:
            return
        try:
            backup = self._settings.backups_dir / BACKUP_NAME
            backup.parent.mkdir(parents=True, exist_ok=True)
            write_file(self._engine, backup)
            with self._sessions() as db, open_snapshot(self._database) as source:
                files = self._files_there(source, state)
                install_files(
                    compare(db, source, self._settings, state.choices, files), self._settings, self._staged
                )
                # The comparison ended its reading; what counts is the library at this moment.
                db.rollback()
                begin_write(db)
                merged = merge(db, source, self._settings, state.choices, files, self._staged)
                finished = state.model_copy(update={"status": "done", "result": merged.result})
                self._save(finished, db)
                db.commit()
        except NotReadyError:
            logger.info("The library changed during the transfer, more files are needed")
            with self._lock:
                state.status = "copying"
                self._remaining = None
            return
        except AppError as exc:
            logger.warning("The transfer failed: %s", exc.message)
            with self._lock:
                self._fail(state, exc.code)
            return
        except Exception as exc:
            logger.exception("The transfer failed")
            known = storage_error(exc)
            with self._lock:
                self._fail(state, known.code if known is not None else "unknown_error")
            return
        logger.info("Transfer finished", extra=merged.result.model_dump(exclude={"accounts"}))
        with self._lock:
            self._state = finished
            self._forget_files()
        # Errors from here on do not undo what is done.
        try:
            for file in merged.unused:
                file.unlink(missing_ok=True)
            for track in merged.changed:
                self._events.publish(track_event(track))
            self._sound.changed()
            with self._sessions() as db:
                self._sound.switch_models(db)
        except Exception:
            logger.exception("Tidying up after the transfer failed")
        topics: tuple[Topic, ...] = ("library", "playlists", "likes", "history", "jobs")
        for topic in topics:
            self._events.publish(changed(topic))
