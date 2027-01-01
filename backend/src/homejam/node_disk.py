"""Fills a node from a disk: the first copy of a large collection takes days over the internet.

`./setup.sh disk-for-node` starts this next to the server. It writes the songs as a node keeps them
(`music.py` in `node/`): the same bytes, `music/Artist/Album/01 - Title [id].flac`, only shared songs. So the
disk can also become the folder of the node as it is. `homejam-songs.jsonl` has the checksums; `fill.py` of
the node compares them, because a disk that travels is not always a good one.

`check` in the place of `write` also compares what is there already, and writes damaged songs again.

A disk belongs to one server: songs that become private or are deleted here also leave the disk, and those of
another server must not. Nothing else of the server changes. The next time the node connects, it says what it
has, and the server only sends what is missing. Stopped or full, the same command goes on where it was."""

import contextlib
import errno
import hashlib
import json
import os
import secrets
import shutil
import sys
import time
import unicodedata
from collections.abc import Callable, Collection, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, NamedTuple

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from homejam.config import Settings, get_settings
from homejam.db import make_engine, make_sessionmaker
from homejam.file_view import FileView
from homejam.filing import safe_name
from homejam.models import Node, NodeSong, ServerState, set_server_state
from homejam.node_music import (
    SUFFIXES,
    Copy,
    pieces,
    place_of,
    shared_ids,
    sizes_here,
    songs_for_nodes,
    source_of,
)

FOLDER = "music"
LIST = "homejam-songs.jsonl"
# `ServerState`: tells the disks of this server from those of others.
_SERVER = "disk_server"
_SAY_S = 10.0
_CANNOT_WRITE = (errno.ENOSPC, errno.EROFS, errno.EACCES, errno.EPERM, errno.EIO, errno.ENODEV)


class DiskError(Exception):
    """The disk takes nothing more; the message is for the person in front of it."""


class _UnreadableError(Exception):
    """The server does not have the song, or cannot read it."""


class _TakenError(Exception):
    """Somebody else has put another file in its place."""


class Line(NamedTuple):
    path: str
    size: int
    sha256: str


Key = tuple[str, str]
# The newest line of a song is the last one.
Listed = dict[Key, list[Line]]


@dataclass
class Result:
    written: int = 0
    there: int = 0
    missing: int = 0
    # Files of somebody else have their names.
    taken: int = 0
    # Private or deleted since they were written.
    removed: int = 0


def songs_for(db: Session, settings: Settings, node_id: int | None) -> list[Copy]:
    """What `node_id` does not have yet, the most important first: the disk may be too small for all."""
    held: set[tuple[str, str, int]] = set()
    if node_id is not None:
        if db.get(Node, node_id) is None:
            raise DiskError(f"There is no node {node_id}")
        rows = db.execute(
            select(NodeSong.audio_id, NodeSong.kind, NodeSong.size).where(NodeSong.node_id == node_id)
        )
        held = {(audio_id, kind, size) for audio_id, kind, size in rows}
    songs = [
        song
        for song in songs_for_nodes(db, sizes_here(settings))
        if (song.audio_id, song.kind, song.size) not in held
    ]
    return sorted(songs, key=lambda song: (not song.own, -song.plays))


