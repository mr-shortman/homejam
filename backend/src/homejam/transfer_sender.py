"""The sending side of a transfer between two servers: a thread that brings the other server what it asks for.

It has no plan of its own. It asks the other server how far it is and does the next step, so both can restart
at any time. Nothing changes on this server: what only nodes have is fetched for the way and deleted again."""

from __future__ import annotations

import hashlib
import http.client
import json
import logging
import re
import secrets
import shutil
import sqlite3
import ssl
import threading
from collections import Counter, defaultdict
from collections.abc import Callable, Collection, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from functools import partial
from pathlib import Path
from typing import Any, Literal, Protocol
from urllib.parse import urlencode, urlsplit

from pydantic import BaseModel, ValidationError
from sqlalchemy import Engine, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from homejam import originals, paths
from homejam.config import LOCAL_HOSTS, Settings
from homejam.errors import AppError
from homejam.library_file import write_file
from homejam.middleware import origin_of
from homejam.models import NodeSong, Track, User, get_server_state, set_server_state
from homejam.node_music import NodeMusic
from homejam.transfer import CREATE_FILES, FILES_TABLE, SOURCE_ADMIN, SOURCE_URL, ResultOut
from homejam.transfer_receiver import TOKEN_PREFIX, ProgressOut

logger = logging.getLogger(__name__)

STATE_KEY = "transfer_outgoing"
# Covers are thousands of tiny files, so most of the time is waiting for answers.
PARALLEL_FILES = 3
POLL_S = 3.0
RETRY_S = (5.0, 15.0, 60.0, 300.0)
BUSY_WAIT_S = 1.0
# The other server compares both libraries before it answers.
TIMEOUT_S = 900
_BLOCK = 256 * 1024
_MISSING_CHUNK = 2000
_BUSY_RETRIES = 30
# How often the other server may want a piece again before the whole step is repeated.
_MAX_STEPS_BACK = 3
# After this many tries a song counts as lost that a node has, but cannot bring.
_MAX_REFUSALS = 5
# What nodes have of a song (`NodeSong.kind`) that is missing here.
_KINDS = {".m4a": "aac", ".flac": "flac", ".original": "flac"}
# Whatever the other server says: smaller pieces only cost time, larger ones memory.
_MIN_PART, _MAX_PART = 64 * 1024, 32 * 1024**2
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
        "heard_songs",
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

    @property
    def can_retry(self) -> bool:
        return self.status == "failed" and self.token != ""


class RefusedError(Exception):
    """The other server answered with an error."""

    def __init__(self, status: int, code: str) -> None:
        super().__init__(f"{status} {code}")
        self.status = status
        self.code = code

    @property
    def is_temporary(self) -> bool:
        # `transfer_changed`: an answer got lost and the other server is one step further. Ask it again.
        return self.status in (408, 429) or self.status >= 500 or self.code == "transfer_changed"


class LocalError(RefusedError):
    """This server cannot read its own library. It tries again, a disk may come back."""

    def __init__(self) -> None:
        super().__init__(507, "transfer_sender_storage")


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
        piece: bytes | None = None,
    ) -> Any: ...

    def close(self) -> None: ...


def answer_of(status: int, body: bytes) -> Any:
    """What the other server said; raises `RefusedError`, or `OSError` when only its proxy answers."""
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
    if not isinstance(code, str):
        # Homejam always gives a reason, so this is a proxy: the server behind it is down, or it has a limit
        # for uploads or a login of its own.
        if status >= 500:
            raise OSError(f"The proxy of the other server answers with {status}")
        code = "transfer_proxy"
    # Here it would sound as if this server was full.
    raise RefusedError(status, "transfer_receiver_full" if code == "storage_full" else code)


@contextmanager
def _local_errors() -> Iterator[None]:
    """An `OSError` here is about this server, not about the connection to the other one."""
    try:
        yield
    except (OSError, sqlite3.Error, SQLAlchemyError) as exc:
        logger.warning("This server cannot read its own library", exc_info=exc)
        raise LocalError from exc


