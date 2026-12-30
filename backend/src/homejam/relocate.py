"""Moves a library to other folders, `./setup.sh move`: the database to a fast disk, the audio to a large one.

`python -m homejam.relocate STEP OLD_DATA OLD_MEDIA NEW_DATA NEW_MEDIA`, where data and media may be the same
folder. The steps:

- `size` prints the MB that the new data and the new media folder need.
- `copy` copies everything but the database while the server runs. That is what takes long.
- `finish` copies what changed since and then the database, with the server stopped.
- `accept` ends it, once the server runs with the new folders. Until then all steps can be repeated.
- `clean` deletes the old copies.

Until `clean` nothing changes in the old folders, so the server can go back to them at any time. What is in
its place already is neither copied nor deleted: when only the database moves, the audio stays where it is."""

import os
import shutil
import sqlite3
import sys
import time
from collections.abc import Iterator
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

MEDIA = ("audio", "music", "uploads", "transfer")
DATA = (
    "covers",
    "backups",
    "models",
    "apps",
    "transfer-library",
    "cookies.txt",
    # Without its key the server makes no more backups to the nodes (`node_backup.py`).
    "backup.key",
    # Stops a start with an empty database (`library_file.py`).
    ".homejam-library",
)
# The files of compose.postgres.yaml. Only a stopped database can be copied, so `finish` does it.
POSTGRES = "postgres"
# The library of a server that was not started since it knows PostgreSQL.
DATABASE = "homejam.db"
DATABASE_FILES = (DATABASE, f"{DATABASE}-wal", f"{DATABASE}-shm")
# Says that what lies in the new folder is an unfinished copy and may be replaced.
MARK = ".homejam-move"
# Some file systems only remember every second one.
MTIME_TOLERANCE_NS = 2_000_000_000
PROGRESS_S = 5.0


class RelocateError(Exception):
    """The message is meant for the person who runs the server."""


@dataclass(frozen=True)
class Part:
    """A file or folder that changes its place."""

    source: Path
    target: Path


@dataclass(frozen=True)
class Move:
    old_data: Path
    old_media: Path
    new_data: Path
    new_media: Path

    @property
    def media(self) -> list[Part]:
        return self._parts(MEDIA, self.old_media, self.new_media)

    @property
    def data(self) -> list[Part]:
        return self._parts(DATA, self.old_data, self.new_data)

    @property
    def database(self) -> Part | None:
        return next(iter(self._parts((DATABASE,), self.old_data, self.new_data)), None)

    @property
    def postgres(self) -> Part | None:
        return next(iter(self._parts((POSTGRES,), self.old_data, self.new_data)), None)

    @staticmethod
    def _parts(names: tuple[str, ...], old: Path, new: Path) -> list[Part]:
        if _is_same(old, new):
            return []
        return [Part(old / name, new / name) for name in names if (old / name).exists()]

    # --- steps --------------------------------------------------------------------------------------------

    def size(self) -> tuple[int, int]:
        """Bytes for the new data and the new media folder, without what an earlier try copied."""
        data = sum(_missing_bytes(part) for part in self.data)
        if self.database is not None:
            data += sum(_size(self.old_data / name) for name in DATABASE_FILES)
        if self.postgres is not None:
            data += sum(_size(self.postgres.source / file) for file in _files(self.postgres.source))
        return data, sum(_missing_bytes(part) for part in self.media)

    def copy(self) -> None:
        self._claim()
        progress = _Progress(sum(self.size()))
        for part in (*self.data, *self.media):
            _copy(part, progress)

    def finish(self) -> None:
        self.copy()
        for part in (*self.data, *self.media):
            _delete_extra(part)
        if self.database is not None:
            _copy_database(self.database)
        if self.postgres is not None:
            _copy_postgres(self.postgres)
        os.sync()

    def accept(self) -> None:
        for folder in (self.new_data, self.new_media):
            (folder / MARK).unlink(missing_ok=True)

    def clean(self) -> None:
        if self.database is not None and not (self.new_data / DATABASE).is_file():
            raise RelocateError(f"There is no database in {self.new_data}, nothing was deleted")
        if self.postgres is not None and not self.postgres.target.is_dir():
            raise RelocateError(f"There is no database in {self.new_data}, nothing was deleted")
        for part in (*self.data, *self.media):
            if not part.target.exists():
                raise RelocateError(f"{part.target.name} is missing in the new folder, nothing was deleted")
        parts, has_media = [*self.data, *self.media], bool(self.media)
        for part in parts:
            if part.source.is_dir():
                shutil.rmtree(part.source)
            else:
                part.source.unlink(missing_ok=True)
        if has_media:
            shutil.rmtree(self.old_media / "tmp", ignore_errors=True)
        if self.database is not None:
            for name in DATABASE_FILES:
                (self.old_data / name).unlink(missing_ok=True)
        if self.postgres is not None:
            shutil.rmtree(self.postgres.source)

    def _claim(self) -> None:
        """Never mix with something that is there already."""
        databases = [part for part in (self.database, self.postgres) if part is not None]
        parts = [*self.data, *self.media, *databases]
        if self.postgres is not None:
            # Where it is copied to at first.
            parts.append(Part(self.postgres.source, _unfinished(self.postgres)))
        # Both folders are checked before one is marked: a mark allows to replace what is in there.
        for part in parts:
            if not (part.target.parent / MARK).exists() and _is_used(part.target):
                raise RelocateError(f"There is a {part.target.name} in the new folder already")
        for part in parts:
            (part.target.parent / MARK).touch()


