"""Takes songs from a disk that `./setup.sh disk-for-node` has written next to the server.

It runs next to the node, which goes on meanwhile. Every file is copied into the folder of the node like one
that the server sends: complete and compared with the checksum in the list of the disk, or not at all. Files
that are not in the list are taken by their names, without a comparison. The node is started again afterwards,
so that it looks at its folder and tells the server."""

import json
import logging
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

from homejam_node.music import DELETED, FOLDER, KINDS, UNFINISHED, MusicStore, id_of
from homejam_node.store import CHUNK, StoreError

logger = logging.getLogger(__name__)

LIST = "homejam-songs.jsonl"
_SAY_S = 10.0


class FillError(Exception):
    """The message is for the person in front of the node."""


@dataclass
class Result:
    copied: int = 0
    there: int = 0
    # Not what the list says, or not readable.
    damaged: int = 0


def _checksums(disk: Path) -> dict[tuple[str, str], tuple[int, str]]:
    found = {}
    try:
        lines = (disk / LIST).read_text(encoding="utf-8", errors="replace").splitlines()
    except FileNotFoundError:
        return {}
    for line in lines:
        try:
            song = json.loads(line)
            found[str(song["id"]), str(song["kind"])] = (int(song["size"]), str(song["sha256"]))
        except (ValueError, KeyError, TypeError):
            continue
    return found


def _songs(folder: Path) -> Iterator[tuple[Path, str, str]]:
    for path in sorted(folder.rglob("*")):
        kind, audio_id = KINDS.get(path.suffix), id_of(path)
        inside = path.relative_to(folder).parts[0]
        if kind is None or audio_id is None or inside in (DELETED, UNFINISHED):
            continue
        if path.is_file() and not path.is_symlink():
            yield path, audio_id, kind


def fill(music: MusicStore, disk: Path, say: Callable[[str], None]) -> Result:
    # Somebody may have copied only what is in it.
    folder = disk / FOLDER if (disk / FOLDER).is_dir() else disk
    if (problem := music.problem()) is not None:
        raise FillError(f"The folder of the node cannot be used: {problem}")
    checksums = _checksums(disk)
    have = {(audio_id, kind): size for audio_id, kind, size in music.listing()}
    songs = [(*song, song[0].stat().st_size) for song in _songs(folder)]
    if not songs:
        raise FillError("There are no songs for a node in this folder")
    total, done, new = sum(size for *_, size in songs), 0, 0
    result = Result()
    say(f"{len(songs)} files, {total / 1e9:.1f} GB on the disk")
    began = said = time.monotonic()
    for number, (path, audio_id, kind, size) in enumerate(songs, 1):
        done += size
        if have.get((audio_id, kind)) == size:
            result.there += 1
            continue
        expected, sha256 = checksums.get((audio_id, kind), (size, None))
        if size != expected or size == 0 or not _copy(music, folder, path, audio_id, kind, size, sha256):
            logger.warning("Damaged on the disk: %s", path.relative_to(folder))
            result.damaged += 1
            continue
        result.copied += 1
        new += size
        now = time.monotonic()
        if now - said >= _SAY_S:
            said, speed = now, new / (now - began)
            say(
                f"{number} of {len(songs)} songs, {done / 1e9:.0f} of {total / 1e9:.0f} GB, "
                f"{speed / 1e6:.0f} MB/s, about {(total - done) / speed / 60:.0f} minutes left"
            )
    return result


def _copy(
    music: MusicStore, folder: Path, path: Path, audio_id: str, kind: str, size: int, sha256: str | None
) -> bool:
    """False: the file is damaged. Everything else that goes wrong is a problem of the node."""
    place = path.relative_to(folder).with_suffix("").as_posix().removesuffix(f"[{audio_id}]").rstrip()
    # The node that runs beside this looks at its folder now and then, and tidies up what it does not know.
    for attempt in range(3):
        writer = None
        try:
            writer = music.writer(audio_id, kind, place, size, sha256)
            with path.open("rb") as file:
                while chunk := file.read(CHUNK):
                    writer.write(chunk)
            writer.finish()
            return True
        except StoreError as exc:
            if exc.status == 507:
                raise FillError(
                    "There is no more room for songs in the folder of the node. What is there stays"
                ) from exc
            if exc.status in (400, 422):
                return False
            if attempt == 2:
                raise FillError(str(exc)) from exc
        except OSError:
            # Only reading is left: the writer has errors of its own.
            return False
        finally:
            if writer is not None:
                writer.discard()
    return False
