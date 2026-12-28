"""The sending side of a transfer between two servers: a thread that brings the other server what it asks for.

It has no plan of its own. It asks the other server how far it is and does the next step, so both can restart
at any time. Nothing changes on this server."""

from __future__ import annotations

import hashlib
import http.client
import json
import logging
import re
import sqlite3
import ssl
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from typing import Any, Literal, Protocol
from urllib.parse import urlencode, urlsplit

from pydantic import BaseModel, ValidationError
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from homejam import originals, paths
from homejam.backup import snapshot
from homejam.config import LOCAL_HOSTS, Settings
from homejam.errors import AppError
from homejam.middleware import origin_of
from homejam.models import User, get_server_state, set_server_state
from homejam.transfer import FILES_TABLE, SOURCE_ADMIN, SOURCE_URL, ResultOut
from homejam.transfer_receiver import TOKEN_PREFIX, ProgressOut

logger = logging.getLogger(__name__)

STATE_KEY = "transfer_outgoing"
# Covers are thousands of tiny files, so most of the time is waiting for answers.
PARALLEL_FILES = 3
POLL_S = 3.0
RETRY_S = (5.0, 15.0, 60.0)
BUSY_WAIT_S = 1.0
# The other server compares both libraries before it answers.
TIMEOUT_S = 900
_BLOCK = 256 * 1024
_MISSING_CHUNK = 2000
_BUSY_RETRIES = 30
_MAX_ANSWER = 64 * 1024**2
_CODE = re.compile(rf"(?P<url>\S+?)/?#(?P<token>{TOKEN_PREFIX}[A-Za-z0-9_-]{{43}})")
# Everything else stays here: logins, tokens, speakers, imports, queues.
_TABLES = frozenset(
    (
        "alembic_version",
        "users",
        "artists",
        "albums",
        "distinct_artists",
        "tracks",
        "track_guests",
        "playlists",
        "playlist_tracks",
        "playlist_follows",
        "likes",
        "album_favorites",
        "artist_favorites",
        "play_history",
        "radio_feedback",
        "track_descriptions",
        "fingerprints",
        "spotify_track_matches",
    )
)

Status = Literal["connecting", "preparing", "review", "copying", "merging", "done", "failed"]
_ENDED = ("done", "failed")


class OutgoingState(BaseModel):
    url: str
    token: str
    admin_id: int
    status: Status = "connecting"
    # The other server does not answer right now.
    offline: bool = False
    done_files: int = 0
    total_files: int = 0
    done_bytes: int = 0
    total_bytes: int = 0
    result: ResultOut | None = None
    error_code: str | None = None


class RefusedError(Exception):
    """The other server answered with an error."""

    def __init__(self, status: int, code: str) -> None:
        super().__init__(f"{status} {code}")
        self.status = status
        self.code = code

    @property
    def is_temporary(self) -> bool:
        return self.status in (408, 429) or self.status >= 500


class Connection(Protocol):
    """One request after the other; raises `OSError` when the other server cannot be reached."""

    def request(
        self,
        method: str,
        path: str,
        params: dict[str, str] | None = None,
        *,
        data: Any = None,
        file: Path | None = None,
    ) -> Any: ...

    def close(self) -> None: ...


def answer_of(status: int, body: bytes) -> Any:
    """What the other server said; raises `RefusedError`."""
    try:
        answer = json.loads(body) if body else None
    except ValueError:
        answer = None
    if 200 <= status < 300:
        return answer
    error = answer.get("error") if isinstance(answer, dict) else None
    code = error.get("code") if isinstance(error, dict) else None
    # A server from before transfers, or something else at this address.
    if status < 400 or (status in (404, 405) and code in (None, "not_found", "method_not_allowed")):
        raise RefusedError(status, "transfer_not_supported")
    raise RefusedError(status, code if isinstance(code, str) else "unknown_error")


