"""Music folders that are played in place, and originals with readable names."""

import os
import shutil
from collections.abc import Callable
from pathlib import Path, PurePosixPath
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from homejam import media, paths
from homejam.config import Settings
from homejam.filing import Filer, safe_name
from homejam.flac import view
from homejam.folders import FolderScanner
from homejam.models import FolderFile, LibraryFile, Track
from homejam.uploads import UNKNOWN_ARTIST, read_metadata, read_path
from tests.helpers import create_track, db_session
from tests.media_helpers import make_image
from tests.test_uploads import make_file, run_worker, track_by_title, upload

URL = "/api/admin/music-folders"
Scan = Callable[[], None]


def settle(folder: Path) -> None:
    """As if nobody had written to the files for a while."""
    for file in folder.rglob("*"):
        if file.is_file() and file.stat().st_mtime > 2000:
            os.utime(file, (1000, 1000))


@pytest.fixture
def music(tmp_path: Path, settings: Settings) -> Path:
    folder = tmp_path / "collection"
    folder.mkdir()
    settings.music_folders = f"{folder}=/data/music"
    return folder


@pytest.fixture
def scan(app: FastAPI, admin_client: TestClient, music: Path) -> Scan:
    def run() -> None:
        settle(music)
        app.state.folders.scan()
        run_worker(admin_client)

    return run


def use(client: TestClient, private_to: int | None = None) -> Any:
    response = client.post(URL, json={"name": "/data/music", "private_to": private_to})
    assert response.status_code == 201, response.text
    return response.json()[0]


def state(client: TestClient) -> Any:
    return client.get(URL).json()[0]


def songs(client: TestClient) -> dict[str, Any]:
    return {track["title"]: track for track in client.get("/api/tracks").json()["items"]}


@pytest.mark.parametrize(
    ("path", "tags", "expected"),
    [
        (
            "Blackmail/Ken I Die/01 - Ken I Die (Single Version).flac",
            {},
            ("Ken I Die (Single Version)", "Blackmail", "Ken I Die", "Blackmail", 1, None),
        ),
        (
            "Blackmail/Tempo Tempo/03 - (Feel It) Day By Day.flac",
            {},
            ("(Feel It) Day By Day", "Blackmail", "Tempo Tempo", "Blackmail", 3, None),
        ),
        ("A/B (1999)/CD 2/03 Song - Live.mp3", {}, ("Song - Live", "A", "B", "A", 1003, 1999)),
        ("A/1999 - B/2-03 - Song.mp3", {}, ("Song", "A", "B", "A", 1003, 1999)),
        ("A/A - B/A - Song.mp3", {}, ("Song", "A", "B", "A", None, None)),
        ("Various Artists/Hits/02 - X - Song.mp3", {}, ("Song", "X", "Hits", "Various Artists", 2, None)),
        ("A/01 - Song.mp3", {}, ("Song", "A", None, None, None, None)),
        ("01 - Song.mp3", {}, ("Song", UNKNOWN_ARTIST, None, None, None, None)),
        (
            "A/B/09 - Name.flac",
            {"title": "T", "artist": "X", "album": "Y", "track": "4", "date": "2001"},
            ("T", "X", "Y", None, 4, 2001),
        ),
    ],
)
def test_place_of_a_file(path: str, tags: dict[str, str], expected: tuple[Any, ...]) -> None:
    place = PurePosixPath(path)
    found = read_metadata(tags, place.name, read_path(place))
    album_artist = found.album_artist or (found.artist if found.album and not tags else None)
    assert (
        found.title,
        found.artist,
        found.album,
        album_artist,
        found.track_number,
        found.year,
    ) == expected


