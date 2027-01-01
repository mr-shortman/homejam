"""The disk that brings the songs to a node."""

import hashlib
import json
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from homejam import node_disk, paths
from homejam.config import Settings
from homejam.models import Node, NodeSong, PlayHistory, Track, set_server_state, utcnow
from homejam.node_disk import LIST, Disk, DiskError, Result, songs_for
from tests.helpers import create_track, db_session
from tests.test_exchange import app_for, run_worker
from tests.test_uploads import make_file

VIDEO = "dQw4w9WgXcQ"
OTHER_VIDEO = "9bZkp7q19f0"


@pytest.fixture
def disk(tmp_path: Path) -> Path:
    folder = tmp_path / "disk"
    folder.mkdir()
    return folder


def write(
    client: TestClient, settings: Settings, disk: Path, node_id: int | None = None, *, check: bool = False
) -> Result:
    with db_session(client) as db:
        songs = songs_for(db, settings, node_id)
    return Disk(settings, app_for(client).state.sessionmaker, disk, check=check).write(songs, lambda _: None)


def fill(client: TestClient, settings: Settings, tmp_path: Path) -> None:
    """A download, an uploaded FLAC file and a private song."""
    with db_session(client) as db:
        create_track(db, settings, VIDEO, "One: 1", "AC/DC", "Album").track_number = 3
        create_track(db, settings, OTHER_VIDEO, "Hidden", "B", private_to=1)
        for track in db.scalars(select(Track)):
            assert track.file_path is not None
            track.file_size = paths.absolute(settings, track.file_path).stat().st_size
        db.commit()
    file = make_file(tmp_path / "own.flac", title="Own", artist="D", comment="secret")
    client.post("/api/uploads", params={"file_name": "own.flac"}, content=file.read_bytes())
    client.post("/api/uploads/import", json={"private": False})
    run_worker(client)


def files(disk: Path) -> list[str]:
    return sorted(str(path.relative_to(disk)) for path in disk.rglob("*") if path.is_file())


def test_disk_has_what_a_node_would_get(
    admin_client: TestClient, settings: Settings, disk: Path, tmp_path: Path
) -> None:
    fill(admin_client, settings, tmp_path)
    assert write(admin_client, settings, disk) == Result(written=2)
    with db_session(admin_client) as db:
        own = db.scalars(select(Track.youtube_id).where(Track.title == "Own")).one()
    assert files(disk) == sorted(
        [LIST, f"music/AC_DC/Album/03 - One_ 1 [{VIDEO}].m4a", f"music/D/Singles/Own [{own}].flac"]
    )
    lines = [json.loads(line) for line in (disk / LIST).read_text().splitlines()]
    # What nobody could load again comes first: the disk may be too small.
    assert [(line["id"], line["kind"]) for line in lines] == [(own, "flac"), (VIDEO, "aac")]
    for line in lines:
        content = (disk / line["path"]).read_bytes()
        assert (len(content), hashlib.sha256(content).hexdigest()) == (line["size"], line["sha256"])
    # Byte by byte what the server sends, without the tags of the user.
    with db_session(admin_client) as db:
        track_id = db.scalars(select(Track.id).where(Track.title == "Own")).one()
    content = (disk / lines[0]["path"]).read_bytes()
    assert admin_client.get(f"/api/tracks/{track_id}/stream.flac").content == content
    assert b"secret" not in content


def test_goes_on_where_it_was(
    admin_client: TestClient, settings: Settings, disk: Path, tmp_path: Path
) -> None:
    fill(admin_client, settings, tmp_path)
    write(admin_client, settings, disk)
    assert write(admin_client, settings, disk) == Result(there=2)
    song = next(disk.rglob(f"*{VIDEO}*"))
    before = song.read_bytes()
    song.write_bytes(b"half")
    # The disk was pulled out while the last line was written.
    with (disk / LIST).open("a") as names:
        names.write('{"id": "x", "ki')
    with (disk / LIST).open("ab") as torn:
        torn.write("ö".encode()[:1])
    assert write(admin_client, settings, disk) == Result(written=1, there=1)
    assert song.read_bytes() == before
    assert write(admin_client, settings, disk) == Result(there=2)


def test_leaves_out_what_the_node_has(
    admin_client: TestClient, settings: Settings, disk: Path, tmp_path: Path
) -> None:
    fill(admin_client, settings, tmp_path)
    with db_session(admin_client) as db:
        node = Node(name="pi", token_hash="x", created_at=utcnow())
        db.add(node)
        db.flush()
        size = db.scalars(select(Track.file_size).where(Track.youtube_id == VIDEO)).one()
        assert size is not None
        db.add(NodeSong(node_id=node.id, audio_id=VIDEO, kind="aac", size=size))
        db.commit()
        node_id = node.id
    assert write(admin_client, settings, disk, node_id) == Result(written=1)
    assert not any(VIDEO in name for name in files(disk))
    with pytest.raises(DiskError), db_session(admin_client) as db:
        songs_for(db, settings, 999)


