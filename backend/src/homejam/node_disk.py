"""Fills a node from a disk: the first copy of a large collection takes days over the internet.

`./setup.sh disk-for-node` starts this next to the server. It writes the songs as a node keeps them
(`music.py` in `node/`): the same bytes, `music/Artist/Album/01 - Title [id].flac`, only shared songs. So the
disk can also become the folder of the node as it is. `homejam-songs.jsonl` has the checksums; `fill.py` of
the node compares them, because a disk that travels is not always a good one.

Nothing of the server changes. The next time the node connects, it says what it has, and the server only sends
what is missing. Stopped or full, the same command goes on where it was."""

import errno
import hashlib
import json
import os
import shutil
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from homejam.config import Settings, get_settings
from homejam.db import make_engine, make_sessionmaker
from homejam.file_view import FileView
from homejam.filing import safe_name
from homejam.models import Node, NodeSong
from homejam.node_music import (
    SUFFIXES,
    Copy,
    pieces,
    place_of,
    sizes_here,
    songs_for_nodes,
    source_of,
)

FOLDER = "music"
LIST = "homejam-songs.jsonl"
_SAY_S = 10.0
_CANNOT_WRITE = (errno.ENOSPC, errno.EROFS, errno.EACCES, errno.EPERM, errno.EIO, errno.ENODEV)


class DiskError(Exception):
    """The disk takes nothing more; the message is for the person in front of it."""


@dataclass
class Result:
    written: int = 0
    there: int = 0
    # The server does not have their files itself.
    missing: int = 0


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
    def __init__(self, settings: Settings, sessions: sessionmaker[Session], root: Path) -> None:
        self.settings = settings
        self._sessions = sessions
        self._root = root
        self._list = root / LIST

    def _listed(self) -> dict[tuple[str, str], tuple[str, int]]:
        found = {}
        if self._list.is_file():
            for line in self._list.read_text(encoding="utf-8").splitlines():
                try:
                    song = json.loads(line)
                    found[song["id"], song["kind"]] = (song["path"], song["size"])
                except (ValueError, KeyError, TypeError):
                    # The last one, when the disk was pulled out.
                    continue
        return found

    def write(self, songs: list[Copy], say: Callable[[str], None]) -> Result:
        result, listed = Result(), self._listed()
        total, done, new = sum(song.size for song in songs), 0, 0
        began = said = time.monotonic()
        try:
            with self._list.open("a", encoding="utf-8") as names:
                # Behind a line that is only half there.
                names.write("\n" if self._list.stat().st_size else "")
                for number, song in enumerate(songs, 1):
                    done += song.size
                    with self._sessions() as db:
                        place = place_of(db, song.audio_id)
                        source = source_of(db, self.settings, song.audio_id, song.kind)
                    if place is None or source is None:
                        result.missing += 1
                        continue
                    size = source.size if isinstance(source, FileView) else source.stat().st_size
                    if self._is_there(listed.get(song.key), size):
                        result.there += 1
                        continue
                    line = self._write(song, place, source, size)
                    names.write(json.dumps(line, ensure_ascii=False) + "\n")
                    names.flush()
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
                os.fsync(names.fileno())
        except OSError as exc:
            if exc.errno in _CANNOT_WRITE:
                raise DiskError(
                    f"The disk cannot be written any more: {exc.strerror}. {result.written} songs are new "
                    "on it. The same command goes on from here"
                ) from exc
            raise
        return result

    def _is_there(self, listed: tuple[str, int] | None, size: int) -> bool:
        if listed is None or listed[1] != size:
            return False
        try:
            return (self._root / listed[0]).stat().st_size == size
        except OSError:
            return False

    def _write(self, song: Copy, place: str, source: Path | FileView, size: int) -> dict[str, object]:
        *folders, name = map(safe_name, place.split("/"))
        path = Path(FOLDER, *folders, f"{name} [{song.audio_id}]{SUFFIXES[song.kind]}")
        target = self._root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        part = target.with_name(f".{song.audio_id}.part")
        digest = hashlib.sha256()
        try:
            with part.open("wb") as file:
                for block in pieces(source):
                    digest.update(block)
                    file.write(block)
                file.flush()
                os.fsync(file.fileno())
            if part.stat().st_size != size:
                raise OSError(errno.EAGAIN, "The song changed while it was read")
            part.replace(target)
        finally:
            part.unlink(missing_ok=True)
        return {
            "id": song.audio_id,
            "kind": song.kind,
            "size": size,
            "sha256": digest.hexdigest(),
            "path": path.as_posix(),
        }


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
            case ["write", target, *node] if len(node) <= 1:
                root = Path(target)
                if not root.is_dir():
                    raise DiskError(f"{root} is not there")
                with sessions() as db:
                    songs = songs_for(db, settings, _number(node[0]) if node else None)
                size, free = sum(song.size for song in songs), shutil.disk_usage(root).free
                say(f"{len(songs)} files, {size / 1e9:.1f} GB. Free on the disk: {free / 1e9:.1f} GB")
                result = Disk(settings, sessions, root).write(songs, say)
                say(f"Done: {result.written} new on the disk, {result.there} were there before")
                if result.missing:
                    say(f"{result.missing} are not on this server and were left out")
            case _:
                sys.exit("Usage: python -m homejam.node_disk nodes | write FOLDER [NODE]")
    except DiskError as exc:
        sys.exit(str(exc))
    except KeyboardInterrupt:
        sys.exit("Stopped. The same command goes on from here")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
