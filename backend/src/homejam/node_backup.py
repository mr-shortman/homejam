"""Encrypted backups of everything to the nodes, with restic.

Every node has a complete copy, so any single one is enough to bring everything back. One backup runs at a
time. A pause ends restic: what was uploaded stays, `repair index` finds it, and the next run goes on from
there. So a pause may last for days, and a restart of the server or a lost line are the same thing.

What an admin wants is in the database (`Node.wanted`, `paused_at`, `skip_until`, `BackupRun.ending`), and
`_claim` decides in one transaction with it what runs next. So a pause that was answered is a pause, whatever
happens at the same moment. The database is only used in threads: it may wait for another writer, and the
event loop sends the music.

The key is a file in the data folder. The admin has to confirm that a copy of it is somewhere else, because
without it no backup can be read by anybody."""

import asyncio
import contextlib
import hashlib
import json
import logging
import os
import re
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

from sqlalchemy import Engine, delete, select, update
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

from homejam import paths
from homejam.backup import write_latest
from homejam.config import Settings
from homejam.db import begin_write
from homejam.errors import AppError
from homejam.folders import walk_music
from homejam.models import (
    BackupRun,
    FolderFile,
    MusicFolder,
    Node,
    ServerState,
    get_server_state,
    set_server_state,
    utcnow,
)
from homejam.node_music import song_files
from homejam.node_repository import repository_url
from homejam.nodes import NodeHub

logger = logging.getLogger(__name__)

# The fingerprint of the key that the admin has stored.
KEY_SAVED = "backup_key_saved"
HOUR = "node_backup_hour"
DEFAULT_HOUR = 2
# What a new installation needs besides the data folder, see `restore.py`.
SETTINGS_FILE = "settings.json"
CACHE_DIR = "restic-cache"
# A restore sets the old songs aside in the library itself when it is a separate mount.
OLD_LIBRARY = "before-????-??-??-??????".replace("?", "[0-9]")
# On a snapshot that lacks files, for `restore.py`.
INCOMPLETE_TAG = "incomplete"

KEEP = ("--keep-daily", "7", "--keep-weekly", "5", "--keep-monthly", "12")
PRUNE_INTERVAL = timedelta(days=7)
CHECK_INTERVAL = timedelta(days=7)
# This much is read back from the node by every check, chosen at random.
CHECK_BYTES = "200M"
RETRY_AFTER = timedelta(hours=1)
# A run from the future was made with a wrong clock and says nothing.
WRONG_CLOCK = timedelta(hours=1)
# At least this long between two runs that begin by themselves, whatever the clock says.
REST_S = 60
POLL_S = 30
# restic itself tries again for 15 minutes. This is longer than most routers need to start.
LOST_AFTER_S = 5 * 60
STOP_S = 20
SPEED_PERIOD_S = 15
MAX_SECONDS_LEFT = 30 * 24 * 3600

# Exit codes of restic.
NO_REPOSITORY = 10
WRONG_KEY = 12
INCOMPLETE = 3
# What `restic check` says when it has read everything it wanted and something was wrong.
DAMAGE = "repository contains errors"

# Errors that may be gone in an hour. Others wait for the next day, or an admin.
_PASSING = ("node_failed", "restic_failed", "check_failed", "internal")

Phase = Literal["snapshot", "connect", "repair", "upload", "expire", "prune", "check"]
Ending = Literal["paused", "cancelled"]
# Without 0, 1, I and O, which look alike on paper.
_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


# --- the key ------------------------------------------------------------------------------------------------


def key_path(settings: Settings) -> Path:
    return settings.data_dir / "backup.key"


def _fingerprint(key: str) -> str:
    return hashlib.sha256(f"homejam backup key {key}".encode()).hexdigest()


def read_key(settings: Settings) -> str | None:
    try:
        return key_path(settings).read_text().strip() or None
    except FileNotFoundError:
        return None


def write_key(settings: Settings, key: str) -> None:
    path = key_path(settings)
    new = path.with_suffix(f".{secrets.token_hex(4)}")
    new.touch(mode=0o600)
    new.write_text(key + "\n")
    os.replace(new, path)