def test_songs_are_played_where_they_are(
    admin_client: TestClient, settings: Settings, music: Path, scan: Scan, tmp_path: Path
) -> None:
    c = admin_client
    album = music / "Blackmail" / "Ken I Die"
    album.mkdir(parents=True)
    file = make_file(album / "01 - Ken I Die (Single Version).flac", comment="my-private-tag")
    make_file(album / "02 - Booth Baby.flac", seconds=2)
    make_image(album / "cover.jpg", 300, 300)
    make_file(music / "Blackmail" / "wave.wav", seconds=1)
    (album / "03 - broken.flac").write_text("nothing")
    make_file(tmp_path / "outside.flac", seconds=4)
    (album / "04 - link.flac").symlink_to(tmp_path / "outside.flac")
    before = {path: path.stat().st_mtime for path in music.rglob("*")}

    assert state(c)["id"] is None and state(c)["problem"] is None
    use(c)
    scan()

    found = songs(c)
    assert set(found) == {"Ken I Die (Single Version)", "Booth Baby", "wave"}
    song = found["Ken I Die (Single Version)"]
    assert (song["artist"]["name"], song["album"]["title"]) == ("Blackmail", "Ken I Die")
    assert song["cover_id"] and song["source_audio"]["flac"] and not song["private"]
    source_id = song["youtube_id"]
    # Nothing but the file for the players is copied.
    assert not paths.absolute(settings, paths.original_rel_path(source_id)).exists()
    assert not paths.absolute(settings, paths.flac_rel_path(source_id)).exists()
    assert not list(settings.uploads_dir.iterdir())
    assert paths.absolute(settings, paths.flac_rel_path(found["wave"]["youtube_id"])).is_file()
    assert (state(c)["songs"], state(c)["unreadable"], state(c)["missing"]) == (3, 1, 0)

    url = f"/api/tracks/{song['id']}/stream.flac"
    whole = c.get(url)
    assert whole.status_code == 200 and whole.headers["content-type"] == "audio/flac"
    assert b"my-private-tag" in file.read_bytes() and b"my-private-tag" not in whole.content
    assert int(whole.headers["content-length"]) == len(whole.content)
    copy = tmp_path / "copy.flac"
    copy.write_bytes(whole.content)
    assert media.audio_hash(copy) == media.audio_hash(file)
    for wanted, part in (
        ("bytes=2-9", whole.content[2:10]),
        ("bytes=30-900", whole.content[30:901]),
        ("bytes=500-", whole.content[500:]),
        ("bytes=-7", whole.content[-7:]),
    ):
        answer = c.get(url, headers={"Range": wanted})
        assert answer.status_code == 206 and answer.content == part
    assert c.get(url, headers={"Range": f"bytes={len(whole.content)}-"}).status_code == 416
    etag = whole.headers["etag"]
    assert c.get(url, headers={"Range": "bytes=0-3", "If-Range": etag}).status_code == 206
    assert c.get(url, headers={"Range": "bytes=0-3", "If-Range": '"other"'}).status_code == 200

    # A cut comes from the file in the folder.
    cut = c.put(f"/api/tracks/{song['id']}/cut", json={"start_ms": 1000, "end_ms": 2500})
    assert cut.is_success, cut.text
    assert media.duration_ms(paths.absolute(settings, paths.flac_rel_path(cut.json()["youtube_id"]))) == 1500
    assert c.put(f"/api/tracks/{song['id']}/cut", json={"start_ms": 0}).is_success

    # A deleted song leaves its file alone and does not come back.
    assert c.delete(f"/api/tracks/{found['Booth Baby']['id']}").status_code == 204
    scan()
    assert "Booth Baby" not in songs(c)
    after = {path: path.stat().st_mtime for path in music.rglob("*")}
    assert set(after) == set(before)