class Disk:
    """`check` also reads what is on the disk already, which takes about as long as writing it."""

    def __init__(
        self, settings: Settings, sessions: sessionmaker[Session], root: Path, *, check: bool = False
    ) -> None:
        self.settings = settings
        self._sessions = sessions
        self._root = root
        self._check = check
        self._server = ""
        self._lines: Listed = {}

    def write(self, songs: list[Copy], say: Callable[[str], None]) -> Result:
        result = Result()
        with _disk_errors(result):
            self._write_all(songs, result, say)
        return result

    def _write_all(self, songs: list[Copy], result: Result, say: Callable[[str], None]) -> None:
        total, done, new = sum(song.size for song in songs), 0, 0
        with self._sessions() as db:
            self._server = _server_id(db)
        with self._open_list() as names:
            listed = self._lines = self._listed(names)
            here = self._without_hidden(listed, result)
            # Behind a line that is only half there.
            names.write(b"\n" if names.tell() else b"")
            began = said = time.monotonic()
            for number, song in enumerate(songs, 1):
                done += song.size
                with self._sessions() as db:
                    place = place_of(db, song.audio_id)
                    source = source_of(db, self.settings, song.audio_id, song.kind)
                try:
                    if place is None or source is None:
                        raise _UnreadableError
                    size = source.size if isinstance(source, FileView) else source.stat().st_size
                    lines = listed.get(song.key)
                    if self._is_there(lines[-1] if lines else None, here.get(song.key, ()), size):
                        result.there += 1
                        continue
                    line = self._write(song, place, source, size, names)
                except (_UnreadableError, FileNotFoundError):
                    result.missing += 1
                    continue
                except _TakenError:
                    result.taken += 1
                    continue
                listed.setdefault(song.key, []).append(line)
                # It had another name before.
                for path in here.get(song.key, ()):
                    if not self._is_at(path, line.path):
                        self._remove(path)
                result.written += 1
                new += size
                now = time.monotonic()
                if now - said >= _SAY_S:
                    said, speed = now, new / (now - began)
                    minutes = (total - done) / speed / 60
                    say(
                        f"{number} of {len(songs)} songs, {done / 1e9:.0f} of {total / 1e9:.0f} GB, "
                        f"{speed / 1e6:.0f} MB/s, about {minutes:.0f} minutes left"
                    )
            names.flush()
            os.fsync(names.fileno())
            # It can take a day.
            self._without_hidden(listed, result)

    def _open_list(self) -> BinaryIO:
        """Somebody else may have had the disk: nothing here goes through a link to another place."""
        flags = os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW | os.O_CLOEXEC
        try:
            return os.fdopen(os.open(self._root / LIST, flags, 0o666), "a+b")
        except OSError as exc:
            if exc.errno in (errno.ELOOP, errno.EISDIR):
                raise DiskError(f"{LIST} on the disk is no file") from exc
            raise

    def _listed(self, file: BinaryIO) -> Listed:
        """What was written before. The last line may be only half there, when the disk was pulled out."""
        found: Listed = {}
        file.seek(0)
        for line in file:
            with contextlib.suppress(ValueError, KeyError, TypeError):
                song = json.loads(line)
                values = Line(str(song["path"]), int(song["size"]), str(song["sha256"]))
                if song.get("server") != self._server:
                    raise DiskError(
                        "The disk has songs of another server. Take another one, or make a folder on it and "
                        "use that"
                    )
                found.setdefault((str(song["id"]), str(song["kind"])), []).append(values)
        file.seek(0, os.SEEK_END)
        return found

    def _without_hidden(self, listed: Listed, result: Result) -> dict[Key, list[Path]]:
        """The songs that were written here and are still there. Those that became private or were deleted
        since then must not travel with the disk. What is not in the list belongs to somebody else."""
        root = self._root / FOLDER
        if root.is_symlink():
            raise DiskError(f"{FOLDER} on the disk is no folder")
        with self._sessions() as db:
            shared = shared_ids(db)
        hidden = {audio_id for audio_id, _ in listed if audio_id not in shared}
        exact = {line.path: key for key, lines in listed.items() for line in lines}
        alike = {_folded(path): path for path in exact}
        here: dict[Key, list[Path]] = {}
        # A folder that cannot be read may have one of them: then their lines have to stay.
        places = os.walk(root, onerror=_raise, followlinks=False) if root.exists() else ()
        for folder, folders, names in places:
            folders.sort()
            for name in names:
                path = Path(folder, name)
                place = path.relative_to(self._root).as_posix()
                if place not in exact and self._is_at(path, other := alike.get(_folded(place), "")):
                    place = other
                key = exact.get(place)
                if key is None or path.is_symlink():
                    continue
                if key[0] in hidden:
                    self._remove(path)
                    result.removed += 1
                else:
                    here.setdefault(key, []).append(path)
        if hidden:
            self._forget(hidden)
            for key in [key for key in listed if key[0] in hidden]:
                del listed[key]
        return here

    def _remove(self, path: Path) -> None:
        """The folders are called like the artist and the album."""
        path.unlink(missing_ok=True)
        with contextlib.suppress(OSError):
            for folder in path.parents:
                if folder == self._root / FOLDER:
                    break
                folder.rmdir()

    def _forget(self, ids: set[str]) -> None:
        """Their lines become empty. The rest of the list is not touched, so nothing can happen to it when the
        disk is pulled out."""
        with os.fdopen(os.open(self._root / LIST, os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC), "r+b") as file:
            places, at = [], 0
            for line in file:
                with contextlib.suppress(ValueError, KeyError, TypeError):
                    if json.loads(line)["id"] in ids:
                        places.append((at, len(line) - 1))
                at += len(line)
            for start, length in places:
                file.seek(start)
                file.write(b" " * length)
            file.flush()
            os.fsync(file.fileno())

    def _is_at(self, path: Path, place: str) -> bool:
        """Whether the file `path` is the one that the list has at `place`. exFAT knows no difference between
        "Abba" and "ABBA": the second one lies in the folder of the first. On other disks these are two."""
        name = path.relative_to(self._root).as_posix()
        if name == place:
            return True
        with contextlib.suppress(OSError):
            return _folded(name) == _folded(place) and path.samefile(self._root / place)
        return False

    def _is_there(self, line: Line | None, here: Collection[Path], size: int) -> bool:
        if line is None or line.size != size:
            return False
        for path in here:
            if self._is_at(path, line.path):
                return path.stat().st_size == size and (not self._check or _is_same(path, line))
        return False

    def _write(self, song: Copy, place: str, source: Path | FileView, size: int, names: BinaryIO) -> Line:
        *folders, name = map(safe_name, place.split("/"))
        path = Path(FOLDER, *folders, f"{name} [{song.audio_id}]{SUFFIXES[song.kind]}")
        folder = self._root
        for part_of_path in path.parts[:-1]:
            folder /= part_of_path
            with contextlib.suppress(FileExistsError):
                folder.mkdir()
                _sync(folder.parent)
            if folder.is_symlink() or not folder.is_dir():
                raise DiskError(f"{folder.relative_to(self._root)} on the disk is no folder")
        target = self._root / path
        is_ours = any(self._is_at(target, line.path) for line in self._lines.get(song.key, ()))
        is_strange = target.exists(follow_symlinks=False) and not is_ours
        part = folder / f".{song.audio_id}.part"
        digest = hashlib.sha256()
        written = 0
        try:
            # A new file, whatever has this name.
            part.unlink(missing_ok=True)
            with part.open("xb") as file:
                for block in _read(source):
                    digest.update(block)
                    file.write(block)
                    written += len(block)
                file.flush()
                os.fsync(file.fileno())
            if written != size:
                # It changed while it was read.
                raise _UnreadableError
            line = Line(path.as_posix(), size, digest.hexdigest())
            if is_strange and not _is_same(target, line):
                raise _TakenError
            values = {
                "id": song.audio_id,
                "kind": song.kind,
                **line._asdict(),
                # A node may only want what nobody could load again.
                "own": song.own,
                "server": self._server,
            }
            # Before the song has its name: without a line nobody would know whose it is.
            names.write(json.dumps(values, ensure_ascii=False).encode() + b"\n")
            names.flush()
            part.replace(target)
            _sync(folder)
        finally:
            part.unlink(missing_ok=True)
        return line


