"""Encrypted backups of everything to the nodes, with restic.

Every node has a complete copy, so any single one is enough to bring everything back. One backup runs at a
time. A pause ends restic: what was uploaded stays, `repair index` finds it, and the next run goes on from
there. So a pause may last for days, and a restart of the server or a lost line are the same thing.

The key is a file in the data folder. The admin has to confirm that a copy of it is somewhere else, because
without it no backup can be read by anybody."""

import asyncio
import contextlib
import json
import logging
import os
import secrets
import shutil
import signal
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from sqlalchemy import Engine, select, update
from sqlalchemy.orm import Session, sessionmaker

from homejam import paths
from homejam.backup import write_latest
from homejam.config import Settings
from homejam.errors import AppError
from homejam.models import (
    BackupRun,
    MusicFolder,
    Node,
    get_server_state,
    set_server_state,
    utcnow,
)
from homejam.node_repository import repository_url
from homejam.nodes import NodeHub

logger = logging.getLogger(__name__)

KEY_SAVED = "backup_key_saved_at"
HOUR = "node_backup_hour"
DEFAULT_HOUR = 2
# What a new installation needs besides the data folder, see `restore.py`.
SETTINGS_FILE = "settings.json"
# Besides the database copy these parts of the data folder can be made again or belong to this moment.
CACHE_DIR = "restic-cache"

KEEP = ("--keep-daily", "7", "--keep-weekly", "5", "--keep-monthly", "12")
PRUNE_INTERVAL = timedelta(days=7)
CHECK_INTERVAL = timedelta(days=7)
# This much is read back from the node by every check, chosen at random.
CHECK_BYTES = "200M"
RETRY_AFTER = timedelta(hours=1)
POLL_S = 30
# restic itself tries again for 15 minutes. This is longer than most routers need to start.
LOST_AFTER_S = 5 * 60
STOP_S = 20
SPEED_PERIOD_S = 15

NO_REPOSITORY = 10
WRONG_KEY = 12
INCOMPLETE = 3

# Errors that may be gone in an hour. Others wait for the next day, or an admin.
_PASSING = ("node_failed", "restic_failed", "internal")

Phase = Literal["snapshot", "connect", "repair", "upload", "expire", "prune", "check"]
Ending = Literal["paused", "cancelled", "interrupted"]
# Without 0, 1, I and O, which look alike on paper.
_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def key_path(settings: Settings) -> Path:
    return settings.data_dir / "backup.key"


def backup_key(settings: Settings) -> str:
    """The password of all backups of this server; made at the first call. 160 bits."""
    path = key_path(settings)
    with contextlib.suppress(FileNotFoundError):
        return path.read_text().strip()
    key = "-".join("".join(secrets.choice(_ALPHABET) for _ in range(4)) for _ in range(8))
    new = path.with_suffix(f".{secrets.token_hex(4)}")
    new.touch(mode=0o600)
    new.write_text(key + "\n")
    try:
        # Two at once: the first one counts.
        os.link(new, path)
    except FileExistsError:
        return path.read_text().strip()
    finally:
        new.unlink()
    return key


class Failed(Exception):
    def __init__(self, code: str, text: str = "") -> None:
        super().__init__(text or code)
        self.code = code
        self.text = text


class Stopped(Exception):
    """By an admin, the end of the server or a lost connection."""


@dataclass
class Current:
    """What the app shows of the backup that runs."""

    node_id: int
    run_id: int
    started_at: datetime
    phase: Phase = "snapshot"
    files_done: int = 0
    files_total: int = 0
    bytes_done: int = 0
    bytes_total: int = 0
    seconds_left: int | None = None
    ending: Ending | None = None
    # The node has no space left. restic would try again for a long time.
    full: bool = False
    # Bytes that went over the line, with the time.
    moved: deque[tuple[float, int]] = field(default_factory=lambda: deque(maxlen=600))

    def bytes_per_s(self) -> int | None:
        while len(self.moved) > 2 and self.moved[-1][0] - self.moved[0][0] > SPEED_PERIOD_S:
            self.moved.popleft()
        if len(self.moved) < 2 or self.moved[-1][0] - self.moved[0][0] < 1:
            return None
        (start, first), (end, last) = self.moved[0], self.moved[-1]
        return round((last - first) / (end - start))