def _received(answer: Any) -> int:
    received = answer.get("received") if isinstance(answer, dict) else None
    if not isinstance(received, int) or received < 0:
        raise RefusedError(502, "transfer_proxy")
    return received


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
        piece: bytes | None = None,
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
                encoded = json.dumps(data).encode() if data is not None else piece
                if encoded is not None:
                    is_json = data is not None
                    headers["Content-Type"] = "application/json" if is_json else "application/octet-stream"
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
    write_file(engine, target)
    with closing(sqlite3.connect(target)) as copy:
        names = copy.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
        for (name,) in names:
            if name not in _TABLES:
                copy.execute(f'DELETE FROM "{name}"')
        copy.executemany(
            "INSERT INTO server_state (key, value) VALUES (?, ?)",
            [(SOURCE_URL, settings.public_url), (SOURCE_ADMIN, str(admin_id))],
        )
        copy.execute(CREATE_FILES)
        for folder in (settings.audio_dir, settings.covers_dir):
            files = (file for file in folder.rglob("*") if file.is_file() and not file.is_symlink())
            copy.executemany(
                f"INSERT INTO {FILES_TABLE} VALUES (?, ?)",
                ((file.relative_to(folder.parent).as_posix(), file.stat().st_size) for file in files),
            )
        with Session(engine) as db:
            add = f"INSERT OR IGNORE INTO {FILES_TABLE} VALUES (?, ?)"
            # What a private song shares with others lies in the data folder as well.
            copy.executemany(add, originals.elsewhere(db, settings))
            here = {path for (path,) in copy.execute(f"SELECT path FROM {FILES_TABLE}")}
            copy.executemany(add, _on_nodes(db, here))
        copy.commit()
        copy.execute("VACUUM")


def _on_nodes(db: Session, here: Collection[str]) -> Iterator[tuple[str, int]]:
    """What only nodes have of the songs (`Copies.make_room`), by the paths the files would have `here`.
    Also of nodes that are away at the moment: the transfer waits for them."""
    kinds: defaultdict[str, dict[str, int]] = defaultdict(dict)
    for audio_id, kind, size in db.execute(select(NodeSong.audio_id, NodeSong.kind, NodeSong.size)):
        kinds[audio_id][kind] = size
    songs = select(Track.youtube_id, Track.source_audio).where(
        Track.private_to.is_(None),
        Track.temporary_until.is_(None),
        Track.source_id.is_(None),
        Track.status == "ready",
    )
    for audio_id, audio in db.execute(songs):
        sizes = kinds.get(audio_id)
        if sizes is None or audio_id is None:
            continue
        original = paths.original_rel_path(audio_id)
        is_lossless = bool(audio and audio["flac"])
        if is_lossless and (original in here or paths.flac_rel_path(audio_id) in here):
            continue
        if is_lossless and "flac" in sizes:
            # The other server plays a lossless song from its original alone, but not from the FLAC file.
            yield original, sizes["flac"]
        elif "aac" in sizes and not (audio and audio["codec"] == "aac" and original in here):
            yield paths.audio_rel_path(audio_id), sizes["aac"]


def _is_aac(db: Session, audio_id: str) -> bool:
    track = db.scalar(select(Track).where(Track.youtube_id == audio_id, Track.private_to.is_(None)))
    return track is not None and track.source_audio is not None and track.source_audio["codec"] == "aac"


