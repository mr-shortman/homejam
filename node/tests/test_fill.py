"""Songs that come on a disk (`node_disk.py` of the server writes it)."""

import fcntl
import hashlib
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from homejam_node.fill import LIST, FillError, Result, fill
from homejam_node.music import MusicStore
from homejam_node.store import Store, StoreError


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
        "own": name.endswith("flac"),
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


def test_songs_of_the_node_stay_as_they_are(store: Store, disk: Path) -> None:
    good = store.root / "music/D/Singles/Own [own].flac"
    good.parent.mkdir(parents=True)
    good.write_bytes(b"fLaC the good one")
    # The list was torn, and the file as well.
    first = (disk / LIST).read_bytes().splitlines(keepends=True)[0]
    (disk / LIST).write_bytes(first + '{"id": "ö'.encode()[:-1])
    (disk / "music/D/Singles/Own [own].flac").write_bytes(b"fL")
    assert fill(MusicStore(store, tidies=False), disk, quiet) == Result(copied=1, there=1)
    assert good.read_bytes() == b"fLaC the good one"
    # Without the song nobody can say whether the file is right.
    good.unlink()
    assert fill(MusicStore(store, tidies=False), disk, quiet) == Result(there=1, damaged=1)
    assert not good.exists()


def test_a_song_that_arrives_meanwhile_stays(store: Store, disk: Path) -> None:
    music = MusicStore(store, tidies=False)
    writer = music.writer("own", "flac", "D/Singles/Own", 8, None, replaces=False)
    writer.write(b"fLaC own")
    good = store.root / "music/D/Singles/Own [own].flac"
    good.parent.mkdir(parents=True)
    good.write_bytes(b"of the server")
    with pytest.raises(StoreError):
        writer.finish()
    writer.discard()
    assert good.read_bytes() == b"of the server"


def test_a_node_that_only_keeps_uploads(store: Store, disk: Path) -> None:
    result = fill(MusicStore(store, tidies=False), disk, quiet, only_own=True)
    assert result == Result(copied=1, left_out=1)
    assert [audio_id for audio_id, *_ in MusicStore(store).listing()] == ["own"]
    (disk / LIST).unlink()
    with pytest.raises(FillError, match="only keeps"):
        fill(MusicStore(store, tidies=False), disk, quiet, only_own=True)


def test_a_good_copy_with_another_name_stays(store: Store, disk: Path) -> None:
    music = MusicStore(store, tidies=False)
    music.scan()
    writer = music.writer("own", "flac", "D/Singles/Own", 8, None, replaces=False)
    writer.write(b"fLaC own")
    good = store.root / "music/D/Renamed [own].flac"
    good.parent.mkdir(parents=True)
    good.write_bytes(b"of the server")
    music.scan()
    with pytest.raises(StoreError):
        writer.finish()
    writer.discard()
    assert good.read_bytes() == b"of the server"


def test_two_processes_never_put_a_song_at_once(store: Store, disk: Path) -> None:
    """The node receives a song in the moment after `fill` has seen that it is missing."""
    ours = MusicStore(store, tidies=False).writer("own", "flac", "D/Own", 8, None, replaces=False)
    ours.write(b"fLaC own")
    theirs = MusicStore(store).writer("own", "flac", "D/Own", 8, None)
    theirs.write(b"fLaC srv")
    folder = os.open(store.root / "music", os.O_RDONLY)
    fcntl.flock(folder, fcntl.LOCK_EX)
    with ThreadPoolExecutor() as pool:
        waiting = pool.submit(ours.finish)
        time.sleep(0.1)
        assert not waiting.done()
        # What the node does while it has the lock.
        good = store.root / "music/D/Own [own].flac"
        good.parent.mkdir(exist_ok=True)
        good.write_bytes(b"fLaC srv")
        os.close(folder)
        with pytest.raises(StoreError):
            waiting.result()
    ours.discard()
    theirs.discard()
    assert good.read_bytes() == b"fLaC srv"


def put(music: MusicStore, place: str, content: bytes, **how: bool) -> None:
    writer = music.writer("own", "flac", place, len(content), None, **how)
    try:
        writer.write(content)
        writer.finish()
    finally:
        writer.discard()


def test_the_node_and_fill_know_what_the_other_one_puts(store: Store) -> None:
    node, ours = MusicStore(store), MusicStore(store, tidies=False)
    node.scan()
    ours.scan()
    put(node, "D/Of the server", b"server")
    with pytest.raises(StoreError):
        put(ours, "D/Of the disk", b"disk!!", replaces=False)
    assert [path.name for path in store.root.rglob("*own*")] == ["Of the server [own].flac"]
    # The other way round: the server knows better, and there is still only one.
    node.delete("own", "flac", forget=True)
    put(ours, "D/Of the disk", b"disk!!", replaces=False)
    assert node.listing() == [("own", "flac", 6)]
    put(node, "D/New", b"server new")
    assert [path.name for path in store.root.rglob("*own*")] == ["New [own].flac"]
    # Private now: nobody may have it any longer.
    node.delete("own", "flac", forget=True)
    assert not list(store.root.rglob("*own*"))
    assert MusicStore(store).listing() == []


def test_every_copy_of_a_private_song_goes(store: Store) -> None:
    for name in ("A/One [own].flac", "B/Two [own].flac"):
        path = store.root / "music" / name
        path.parent.mkdir(parents=True)
        path.write_bytes(b"fLaC")
    MusicStore(store).delete("own", "flac", forget=True)
    assert not list(store.root.rglob("*own*"))


def test_links_on_the_disk(store: Store, disk: Path, tmp_path: Path) -> None:
    linked = tmp_path / "linked"
    linked.mkdir()
    (linked / "music").symlink_to(disk / "music")
    with pytest.raises(FillError, match="link"):
        fill(MusicStore(store, tidies=False), linked, quiet)


def test_a_disk_that_knows_no_upper_case(store: Store) -> None:
    """On exFAT both names are the same folder; here a link does that."""
    node, ours = MusicStore(store), MusicStore(store, tidies=False)
    node.scan()
    put(ours, "Abba/Song", b"disk", replaces=False)
    (store.root / "music/ABBA").symlink_to(store.root / "music/Abba")
    put(node, "ABBA/Song", b"server")
    assert (store.root / "music/Abba/Song [own].flac").read_bytes() == b"server"
    assert node.find("own", "flac").read_bytes() == b"server"


def test_a_torn_note(store: Store) -> None:
    node, ours = MusicStore(store), MusicStore(store, tidies=False)
    node.scan()
    ours.scan()
    (store.root / "music/.arrived").write_bytes(b"D/Hal")
    put(node, "D/Of the server", b"server")
    with pytest.raises(StoreError):
        put(ours, "D/Of the disk", b"disk", replaces=False)


def test_a_copy_that_cannot_be_deleted(store: Store) -> None:
    paths = [store.root / "music" / name for name in ("A/One [own].flac", "B/Two [own].flac")]
    for path in paths:
        path.parent.mkdir(parents=True)
        path.write_bytes(b"fLaC")
    music = MusicStore(store)
    music.scan()
    for path in paths:
        path.parent.chmod(0o500)
    with pytest.raises(StoreError) as error:
        music.delete("own", "flac", forget=True)
    assert error.value.status == 500
    for path in paths:
        path.parent.chmod(0o700)
    music.delete("own", "flac", forget=True)
    assert not list(store.root.rglob("*own*"))
