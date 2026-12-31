"""Songs that everybody can play, as a copy for the server and to send them to its listeners.

A file is called `Artist/Album/01 - Title [id].m4a`. The id between the brackets is all this program needs, so
the folder explains itself: nothing else has to be kept, any other server that asks for the id can use it, and
the songs can be played without Homejam. The bytes are exactly those that the server sends, because a player
may get one part of a song from there and the next one from here.

`library` is a folder of another Homejam server (`audio/ab/abc.m4a`), which is only read. What lies there is
only told to a server that names the id: some of these songs may be private."""

import contextlib
import fcntl
import hashlib
import logging
import os
import re
import secrets
import shutil
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from homejam_node.store import CHUNK, RESERVE_BYTES, Store, StoreError, Usage, sync_folder

logger = logging.getLogger(__name__)

FOLDER = "music"
DELETED = ".deleted"
UNFINISHED = ".unfinished"
# One line for every song that arrived. `fill` runs beside the node, and each has to know what the other one
# puts into the folder: the same song may have another name.
ARRIVED = ".arrived"
SUFFIXES = {"aac": ".m4a", "flac": ".flac"}
KINDS = {suffix: kind for kind, suffix in SUFFIXES.items()}
_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")
_NAMED = re.compile(r".*\[([A-Za-z0-9_-]{1,128})\]", re.DOTALL)
_FORBIDDEN = re.compile(r'[\x00-\x1f\x7f<>:"/\\|?*]')
_RESERVED = re.compile(r"(?:con|prn|aux|nul|com\d|lpt\d)(?:\..*)?", re.IGNORECASE)
MAX_NAME_BYTES = 150
RESCAN_S = 6 * 3600


@dataclass(frozen=True)
class Song:
    path: Path
    size: int
    # In the folder of another server, which nobody changes here.
    foreign: bool = False


Key = tuple[str, str]


def id_of(path: Path) -> str | None:
    """The id in the name of a song, None for every other file."""
    named = _NAMED.fullmatch(path.stem)
    return named[1] if named else None


def safe_name(text: str) -> str:
    """One part of a path that also Windows and network drives accept."""
    name = _FORBIDDEN.sub("_", text).strip().rstrip(".") or "_"
    if _RESERVED.fullmatch(name) or name.startswith("."):
        name = f"_{name}"
    return name.encode()[:MAX_NAME_BYTES].decode(errors="ignore").rstrip(" .") or "_"


