"""The folder with the backups: a repository of restic, so `restic -r FOLDER` reads it without this program.

Everything in it is encrypted by the server. The node checks that a file arrived complete, never replaces a
good one, and keeps what the server deletes for some weeks: whoever takes over the server cannot destroy the
backups.

One lock covers every change of the folder together with the count of its bytes; only the bodies of files are
written without it, into a folder of their own. How long a deleted file waits is counted in the time this
program runs and not by the clock: a Raspberry Pi has none of its own, and one wrong date must not delete
anything."""

import contextlib
import errno
import hashlib
import io
import logging
import os
import re
import secrets
import shutil
import stat
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

KINDS = ("data", "keys", "locks", "snapshots", "index")
DELETED = ".deleted"
UNFINISHED = ".unfinished"
# What `undelete` found damaged, for somebody who wants to look at it.
DAMAGED = ".damaged"
SPEED_FILE = ".speed"
# How many seconds this program has run with this folder.
AGE_FILE = ".age"
# Gone while the node runs: the disk is no longer mounted. After a restart only the server can tell.
MARK = ".homejam-node"
_NAME = re.compile(r"[0-9a-f]{64}")
CHUNK = 1024**2
# The disk is never filled to the last byte, others use it as well.
RESERVE_BYTES = 512 * 1024**2
SPEED_BYTES = 16 * 1024**2
RECOUNT_S = 24 * 3600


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


@dataclass(frozen=True)
class BroughtBack:
    files: int
    # Deleted ones that are damaged; they stay where they are.
    damaged: int