class BackupManager:
    """`restic` and `now` are attributes tests replace."""

    def __init__(
        self, settings: Settings, engine: Engine, sessions: sessionmaker[Session], hub: NodeHub
    ) -> None:
        self._settings = settings
        self._engine = engine
        self._sessions = sessions
        self._hub = hub
        self.restic: tuple[str, ...] = ("nice", "-n", "19", "restic")
        self.now: Callable[[], datetime] = utcnow
        self.current: Current | None = None
        self.queue: list[int] = []
        self._process: asyncio.subprocess.Process | None = None
        self._stop = asyncio.Event()
        self._wakeup = asyncio.Event()
        self._loop: asyncio.AbstractEventLoop | None = None

    @property
    def available(self) -> bool:
        return shutil.which(self.restic[-1]) is not None

    # --- what an admin does; on the event loop -------------------------------------------------------------

    def start(self, node_id: int) -> None:
        """Now, or as soon as the others are done and the node is there."""
        if not self.available:
            raise AppError(409, "restic_missing", "restic is not installed on the server")
        if self.busy_with(node_id) or node_id in self.queue:
            return
        self.queue.append(node_id)
        self.wake()

    def stop(self, node_id: int, ending: Ending) -> None:
        if node_id in self.queue:
            self.queue.remove(node_id)
        if self.current is not None and self.current.node_id == node_id:
            self._end(ending)

    def _end(self, ending: Ending) -> None:
        if self.current is not None and self.current.ending is None:
            self.current.ending = ending
            self._stop.set()

    def busy_with(self, node_id: int) -> bool:
        return self.current is not None and self.current.node_id == node_id

    # --- the loop -------------------------------------------------------------------------------------------

    async def run(self) -> None:
        self._loop = asyncio.get_running_loop()
        self._hub.wake = self.wake
        await asyncio.to_thread(self._recover)
        while True:
            self._wakeup.clear()
            try:
                node_id = await asyncio.to_thread(self._next)
                if node_id is not None:
                    await self._back_up(node_id)
                    continue
            except Exception:
                logger.exception("The loop of the backups failed")
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._wakeup.wait(), POLL_S)

    def wake(self) -> None:
        """Thread-safe."""
        if self._loop is not None and not self._loop.is_closed():
            self._loop.call_soon_threadsafe(self._wakeup.set)

    def _recover(self) -> None:
        """What ran when the server ended goes on by itself."""
        with self._sessions() as db:
            db.execute(
                update(BackupRun)
                .where(BackupRun.status == "running")
                .values(status="interrupted", finished_at=self.now())
            )
            db.commit()

    def _next(self) -> int | None:
        for node_id in self.queue:
            if self._hub.online(node_id):
                self.queue.remove(node_id)
                return node_id
        if not self.available:
            return None
        now = self.now()
        with self._sessions() as db:
            if get_server_state(db, KEY_SAVED) is None:
                return None
            due = last_due(db, now)
            for node in db.scalars(select(Node).where(Node.paused_at.is_(None)).order_by(Node.id)):
                if self._hub.online(node.id) and self._has_storage(node.id) and _is_due(db, node, due, now):
                    return node.id
        return None

    def _has_storage(self, node_id: int) -> bool:
        report = self._hub.report_of(node_id)
        return report is not None and report.storage is not None

    async def _back_up(self, node_id: int) -> None:
        self._stop.clear()
        with self._sessions() as db:
            node = db.get(Node, node_id)
            if node is None:
                return
            run = BackupRun(node_id=node_id, status="running", started_at=self.now(), steps=[])
            db.add(run)
            db.commit()
            current = self.current = Current(node_id, run.id, run.started_at)
        self._hub.publish()
        watch = asyncio.create_task(self._watch(current))
        result: dict[str, Any] = {}
        try:
            await self._steps(current, result)
            result["status"] = "done"
        except Stopped:
            if current.full:
                result.update(status="failed", error_code="storage_full")
            else:
                result["status"] = current.ending or "interrupted"
        except asyncio.CancelledError:
            result["status"] = "interrupted"
            raise
        except Failed as exc:
            result.update(status="failed", error_code=exc.code, error_text=exc.text[-2000:] or None)
            logger.warning("The backup to node %s failed: %s %s", node_id, exc.code, exc.text)
        except Exception as exc:
            result.update(status="failed", error_code="internal", error_text=str(exc)[-2000:])
            logger.exception("The backup to node %s failed", node_id)
        finally:
            watch.cancel()
            self.current = None
            with self._sessions() as db:
                # The node may have been removed meanwhile.
                db.execute(
                    update(BackupRun)
                    .where(BackupRun.id == current.run_id)
                    .values(finished_at=self.now(), **result)
                )
                db.commit()
            self._hub.publish()

    async def _watch(self, current: Current) -> None:
        """The speed, and the end when the node does not come back."""
        while True:
            await asyncio.sleep(1)
            current.moved.append((time.monotonic(), self._hub.moved[current.node_id]))
            if self._hub.refusals.get(current.node_id) == 507:
                current.full = True
                self._stop.set()
            lost = self._hub.disconnected_at.get(current.node_id)
            if lost is not None and time.monotonic() - lost > LOST_AFTER_S:
                self._end("interrupted")

    # --- one backup -----------------------------------------------------------------------------------------

    def _phase(self, current: Current, phase: Phase) -> None:
        if self._stop.is_set():
            raise Stopped
        current.phase = phase
        with self._sessions() as db:
            run = db.get(BackupRun, current.run_id)
            if run is None:
                raise Stopped
            run.steps = [*run.steps, {"phase": phase, "started_at": self.now().isoformat() + "Z"}]
            db.commit()

    def _node(self, node_id: int, **values: Any) -> Node:
        with self._sessions(expire_on_commit=False) as db:
            node = db.get(Node, node_id)
            if node is None:
                raise Stopped
            for name, value in values.items():
                setattr(node, name, value)
            db.commit()
            return node

    async def _steps(self, current: Current, result: dict[str, Any]) -> None:
        node_id = current.node_id
        self._phase(current, "snapshot")
        await asyncio.to_thread(self._write_snapshot)

        self._phase(current, "connect")
        await self._open(node_id)
        if self._node(node_id).unclean:
            self._phase(current, "repair")
            # Nobody else uses this storage, so every lock is one of a run that ended early.
            await self._must(node_id, "unlock", "--remove-all")
            await self._must(node_id, "repair", "index")

        self._phase(current, "upload")
        node = self._node(node_id, unclean=True)
        await self._upload(current, node.limit_mbit, result)

        self._phase(current, "expire")
        await self._must(
            node_id, "forget", "--host", "homejam", "--group-by", "host", *KEEP, "--retry-lock", "2m"
        )
        if _is_old(node.last_prune_at, self.now(), PRUNE_INTERVAL):
            self._phase(current, "prune")
            await self._must(node_id, "prune", "--max-unused", "10%")
            self._node(node_id, last_prune_at=self.now())
        if node.last_check_ok is False or _is_old(node.last_check_at, self.now(), CHECK_INTERVAL):
            self._phase(current, "check")
            code, text = await self._restic(node_id, "check", f"--read-data-subset={CHECK_BYTES}")
            if code != 0 and self._refusal(node_id) is not None:
                raise self._failure(node_id, text)
            self._node(node_id, last_check_at=self.now(), last_check_ok=code == 0)
            if code != 0:
                raise Failed("damaged", text)
        self._node(node_id, unclean=False)

    def _write_snapshot(self) -> None:
        write_latest(self._engine, self._settings)
        settings = self._settings
        content = {
            "public_url": settings.public_url,
            # The tokens of bridges, analyzers and nodes count only with the secret they were made with.
            "session_secret": settings.session_secret,
            "data_dir": str(settings.data_dir.resolve()),
            "media_dir": str(settings.media_root.resolve()),
            "library_dir": str(settings.library_dir.resolve()),
        }
        target = settings.backups_dir / SETTINGS_FILE
        new = target.with_suffix(".new")
        new.unlink(missing_ok=True)
        new.touch(mode=0o600)
        new.write_text(json.dumps(content))
        new.replace(target)

    async def _open(self, node_id: int) -> None:
        """The repository on the node, a new one when there was none."""
        code, text = await self._restic(node_id, "cat", "config")
        if code == NO_REPOSITORY:
            with self._sessions() as db:
                known = db.scalar(
                    select(BackupRun.id).where(BackupRun.node_id == node_id, BackupRun.status == "done")
                )
            if known is not None:
                # More likely a disk that is not mounted than somebody who wants a new beginning.
                raise Failed("backup_gone", text)
            await self._must(node_id, "init")
            # There is nothing to clean up in a new one.
            self._node(node_id, last_prune_at=self.now())
        elif code == WRONG_KEY:
            raise Failed("other_key", text)
        elif code != 0:
            raise self._failure(node_id, text)

    def sources(self) -> list[Path]:
        """The data folder, what of it is on another disk, and the music folders chosen for it."""
        settings = self._settings
        data, media = settings.data_dir.resolve(), settings.media_root.resolve()
        found = [data]
        if media != data:
            found += [media / part for part in ("audio", "music", "uploads")]
        library = settings.library_dir.resolve()
        if not any(library.is_relative_to(folder) for folder in found):
            found.append(library)
        with self._sessions() as db:
            names = db.scalars(select(MusicFolder.name).where(MusicFolder.backup).order_by(MusicFolder.id))
            found += [settings.folders[name].resolve() for name in names if name in settings.folders]
        return [folder for folder in found if folder.is_dir()]

    def excludes(self) -> list[Path]:
        settings = self._settings
        data, media = settings.data_dir.resolve(), settings.media_root.resolve()
        found = [data / name for name in ("tmp", "transfer", "restore", "homejam.db*", CACHE_DIR)]
        found.append(data / "backups" / "homejam-*.db")
        if media != data:
            # What is left there from before a move.
            found += [data / part for part in ("audio", "music", "uploads")]
        return found

    async def _upload(self, current: Current, limit_mbit: int | None, result: dict[str, Any]) -> None:
        arguments = ["backup", "--json", "--host", "homejam", "--group-by", "host", "--tag", "homejam"]
        arguments += ["--read-concurrency", "1", "--retry-lock", "2m"]
        if limit_mbit is not None:
            arguments += ["--limit-upload", str(max(1, limit_mbit * 1000**2 // 8 // 1024))]
        arguments += [f"--exclude={path}" for path in self.excludes()]
        arguments += [str(path) for path in await asyncio.to_thread(self.sources)]

        def show(line: str) -> None:
            try:
                message = json.loads(line)
            except ValueError:
                return
            if message.get("message_type") == "status":
                current.files_done = message.get("files_done", 0)
                current.files_total = message.get("total_files", 0)
                current.bytes_done = message.get("bytes_done", 0)
                current.bytes_total = message.get("total_bytes", 0)
                current.seconds_left = message.get("seconds_remaining")
            elif message.get("message_type") == "summary":
                result["files"] = message["total_files_processed"]
                result["total_bytes"] = message["total_bytes_processed"]
                result["added_bytes"] = message.get("data_added_packed", message["data_added"])

        code, text = await self._restic(current.node_id, *arguments, show=show)
        if code == INCOMPLETE:
            result["unreadable"] = True
            result["error_text"] = text[-2000:]
        elif code != 0:
            raise self._failure(current.node_id, text)

    def _refusal(self, node_id: int) -> str | None:
        """Why the node did not do it; None when the node is not the reason."""
        if self._hub.refusals.get(node_id) == 507:
            return "storage_full"
        if not self._hub.online(node_id) or node_id in self._hub.refusals:
            return "node_failed"
        return None

    def _failure(self, node_id: int, text: str) -> Failed:
        return Failed(self._refusal(node_id) or "restic_failed", text)

    async def _must(self, node_id: int, *arguments: str) -> None:
        code, text = await self._restic(node_id, *arguments)
        if code != 0:
            raise self._failure(node_id, text)

    async def _restic(
        self, node_id: int, *arguments: str, show: Callable[[str], None] | None = None
    ) -> tuple[int, str]:
        """The exit code and what it wrote about errors. Ends it when the backup has to stop."""
        self._hub.refusals.pop(node_id, None)
        if self._stop.is_set():
            raise Stopped
        process = await asyncio.create_subprocess_exec(
            *self.restic,
            *arguments,
            env=restic_environment(self._settings, node_id),
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            limit=2**20,
        )
        assert process.stdout is not None and process.stderr is not None
        errors: deque[str] = deque(maxlen=40)

        async def read(stream: asyncio.StreamReader, use: Callable[[str], None]) -> None:
            async for line in stream:
                use(line.decode(errors="replace").strip())

        reading = asyncio.gather(
            read(process.stdout, show or (lambda _line: None)), read(process.stderr, errors.append)
        )
        stopping = asyncio.create_task(self._stop.wait())
        finished = asyncio.create_task(process.wait())
        try:
            await asyncio.wait({stopping, finished}, return_when=asyncio.FIRST_COMPLETED)
            if not finished.done():
                # It takes its lock back and ends.
                process.send_signal(signal.SIGINT)
                await asyncio.wait({finished}, timeout=STOP_S)
                raise Stopped
            await reading
            return finished.result(), "\n".join(line for line in errors if line)
        finally:
            stopping.cancel()
            if process.returncode is None:
                process.kill()
            await asyncio.gather(finished, reading, return_exceptions=True)


def restic_environment(settings: Settings, node_id: int) -> dict[str, str]:
    """Nothing else of the environment: a child has no use for the secrets of the server."""
    temporary = paths.tmp_dir(settings)
    temporary.mkdir(parents=True, exist_ok=True)
    backup_key(settings)
    return {
        "PATH": os.environ.get("PATH", os.defpath),
        "HOME": str(temporary),
        # Packs of 16 MB are put together there; `/tmp` of the container is small.
        "TMPDIR": str(temporary),
        "RESTIC_REPOSITORY": repository_url(settings, node_id),
        "RESTIC_PASSWORD_FILE": str(key_path(settings)),
        "RESTIC_CACHE_DIR": str(settings.data_dir / CACHE_DIR),
        "RESTIC_PROGRESS_FPS": "1",
        # Less memory for a little more computing, and one core stays free for the music.
        "GOGC": "20",
        "GOMAXPROCS": "2",
    }


# --- when ---------------------------------------------------------------------------------------------------


def backup_hour(db: Session) -> int:
    value = get_server_state(db, HOUR)
    return int(value) if value is not None else DEFAULT_HOUR


def set_backup_hour(db: Session, hour: int) -> None:
    set_server_state(db, HOUR, str(hour))


def last_due(db: Session, now: datetime) -> datetime:
    """The last moment at which the daily backup should have begun."""
    today = now.replace(hour=backup_hour(db), minute=0, second=0, microsecond=0)
    return today if today <= now else today - timedelta(days=1)


def _is_due(db: Session, node: Node, due: datetime, now: datetime) -> bool:
    last = db.scalar(
        select(BackupRun)
        .where(BackupRun.node_id == node.id)
        .order_by(BackupRun.started_at.desc(), BackupRun.id.desc())
        .limit(1)
    )
    if last is None:
        # The first one: at once. Until it is through there is no backup at all.
        return True
    if last.status == "interrupted":
        return True
    if last.status == "failed" and last.error_code in _PASSING and last.started_at < now - RETRY_AFTER:
        return True
    return last.started_at < due


def _is_old(value: datetime | None, now: datetime, interval: timedelta) -> bool:
    return value is None or value < now - interval