class MusicStore:
    """`clock` counts seconds and never goes back; tests replace it."""

    def __init__(
        self,
        store: Store | None,
        max_bytes: int | None = None,
        keep_deleted_days: int = 30,
        library: Path | None = None,
        clock: Callable[[], float] = time.monotonic,
        *,
        tidies: bool = True,
    ) -> None:
        # False beside a running node: what looks left over may be what that one receives right now.
        self._tidies = tidies
        # None: there is only the folder of another server. Otherwise the songs lie next to the backups, whose
        # store knows whether the disk is there and how long this program has run.
        self._store = store
        self.root = store.root / FOLDER if store is not None else None
        self._library = library
        self._max_bytes = max_bytes
        self._keep_s = keep_deleted_days * 24 * 3600
        self._clock = clock
        self._lock = threading.RLock()
        self._songs: dict[Key, Song] = {}
        # Further files of the same songs, which somebody copied there.
        self._twins: dict[Key, list[Path]] = {}
        # How far `ARRIVED` was read.
        self._arrived = 0
        self._foreign: dict[Key, Song] = {}
        self._deleted = 0
        self._reserved = 0
        self._writers: set[Path] = set()
        self._scanned_at: float | None = None
        self._library_scanned_at: float | None = None

    # --- what is there --------------------------------------------------------------------------------------

    def scan(self) -> None:
        """Looks at every file. Somebody may have changed something in the folder. Without the disk everything
        stays as it was, and the next question looks again."""
        own: dict[Key, Song] = {}
        twins: dict[Key, list[Path]] = {}
        deleted = 0
        if self.problem() is not None:
            return
        arrived = self._arrived_bytes()
        if self.root is not None:
            for path, size in _files(self.root):
                parts = path.relative_to(self.root).parts
                if parts[0] == UNFINISHED:
                    if self._tidies and path not in self._writers:
                        path.unlink(missing_ok=True)
                    continue
                if parts[0] == DELETED:
                    deleted += size
                    continue
                audio_id, kind = id_of(path), KINDS.get(path.suffix)
                if audio_id is not None and kind is not None:
                    if (other := own.get((audio_id, kind))) is not None:
                        twins.setdefault((audio_id, kind), []).append(other.path)
                    own[audio_id, kind] = Song(path, size)
        if self.problem() is not None:
            # It went away in the middle, so this is only a part.
            return
        with self._lock:
            self._songs, self._twins, self._deleted, self._arrived = own, twins, deleted, arrived
            self._scanned_at = self._clock()

    def _arrived_bytes(self) -> int:
        assert self.root is not None or self._store is None
        try:
            return (self.root / ARRIVED).stat().st_size if self.root is not None else 0
        except OSError:
            return 0

    def _catch_up(self) -> None:
        """What another process has put into the folder since this one looked at all of it."""
        if self.root is None or self._arrived_bytes() == self._arrived:
            return
        with self._lock, contextlib.suppress(OSError), (self.root / ARRIVED).open("rb") as file:
            file.seek(self._arrived)
            for line in file:
                if not line.endswith(b"\n"):
                    break
                self._arrived += len(line)
                path = self.root / line.decode(errors="replace").rstrip("\n")
                audio_id, kind = id_of(path), KINDS.get(path.suffix)
                if audio_id is None or kind is None or ".." in path.parts:
                    continue
                with contextlib.suppress(OSError):
                    self._songs[audio_id, kind] = Song(path, path.stat().st_size)

    def _note(self, path: Path) -> None:
        """Before the song has its name: a line without a song means nothing, a song without a line is one
        that nobody else knows."""
        assert self.root is not None
        with (self.root / ARRIVED).open("a+b") as file:
            size = file.tell()
            if size:
                file.seek(size - 1)
            # The last line may be only half there.
            begin = b"\n" if size and file.read(1) != b"\n" else b""
            file.write(begin + f"{path.relative_to(self.root).as_posix()}\n".encode())

    def _scan_library(self) -> None:
        foreign = {}
        if self._library is not None:
            for path, size in _files(self._library / "audio"):
                kind = KINDS.get(path.suffix)
                if kind is not None and _ID.fullmatch(path.stem):
                    foreign[path.stem, kind] = Song(path, size, foreign=True)
        with self._lock:
            self._foreign = foreign
            self._library_scanned_at = self._clock()

    def _ready(self) -> None:
        if self._is_old(self._scanned_at):
            self.scan()
        self._catch_up()
        if self._is_old(self._library_scanned_at):
            self._scan_library()

    def _is_old(self, at: float | None) -> bool:
        return at is None or self._clock() - at > RESCAN_S

    def problem(self) -> str | None:
        """Why no songs can be stored now."""
        if self._store is None or self.root is None:
            return None
        if (problem := self._store.problem()) is not None:
            return problem
        try:
            self.root.mkdir(exist_ok=True)
        except OSError:
            return "not_writable"
        return None if os.access(self.root, os.R_OK | os.W_OK | os.X_OK) else "not_writable"

    def usage(self) -> Usage | None:
        """None: nothing can be stored here, there is only a folder to read."""
        if self.root is None:
            return None
        self._ready()
        with self._lock:
            used = sum(song.size for song in self._songs.values()) + self._deleted
            disk = shutil.disk_usage(self.root)
            free, total = disk.free - RESERVE_BYTES - self._reserved, disk.total
            if self._max_bytes is not None:
                free = min(free, self._max_bytes - used - self._reserved)
                total = min(total, self._max_bytes)
            return Usage(total, max(0, free), used, self._deleted)

    def listing(self) -> list[tuple[str, str, int]]:
        """What the server put here. An error while the disk is away: an empty list would mean that all songs
        are gone."""
        self._ready()
        if (problem := self.problem()) is not None:
            raise StoreError(503, f"The folder for music cannot be used: {problem}")
        with self._lock:
            return [(audio_id, kind, song.size) for (audio_id, kind), song in self._songs.items()]

    def known(self, ids: list[str]) -> list[tuple[str, str, int]]:
        """Which of these lie in the folder of the other server."""
        self._ready()
        with self._lock:
            return [
                (audio_id, kind, song.size)
                for audio_id in ids
                for kind in SUFFIXES
                if (song := self._foreign.get((audio_id, kind))) is not None
            ]

    def find(self, audio_id: str, kind: str) -> Path:
        if kind == "cover":
            return self._cover(audio_id)
        self._ready()
        with self._lock:
            song = self._songs.get((audio_id, kind)) or self._foreign.get((audio_id, kind))
        if song is None:
            raise StoreError(404, "Not found")
        return song.path

    def _cover(self, audio_id: str) -> Path:
        if self._library is not None and _ID.fullmatch(audio_id):
            path = self._library / "covers" / f"{audio_id}_600.jpg"
            if path.is_file() and not path.is_symlink():
                return path
        raise StoreError(404, "Not found")

    def read(
        self, audio_id: str, kind: str, offset: int = 0, length: int | None = None
    ) -> tuple[int, Iterator[bytes]]:
        """How many bytes there are, and the bytes."""
        path = self.find(audio_id, kind)
        try:
            file = path.open("rb")
        except OSError:
            self._scanned_at = self._library_scanned_at = None
            raise StoreError(404, "Not found") from None
        size = os.fstat(file.fileno()).st_size
        end = size if length is None else min(size, offset + length)
        if not 0 <= offset <= end:
            file.close()
            raise StoreError(416, "Behind the end of the file")
        return end - offset, _chunks(file, offset, end)

    # --- changes --------------------------------------------------------------------------------------------

    def writer(
        self, audio_id: str, kind: str, path: str, size: int, sha256: str | None, *, replaces: bool = True
    ) -> "SongWriter":
        """Without `replaces` a file that is there stays."""
        if self.root is None or self.problem() is not None:
            raise StoreError(503, "No folder for music")
        if not _ID.fullmatch(audio_id) or kind not in SUFFIXES or size < 1:
            raise StoreError(400, "Not a song")
        usage = self.usage()
        assert usage is not None
        with self._lock:
            if size > usage.free_bytes:
                raise StoreError(507, "No space left for music")
            self._reserved += size
        return SongWriter(self, audio_id, kind, self._place(path, audio_id, kind), size, sha256, replaces)

    def _place(self, path: str, audio_id: str, kind: str) -> Path:
        assert self.root is not None
        parts = [safe_name(part) for part in path.split("/")[:3]] or ["_"]
        return self.root.joinpath(*parts[:-1], f"{parts[-1]} [{audio_id}]{SUFFIXES[kind]}")

    def put(self, file: Path, audio_id: str, kind: str, song: Song, replaces: bool) -> None:
        """Gives a complete file its name. The caller is alone in the folder."""
        with self._lock:
            self._catch_up()
            before = self._songs.get((audio_id, kind))
            is_there = before is not None and before.path.exists()
            if not replaces and (is_there or song.path.exists()):
                raise StoreError(409, "There is one already")
            self._note(song.path)
            file.replace(song.path)
            self._songs[audio_id, kind] = song
            # exFAT knows no upper case, so another name can be the same file.
            if before is not None and before.path.exists() and not before.path.samefile(song.path):
                before.path.unlink()

    def delete(self, audio_id: str, kind: str, *, forget: bool) -> None:
        """It waits for some weeks, because the server may be wrong or in strange hands. `forget`: it became
        private, so nobody here may have it any longer."""
        self._ready()
        if (problem := self.problem()) is not None:
            # It would be back with the disk.
            raise StoreError(503, f"The folder for music cannot be used: {problem}")
        with self._lock:
            song = self._songs.pop((audio_id, kind), None)
            if song is None:
                raise StoreError(404, "Not found")
            assert self.root is not None and self._store is not None
            try:
                for twin in self._twins.get((audio_id, kind), []):
                    twin.unlink(missing_ok=True)
                self._twins.pop((audio_id, kind), None)
                if forget or self._keep_s == 0:
                    song.path.unlink(missing_ok=True)
                else:
                    target = self.root / DELETED / song.path.relative_to(self.root)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    before = target.stat().st_size if target.exists() else 0
                    song.path.replace(target)
                    age = self._store.grow_older()
                    os.utime(target, (age, age))
                    self._deleted += song.size - before
            except FileNotFoundError:
                pass
            except OSError as exc:
                self._songs[audio_id, kind] = song
                raise StoreError(500, f"The file cannot be deleted: {exc.strerror}") from exc
            _remove_empty(song.path.parent, self.root)

    def expire(self) -> int:
        """Now the oldest are really deleted. Called every few hours."""
        if self._store is None or self.root is None or self.problem() is not None:
            return 0
        self._ready()
        count, now = 0, self._store.grow_older()
        for path, size in list(_files(self.root / DELETED)):
            with contextlib.suppress(OSError):
                if now - path.stat().st_mtime > self._keep_s:
                    path.unlink()
                    _remove_empty(path.parent, self.root)
                    count += 1
                    with self._lock:
                        self._deleted = max(0, self._deleted - size)
        return count