def make_key() -> str:
    """The password of all backups of this server. 160 bits."""
    return "-".join("".join(secrets.choice(_ALPHABET) for _ in range(4)) for _ in range(8))


def clean_key(text: str) -> str:
    """People type it from paper: small letters, spaces instead of dashes or nothing at all."""
    letters = re.sub(r"[^A-Z0-9]", "", text.upper())
    if len(letters) != 32:
        # Perhaps a password that somebody chose for a repository of their own.
        return text.strip()
    return "-".join(letters[start : start + 4] for start in range(0, 32, 4))


KeyState = Literal["new", "saved", "missing"]


def key_state(db: Session, settings: Settings) -> KeyState:
    """`missing`: the admin has stored a key, and the file here is gone or another one. Nothing makes a new
    one by itself then: the backups would go on with a key that nobody has."""
    saved, key = get_server_state(db, KEY_SAVED), read_key(settings)
    if saved is None:
        return "new"
    return "saved" if key is not None and _fingerprint(key) == saved else "missing"


def confirm_key(db: Session, key: str) -> None:
    set_server_state(db, KEY_SAVED, _fingerprint(key))


def forget_key(db: Session, settings: Settings) -> None:
    """Nobody has it any more, so nobody can read the backups made with it. The next one is another key."""
    db.execute(delete(ServerState).where(ServerState.key == KEY_SAVED))
    key_path(settings).unlink(missing_ok=True)


def is_saved_key(db: Session, key: str) -> bool:
    return get_server_state(db, KEY_SAVED) == _fingerprint(key)