class _Progress:
    def __init__(self, total: int) -> None:
        self.total = total
        self.done = 0
        self._next = time.monotonic() + PROGRESS_S

    def add(self, size: int) -> None:
        self.done += size
        if time.monotonic() >= self._next:
            self._next = time.monotonic() + PROGRESS_S
            print(f"{_mb(self.done)} / {_mb(self.total)} MB", flush=True)


def _mb(size: int) -> int:
    return (size + 1024**2 - 1) // 1024**2


def _is_same(first: Path, second: Path) -> bool:
    """Also through two mounts of one folder, as in a container."""
    try:
        return os.path.samefile(first, second)
    except OSError:
        return False


def _is_used(path: Path) -> bool:
    if path.is_dir():
        return next(path.iterdir(), None) is not None
    return path.exists()


def _size(path: Path) -> int:
    try:
        return path.stat().st_size
    except OSError:
        return 0


def _files(folder: Path) -> Iterator[Path]:
    """Every file below, relative. Something may disappear meanwhile, because the server runs."""
    for current, _, names in os.walk(folder):
        for name in names:
            file = Path(current, name)
            if not file.is_symlink() and not _is_unfinished(file):
                yield file.relative_to(folder)


def _is_unfinished(file: Path) -> bool:
    return file.suffix == ".part"


def _pairs(part: Part) -> Iterator[Part]:
    if part.source.is_dir():
        for file in _files(part.source):
            yield Part(part.source / file, part.target / file)
    else:
        yield part


def _is_copied(file: Part) -> bool:
    try:
        source, target = file.source.stat(), file.target.stat()
    except OSError:
        return False
    same_time = abs(source.st_mtime_ns - target.st_mtime_ns) < MTIME_TOLERANCE_NS
    return source.st_size == target.st_size and same_time


def _missing_bytes(part: Part) -> int:
    return sum(_size(file.source) for file in _pairs(part) if not _is_copied(file))


def _copy(part: Part, progress: _Progress) -> None:
    if part.source.is_dir():
        part.target.mkdir(parents=True, exist_ok=True)
        shutil.copymode(part.source, part.target)
    for file in _pairs(part):
        if _is_copied(file):
            continue
        unfinished = file.target.with_name(f".{file.target.name[:100]}.part")
        try:
            _make_folders(file, part)
            shutil.copyfile(file.source, unfinished)
            shutil.copystat(file.source, unfinished)
            if _size(unfinished) != _size(file.source):
                raise RelocateError(f"{file.source.name} changed while it was copied")
            os.replace(unfinished, file.target)
        except FileNotFoundError:
            # Deleted or renamed by the server that still runs; `finish` looks again.
            continue
        finally:
            unfinished.unlink(missing_ok=True)
        progress.add(_size(file.target))


def _make_folders(file: Part, part: Part) -> None:
    """With the modes of the old ones: others may read the originals, but nothing else."""
    missing = []
    source, target = file.source.parent, file.target.parent
    while target != part.target.parent and not target.is_dir():
        missing.append((source, target))
        source, target = source.parent, target.parent
    for old, new in reversed(missing):
        new.mkdir()
        shutil.copymode(old, new)


def _delete_extra(part: Part) -> None:
    """What the server deleted or renamed after it was copied."""
    if not part.source.is_dir():
        return
    for current, _, names in os.walk(part.target, topdown=False):
        folder = Path(current)
        source = part.source / folder.relative_to(part.target)
        for name in names:
            # An unfinished one is left when an earlier try was killed.
            if _is_unfinished(folder / name) or not (source / name).exists():
                (folder / name).unlink(missing_ok=True)
        if not source.exists():
            folder.rmdir()


def _unfinished(part: Part) -> Path:
    return part.target.with_name(f"{part.target.name}.new")


def _copy_postgres(part: Part) -> None:
    """Always all of it: a file that changed can have the same size and nearly the same time."""
    if next(part.source.rglob("postmaster.pid"), None) is not None:
        raise RelocateError("The database is still running")
    unfinished = _unfinished(part)
    shutil.rmtree(unfinished, ignore_errors=True)
    # It also has empty folders, which have to be there.
    shutil.copytree(part.source, unfinished, symlinks=True)
    shutil.rmtree(part.target, ignore_errors=True)
    unfinished.rename(part.target)


def _copy_database(part: Part) -> None:
    """Through SQLite, which also takes what is only in the WAL file, and checked."""
    unfinished = part.target.with_name(f"{part.target.name}.new")
    unfinished.unlink(missing_ok=True)
    try:
        with closing(sqlite3.connect(part.source)) as old, closing(sqlite3.connect(unfinished)) as new:
            old.backup(new)
            # In one file, so that it can be renamed. The server switches back by itself.
            new.execute("PRAGMA journal_mode=DELETE")
            result = new.execute("PRAGMA integrity_check").fetchone()[0]
            if result != "ok":
                raise RelocateError(f"The copy of the database is damaged: {result}")
        unfinished.chmod(0o600)
        for name in DATABASE_FILES:
            # A server that did not get far left them; they would spoil the new copy.
            part.target.with_name(name).unlink(missing_ok=True)
        os.replace(unfinished, part.target)
    finally:
        unfinished.unlink(missing_ok=True)


def main(arguments: list[str]) -> None:
    os.umask(0o077)
    step, *folders = arguments
    move = Move(*map(Path, folders))
    try:
        match step:
            case "size":
                print(*map(_mb, move.size()))
            case "copy":
                move.copy()
            case "finish":
                move.finish()
            case "accept":
                move.accept()
            case "clean":
                move.clean()
            case _:
                raise RelocateError(f"Unknown step: {step}")
    except (RelocateError, OSError, sqlite3.Error) as exc:
        sys.exit(str(exc))


if __name__ == "__main__":
    main(sys.argv[1:])