def test_files_move_change_and_disappear(
    app: FastAPI, admin_client: TestClient, settings: Settings, music: Path, scan: Scan
) -> None:
    c = admin_client
    album = music / "Artist" / "Album"
    album.mkdir(parents=True)
    file = make_file(album / "01 - One.flac", title="One", artist="Artist", album="Album")
    use(c)
    scan()
    song = songs(c)["One"]
    c.put(f"/api/likes/{song['id']}")
    assert c.patch(f"/api/tracks/{song['id']}", json={"title": "Corrected"}).is_success

    # Another place and other tags: the same song, and what was corrected in the app stays.
    moved = music / "Artist" / "Other"
    moved.mkdir()
    retagged = make_file(moved / "02 - One.flac", title="One", artist="Artist", album="Other", track="2")
    assert media.audio_hash(retagged) == media.audio_hash(file)
    file.unlink()
    scan()
    (found,) = songs(c).values()
    assert (found["id"], found["youtube_id"], found["title"]) == (song["id"], song["youtube_id"], "Corrected")
    assert found["album"]["title"] == "Other" and found["liked"]
    assert c.get(f"/api/tracks/{song['id']}/stream.flac").status_code == 200

    # Other audio in the same file.
    make_file(retagged, seconds=5, title="One", artist="Artist", album="Other", track="2")
    os.utime(retagged, (2000, 2000))
    app.state.folders.scan()
    run_worker(c)
    (found,) = songs(c).values()
    assert found["id"] == song["id"] and found["youtube_id"] != song["youtube_id"]
    assert found["duration_s"] == 5 and found["liked"] and found["title"] == "Corrected"
    assert not paths.absolute(settings, paths.audio_rel_path(song["youtube_id"])).exists()

    # Without its file the song still plays from its AAC copy.
    assert c.get(f"/api/tracks/{song['id']}/stream").status_code == 200
    second = make_file(moved / "03 - Two.flac", seconds=2)
    scan()
    hidden = music.with_name("elsewhere")
    retagged.rename(hidden)
    scan()
    assert state(c)["missing"] == 1
    assert c.get(f"/api/tracks/{song['id']}/stream").status_code == 200
    assert c.get(f"/api/tracks/{song['id']}/stream.flac").status_code == 404
    hidden.rename(retagged)
    scan()
    assert state(c)["missing"] == 0
    assert c.get(f"/api/tracks/{song['id']}/stream.flac").status_code == 200

    # An empty folder is a drive that is not mounted.
    away = music.with_name("away")
    music.rename(away)
    scan()
    assert (state(c)["problem"], state(c)["missing"]) == ("not_found", 0)
    music.mkdir()
    scan()
    assert (state(c)["problem"], state(c)["missing"]) == ("empty", 0)
    music.rmdir()
    away.rename(music)
    second.unlink()
    scan()
    assert (state(c)["problem"], state(c)["missing"]) == (None, 1)
    folder_id = state(c)["id"]
    assert c.delete(f"{URL}/{folder_id}/missing").json()[0]["songs"] == 1
    assert set(songs(c)) == {"Corrected"}


def test_who_sees_a_folder(
    admin_client: TestClient,
    client_factory: Callable[[str, str], TestClient],
    music: Path,
    scan: Scan,
) -> None:
    c = admin_client
    anna = client_factory("anna", "user")
    anna_id = anna.get("/api/auth/me").json()["id"]
    make_file(music / "Song.flac", title="Song")
    make_file(music / "Other.flac", title="Other", seconds=2)
    assert anna.get(URL).status_code == 403
    assert c.post(URL, json={"name": "/etc", "private_to": None}).status_code == 404
    folder = use(c, anna_id)
    assert folder["private_to"]["username"] == "anna"
    assert c.post(URL, json={"name": "/data/music", "private_to": None}).status_code == 409
    scan()
    assert songs(c) == {} and set(songs(anna)) == {"Song", "Other"}

    url = f"{URL}/{folder['id']}"
    assert c.patch(url, json={"private_to": None}).json()[0]["songs"] == 2
    assert set(songs(c)) == {"Song", "Other"}
    song = songs(c)["Song"]["id"]
    c.put(f"/api/likes/{song}")
    answer = c.patch(url, json={"private_to": anna_id})
    assert (answer.status_code, answer.json()["error"]["code"]) == (409, "folder_used_by_others")
    c.delete(f"/api/likes/{song}")
    assert c.patch(url, json={"private_to": anna_id}).is_success
    assert songs(c) == {} and set(songs(anna)) == {"Song", "Other"}
    scan()
    assert set(songs(anna)) == {"Song", "Other"}

    assert c.delete(url).json()[0]["id"] is None
    assert songs(anna) == {}
    assert (music / "Song.flac").is_file()