class HttpConnection:
    """Keeps the connection open: a library has many small files."""

    def __init__(self, url: str, token: str) -> None:
        parts = urlsplit(url)
        host = parts.hostname or ""
        self._connection: http.client.HTTPConnection
        if parts.scheme == "https":
            self._connection = http.client.HTTPSConnection(
                host, parts.port, timeout=TIMEOUT_S, blocksize=_BLOCK, context=ssl.create_default_context()
            )
        else:
            self._connection = http.client.HTTPConnection(
                host, parts.port, timeout=TIMEOUT_S, blocksize=_BLOCK
            )
        self._token = token

    def request(
        self,
        method: str,
        path: str,
        params: dict[str, str] | None = None,
        *,
        data: Any = None,
        file: Path | None = None,
    ) -> Any:
        target = f"{path}?{urlencode(params)}" if params else path
        headers = {"Authorization": f"Bearer {self._token}"}
        try:
            if file is not None:
                headers["Content-Length"] = str(file.stat().st_size)
                headers["Content-Type"] = "application/octet-stream"
                with file.open("rb") as body:
                    self._connection.request(method, target, body, headers)
                    status, answer = self._read()
            else:
                encoded = json.dumps(data).encode() if data is not None else None
                if encoded is not None:
                    headers["Content-Type"] = "application/json"
                self._connection.request(method, target, encoded, headers)
                status, answer = self._read()
        except http.client.HTTPException as exc:
            self.close()
            raise OSError("The other server broke off the answer") from exc
        except OSError:
            self.close()
            raise
        return answer_of(status, answer)

    def _read(self) -> tuple[int, bytes]:
        response = self._connection.getresponse()
        body = response.read(_MAX_ANSWER + 1)
        if len(body) > _MAX_ANSWER:
            raise OSError("The answer is too large")
        return response.status, body

    def close(self) -> None:
        self._connection.close()


def ask_progress(connection: Connection) -> ProgressOut:
    try:
        return ProgressOut.model_validate(connection.request("GET", "/api/transfer"))
    except ValidationError as exc:
        raise RefusedError(404, "transfer_not_supported") from exc


def read_code(code: str) -> tuple[str, str]:
    """Address and token of the other server."""
    invalid = AppError(422, "invalid_transfer_code", "This is no code of a transfer")
    match = _CODE.fullmatch(code.strip())
    if match is None:
        raise invalid
    try:
        parts = urlsplit(match["url"])
        host, port = parts.hostname, parts.port
    except ValueError as exc:
        raise invalid from exc
    # The library, with the hashes of the passwords, does not travel unencrypted.
    is_safe = parts.scheme == "https" or (parts.scheme == "http" and host in LOCAL_HOSTS)
    if not host or port == 0 or not is_safe or parts.path or parts.query or parts.username:
        raise invalid
    return origin_of(match["url"]), match["token"]


def make_snapshot(engine: Engine, settings: Settings, admin_id: int, target: Path) -> None:
    """The library without everything the other server does not need, and the list of all files."""
    target.unlink(missing_ok=True)
    snapshot(engine, target)
    with closing(sqlite3.connect(target)) as copy:
        names = copy.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
        # The index keeps its content in tables of its own, which only it may write.
        for (name,) in names:
            if name not in _TABLES and not name.startswith(("tracks_fts_", "sqlite_")):
                copy.execute(f'DELETE FROM "{name}"')
        copy.executemany(
            "INSERT INTO server_state (key, value) VALUES (?, ?)",
            [(SOURCE_URL, settings.public_url), (SOURCE_ADMIN, str(admin_id))],
        )
        copy.execute(f"CREATE TABLE {FILES_TABLE} (path TEXT PRIMARY KEY, size INTEGER NOT NULL)")
        for folder in (settings.audio_dir, settings.covers_dir):
            files = (file for file in folder.rglob("*") if file.is_file() and not file.is_symlink())
            copy.executemany(
                f"INSERT INTO {FILES_TABLE} VALUES (?, ?)",
                ((file.relative_to(folder.parent).as_posix(), file.stat().st_size) for file in files),
            )
        with Session(engine) as db:
            # What a private song shares with others lies in the data folder as well.
            copy.executemany(
                f"INSERT OR IGNORE INTO {FILES_TABLE} VALUES (?, ?)", originals.elsewhere(db, settings)
            )
        copy.commit()
        copy.execute("VACUUM")