# --- one run ------------------------------------------------------------------------------------------------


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
    hostile: str | None = None
    # What the counter of the hub said at the beginning.
    moved_before: int = 0
    # Bytes that went over the line, with the time.
    moved: deque[tuple[float, int]] = field(default_factory=lambda: deque(maxlen=600))

    def bytes_per_s(self) -> int | None:
        points = list(self.moved)
        points = [point for point in points if points[-1][0] - point[0] <= SPEED_PERIOD_S]
        if len(points) < 2 or points[-1][0] - points[0][0] < 1:
            return None
        (start, first), (end, last) = points[0], points[-1]
        return round((last - first) / (end - start))

    def moved_bytes(self) -> int:
        return self.moved[-1][1] - self.moved_before if self.moved else 0

    def progress(self, message: dict[str, Any]) -> None:
        """What restic says. A file that grew after it was counted makes nonsense of the rest of the time."""
        self.files_done = message.get("files_done", 0)
        self.files_total = max(message.get("total_files", 0), self.files_done)
        self.bytes_done = message.get("bytes_done", 0)
        self.bytes_total = max(message.get("total_bytes", 0), self.bytes_done)
        left = message.get("seconds_remaining")
        self.seconds_left = left if left is not None and 0 <= left <= MAX_SECONDS_LEFT else None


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
        self._stop = asyncio.Event()
        self._wakeup = asyncio.Event()
        self._loop: asyncio.AbstractEventLoop | None = None
        # When a run to a node ended last, by a clock that nobody can change.
        self._ended_at: dict[int, float] = {}

    @property
    def available(self) -> bool:
        return shutil.which(self.restic[-1]) is not None

    def busy_with(self, node_id: int) -> bool:
        current = self.current
        return current is not None and current.node_id == node_id

    # --- what an admin does; in the thread of the request ---------------------------------------------------

    def start(self, db: Session, node: Node) -> None:
        """Now, or as soon as the others are done and the node is there. Also ends a pause."""
        if not self.available:
            raise AppError(409, "restic_missing", "restic is not installed on the server")
        if key_state(db, self._settings) != "saved":
            raise AppError(409, "backup_key_not_saved", "Store the key of the backups somewhere else first")
        begin_write(db)
        db.refresh(node)
        running = db.scalar(_running(node.id))
        # One that is just being stopped does not count: then the next one follows.
        node.wanted = running is None or running.ending is not None
        node.paused_at = node.skip_until = None
        db.commit()
        self.wake()

    def stop(self, db: Session, node: Node, ending: Ending) -> None:
        begin_write(db)
        db.refresh(node)
        node.wanted = False
        if ending == "paused":
            node.paused_at = node.paused_at or self.now()
        else:
            node.skip_until = last_due(db, self.now()) + timedelta(days=1)
        running = db.scalar(_running(node.id))
        if running is not None:
            running.ending = ending
        db.commit()
        self._from_thread(lambda: self._end(node.id, ending))

    def let_go(self, node_id: int, seconds: float) -> None:
        """The node is about to be removed: waits until restic has taken its lock back."""
        end = time.monotonic() + seconds
        while self.busy_with(node_id) and time.monotonic() < end:
            time.sleep(0.05)
        # The next node may get the same id.
        self._ended_at.pop(node_id, None)

    def _from_thread(self, call: Callable[[], None]) -> None:
        if self._loop is not None and not self._loop.is_closed():
            self._loop.call_soon_threadsafe(call)

    def wake(self) -> None:
        """Something may have to be done now. Thread-safe."""
        self._from_thread(self._wakeup.set)

    def _end(self, node_id: int, ending: Ending) -> None:
        # Not there yet: then its first step sees it in the database.
        if self.current is not None and self.current.node_id == node_id:
            self.current.ending = self.current.ending or ending
            self._stop.set()

    # --- the loop -------------------------------------------------------------------------------------------

    async def run(self) -> None:
        self._loop = asyncio.get_running_loop()
        self._hub.wake = self.wake
        while True:
            self._wakeup.clear()
            try:
                current = await asyncio.to_thread(self._claim)
                if current is not None:
                    await self._back_up(current)
                    continue
            except Exception:
                logger.exception("The loop of the backups failed")
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._wakeup.wait(), POLL_S)

    def _claim(self) -> Current | None:
        """What runs next, already written down. Only called while nothing runs."""
        now = self.now()
        with self._sessions() as db:
            begin_write(db)
            # Whatever still says so ran when the server ended. It goes on by itself, unless it was to stop.
            for run in db.scalars(select(BackupRun).where(BackupRun.status == "running")):
                run.status, run.finished_at = run.ending or "interrupted", now
            node = None
            if self.available and key_state(db, self._settings) == "saved":
                node = self._next(db, now)
            if node is None:
                db.commit()
                return None
            node.wanted = False
            run = BackupRun(node_id=node.id, status="running", started_at=now, steps=[])
            db.add(run)
            db.commit()
            return Current(node.id, run.id, now)

    def _next(self, db: Session, now: datetime) -> Node | None:
        due = last_due(db, now)
        nodes = db.scalars(select(Node).where(Node.paused_at.is_(None)).order_by(~Node.wanted, Node.id))
        for node in nodes:
            if not self._hub.online(node.id):
                continue
            if node.wanted:
                return node
            rested = time.monotonic() - self._ended_at.get(node.id, float("-inf")) > REST_S
            if rested and self._has_storage(node.id) and _is_due(db, node, due, now):
                return node
        return None

    def _has_storage(self, node_id: int) -> bool:
        report = self._hub.report_of(node_id)
        return report is not None and report.storage is not None

    async def _back_up(self, current: Current) -> None:
        self._stop.clear()
        # That of the last run. `_watch` would take it for a new one before restic is called.
        self._hub.refusals.pop(current.node_id, None)
        current.moved_before = self._hub.moved[current.node_id]
        self.current = current
        self._hub.publish()
        watch = asyncio.create_task(self._watch(current))
        result: dict[str, Any] = {}
        try:
            await self._steps(current, result)
            result["status"] = "done"
        except Stopped:
            if current.hostile is not None:
                result.update(status="failed", error_code="untrusted", error_text=current.hostile)
            elif current.full:
                result.update(status="failed", error_code="storage_full")
            else:
                result["status"] = current.ending or "interrupted"
        except asyncio.CancelledError:
            result["status"] = current.ending or "interrupted"
            raise
        except Failed as exc:
            result.update(status="failed", error_code=exc.code, error_text=exc.text[-2000:] or None)
            logger.warning("The backup to node %s failed: %s %s", current.node_id, exc.code, exc.text)
        except Exception as exc:
            result.update(status="failed", error_code="internal", error_text=str(exc)[-2000:])
            logger.exception("The backup to node %s failed", current.node_id)
        finally:
            watch.cancel()
            await self._finish(current, result)

    async def _finish(self, current: Current, result: dict[str, Any]) -> None:
        """The page shows the run until its end is written down."""
        while True:
            try:
                await asyncio.to_thread(self._write_end, current.run_id, result)
                break
            except OperationalError:
                logger.warning("The end of a backup could not be written down, trying again")
                await asyncio.sleep(1)
        self._ended_at[current.node_id] = time.monotonic()
        self.current = None
        self._hub.publish()

    def _write_end(self, run_id: int, result: dict[str, Any]) -> None:
        with self._sessions() as db:
            # The node may have been removed meanwhile, and the run with it.
            db.execute(
                update(BackupRun).where(BackupRun.id == run_id).values(finished_at=self.now(), **result)
            )
            db.commit()

    async def _watch(self, current: Current) -> None:
        """The speed, and the end when it makes no sense to go on."""
        while True:
            await asyncio.sleep(1)
            current.moved.append((time.monotonic(), self._hub.moved[current.node_id]))
            current.hostile = self._hub.hostile.pop(current.node_id, None)
            current.full = self._hub.refusals.get(current.node_id) == 507
            lost = self._hub.disconnected_at.get(current.node_id)
            gone = lost is not None and time.monotonic() - lost > LOST_AFTER_S
            if current.hostile is not None or current.full or gone:
                self._stop.set()
                return

    # --- one backup -----------------------------------------------------------------------------------------

    async def _phase(self, current: Current, phase: Phase) -> None:
        if self._stop.is_set():
            raise Stopped
        ending = await asyncio.to_thread(self._write_phase, current.run_id, phase)
        if ending is not None:
            current.ending = ending
            raise Stopped
        current.phase = phase

    def _write_phase(self, run_id: int, phase: Phase) -> Ending | None:
        with self._sessions() as db:
            begin_write(db)
            run = db.get(BackupRun, run_id)
            if run is None:
                return "cancelled"
            if run.ending is None:
                run.steps = [*run.steps, {"phase": phase, "started_at": self.now().isoformat() + "Z"}]
            db.commit()
            ending: Ending | None = run.ending  # type: ignore[assignment]
            return ending

    async def _node(self, node_id: int, **values: Any) -> Node:
        def change() -> Node | None:
            with self._sessions(expire_on_commit=False) as db:
                node = db.get(Node, node_id)
                if node is not None:
                    for name, value in values.items():
                        setattr(node, name, value)
                    db.commit()
                return node

        node = await asyncio.to_thread(change)
        if node is None:
            raise Stopped
        return node

    async def _steps(self, current: Current, result: dict[str, Any]) -> None:
        node_id = current.node_id
        await self._phase(current, "snapshot")
        await asyncio.to_thread(self._write_snapshot)

        await self._phase(current, "connect")
        await self._open(node_id)
        # Nobody else uses this storage, so every lock is one of a run that ended early.
        await self._must(node_id, "unlock", "--remove-all")
        if (await self._node(node_id)).unclean:
            await self._phase(current, "repair")
            await self._must(node_id, "repair", "index")

        await self._phase(current, "upload")
        node = await self._node(node_id, unclean=True)
        set_limit(self._hub, node)
        complete = await self._upload(current, result)

        if complete:
            # Otherwise the last complete one could be among those that go.
            await self._phase(current, "expire")
            await self._must(node_id, "forget", "--host", "homejam", "--group-by", "host", *KEEP)
            if _is_old(node.last_prune_at, self.now(), PRUNE_INTERVAL):
                await self._phase(current, "prune")
                await self._must(node_id, "prune", "--max-unused", "10%")
                await self._node(node_id, last_prune_at=self.now())
        if node.last_check_ok is False or _is_old(node.last_check_at, self.now(), CHECK_INTERVAL):
            await self._phase(current, "check")
            await self._check(node_id)
        await self._node(node_id, unclean=False)

    async def _check(self, node_id: int) -> None:
        code, text = await self._restic(node_id, "check", f"--read-data-subset={CHECK_BYTES}")
        if code != 0 and DAMAGE not in text:
            # It could not look. That says nothing about the data.
            raise self._failure(node_id, text, "check_failed")
        await self._node(node_id, last_check_at=self.now(), last_check_ok=code == 0)
        if code != 0:
            raise Failed("damaged", text)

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
        # Without a lock: one that a crash left would be in the way.
        code, text = await self._restic(node_id, "cat", "config", "--no-lock")
        if code == NO_REPOSITORY:
            if await asyncio.to_thread(self._had_backup, node_id):
                # More likely a disk that is not mounted than somebody who wants a new beginning.
                raise Failed("backup_gone", text)
            await self._must(node_id, "init")
            # There is nothing to clean up in a new one.
            await self._node(node_id, last_prune_at=self.now())
        elif code == WRONG_KEY:
            raise Failed("other_key", text)
        elif code != 0:
            raise self._failure(node_id, text)

    def _had_backup(self, node_id: int) -> bool:
        with self._sessions() as db:
            done = select(BackupRun.id).where(BackupRun.node_id == node_id, BackupRun.status == "done")
            return db.scalar(done.limit(1)) is not None

    def sources(self) -> tuple[list[Path], list[str]]:
        """The data folder, what of it is on another disk, and the music folders chosen for it. Then the names
        of the music folders that should be there and are not."""
        settings = self._settings
        data, media = settings.data_dir.resolve(), settings.media_root.resolve()
        found = [data]
        if media != data:
            found += [media / part for part in ("audio", "music", "uploads")]
        library = settings.library_dir.resolve()
        if not any(library.is_relative_to(folder) for folder in found):
            found.append(library)
        found = [folder for folder in found if folder.is_dir()]
        missing = []
        with self._sessions() as db:
            has_files = select(FolderFile.id).where(FolderFile.folder_id == MusicFolder.id).exists()
            chosen = select(MusicFolder.name, has_files).where(MusicFolder.backup).order_by(MusicFolder.id)
            for name, had_files in db.execute(chosen):
                folder = settings.folders.get(name)
                if folder is not None and _is_mounted(folder, had_files):
                    found.append(folder.resolve())
                else:
                    missing.append(name)
        return found, missing

    def excludes(self) -> list[str]:
        """Patterns of restic: `[` and the like have a meaning there, but not in the name of the folder."""

        def escape(folder: Path) -> str:
            return re.sub(r"([\\*?\[\]])", r"\\\1", str(folder))

        settings = self._settings
        data, media = settings.data_dir.resolve(), settings.media_root.resolve()
        inside = ["tmp", "transfer", "transfer-library", "restore", "before-*"]
        inside += ["homejam.db*", "postgres", CACHE_DIR, "backups/homejam-*.db"]
        if media != data:
            # What is left there from before a move.
            inside += ["audio", "music", "uploads"]
        folder = escape(data)
        patterns = [f"{folder}/{name}" for name in inside]
        library = settings.library_dir.resolve()
        if library != media / "music":
            patterns.append(f"{escape(library)}/{OLD_LIBRARY}")
        return patterns

    def _write_kept_by_nodes(self, node_id: int, target: Path) -> bool:
        """The files of songs that some node keeps in a form that can be played (`node_music.py`), when an
        admin does not want them in the backup as well. After a restore the server gets them from there.
        Private songs are never among them."""
        settings = self._settings
        with self._sessions() as db:
            node = db.get(Node, node_id)
            if node is None or node.songs_in_backup:
                return False
            files = song_files(db, settings)
        if not files:
            return False
        target.parent.mkdir(parents=True, exist_ok=True)
        # As in `excludes`; a pattern that begins with `!` or `#` cannot happen, these are whole paths.
        lines = (re.sub(r"([\\*?\[\]$])", _escaped, str(file.resolve())) for file in files)
        target.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return True

    async def _upload(self, current: Current, result: dict[str, Any]) -> bool:
        """Whether every file could be read."""
        sources, missing = await asyncio.to_thread(self.sources)
        arguments = ["backup", "--json", "--host", "homejam", "--group-by", "host", "--tag", "homejam"]
        if missing:
            # At once: when the line breaks right after the backup, nobody could add it.
            arguments += ["--tag", INCOMPLETE_TAG]
        arguments += ["--read-concurrency", "1"]
        arguments += [f"--exclude={pattern}" for pattern in self.excludes()]
        kept_by_nodes = paths.tmp_dir(self._settings) / "kept-by-nodes"
        if await asyncio.to_thread(self._write_kept_by_nodes, current.node_id, kept_by_nodes):
            arguments += [f"--exclude-file={kept_by_nodes}"]
        arguments += ["--", *map(str, sources)]
        snapshot = ""

        def show(line: str) -> None:
            nonlocal snapshot
            try:
                message = json.loads(line)
            except ValueError:
                return
            if message.get("message_type") == "status":
                current.progress(message)
            elif message.get("message_type") == "summary":
                snapshot = message["snapshot_id"]
                result["files"] = message["total_files_processed"]
                result["total_bytes"] = message["total_bytes_processed"]
                result["added_bytes"] = message.get("data_added_packed", message["data_added"])

        code, text = await self._restic(current.node_id, *arguments, show=show)
        if code not in (0, INCOMPLETE):
            raise self._failure(current.node_id, text)
        complete = code == 0 and not missing
        if not complete:
            absent = [f"The music folder {name} is not there. Is its disk mounted?" for name in missing]
            result.update(unreadable=True, error_text="\n".join([*absent, text[-2000:]]).strip())
            if not missing:
                await self._must(current.node_id, "tag", "--add", INCOMPLETE_TAG, snapshot)
        return complete

    def _refusal(self, node_id: int) -> str | None:
        """Why the node did not do it; None when the node is not the reason."""
        if self._hub.refusals.get(node_id) == 507:
            return "storage_full"
        if not self._hub.online(node_id) or node_id in self._hub.refusals:
            return "node_failed"
        return None

    def _failure(self, node_id: int, text: str, otherwise: str = "restic_failed") -> Failed:
        hostile = self._hub.hostile.pop(node_id, None)
        if hostile is not None:
            return Failed("untrusted", hostile)
        return Failed(self._refusal(node_id) or otherwise, text)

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
            env=await asyncio.to_thread(restic_environment, self._settings, node_id),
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