def test_songs_from_elsewhere_wait_for_a_decision(
    admin_client: TestClient, settings: Settings, music: Path, scan: Scan
) -> None:
    """The library has a song from YouTube, and the collection has it twice."""
    c = admin_client
    with db_session(c) as db:
        known = create_track(db, settings, "youtube0001", "Song", "Artist")
        known.duration_s = 3
        db.commit()
        known_id = known.id
    for album in ("Album", "Best Of"):
        folder = music / "Artist" / album
        folder.mkdir(parents=True)
        make_file(folder / "01 - Song.flac", comment=album)
        make_file(folder / f"02 - {album} only.flac", seconds=2, comment=album)
        make_file(folder / "03 - Both.flac", seconds=4, comment=album)
    use(c)
    scan()
    # Both albums are complete, apart from the song that would replace something.
    titles = [t["title"] for t in c.get("/api/tracks").json()["items"]]
    assert sorted(titles) == ["Album only", "Best Of only", "Both", "Both", "Song"]
    waiting = c.get("/api/uploads", params={"automatic": True}).json()
    assert len(waiting) == 2 and {item["existing_track"]["id"] for item in waiting} == {known_id}
    item = waiting[0]
    body = {
        "source_id": item["source_id"],
        "track_id": known_id,
        "version": "youtube0001",
        "private": False,
    }
    assert c.post(f"/api/quality/uploads/{item['id']}", json=body).status_code == 204
    run_worker(c)
    assert c.get(f"/api/tracks/{known_id}").json()["youtube_id"] == item["source_id"]
    assert c.get(f"/api/tracks/{known_id}/stream.flac").status_code == 200
    rest = c.get("/api/uploads", params={"automatic": True}).json()
    assert len(rest) == 1 and rest[0]["existing_track"] is None


def test_folder_and_own_data_never_overlap(
    app: FastAPI, admin_client: TestClient, settings: Settings, tmp_path: Path
) -> None:
    settings.music_folders = f"{settings.data_dir}=data;{tmp_path}=above;{tmp_path / 'none'}=none"
    problems = {item["name"]: item["problem"] for item in admin_client.get(URL).json()}
    assert problems == {"data": "overlap", "above": "overlap", "none": "not_found"}
    answer = admin_client.post(URL, json={"name": "above", "private_to": None})
    assert answer.json()["error"]["code"] == "folder_not_readable"
    with pytest.raises(ValueError, match="absolute"):
        Settings(music_folders="music")


def test_scan_can_be_interrupted(app: FastAPI, admin_client: TestClient, music: Path, scan: Scan) -> None:
    make_file(music / "Song.flac")
    use(admin_client)
    scanner: FolderScanner = app.state.folders
    with scanner.hold():
        assert not scanner._ends()
    scanner._interrupt.set()
    settle(music)
    scanner.scan()
    assert songs(admin_client) == {}
    scanner._interrupt.clear()
    scan()
    assert set(songs(admin_client)) == {"Song"}


# --- readable names -------------------------------------------------------------------------------------


@pytest.fixture
def filer(app: FastAPI) -> Filer:
    result: Filer = app.state.filer
    result.pause = 0
    return result


def files_in(folder: Path) -> list[str]:
    return sorted(path.relative_to(folder).as_posix() for path in folder.rglob("*") if path.is_file())