class Store:
    """`clock` counts seconds and never goes back; tests replace it."""

    def __init__(
        self,
        root: Path,
        max_bytes: int | None = None,
        keep_deleted_days: int = 30,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.root = root
        self._max_bytes = max_bytes
        self._keep_s = keep_deleted_days * 24 * 3600
        self._clock = clock
        self._lock = threading.RLock()
        self._used = 0
        self._deleted = 0
        self._counted_at: float | None = None
        # Of files on their way: what they may take, and what of it is on the disk already.
        self._reserved = 0
        self._written = 0
        self._writers: set[Path] = set()
        self._known = False
        self._age: float | None = None
        self._aged_at = 0.0

    # --- the folder -----------------------------------------------------------------------------------------

    def problem(self) -> str | None:
        """Why nothing can be stored now."""
        with self._lock:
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
        if self._counted_at is None:
            self.count()

    def _inside(self, path: Path) -> Path:
        """Links could lead anywhere, so there are none on the way to a file and it is none itself."""
        relative = path.relative_to(self.root)
        if os.path.realpath(path) != str(Path(os.path.realpath(self.root)) / relative):
            raise StoreError(403, "There is a link in the backup folder")
        return path

    def _folder(self, *names: str) -> Path:
        folder = self.root
        for name in names:
            parent, folder = folder, folder / name
            if not folder.is_dir():
                folder.mkdir(mode=0o700, exist_ok=True)
                sync_folder(parent)
        return self._inside(folder)

    def _path(self, kind: str, name: str) -> Path:
        # Both come from the server, and nothing outside of the folder is its business.
        if kind == name == "config":
            return self._inside(self.root / "config")
        if kind not in KINDS or not _NAME.fullmatch(name):
            raise StoreError(400, "Unknown kind of file")
        folder = self.root / kind / name[:2] if kind == "data" else self.root / kind
        return self._inside(folder / name)

    # --- space ----------------------------------------------------------------------------------------------

    def count(self) -> None:
        """Looks at every file. Also leaves nothing of uploads that broke off."""
        with self._lock:
            for entry in _walk(self.root / UNFINISHED):
                if Path(entry.path) not in self._writers:
                    os.unlink(entry.path)
            self._deleted = _size(self.root / DELETED)
            unfinished = _size(self.root / UNFINISHED)
            # Some bytes that change all the time.
            age = sum(file.stat().st_size for file in self.root.glob(f"{AGE_FILE}*"))
            # The songs have a limit of their own (`music.py`).
            self._used = _size(self.root) - unfinished - age - _size(self.root / "music")
            self._counted_at = self._clock()

    def usage(self) -> Usage:
        with self._lock:
            if self._counted_at is None:
                self.count()
            disk = shutil.disk_usage(self.root)
            free = disk.free - RESERVE_BYTES - (self._reserved - self._written)
            total = disk.total
            if self._max_bytes is not None:
                free = min(free, self._max_bytes - self._used - self._reserved)
                total = min(total, self._max_bytes)
            return Usage(total, max(0, free), self._used, self._deleted)

    def _reserve(self, size: int) -> None:
        with self._lock:
            if size > self.usage().free_bytes:
                raise StoreError(507, "No space left for backups")
            self._reserved += size

    # --- files ----------------------------------------------------------------------------------------------

    def create(self) -> None:
        self._ready()
        with self._lock, _errors():
            for kind in KINDS:
                self._folder(kind)
            for number in range(256):
                (self.root / "data" / f"{number:02x}").mkdir(mode=0o700, exist_ok=True)
            sync_folder(self.root / "data")

    def files(self, kind: str) -> list[tuple[str, int]]:
        self._ready()
        if kind not in KINDS:
            raise StoreError(400, "Unknown kind of file")
        found = []
        for entry in _walk(self._inside(self.root / kind)):
            # Deleted meanwhile.
            with contextlib.suppress(FileNotFoundError):
                if _NAME.fullmatch(entry.name):
                    found.append((entry.name, entry.stat(follow_symlinks=False).st_size))
        return found

    def size(self, kind: str, name: str) -> int:
        self._ready()
        try:
            return self._path(kind, name).stat(follow_symlinks=False).st_size
        except FileNotFoundError:
            raise StoreError(404, "Not found") from None

    def read(
        self, kind: str, name: str, offset: int = 0, length: int | None = None
    ) -> tuple[int, Iterator[bytes]]:
        """How many bytes there are, and the bytes."""
        self._ready()
        try:
            file = _open(self._path(kind, name))
        except FileNotFoundError:
            raise StoreError(404, "Not found") from None
        size = os.fstat(file.fileno()).st_size
        end = size if length is None else min(size, offset + length)
        if not 0 <= offset <= size or end < offset:
            file.close()
            raise StoreError(416, "Behind the end of the file")

        def chunks() -> Iterator[bytes]:
            with file:
                file.seek(offset)
                left = end - offset
                while left > 0 and (chunk := file.read(min(CHUNK, left))):
                    left -= len(chunk)
                    yield chunk

        return end - offset, chunks()

    def writer(self, kind: str, name: str, size: int | None) -> "Writer":
        """`size` None: nobody knows it, then every piece asks for its space."""
        self._ready()
        with _errors():
            target = self._path(kind, name)
            if kind == "config" and target.exists():
                raise StoreError(403, "There is a repository already")
            return Writer(self, kind, name, target, size)

    def delete(self, kind: str, name: str) -> None:
        """Locks are gone at once, everything else waits in a folder of its own."""
        self._ready()
        if kind == "config":
            raise StoreError(403, "The repository can only be deleted on the node itself")
        with self._lock, _errors():
            path = self._path(kind, name)
            try:
                size = path.stat(follow_symlinks=False).st_size
            except FileNotFoundError:
                raise StoreError(404, "Not found") from None
            if kind == "locks" or self._keep_s == 0:
                path.unlink()
                self._used -= size
                return
            target = self._inside(self._folder(DELETED, kind) / name)
            age = self.grow_older()
            if target.exists():
                # It was deleted before and came again. Of two equal files one is enough, and it waits anew.
                before = target.stat().st_size
                if _is_good(target, name):
                    os.utime(target, (age, age))
                    path.unlink()
                    self._used -= size
                    sync_folder(path.parent)
                    return
                self._used -= before
                self._deleted -= before
            os.utime(path, (age, age))
            path.replace(target)
            self._deleted += size
            sync_folder(target.parent)
            sync_folder(path.parent)

    # --- what was deleted -----------------------------------------------------------------------------------

    def grow_older(self) -> float:
        """The seconds this program has run with this folder. The time without it does not count: then deleted
        files wait longer, never shorter."""
        now = self._clock()
        if self._age is None:
            try:
                self._age = float((self.root / AGE_FILE).read_text())
            except (OSError, ValueError):
                # Never younger than what was deleted last.
                waiting = (entry.stat().st_mtime for entry in _walk(self.root / DELETED))
                self._age = max(waiting, default=0.0)
        else:
            self._age += max(0.0, now - self._aged_at)
        self._aged_at = now
        return self._age

    def expire(self) -> int:
        """Now the oldest are really deleted. Called every few hours."""
        if self.problem() is not None:
            return 0
        count = 0
        with self._lock:
            age = self.grow_older()
            with _errors():
                new = self.root / f"{AGE_FILE}.new"
                with new.open("w") as file:
                    file.write(str(age))
                    file.flush()
                    os.fsync(file.fileno())
                new.replace(self.root / AGE_FILE)
            for entry in _walk(self.root / DELETED):
                info = entry.stat(follow_symlinks=False)
                if age - info.st_mtime > self._keep_s:
                    os.unlink(entry.path)
                    self._used -= info.st_size
                    self._deleted -= info.st_size
                    count += 1
            if self._counted_at is None or self._clock() - self._counted_at > RECOUNT_S:
                self.count()
        return count

    def bring_back(self) -> BroughtBack:
        """Everything deleted that is still there and undamaged. A good file is never replaced.
        `restic repair index` has to run afterwards."""
        files = damaged = 0
        with self._lock:
            for entry in list(_walk(self.root / DELETED)):
                source = Path(entry.path)
                kind = source.parent.name
                if not _is_good(source, source.name):
                    damaged += 1
                    continue
                target = self._path(kind, source.name)
                self._folder(*target.parent.relative_to(self.root).parts)
                if target.exists():
                    if _is_good(target, target.name):
                        continue
                    target.replace(self._folder(DAMAGED) / f"{kind}-{target.name}")
                source.replace(target)
                sync_folder(target.parent)
                files += 1
            self.count()
        return BroughtBack(files, damaged)

    # --- how fast the disk is -------------------------------------------------------------------------------

    def measure(self, clock: Callable[[], float] = time.perf_counter) -> tuple[float, float] | None:
        """Milliseconds until the first bytes are there, and MB per second from then on. Not from memory.
        None when there is no space for the file that is read."""
        path = self._inside(self.root / SPEED_FILE)
        try:
            with self._lock:
                if not path.is_file() or path.stat().st_size != SPEED_BYTES:
                    if self.usage().free_bytes < SPEED_BYTES:
                        return None
                    before = path.stat().st_size if path.is_file() else 0
                    with path.open("wb") as file:
                        file.write(os.urandom(SPEED_BYTES))
                        file.flush()
                        os.fsync(file.fileno())
                    self._used += SPEED_BYTES - before
            return _read_speed(path, clock)
        except OSError as exc:
            logger.warning("The speed of the disk cannot be measured: %s", exc.strerror)
            return None


class Writer:
    """A new file. It gets its name only when it is complete."""

    def __init__(self, store: Store, kind: str, name: str, target: Path, size: int | None) -> None:
        self._store, self._kind, self._name, self._target = store, kind, name, target
        self._expected = size
        self._hash = hashlib.sha256()
        self._size = 0
        self._reserved = size or 0
        store._reserve(self._reserved)
        self._path = store.root / UNFINISHED / secrets.token_hex(16)
        self._open = True
        with store._lock:
            store._writers.add(self._path)
        try:
            store._folder(UNFINISHED)
            self._file = self._path.open("xb")
        except BaseException:
            self._release()
            raise

    def write(self, chunk: bytes) -> None:
        if self._expected is None:
            self._store._reserve(len(chunk))
            self._reserved += len(chunk)
        elif self._size + len(chunk) > self._expected:
            raise StoreError(400, "The file is longer than announced")
        with _errors():
            self._file.write(chunk)
        self._hash.update(chunk)
        self._size += len(chunk)
        with self._store._lock:
            self._store._written += len(chunk)

    def finish(self) -> None:
        if self._expected not in (None, self._size):
            raise StoreError(400, "The file is not complete")
        # restic names files by their content.
        if self._kind != "config" and self._hash.hexdigest() != self._name:
            raise StoreError(400, "The file is damaged")
        with _errors():
            self._file.flush()
            os.fsync(self._file.fileno())
            self._file.close()
        with self._store._lock, _errors():
            self._store._ready()
            self._store._folder(*self._target.parent.relative_to(self._store.root).parts)
            if self._store._inside(self._target).exists():
                if self._kind == "config":
                    raise StoreError(403, "There is a repository already")
                if _is_good(self._target, self._name):
                    # restic sends a file again when it did not hear the answer.
                    return
                self._store._used -= self._target.stat().st_size
            self._path.replace(self._target)
            sync_folder(self._target.parent)
            self._store._used += self._size

    def discard(self) -> None:
        """Always the last one. After `finish` only the reserved space is given back."""
        if not self._open:
            return
        with contextlib.suppress(OSError):
            self._file.close()
        with contextlib.suppress(OSError):
            self._path.unlink(missing_ok=True)
        self._release()

    def _release(self) -> None:
        self._open = False
        with self._store._lock:
            self._store._reserved -= self._reserved
            self._store._written -= self._size
            self._store._writers.discard(self._path)


@contextlib.contextmanager
def _errors() -> Iterator[None]:
    """What the disk says, in the words of the protocol."""
    try:
        yield
    except OSError as exc:
        if exc.errno in (errno.ENOSPC, errno.EDQUOT):
            raise StoreError(507, "No space left for backups") from exc
        raise StoreError(500, f"The disk failed: {exc.strerror}") from exc


def _open(path: Path) -> io.BufferedReader:
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise StoreError(400, "This is no file")
    return os.fdopen(fd, "rb")


def _is_good(path: Path, name: str) -> bool:
    try:
        with _open(path) as file:
            return hashlib.file_digest(file, "sha256").hexdigest() == name
    except (OSError, StoreError):
        return False


def sync_folder(folder: Path) -> None:
    """A rename is only safe from a power cut when the folder is written as well."""
    with contextlib.suppress(OSError):
        fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
        try:
            # Some network drives cannot do it.
            os.fsync(fd)
        finally:
            os.close(fd)


def _walk(folder: Path) -> Iterator[os.DirEntry[str]]:
    if folder.is_symlink():
        return
    stack = [str(folder)]
    while stack:
        try:
            entries = list(os.scandir(stack.pop()))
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
            total += entry.stat(follow_symlinks=False).st_size
    return total


def _read_speed(path: Path, clock: Callable[[], float]) -> tuple[float, float]:
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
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