@contextlib.contextmanager
def _disk_errors(result: Result) -> Iterator[None]:
    try:
        yield
    except OSError as exc:
        if exc.errno in _CANNOT_WRITE:
            raise DiskError(
                f"The disk cannot be written any more: {exc.strerror}. {result.written} songs are new "
                "on it. The same command goes on from here"
            ) from exc
        raise


def _folded(path: str) -> str:
    return unicodedata.normalize("NFC", path).casefold()


def _raise(error: OSError) -> None:
    raise error


def _is_same(path: Path, line: Line) -> bool:
    try:
        if path.is_symlink() or path.stat().st_size != line.size:
            return False
        with path.open("rb") as file:
            return hashlib.file_digest(file, "sha256").hexdigest() == line.sha256
    except OSError:
        # That part of the disk is broken. The new file gets another one.
        return False


def _server_id(db: Session) -> str:
    known = db.get(ServerState, _SERVER)
    if known is None:
        set_server_state(db, _SERVER, secrets.token_hex(8))
        db.commit()
        known = db.get_one(ServerState, _SERVER)
    return known.value


def _read(source: Path | FileView) -> Iterator[bytes]:
    try:
        yield from pieces(source)
    except OSError as exc:
        # One song of the server, and not the disk.
        raise _UnreadableError from exc


def _sync(folder: Path) -> None:
    """A new name is only safe from a power cut when the folder is written as well."""
    with contextlib.suppress(OSError):
        fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def _number(value: str) -> int:
    if not value.isdecimal():
        sys.exit(f"This is no number of a node: {value}")
    return int(value)


def main() -> None:
    settings = get_settings()
    engine = make_engine(settings)
    sessions = make_sessionmaker(engine)

    def say(text: str) -> None:
        print(text, flush=True)

    try:
        match sys.argv[1:]:
            case ["nodes"]:
                with sessions() as db:
                    for node_id, name in db.execute(select(Node.id, Node.name).order_by(Node.id)):
                        say(f"{node_id} {name}")
            case ["write" | "check" as command, target, *node] if len(node) <= 1:
                root = Path(target)
                if not root.is_dir():
                    raise DiskError(f"{root} is not there")
                with sessions() as db:
                    songs = songs_for(db, settings, _number(node[0]) if node else None)
                size, free = sum(song.size for song in songs), shutil.disk_usage(root).free
                say(f"{len(songs)} files, {size / 1e9:.1f} GB. Free on the disk: {free / 1e9:.1f} GB")
                result = Disk(settings, sessions, root, check=command == "check").write(songs, say)
                say(f"Done: {result.written} new on the disk, {result.there} were there before")
                if result.missing:
                    say(f"{result.missing} are not on this server or cannot be read and were left out")
                if result.taken:
                    say(f"{result.taken} were left out: another file on the disk has the same name")
                if result.removed:
                    say(f"{result.removed} are private or deleted now and are no longer on the disk")
            case _:
                sys.exit(
                    "Usage: python -m homejam.node_disk nodes | write FOLDER [NODE] | check FOLDER [NODE]"
                )
    except DiskError as exc:
        sys.exit(str(exc))
    except KeyboardInterrupt:
        sys.exit("Stopped. The same command goes on from here")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