def test_uploads_get_names(
    admin_client: TestClient, settings: Settings, filer: Filer, tmp_path: Path
) -> None:
    c = admin_client
    names: dict[str, Any] = {"artist": "AC/DC", "album": "Live: 1992", "album_artist": "AC/DC"}
    file = make_file(tmp_path / "a.flac", title="Who Made Who?", track="3", disc="2", **names)
    upload(c, file)
    twin = make_file(tmp_path / "b.flac", seconds=20, title="who made who?", track="3", disc="2", **names)
    upload(c, twin)
    upload(c, make_file(tmp_path / "c.mp3", title="..hidden", artist="Solo"))
    assert c.post("/api/uploads/import", json={"private": False}).is_success
    run_worker(c)
    filer.file_all()
    library = settings.data_dir / "music"
    assert files_in(library) == [
        "AC_DC/Live_ 1992/2-03 - Who Made Who_.flac",
        "AC_DC/Live_ 1992/2-03 - who made who_ (2).flac",
        "Solo/__hidden.mp3",
    ]
    assert (library / "AC_DC/Live_ 1992/2-03 - Who Made Who_.flac").read_bytes() == file.read_bytes()
    assert not list(settings.audio_dir.rglob("*.original"))
    assert filer.file_all() == 0
    # Whatever the server keeps to itself elsewhere, other programs may read these.
    assert (library / "Solo/__hidden.mp3").stat().st_mode & 0o777 == 0o644
    assert (library / "Solo").stat().st_mode & 0o777 == 0o755

    track = track_by_title(c, "Who Made Who?")
    url = f"/api/tracks/{track.id}"
    flac = c.get(url + "/stream.flac").content
    # A new name moves the file, and a private song goes back under its id.
    assert c.patch(url, json={"title": "Other", "album": "New"}).is_success
    filer.file_all()
    (named,) = [name for name in files_in(library) if "Other" in name]
    assert named.startswith("AC_DC/New/") and (library / named).read_bytes() == file.read_bytes()
    assert c.put(url + "/visibility", json={"private": True}).is_success
    filer.file_all()
    assert not (library / named).exists() and not (library / "AC_DC/New").exists()
    own = paths.absolute(settings, paths.original_rel_path(track.youtube_id))
    assert own.read_bytes() == file.read_bytes()
    assert c.put(url + "/visibility", json={"private": False}).is_success
    filer.file_all()
    assert (library / named).is_file() and not own.exists()
    # The same for a cut, and the lossless audio of the whole comes back.
    assert c.put(url + "/cut", json={"start_ms": 1000}).is_success
    filer.file_all()
    assert own.is_file() and not (library / named).exists()
    assert c.put(url + "/cut", json={"start_ms": 0}).is_success
    filer.file_all()
    assert c.get(url + "/stream.flac").content == flac
    assert c.delete(url).status_code == 204
    filer.file_all()
    assert not (library / named).exists() and not own.exists()
    with db_session(c) as db:
        assert len(db.scalars(select(LibraryFile)).all()) == 2


@pytest.mark.parametrize(("codec", "suffix"), [("libopus", ".opus"), ("aac", ".m4a")])
def test_downloads_get_tags(
    admin_client: TestClient, settings: Settings, filer: Filer, codec: str, suffix: str
) -> None:
    c = admin_client
    with db_session(c) as db:
        track = create_track(db, settings, "youtube0001", "Song; = #1", "Artist", "Album")
        original = paths.absolute(settings, paths.original_rel_path("youtube0001"))
        make = make_file(settings.data_dir / ("x.webm" if codec == "libopus" else "x.m4a"), "-c:a", codec)
        make.rename(original)
        track.track_number = 7
        track.source_audio = media.probe_audio(original).source(original).model_dump()
        db.commit()
        track_id = track.id
    audio = media.audio_hash(original)
    filer.file_all()
    file = settings.data_dir / "music" / "Artist" / "Album" / f"07 - Song; = #1{suffix}"
    assert file.is_file() and not original.exists()
    info = media.probe_upload(file)
    assert (info.tags["title"], info.tags["artist"], info.tags["track"]) == ("Song; = #1", "Artist", "7")
    assert (info.cover_stream is not None) == (suffix == ".m4a")
    assert media.audio_hash(file) == audio
    assert filer.file_all() == 0

    assert c.patch(f"/api/tracks/{track_id}", json={"artist": "Somebody"}).is_success
    assert filer.file_all() == 1
    (renamed,) = files_in(settings.data_dir / "music")
    assert renamed.startswith("Somebody/")
    assert media.probe_upload(settings.data_dir / "music" / renamed).tags["artist"] == "Somebody"