class SongWriter:
    """A new song. It gets its name only when it is complete and what the server announced."""

    def __init__(
        self,
        store: MusicStore,
        audio_id: str,
        kind: str,
        target: Path,
        size: int,
        sha256: str | None,
        replaces: bool,
    ) -> None:
        assert store.root is not None
        self._store, self._id, self._kind, self._target = store, audio_id, kind, target
        self._expected, self._sha256, self._replaces = size, sha256, replaces
        self._hash = hashlib.sha256()
        self._size = 0
        self._path = store.root / UNFINISHED / secrets.token_hex(16)
        self._open = True
        with store._lock:
            store._writers.add(self._path)
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            self._file = self._path.open("xb")
        except OSError as exc:
            self._release()
            raise StoreError(500, f"The file cannot be written: {exc.strerror}") from exc

    def write(self, chunk: bytes) -> None:
        self._size += len(chunk)
        if self._size > self._expected:
            raise StoreError(400, "The song is longer than announced")
        try:
            self._file.write(chunk)
        except OSError as exc:
            raise StoreError(507, f"The file cannot be written: {exc.strerror}") from exc
        self._hash.update(chunk)

    def finish(self) -> None:
        is_wrong = self._sha256 is not None and self._hash.hexdigest() != self._sha256
        if self._size != self._expected or is_wrong:
            raise StoreError(422, "The song did not arrive complete")
        try:
            self._file.flush()
            os.fsync(self._file.fileno())
            self._file.close()
            self._target.parent.mkdir(parents=True, exist_ok=True)
            # `fill` runs beside the node, and both may have the same song.
            with _alone(self._store.root):
                self._store.put(
                    self._path, self._id, self._kind, Song(self._target, self._size), self._replaces
                )
            sync_folder(self._target.parent)
        except OSError as exc:
            raise StoreError(500, f"The file cannot be written: {exc.strerror}") from exc
        self._release()

    def discard(self) -> None:
        """Also after `finish`, then nothing is left to do."""
        if self._open:
            self._file.close()
            self._path.unlink(missing_ok=True)
            self._release()

    def _release(self) -> None:
        if self._open:
            self._open = False
            with self._store._lock:
                self._store._writers.discard(self._path)
                self._store._reserved -= self._expected


@contextlib.contextmanager
def _alone(folder: Path | None) -> Iterator[None]:
    """No other process puts a song into the folder meanwhile. Some network drives cannot do it."""
    assert folder is not None
    fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
    try:
        with contextlib.suppress(OSError):
            fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def _chunks(file: BinaryIO, offset: int, end: int) -> Iterator[bytes]:
    with file:
        file.seek(offset)
        left = end - offset
        while left > 0 and (chunk := file.read(min(CHUNK, left))):
            left -= len(chunk)
            yield chunk


def _files(folder: Path) -> Iterator[tuple[Path, int]]:
    """Real files below, without links."""
    for current, folders, names in os.walk(folder, followlinks=False):
        folders.sort()
        for name in names:
            path = Path(current, name)
            with contextlib.suppress(OSError):
                if not path.is_symlink():
                    yield path, path.stat().st_size


def _remove_empty(folder: Path, root: Path) -> None:
    with contextlib.suppress(OSError):
        while folder != root and folder.is_relative_to(root):
            folder.rmdir()
            folder = folder.parent