class _NodesAwayError(Exception):
    """A file is only on nodes, and none of them can bring it now."""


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
        *,
        nodes: NodeMusic | None = None,
    ) -> None:
        self._settings = settings
        self._nodes = nodes
        # How often a node that was there could not bring a file.
        self._refusals: Counter[str] = Counter()
        self._engine = engine
        self._sessions = sessions
        # Tests replace it.
        self.connect = connect
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._state: OutgoingState | None = None
        self._loaded = False
        # The snapshot of this transfer is complete, and a lost connection does not need a new one.
        self._has_snapshot = False
        # Bytes that arrived since the start, to tell a slow connection from none.
        self._sent = 0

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
            # After other failures the admin can try again with the same code.
            if state.status == "done" or state.error_code == "invalid_transfer_token":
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

    def retry(self) -> None:
        """After a failure whose reason is gone, for example an update of the other server."""
        with self._lock:
            state = self.state
            if state is None or not state.can_retry:
                raise AppError(409, "transfer_changed", "The transfer is at another step")
            state.status = "connecting"
            state.error_code = None
            self._save()
        self.resume()

    def resume(self) -> None:
        """After a start of the server, or of a transfer."""
        self._forget_snapshot()
        self._refusals.clear()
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
        self._forget_snapshot()

    # --- work ---------------------------------------------------------------------------------------------

    @property
    def _snapshot(self) -> Path:
        return paths.transfer_library_dir(self._settings) / "outgoing" / "library.db"

    def _forget_snapshot(self) -> None:
        self._has_snapshot = False
        paths.remove_transfer_library(self._snapshot.parent)

    def _run(self, state: OutgoingState, stop: threading.Event) -> None:
        failures = 0
        while not stop.is_set() and state.status not in _ENDED:
            sent = self._sent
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
                    self._forget_snapshot()
                    return
                logger.info("The transfer waits: %s", exc)
                self._update(state, offline=False, error_code=exc.code)
                failures += 1
            except OSError as exc:
                logger.info("The transfer waits for the other server: %s", exc)
                self._update(state, offline=True, error_code=None)
                failures += 1
            except Exception:
                logger.exception("The transfer failed")
                self._update(state, status="failed", error_code="unknown_error")
                self._forget_snapshot()
                return
            if self._sent > sent:
                # Something arrived, so the connection works. It is only not reliable.
                failures = min(failures, 1)
            if failures:
                stop.wait(RETRY_S[min(failures, len(RETRY_S)) - 1])

    def step(self, state: OutgoingState, stop: threading.Event | None = None) -> bool:
        """Do what the other server needs next; False when it is not our turn."""
        stop = stop or threading.Event()
        with closing(self.connect(state.url, state.token)) as connection:
            there = ask_progress(connection)
            if there.status == "waiting":
                self._update(state, status="preparing")
                self._send_library(connection, state, there.part_bytes, stop)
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
        self._send_files(state, [str(file["path"]) for file in files], stop, there.part_bytes)
        return bool(files)

    def _send_library(
        self, connection: Connection, state: OutgoingState, part_bytes: int, stop: threading.Event
    ) -> None:
        file = self._snapshot
        with _local_errors():
            if not self._has_snapshot or not file.is_file():
                file.parent.mkdir(parents=True, exist_ok=True)
                make_snapshot(self._engine, self._settings, state.admin_id, file)
                self._has_snapshot = True
            sha256 = _sha256(file)
        if part_bytes and file.stat().st_size > part_bytes:
            self._send_parts(connection, file, {"sha256": sha256}, part_bytes, stop)
        else:
            connection.request("PUT", "/api/transfer/library", {"sha256": sha256}, file=file)
        # Kept after an error: what arrived of it is worth something only with the same file.
        self._forget_snapshot()

    def _send_files(
        self, state: OutgoingState, files: list[str], stop: threading.Event, part_bytes: int = 0
    ) -> None:
        queue = iter(files)
        lock = threading.Lock()
        missing: list[str] = []
        waiting: list[str] = []
        failed = threading.Event()

        def work() -> None:
            with closing(self.connect(state.url, state.token)) as connection:
                while not stop.is_set() and not failed.is_set():
                    with lock:
                        path = next(queue, None)
                    if path is None:
                        return
                    try:
                        size = self._send_file(connection, path, stop, part_bytes)
                    except _NodesAwayError:
                        # The others do not wait for it.
                        waiting.append(path)
                        continue
                    except BaseException:
                        failed.set()
                        raise
                    with lock:
                        if size is None:
                            missing.append(path)
                        else:
                            self._sent += size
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
        if waiting:
            logger.info("%d files are only on nodes that cannot bring them now", len(waiting))
            raise RefusedError(503, "transfer_nodes_away")

    def _send_file(
        self, connection: Connection, path: str, stop: threading.Event, part_bytes: int = 0
    ) -> int | None:
        """The size, or None when the file is no longer here, or cannot be read."""
        try:
            # Only media: the same folder has the database and cookies.
            with _local_errors(), self._sessions() as db:
                found = originals.file_of(db, self._settings, path)
        except ValueError as exc:
            raise RefusedError(400, "transfer_invalid") from exc
        if isinstance(found, Path) and (found.is_file() or found.suffix not in _KINDS):
            return self._send_whole(connection, path, found, stop, part_bytes)
        # The hash and every part come from the same bytes, also when the file gets another name meanwhile.
        copy = paths.tmp_dir(self._settings) / f"send-{secrets.token_hex(8)}"
        try:
            with _local_errors():
                copy.parent.mkdir(parents=True, exist_ok=True)
                if not isinstance(found, Path):
                    found.write_to(copy)
                elif not self._fetch(found, copy):
                    copy = found
            return self._send_whole(connection, path, copy, stop, part_bytes)
        finally:
            if copy != found:
                copy.unlink(missing_ok=True)

    def _fetch(self, file: Path, target: Path) -> bool:
        """What is only on nodes, without a place in the library: that may be too small for all of it. False
        when no node has the file."""
        audio_id = file.stem
        with self._sessions() as db:
            held = set(db.scalars(select(NodeSong.kind).where(NodeSong.audio_id == audio_id)))
            kind = _KINDS[file.suffix]
            if file.suffix == ".original" and kind not in held and _is_aac(db, audio_id):
                # An upload that was moved since the snapshot. Without its tags the AAC file is the same.
                kind = "aac"
            look = originals.lossless if kind == "flac" else originals.playable
            made = look(db, self._settings, audio_id)
            if made is not None:
                # Somebody has played it meanwhile, so it is here again.
                if isinstance(made, Path):
                    shutil.copyfile(made, target)
                else:
                    made.write_to(target)
                return True
            if self._nodes is None or kind not in held:
                return False
            is_there = self._nodes.has(db, audio_id, kind)
        if is_there and self._nodes.fetch(audio_id, kind, target):
            return True
        if is_there:
            self._refusals[file.name] += 1
            if self._refusals[file.name] >= _MAX_REFUSALS:
                logger.warning("No node can bring %s, it stays behind", file.name)
                return False
        raise _NodesAwayError

    def _send_whole(
        self, connection: Connection, path: str, file: Path, stop: threading.Event, part_bytes: int
    ) -> int | None:
        try:
            size = file.stat().st_size
            params = {"path": path, "sha256": _sha256(file)}
        except OSError as exc:
            self._check_disk()
            if not isinstance(exc, FileNotFoundError):
                # One damaged file does not keep the others from arriving.
                logger.warning("A file cannot be read and stays behind: %s", path, exc_info=exc)
            return None
        try:
            if part_bytes and size > part_bytes:
                self._send_parts(connection, file, params, part_bytes, stop)
            else:
                put = partial(connection.request, "PUT", "/api/transfer/files", params, file=file)
                self._patiently(put, stop)
        except FileNotFoundError:
            self._check_disk()
            return None
        return size

    def _check_disk(self) -> None:
        """Without the disk every file looks deleted, and the whole library would stay behind."""
        with _local_errors():
            if not self._settings.audio_dir.is_dir():
                raise FileNotFoundError(self._settings.audio_dir)

    def _send_parts(
        self,
        connection: Connection,
        file: Path,
        params: dict[str, str],
        part_bytes: int,
        stop: threading.Event,
    ) -> None:
        """Goes on where the last try ended."""
        part_bytes = min(max(part_bytes, _MIN_PART), _MAX_PART)
        size = file.stat().st_size
        params = {**params, "size": str(size)}
        path = "/api/transfer/parts"
        received = _received(connection.request("GET", path, params))
        steps_back = 0
        with file.open("rb") as source:
            while received < size:
                if stop.is_set():
                    raise RefusedError(408, "upload_incomplete")
                source.seek(received)
                piece = source.read(part_bytes)
                target = {**params, "offset": str(received)}
                put = partial(connection.request, "PUT", path, target, piece=piece)
                before, received = received, _received(self._patiently(put, stop))
                if received > before:
                    self._sent += received - before
                    continue
                steps_back += 1
                if steps_back > _MAX_STEPS_BACK:
                    raise RefusedError(408, "upload_incomplete")

    def _patiently(self, request: Callable[[], Any], stop: threading.Event) -> Any:
        """A proxy limits requests per second, and thousands of small covers can be faster."""
        for _ in range(_BUSY_RETRIES):
            try:
                return request()
            except RefusedError as exc:
                if exc.status != 429 or stop.wait(BUSY_WAIT_S):
                    raise
        return request()