def _escaped(match: re.Match[str]) -> str:
    # restic reads `$NAME` as a variable, and `$$` as the sign.
    return "$$" if match[0] == "$" else f"\\{match[0]}"


def _is_mounted(folder: Path, had_files: bool) -> bool:
    """Whether a music folder can be backed up. Docker shows an empty one for a disk that is not mounted, and
    when the disk belongs further down, the folders above it are still there. So it needs a song."""
    if not os.access(folder, os.R_OK | os.X_OK):
        return False
    return not had_files or any(
        os.path.isfile(file) and not os.path.islink(file) for file in walk_music(folder)
    )


def _running(node_id: int) -> Any:
    return select(BackupRun).where(BackupRun.node_id == node_id, BackupRun.status == "running")


def set_limit(hub: NodeHub, node: Node) -> None:
    """Counts at once, also for a backup that runs."""
    if node.limit_mbit is None:
        hub.limits.pop(node.id, None)
    else:
        hub.limits[node.id] = node.limit_mbit * 1000**2 / 8


def restic_environment(settings: Settings, node_id: int) -> dict[str, str]:
    """Nothing else of the environment: a child has no use for the secrets of the server."""
    temporary = paths.tmp_dir(settings)
    temporary.mkdir(parents=True, exist_ok=True)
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
    """Whether a backup begins without anybody asking for it."""
    # A moment further away than a day comes from a wrong clock.
    if node.skip_until is not None and now < node.skip_until <= now + timedelta(days=1):
        return False
    runs = select(BackupRun).where(BackupRun.node_id == node.id)
    last = db.scalar(runs.order_by(BackupRun.id.desc()).limit(1))
    if last is None:
        # The first one: at once. Until it is through there is no backup at all.
        return True
    if last.status == "interrupted" or last.started_at > now + WRONG_CLOCK:
        return True
    if last.status == "failed" and last.error_code in _PASSING and last.started_at < now - RETRY_AFTER:
        return True
    return last.started_at < due


def _is_old(value: datetime | None, now: datetime, interval: timedelta) -> bool:
    return value is None or value < now - interval or value > now + WRONG_CLOCK