def test_library_folder_that_is_away(
    app: FastAPI, admin_client: TestClient, settings: Settings, filer: Filer, tmp_path: Path
) -> None:
    c = admin_client
    settings.library_folder = tmp_path / "drive"
    upload(c, make_file(tmp_path / "a.flac", title="Song", artist="Artist"))
    c.post("/api/uploads/import", json={"private": False})
    run_worker(c)
    assert filer.file_all() == 0
    assert len(list(settings.audio_dir.rglob("*.original"))) == 1
    settings.library_folder.mkdir()
    assert filer.file_all() == 1
    assert files_in(settings.library_folder) == ["Artist/Song.flac"]
    # The server stopped between moving a file and remembering it.
    with db_session(c) as db:
        row = db.scalars(select(LibraryFile)).one()
        row.path = "Artist/Old.flac"
        db.commit()
    assert filer.file_all() == 1 and filer.file_all() == 0
    # An empty folder is a drive that is not mounted: nothing is forgotten.
    away = settings.library_folder.rename(tmp_path / "away")
    settings.library_folder.mkdir()
    track = track_by_title(c, "Song")
    assert c.delete(f"/api/tracks/{track.id}").status_code == 204
    assert filer.file_all() == 0
    settings.library_folder.rmdir()
    away.rename(settings.library_folder)
    assert filer.file_all() == 1 and files_in(settings.library_folder) == []


def test_other_server_gets_originals_from_everywhere(
    app: FastAPI, admin_client: TestClient, settings: Settings, filer: Filer, music: Path, scan: Scan
) -> None:
    from homejam import originals

    make_file(music / "Folder.flac")
    use(admin_client)
    scan()
    upload(admin_client, make_file(music.with_name("own.flac"), title="Own", seconds=2))
    admin_client.post("/api/uploads/import", json={"private": False})
    run_worker(admin_client)
    filer.file_all()
    with db_session(admin_client) as db:
        found = dict(originals.elsewhere(db, settings))
        sources = set(db.scalars(select(Track.youtube_id)))
        assert set(found) == {paths.original_rel_path(source) for source in sources}
        for rel_path, size in found.items():
            file = originals.file_of(db, settings, rel_path)
            assert isinstance(file, Path) and file.stat().st_size == size
        assert db.scalars(select(FolderFile)).one().path == "Folder.flac"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("..", "__"),
        ("a/b\\c", "a_b_c"),
        ("CON", "_CON"),
        ("nul.txt", "_nul.txt"),
        ("Ends. ", "Ends"),
        ("", "_"),
        ("ä" * 200, "ä" * 90),
        ("Sigur Rós", "Sigur Rós"),
    ],
)
def test_safe_name(text: str, expected: str) -> None:
    assert safe_name(text) == expected


def test_flac_view_refuses_other_files(tmp_path: Path) -> None:
    file = make_file(tmp_path / "a.flac")
    tagged = tmp_path / "b.flac"
    tagged.write_bytes(b"ID3\x04\x00\x00\x00\x00\x01\x00" + bytes(128) + file.read_bytes())
    first, second = view(file), view(tagged)
    assert first is not None and second is not None
    assert b"".join(first.read(0, first.size)) == b"".join(second.read(0, second.size))
    assert view(make_file(tmp_path / "a.mp3")) is None
    shutil.copy(file, tmp_path / "cut.flac")
    with (tmp_path / "cut.flac").open("r+b") as cut:
        cut.truncate(60)
    assert view(tmp_path / "cut.flac") is None