def _sha256(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


class TransferSender:
    def __init__(
        self,
        settings: Settings,
        engine: Engine,
        sessions: sessionmaker[Session],
        connect: Callable[[str, str], Connection] = HttpConnection,
    ) -> None:
        self._settings = settings
        self._engine = engine
        self._sessions = sessions
        # Tests replace it.
        self.connect = connect
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._state: OutgoingState | None = None
        self._loaded = False

    # --- state --------------------------------------------------------------------------------------------

    @property
    def state(self) -> OutgoingState | None:
        with self._lock:
            if not self._loaded:
                with self._sessions() as db:
                    value = get_server_state(db, STATE_KEY)
                self._state = OutgoingState.model_validate_json(value) if value else None
                self._loaded = True
            return self._state

    def _save(self) -> None:
        with self._sessions() as db:
            set_server_state(db, STATE_KEY, self._state.model_dump_json() if self._state else "")
            db.commit()

    def _update(self, state: OutgoingState, **fields: Any) -> None:
        """Ignored when the transfer was cancelled meanwhile. Progress is not worth a write."""
        with self._lock:
            if self._state is not state:
                return
            changes_status = fields.get("status", state.status) != state.status
            for name, value in fields.items():
                setattr(state, name, value)
            if state.status in _ENDED:
                state.token = ""
            if changes_status:
                self._save()

    # --- control ------------------------------------------------------------------------------------------

    def begin(self, code: str, admin: User) -> None:
        """Checks the code right away, so that a typing mistake shows at once."""
        url, token = read_code(code)
        if url == origin_of(self._settings.public_url):
            raise AppError(422, "transfer_to_itself", "This is the code of this server")
        with self._lock:
            if self.state is not None and self.state.status not in _ENDED:
                raise AppError(409, "transfer_active", "A transfer is running")
        connection = self.connect(url, token)
        try:
            ask_progress(connection)
        except RefusedError as exc:
            raise AppError(502, exc.code, "The other server refused") from exc
        except OSError as exc:
            raise AppError(502, "transfer_unreachable", "The other server cannot be reached") from exc
        finally:
            connection.close()
        with self._lock:
            self._state = OutgoingState(url=url, token=token, admin_id=admin.id)
            self._save()
        self.resume()

    def resume(self) -> None:
        """After a start of the server, or of a transfer."""
        state = self.state
        if state is None or state.status in _ENDED or not self._settings.run_background_tasks:
            return
        self._stop = threading.Event()
        self._thread = threading.Thread(
            target=self._run, args=(state, self._stop), name="transfer-sender", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def discard(self) -> None:
        """Cancel, or hide what is over. The other server keeps waiting until its admin cancels there."""
        self.stop()
        with self._lock:
            self._state = None
            self._save()
        self._snapshot.unlink(missing_ok=True)

    # --- work ---------------------------------------------------------------------------------------------

    @property
    def _snapshot(self) -> Path:
        return paths.tmp_dir(self._settings) / "transfer.db"

    def _run(self, state: OutgoingState, stop: threading.Event) -> None:
        failures = 0
        while not stop.is_set() and state.status not in _ENDED:
            try:
                goes_on = self.step(state, stop)
                failures = 0
                self._update(state, offline=False, error_code=None)
                if not goes_on:
                    stop.wait(POLL_S)
            except RefusedError as exc:
                if not exc.is_temporary:
                    logger.warning("The other server refused the transfer: %s", exc)
                    self._update(state, status="failed", error_code=exc.code)
                    return
                self._update(state, error_code=exc.code)
                failures += 1
            except OSError as exc:
                logger.info("The transfer waits for the other server: %s", exc)
                self._update(state, offline=True)
                failures += 1
            except Exception:
                logger.exception("The transfer failed")
                self._update(state, status="failed", error_code="unknown_error")
                return
            if failures:
                stop.wait(RETRY_S[min(failures, len(RETRY_S)) - 1])

    def step(self, state: OutgoingState, stop: threading.Event | None = None) -> bool:
        """Do what the other server needs next; False when it is not our turn."""
        stop = stop or threading.Event()
        with closing(self.connect(state.url, state.token)) as connection:
            there = ask_progress(connection)
            if there.status == "waiting":
                self._update(state, status="preparing")
                self._send_library(connection, state)
                return True
            # After a failure the admin there can try again, so this side stays ready.
            status = "review" if there.status == "failed" else there.status
            self._update(
                state,
                status=status,
                error_code=None,
                result=there.result,
                done_files=there.done_files,
                total_files=there.total_files,
                done_bytes=there.done_bytes,
                total_bytes=there.total_bytes,
            )
            if there.status != "copying":
                return False
            files = connection.request("GET", "/api/transfer/files")
        self._send_files(state, [str(file["path"]) for file in files], stop)
        return bool(files)

    def _send_library(self, connection: Connection, state: OutgoingState) -> None:
        file = self._snapshot
        file.parent.mkdir(parents=True, exist_ok=True)
        try:
            make_snapshot(self._engine, self._settings, state.admin_id, file)
            connection.request("PUT", "/api/transfer/library", {"sha256": _sha256(file)}, file=file)
        finally:
            file.unlink(missing_ok=True)

    def _send_files(self, state: OutgoingState, files: list[str], stop: threading.Event) -> None:
        queue = iter(files)
        lock = threading.Lock()
        missing: list[str] = []
        failed = threading.Event()

        def work() -> None:
            with closing(self.connect(state.url, state.token)) as connection:
                while not stop.is_set() and not failed.is_set():
                    with lock:
                        path = next(queue, None)
                    if path is None:
                        return
                    try:
                        size = self._send_file(connection, path, stop)
                    except BaseException:
                        failed.set()
                        raise
                    with lock:
                        if size is None:
                            missing.append(path)
                        else:
                            self._update(
                                state,
                                done_files=state.done_files + 1,
                                done_bytes=state.done_bytes + size,
                            )

        with ThreadPoolExecutor(PARALLEL_FILES, thread_name_prefix="transfer") as pool:
            workers = [pool.submit(work) for _ in range(PARALLEL_FILES)]
        for start in range(0, len(missing), _MISSING_CHUNK):
            chunk = missing[start : start + _MISSING_CHUNK]
            with closing(self.connect(state.url, state.token)) as connection:
                connection.request("POST", "/api/transfer/missing", data={"paths": chunk})
        for worker in workers:
            worker.result()

    def _send_file(self, connection: Connection, path: str, stop: threading.Event) -> int | None:
        """The size, or None when the file is no longer here."""
        try:
            # Only media: the same folder has the database and cookies.
            with self._sessions() as db:
                file = originals.file_of(db, self._settings, path)
        except ValueError as exc:
            raise RefusedError(400, "transfer_invalid") from exc
        try:
            size = file.stat().st_size
            params = {"path": path, "sha256": _sha256(file)}
        except FileNotFoundError:
            return None
        for attempt in range(_BUSY_RETRIES + 1):
            try:
                connection.request("PUT", "/api/transfer/files", params, file=file)
                break
            except FileNotFoundError:
                return None
            except RefusedError as exc:
                # A proxy limits requests per second, and thousands of small covers can be faster.
                if exc.status != 429 or attempt == _BUSY_RETRIES or stop.wait(BUSY_WAIT_S):
                    raise
        return size