def test_most_played_songs_come_first(admin_client: TestClient, settings: Settings) -> None:
    with db_session(admin_client) as db:
        for number in range(3):
            track = create_track(db, settings, f"song{number:07}", f"Song {number}")
            track.file_size = 1
        db.add(PlayHistory(user_id=1, track_id=track.id, played_at=utcnow(), played_ms=1))
        db.commit()
        assert songs_for(db, settings, None)[0].audio_id == "song0000002"


def test_full_disk(
    admin_client: TestClient,
    settings: Settings,
    disk: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fill(admin_client, settings, tmp_path)
    real: Callable[..., None] = node_disk.os.fsync
    calls = 0

    def full(number: int) -> None:
        nonlocal calls
        calls += Path(f"/proc/self/fd/{number}").is_file()
        if calls == 2:
            raise OSError(28, "No space left on device")
        real(number)

    monkeypatch.setattr(node_disk.os, "fsync", full)
    with pytest.raises(DiskError, match="1 songs are new"):
        write(admin_client, settings, disk)
    monkeypatch.undo()
    assert not list(disk.rglob("*.part"))
    assert write(admin_client, settings, disk) == Result(written=1, there=1)


def test_damaged_songs_are_written_again(
    admin_client: TestClient, settings: Settings, disk: Path, tmp_path: Path
) -> None:
    fill(admin_client, settings, tmp_path)
    write(admin_client, settings, disk)
    song = next(disk.rglob(f"*{VIDEO}*"))
    before = song.read_bytes()
    song.write_bytes(bytes(len(before)))
    assert write(admin_client, settings, disk) == Result(there=2)
    assert write(admin_client, settings, disk, check=True) == Result(written=1, there=1)
    assert song.read_bytes() == before


def test_songs_that_became_private_leave_the_disk(
    admin_client: TestClient, settings: Settings, disk: Path, tmp_path: Path
) -> None:
    fill(admin_client, settings, tmp_path)
    write(admin_client, settings, disk)
    # Nobody knows whose they are.
    strange = [disk / f"music/X/Y [{name}].m4a" for name in ("notfromhere", OTHER_VIDEO)]
    strange[0].parent.mkdir(parents=True)
    for path in strange:
        path.write_bytes(b"x")
    with db_session(admin_client) as db:
        db.scalars(select(Track).where(Track.youtube_id == VIDEO)).one().private_to = 1
        db.commit()
    assert write(admin_client, settings, disk) == Result(there=1, removed=1)
    # Neither the song nor what it is called.
    assert not (disk / "music/AC_DC").exists()
    assert VIDEO.encode() not in (disk / LIST).read_bytes()
    assert all(path.exists() for path in strange)
    assert write(admin_client, settings, disk) == Result(there=1)


def test_a_song_that_is_deleted_meanwhile(
    admin_client: TestClient, settings: Settings, disk: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fill(admin_client, settings, tmp_path)
    real = Disk._without_hidden
    calls = 0

    def delete_before(*args: Any) -> Any:
        nonlocal calls
        calls += 1
        if calls == 2:
            with db_session(admin_client) as db:
                db.delete(db.scalars(select(Track).where(Track.youtube_id == VIDEO)).one())
                db.commit()
        return real(*args)

    monkeypatch.setattr(Disk, "_without_hidden", delete_before)
    assert write(admin_client, settings, disk) == Result(written=2, removed=1)
    assert not list(disk.rglob(f"*{VIDEO}*"))


def test_the_disk_of_another_server_is_left_alone(
    admin_client: TestClient, settings: Settings, disk: Path, tmp_path: Path
) -> None:
    fill(admin_client, settings, tmp_path)
    write(admin_client, settings, disk)
    before = files(disk)
    with db_session(admin_client) as db:
        set_server_state(db, node_disk._SERVER, "another")
        for track in db.scalars(select(Track)):
            db.delete(track)
        db.commit()
    with pytest.raises(DiskError, match="another server"):
        write(admin_client, settings, disk)
    assert files(disk) == before


def test_a_song_with_a_new_name_is_there_once(
    admin_client: TestClient, settings: Settings, disk: Path, tmp_path: Path
) -> None:
    fill(admin_client, settings, tmp_path)
    write(admin_client, settings, disk)
    next(disk.rglob(f"*{VIDEO}*")).write_bytes(b"half")
    with db_session(admin_client) as db:
        db.scalars(select(Track).where(Track.youtube_id == VIDEO)).one().title = "Two"
        db.commit()
    assert write(admin_client, settings, disk) == Result(written=1, there=1)
    assert [path.name for path in disk.rglob(f"*{VIDEO}*")] == [f"03 - Two [{VIDEO}].m4a"]


@pytest.mark.parametrize("name", [LIST, "music", "music/AC_DC"])
def test_links_on_the_disk_lead_nowhere(
    admin_client: TestClient, settings: Settings, disk: Path, tmp_path: Path, name: str
) -> None:
    fill(admin_client, settings, tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "file").write_bytes(b"mine")
    (outside / f"Hidden [{OTHER_VIDEO}].m4a").write_bytes(b"mine")
    (disk / name).parent.mkdir(exist_ok=True)
    (disk / name).symlink_to(outside / "file" if name == LIST else outside)
    with pytest.raises(DiskError):
        write(admin_client, settings, disk)
    assert files(outside) == [f"Hidden [{OTHER_VIDEO}].m4a", "file"]
    assert (outside / "file").read_bytes() == b"mine"


def test_a_link_in_the_place_of_the_new_file(
    admin_client: TestClient, settings: Settings, disk: Path, tmp_path: Path
) -> None:
    fill(admin_client, settings, tmp_path)
    mine = tmp_path / "mine"
    mine.write_bytes(b"mine")
    folder = disk / "music/AC_DC/Album"
    folder.mkdir(parents=True)
    (folder / f".{VIDEO}.part").symlink_to(mine)
    assert write(admin_client, settings, disk) == Result(written=2)
    assert mine.read_bytes() == b"mine"


def test_files_of_others_stay(
    admin_client: TestClient, settings: Settings, disk: Path, tmp_path: Path
) -> None:
    fill(admin_client, settings, tmp_path)
    write(admin_client, settings, disk)
    song = next(disk.rglob(f"*{VIDEO}*"))
    content = song.read_bytes()
    for path in disk.iterdir():
        shutil.rmtree(path) if path.is_dir() else path.unlink()
    other_name = disk / f"music/Mine/Other [{VIDEO}].m4a"
    for path, data in ((song, b"mine"), (other_name, b"mine too"), (song.with_suffix(".flac"), b"x")):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    assert write(admin_client, settings, disk) == Result(written=1, taken=1)
    # The same song, copied by hand, needs no second copy.
    song.write_bytes(content)
    assert write(admin_client, settings, disk) == Result(written=1, there=1)
    with db_session(admin_client) as db:
        db.scalars(select(Track).where(Track.youtube_id == VIDEO)).one().private_to = 1
        db.commit()
    assert write(admin_client, settings, disk) == Result(there=1, removed=1)
    assert other_name.read_bytes() == b"mine too"
    assert not song.exists() and song.with_suffix(".flac").exists()


def test_a_folder_that_cannot_be_read(
    admin_client: TestClient, settings: Settings, disk: Path, tmp_path: Path
) -> None:
    fill(admin_client, settings, tmp_path)
    write(admin_client, settings, disk)
    with db_session(admin_client) as db:
        db.scalars(select(Track).where(Track.youtube_id == VIDEO)).one().private_to = 1
        db.commit()
    folder = disk / "music/AC_DC/Album"
    folder.chmod(0)
    try:
        with pytest.raises(DiskError):
            write(admin_client, settings, disk)
    finally:
        folder.chmod(0o755)
    assert write(admin_client, settings, disk) == Result(there=1, removed=1)
    assert not list(disk.rglob(f"*{VIDEO}*"))


def test_a_disk_that_knows_no_upper_case(
    admin_client: TestClient, settings: Settings, disk: Path, tmp_path: Path
) -> None:
    """On exFAT a song of "ABBA" lies in the folder of "Abba"."""
    fill(admin_client, settings, tmp_path)
    write(admin_client, settings, disk)
    # A link, so that both names are the same here, too.
    (disk / "music/AC_DC").rename(disk / "music/Ac_Dc")
    (disk / "music/AC_DC").symlink_to(disk / "music/Ac_Dc")
    assert write(admin_client, settings, disk, check=True) == Result(there=2)
    with db_session(admin_client) as db:
        db.scalars(select(Track).where(Track.youtube_id == VIDEO)).one().private_to = 1
        db.commit()
    assert write(admin_client, settings, disk) == Result(there=1, removed=1)
    assert not (disk / "music/Ac_Dc").exists()


def test_names_that_only_differ_in_upper_case(
    admin_client: TestClient, settings: Settings, disk: Path, tmp_path: Path
) -> None:
    fill(admin_client, settings, tmp_path)
    write(admin_client, settings, disk)
    song = next(disk.rglob(f"*{VIDEO}*"))
    mine = song.with_name(song.name.replace("One", "ONE"))
    mine.write_bytes(b"mine")
    with db_session(admin_client) as db:
        db.scalars(select(Track).where(Track.youtube_id == VIDEO)).one().private_to = 1
        db.commit()
    assert write(admin_client, settings, disk) == Result(there=1, removed=1)
    assert mine.read_bytes() == b"mine" and not song.exists()
