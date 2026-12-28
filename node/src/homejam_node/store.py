"""The folder with the backups: a repository of restic, so `restic -r FOLDER` reads it without this program.

Everything in it is encrypted by the server. The node checks that a file arrived complete, never replaces one,
and keeps what the server deletes for some weeks: whoever takes over the server cannot destroy the backups."""

import contextlib
import errno
import hashlib
import logging
import os
import re
import secrets
import shutil
import threading
import time
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

KINDS = ("data", "keys", "locks", "snapshots", "index")
DELETED = ".deleted"
UNFINISHED = ".unfinished"
SPEED_FILE = ".speed"
# Gone while the node runs: the disk is no longer mounted. After a restart only the server can tell.
MARK = ".homejam-node"
_NAME = re.compile(r"[0-9a-f]{64}")
CHUNK = 1024**2
# The disk is never filled to the last byte, others use it as well.
RESERVE_BYTES = 512 * 1024**2


class StoreError(Exception):
    """`status` as in HTTP; the server passes it on to restic."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class Usage:
    total_bytes: int
    free_bytes: int
    used_bytes: int
    deleted_bytes: int


class Store:
    def __init__(self, root: Path, max_bytes: int | None = None, keep_deleted_days: int = 30) -> None:
        self.root = root
        self._max_bytes = max_bytes
        self._keep_s = keep_deleted_days * 24 * 3600
        self._lock = threading.Lock()
        self._used = 0
        self._deleted = 0
        # Counted once; the walk through a large folder takes a while.
        self._counted = False
        self._known = False

    # --- the folder -----------------------------------------------------------------------------------------

    def problem(self) -> str | None:
        """Why nothing can be stored now."""
        try:
            if not self.root.is_dir():
                return "not_found"
            if not os.access(self.root, os.R_OK | os.W_OK | os.X_OK):
                return "not_writable"
            if (self.root / MARK).is_file():
                self._known = True
                return None
            if self._known:
                # It was there since the start of the program.
                return "not_mounted"
            (self.root / MARK).touch()
            self._known = True
        except OSError:
            return "not_readable"
        return None

    def _ready(self) -> None:
        problem = self.problem()
        if problem is not None:
            raise StoreError(503, f"The backup folder cannot be used: {problem}")

    def count(self) -> None:
        with self._lock:
            deleted = _size(self.root / DELETED)
            self._used = _size(self.root)
            self._deleted = deleted
            self._counted = True

    def usage(self) -> Usage:
        if not self._counted:
            self.count()
        disk = shutil.disk_usage(self.root)
        free = max(0, disk.free - RESERVE_BYTES)
        total = disk.total
        if self._max_bytes is not None:
            free = max(0, min(free, self._max_bytes - self._used))
            total = min(total, self._max_bytes)
        return Usage(total, free, self._used, self._deleted)

    def _change(self, used: int, deleted: int = 0) -> None:
        with self._lock:
            self._used += used
            self._deleted += deleted

    def _path(self, kind: str, name: str) -> Path:
        # Both come from the server, and nothing outside of the folder is its business.
        if kind == name == "config":
            return self.root / "config"
        if kind not in KINDS or not _NAME.fullmatch(name):
            raise StoreError(400, "Unknown kind of file")
        return self.root / kind / name[:2] / name if kind == "data" else self.root / kind / name

    # --- files ----------------------------------------------------------------------------------------------

    def create(self) -> None:
        self._ready()
        for kind in KINDS:
            (self.root / kind).mkdir(mode=0o700, exist_ok=True)

    def files(self, kind: str) -> list[tuple[str, int]]:
        self._ready()
        if kind not in KINDS:
            raise StoreError(400, "Unknown kind of file")
        return [
            (entry.name, entry.stat().st_size)
            for entry in _walk(self.root / kind)
            if _NAME.fullmatch(entry.name)
        ]

    def size(self, kind: str, name: str) -> int:
        self._ready()
        try:
            return self._path(kind, name).stat().st_size
        except FileNotFoundError:
            raise StoreError(404, "Not found") from None

    def read(
        self, kind: str, name: str, offset: int = 0, length: int | None = None
    ) -> tuple[int, Iterator[bytes]]:
        """How many bytes there are, and the bytes."""
        size = self.size(kind, name)
        end = size if length is None else min(size, offset + length)
        if offset > size:
            raise StoreError(416, "Behind the end of the file")
        file = self._path(kind, name).open("rb")

        def chunks() -> Iterator[bytes]:
            with file:
                file.seek(offset)
                left = end - offset
                while left > 0 and (chunk := file.read(min(CHUNK, left))):
                    left -= len(chunk)
                    yield chunk

        return end - offset, chunks()

    def writer(self, kind: str, name: str, size: int | None) -> "Writer":
        self._ready()
        target = self._path(kind, name)
        if kind == "config" and target.exists():
            raise StoreError(403, "There is a repository already")
        if (size or 0) > self.usage().free_bytes:
            raise StoreError(507, "No space left for backups")
        return Writer(self, kind, name, target)

    def delete(self, kind: str, name: str) -> None:
        """Locks are gone at once, everything else waits in a folder of its own."""
        self._ready()
        if kind == "config":
            raise StoreError(403, "The repository can only be deleted on the node itself")
        path = self._path(kind, name)
        try:
            size = path.stat().st_size
            if kind == "locks" or self._keep_s == 0:
                path.unlink()
                self._change(-size)
                return
            target = self.root / DELETED / kind / name
            target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            os.utime(path)
            path.replace(target)
            self._change(0, size)
        except FileNotFoundError:
            raise StoreError(404, "Not found") from None

    # --- what was deleted -----------------------------------------------------------------------------------

    def expire(self) -> int:
        """Now it is really deleted."""
        if self.problem() is not None:
            return 0
        oldest = time.time() - self._keep_s
        count = 0
        for entry in _walk(self.root / DELETED):
            info = entry.stat()
            if info.st_mtime < oldest:
                os.unlink(entry.path)
                self._change(-info.st_size, -info.st_size)
                count += 1
        # From an end in the middle of a file.
        for entry in _walk(self.root / UNFINISHED):
            if entry.stat().st_mtime < time.time() - 24 * 3600:
                os.unlink(entry.path)
        return count

    def bring_back(self) -> int:
        """Everything that is still there. `restic repair index` has to run afterwards."""
        count = 0
        for entry in list(_walk(self.root / DELETED)):
            kind = Path(entry.path).parent.name
            target = self._path(kind, entry.name)
            target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            os.replace(entry.path, target)
            count += 1
        self.count()
        return count


class Writer:
    """A new file. It gets its name only when it is complete."""

    def __init__(self, store: Store, kind: str, name: str, target: Path) -> None:
        self._store, self._kind, self._name, self._target = store, kind, name, target
        folder = store.root / UNFINISHED
        folder.mkdir(mode=0o700, exist_ok=True)
        self._path = folder / secrets.token_hex(16)
        self._file = self._path.open("xb")
        self._hash = hashlib.sha256()
        self._size = 0

    def write(self, chunk: bytes) -> None:
        try:
            self._file.write(chunk)
        except OSError as exc:
            raise _full(exc) from exc
        self._hash.update(chunk)
        self._size += len(chunk)

    def finish(self, size: int | None) -> None:
        if size is not None and size != self._size:
            raise StoreError(400, "The file is not complete")
        # restic names files by their content.
        if self._kind != "config" and self._hash.hexdigest() != self._name:
            raise StoreError(400, "The file is damaged")
        try:
            self._file.flush()
            os.fsync(self._file.fileno())
            self._file.close()
            self._target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            before = self._target.stat().st_size if self._target.exists() else 0
            self._path.replace(self._target)
        except OSError as exc:
            raise _full(exc) from exc
        self._store._change(self._size - before)

    def discard(self) -> None:
        """After `finish` there is nothing left to do."""
        with contextlib.suppress(OSError):
            self._file.close()
        self._path.unlink(missing_ok=True)


def _full(error: OSError) -> StoreError:
    if error.errno in (errno.ENOSPC, errno.EDQUOT):
        return StoreError(507, "No space left for backups")
    return StoreError(500, f"The disk failed: {error.strerror}")


def _walk(folder: Path) -> Iterator[os.DirEntry[str]]:
    stack = [str(folder)]
    while stack:
        try:
            entries: Iterable[os.DirEntry[str]] = list(os.scandir(stack.pop()))
        except FileNotFoundError:
            continue
        for entry in entries:
            if entry.is_dir(follow_symlinks=False):
                stack.append(entry.path)
            elif entry.is_file(follow_symlinks=False):
                yield entry


def _size(folder: Path) -> int:
    total = 0
    for entry in _walk(folder):
        with contextlib.suppress(FileNotFoundError):
            total += entry.stat().st_size
    return total


# --- how fast the disk is -----------------------------------------------------------------------------------

SPEED_BYTES = 16 * 1024**2


def measure_disk(root: Path, clock: Callable[[], float] = time.perf_counter) -> tuple[float, float]:
    """Milliseconds until the first bytes are there, and MB per second from then on. Not from memory."""
    path = root / SPEED_FILE
    if not path.is_file() or path.stat().st_size != SPEED_BYTES:
        with path.open("wb") as file:
            file.write(os.urandom(SPEED_BYTES))
            file.flush()
            os.fsync(file.fileno())
    fd = os.open(path, os.O_RDONLY)
    try:
        if hasattr(os, "posix_fadvise"):
            os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
        start = clock()
        os.pread(fd, 4096, SPEED_BYTES // 2)
        first = clock()
        offset = 0
        while chunk := os.pread(fd, CHUNK, offset):
            offset += len(chunk)
        end = clock()
    finally:
        os.close(fd)
    return (first - start) * 1000, SPEED_BYTES / 1000**2 / max(end - first, 1e-6)
