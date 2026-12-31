"""Songs that come on a disk (`node_disk.py` of the server writes it)."""

import hashlib
import json
from pathlib import Path

import pytest

from homejam_node.fill import LIST, FillError, Result, fill
from homejam_node.music import MusicStore
from homejam_node.store import Store


@pytest.fixture
def store(tmp_path: Path) -> Store:
    folder = tmp_path / "backup"
    folder.mkdir()
    return Store(folder)


@pytest.fixture
def disk(tmp_path: Path) -> Path:
    folder = tmp_path / "disk"
    folder.mkdir()
    add(folder, "AC_DC/Album/03 - One [abc-_123].m4a", b"one")
    add(folder, "D/Singles/Own [own].flac", b"fLaC own")
    return folder


def add(disk: Path, name: str, content: bytes, sha256: str | None = None) -> None:
    path = disk / "music" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    line = {
        "id": name.rpartition("[")[2].partition("]")[0],
        "kind": "flac" if name.endswith("flac") else "aac",
        "size": len(content),
        "sha256": sha256 or hashlib.sha256(content).hexdigest(),
        "path": f"music/{name}",
    }
    with (disk / LIST).open("a") as names:
        names.write(json.dumps(line) + "\n")


def quiet(_: str) -> None:
    pass


def test_songs_of_a_disk_are_there_like_those_of_the_server(store: Store, disk: Path) -> None:
    assert fill(MusicStore(store, tidies=False), disk, quiet) == Result(copied=2)
    # The node after its restart.
    music = MusicStore(store)
    assert sorted(music.listing()) == [("abc-_123", "aac", 3), ("own", "flac", 8)]
    assert (store.root / "music/AC_DC/Album/03 - One [abc-_123].m4a").read_bytes() == b"one"
    assert fill(MusicStore(store, tidies=False), disk, quiet) == Result(there=2)


def test_damaged_songs_stay_on_the_disk(store: Store, disk: Path) -> None:
    add(disk, "A/B/Bad [bad].m4a", b"bad", sha256="0" * 64)
    add(disk, "A/B/Short [short].m4a", b"short")
    (disk / "music/A/B/Short [short].m4a").write_bytes(b"sho")
    result = fill(MusicStore(store, tidies=False), disk, quiet)
    assert result == Result(copied=2, damaged=2)
    assert not list((store.root / "music").rglob("*bad*"))
    assert not list((store.root / "music/.unfinished").iterdir())


def test_files_without_a_list_and_without_the_folder(store: Store, tmp_path: Path) -> None:
    folder = tmp_path / "copied"
    (folder / "A" / "B").mkdir(parents=True)
    (folder / "A/B/01 - One [abc].flac").write_bytes(b"fLaC")
    (folder / "A/B/cover.jpg").write_bytes(b"x")
    (folder / "A/B/No id.flac").write_bytes(b"x")
    assert fill(MusicStore(store, tidies=False), folder, quiet) == Result(copied=1)


def test_what_the_running_node_receives_is_left_alone(store: Store, disk: Path) -> None:
    running = MusicStore(store)
    writer = running.writer("new", "aac", "A/B/New", 3, hashlib.sha256(b"new").hexdigest())
    writer.write(b"new")
    fill(MusicStore(store, tidies=False), disk, quiet)
    writer.finish()
    assert (store.root / "music/A/B/New [new].m4a").read_bytes() == b"new"


def test_no_room_and_no_songs(store: Store, disk: Path, tmp_path: Path) -> None:
    with pytest.raises(FillError, match="no more room"):
        fill(MusicStore(store, max_bytes=4, tidies=False), disk, quiet)
    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(FillError, match="no songs"):
        fill(MusicStore(store, tidies=False), empty, quiet)
