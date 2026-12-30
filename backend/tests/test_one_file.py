"""Every song has one file where that is possible: it has its tags on the disk, and nobody gets them."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from homejam import m4a, media, originals, paths
from homejam.config import Settings
from homejam.duplicates import remove_duplicates
from homejam.filing import Filer
from homejam.models import LibraryFile, Track
from tests.fakes import FakeDownloader
from tests.helpers import create_track, db_session
from tests.media_helpers import make_image
from tests.test_music_folders import Scan, filer, files_in, music, scan, songs, use
from tests.test_uploads import make_file, run_worker, track_by_title, upload
from tests.test_worker import VIDEO_ID, import_video

__all__ = ["filer", "music", "scan"]
TAGS = {
    "title": "Tëst; = Titel",
    "artist": "One; Two",
    "album": "Record",
    "album_artist": "One",
    "track": "7",
    "disc": "2",
    "date": "1999",
}


def audio_files(settings: Settings) -> list[str]:
    return sorted(file.name for file in settings.audio_dir.rglob("*.*") if not file.name.startswith("."))


def sent(file: Path) -> bytes:
    view = m4a.view(file)
    assert view is not None
    return b"".join(view.read(0, view.size))


@pytest.fixture
def song(tmp_path: Path) -> Path:
    """As the worker makes it."""
    result = tmp_path / "song.m4a"
    media.to_m4a(make_file(tmp_path / "source.m4a", title="Private", comment="secret"), result)
    return result


# --- the file -------------------------------------------------------------------------------------------


def test_tags_come_and_go_without_a_trace(song: Path, tmp_path: Path) -> None:
    cover = make_image(tmp_path / "cover.jpg", 600, 600)
    assert sent(song) == song.read_bytes()
    tagged, again = tmp_path / "tagged.m4a", tmp_path / "again.m4a"
    assert m4a.write_tagged(song, tagged, TAGS, cover, "audio_id-01")
    assert m4a.id_of(tagged) == "audio_id-01" and m4a.id_of(song) is None
    info = media.probe_upload(tagged)
    assert info.cover_stream is not None and info.duration_s == 3
    assert info.tags | TAGS == info.tags
    assert media.audio_hash(tagged) == media.audio_hash(song)
    assert sent(tagged) == song.read_bytes()
    assert m4a.write_tagged(tagged, again, {"title": "Another", "artist": "Somebody"}, None)
    assert "album" not in media.probe_upload(again).tags and sent(again) == song.read_bytes()
    # Any part of it, also over the end of the new beginning.
    view = m4a.view(again)
    assert view is not None
    edge = len(view.head)
    for start, end in ((0, 10), (edge - 5, edge + 5), (edge + 7, edge + 9), (0, view.size), (5, 5)):
        assert b"".join(view.read(start, end)) == song.read_bytes()[start:end]


def test_a_file_of_a_user_loses_only_its_tags(tmp_path: Path) -> None:
    """The index is at the end here, as many programs write it."""
    file = make_file(tmp_path / "own.m4a", title="Private title", comment="secret note")
    raw = file.read_bytes()
    assert raw.index(b"moov") > raw.index(b"mdat") and b"secret note" in raw
    clean = tmp_path / "clean.m4a"
    clean.write_bytes(sent(file))
    found = clean.read_bytes()
    assert b"secret note" not in found and b"Private title" not in found
    assert found.index(b"moov") < found.index(b"mdat")
    assert media.audio_hash(clean) == media.audio_hash(file)
    assert media.duration_ms(clean) == media.duration_ms(file)

    def samples(path: Path) -> bytes:
        command = ["ffmpeg", "-v", "error", "-i", str(path), "-f", "s16le", "pipe:1"]
        return subprocess.check_output(command, timeout=30)

    assert samples(clean) == samples(file)


def test_strange_files_have_no_view(song: Path, tmp_path: Path) -> None:
    raw = song.read_bytes()
    moov = raw.index(b"moov") - 4
    # The kind of the audio comes after the length of its description.
    kind = raw.index(b"\x04\x80\x80\x80", raw.index(b"esds")) + 4
    assert raw[kind + 1] == 0x40
    strange = {
        "empty": b"",
        "text": b"#EXTM3U\nhttp://example.com",
        "short": raw[:500],
        "no audio": raw[: raw.index(b"mdat") - 4],
        "two": raw + raw[moov:],
        "size": raw.replace(b"trak", b"trak", 1)[: moov + 4] + b"\xff" * 40,
        "elsewhere": raw.replace(b"url \0\0\0\1", b"url \0\0\0\0", 1),
        "protected": raw.replace(b"mp4a", b"enca", 1),
        "mp3 in it": raw[: kind + 1] + b"\x6b" + raw[kind + 2 :],
    }
    for name, content in strange.items():
        assert content != raw, name
        file = tmp_path / "strange.m4a"
        file.write_bytes(content)
        assert m4a.view(file) is None, name
        assert not m4a.write_tagged(file, tmp_path / "out.m4a", TAGS, None), name
    assert m4a.view(make_file(tmp_path / "alac.m4a", "-c:a", "alac")) is None
    assert m4a.view(make_file(tmp_path / "a.flac")) is None
    pieces = make_file(tmp_path / "pieces.mp4", "-c:a", "aac", "-movflags", "frag_keyframe+empty_moov")
    assert m4a.view(pieces) is None


# --- downloads ------------------------------------------------------------------------------------------


def test_a_download_is_one_file(
    app: FastAPI, admin_client: TestClient, settings: Settings, filer: Filer
) -> None:
    c = admin_client
    import_video(c, FakeDownloader())
    run_worker(c)
    assert audio_files(settings) == [f"{VIDEO_ID}.m4a"]
    with db_session(c) as db:
        track = db.scalars(select(Track)).one()
        track_id, size = track.id, track.file_size
    url = f"/api/tracks/{track_id}/stream"
    before = c.get(url)
    assert len(before.content) == size
    assert filer.file_all() == 1
    assert audio_files(settings) == []
    (name,) = files_in(settings.library_dir)
    assert name.endswith(".m4a")
    tagged = settings.library_dir / name
    assert media.probe_upload(tagged).tags["title"] == track.title

    # A player that has a part of it goes on, also after other tags.
    tag = {"If-Range": before.headers["etag"], "Range": "bytes=100-199"}
    for title in (None, "New title"):
        if title is not None:
            assert c.patch(f"/api/tracks/{track_id}", json={"title": title}).is_success
            assert filer.file_all() == 1
        part = c.get(url, headers=tag)
        assert part.status_code == 206 and part.content == before.content[100:200]
        assert c.get(url).content == before.content
    assert len(files_in(settings.library_dir)) == 1
    assert filer.file_all() == 0
    assert app.state.copies.path(VIDEO_ID).is_relative_to(settings.library_dir)
    app.state.copies.tidy()
    assert audio_files(settings) == [] and len(files_in(settings.library_dir)) == 1

    # Private songs have no name that others can read, and still only one file.
    assert c.put(f"/api/tracks/{track_id}/visibility", json={"private": True}).is_success
    filer.file_all()
    assert files_in(settings.library_dir) == [] and audio_files(settings) == [f"{VIDEO_ID}.m4a"]
    assert paths.absolute(settings, paths.audio_rel_path(VIDEO_ID)).read_bytes() == before.content
    assert c.delete(f"/api/tracks/{track_id}").status_code == 204
    assert audio_files(settings) == []


def test_songs_from_before_become_one_file(
    app: FastAPI, admin_client: TestClient, settings: Settings, filer: Filer
) -> None:
    c = admin_client
    with db_session(c) as db:
        # Without an original, with one that has no name yet, and with one that ffmpeg wrote tags into.
        for name in ("oldest00001", "original001", "filed000001"):
            track = create_track(db, settings, name, name, "Artist")
            file = paths.absolute(settings, paths.audio_rel_path(name))
            media.to_m4a(file, file)
            track.codec, track.file_size = "aac", file.stat().st_size
            if name != "oldest00001":
                track.source_audio = media.probe_audio(file).source(file).model_dump()
            original = paths.absolute(settings, paths.original_rel_path(name))
            if name == "original001":
                shutil.copy(file, original)
            if name == "filed000001":
                target = settings.library_dir / "Artist" / f"{name}.m4a"
                target.parent.mkdir(parents=True)
                media.write_tagged(file, target, "aac", {"title": name}, None)
                db.add(LibraryFile(source_id=name, path=f"Artist/{name}.m4a", tags="old"))
        # A copy that was made of an upload, whose file nobody kept, is not taken for that file.
        upload_id = "upload00001"
        create_track(db, settings, upload_id, "Upload", "Artist").uploaded = True
        db.commit()
        ids = list(db.scalars(select(Track.id)))
    before = [c.get(f"/api/tracks/{track_id}/stream").content for track_id in ids]
    assert filer.file_all() == 3
    assert files_in(settings.library_dir) == [
        "Artist/filed000001.m4a",
        "Artist/oldest00001.m4a",
        "Artist/original001.m4a",
    ]
    assert audio_files(settings) == [f"{upload_id}.m4a"]
    assert [c.get(f"/api/tracks/{track_id}/stream").content for track_id in ids] == before
    assert filer.file_all() == 0


def test_a_power_cut_loses_no_song(admin_client: TestClient, settings: Settings, filer: Filer) -> None:
    c = admin_client
    names = ("first000001", "second00001")
    with db_session(c) as db:
        for name in names:
            track = create_track(db, settings, name, "Same title", "Artist", name[:6])
            file = paths.absolute(settings, paths.audio_rel_path(name))
            media.to_m4a(file, file)
            track.codec = "aac"
        track.album = None
        db.commit()
    assert filer.file_all() == 2
    before = files_in(settings.library_dir)
    with db_session(c) as db:
        # What the database wrote last may be gone after a power cut, although the files are there.
        for row in db.scalars(select(LibraryFile)):
            db.delete(row)
        db.commit()
    # Some other file is not taken for a song.
    media.write_tagged(settings.library_dir / before[0], settings.library_dir / "x.m4a", "aac", {}, None)
    filer.file_all()
    with db_session(c) as db:
        assert {row.source_id for row in db.scalars(select(LibraryFile))} == set(names)
        assert sorted(row.path for row in db.scalars(select(LibraryFile))) == before
    for song in c.get("/api/tracks").json()["items"]:
        assert c.get(f"/api/tracks/{song['id']}/stream").status_code == 200
    # The hashes of the tags come back with the next round.
    filer.file_all()
    # The same when the file under the id is still there.
    with db_session(c) as db:
        row = db.get_one(LibraryFile, names[0])
        own = paths.absolute(settings, paths.audio_rel_path(names[0]))
        own.write_bytes(sent(settings.library_dir / row.path))
        db.delete(row)
        db.commit()
    assert filer.file_all() == 1 and not own.exists()
    assert filer.file_all() == 0 and files_in(settings.library_dir) == sorted([*before, "x.m4a"])


def test_a_song_that_cannot_be_tagged_stays_as_it_is(
    admin_client: TestClient, settings: Settings, filer: Filer
) -> None:
    c = admin_client
    with db_session(c) as db:
        track = create_track(db, settings, "strange0001")
        track.codec = "aac"
        db.commit()
        track_id = track.id
    file = paths.absolute(settings, paths.audio_rel_path("strange0001"))
    file.write_bytes(os.urandom(1000))
    assert filer.file_all() == 0 and filer.file_all() == 0
    assert files_in(settings.library_dir) == []
    assert c.get(f"/api/tracks/{track_id}/stream").content == file.read_bytes()


def test_a_drive_that_is_away_loads_nothing_again(
    app: FastAPI, admin_client: TestClient, settings: Settings, filer: Filer, tmp_path: Path
) -> None:
    c = admin_client
    settings.library_folder = tmp_path / "drive"
    settings.library_folder.mkdir()
    fake = FakeDownloader()
    import_video(c, fake)
    run_worker(c)
    filer.file_all()
    track_id = c.get("/api/tracks").json()["items"][0]["id"]
    fake.calls.clear()
    away = settings.library_folder.rename(tmp_path / "away")
    settings.library_folder.mkdir()
    assert c.get(f"/api/tracks/{track_id}/stream").status_code == 404
    assert fake.calls == []
    settings.library_folder.rmdir()
    away.rename(settings.library_folder)
    assert c.get(f"/api/tracks/{track_id}/stream").status_code == 200
    # Somebody deleted the file: it comes again, and gets its name.
    (name,) = files_in(settings.library_folder)
    (settings.library_folder / name).unlink()
    (settings.library_folder / "other.txt").touch()
    assert c.get(f"/api/tracks/{track_id}/stream").status_code == 200
    assert filer.file_all() == 1
    assert name in files_in(settings.library_folder) and audio_files(settings) == []


# --- files of users -------------------------------------------------------------------------------------


@pytest.mark.parametrize("suffix", [".m4a", ".flac"])
def test_an_upload_is_one_file(
    app: FastAPI, admin_client: TestClient, settings: Settings, filer: Filer, tmp_path: Path, suffix: str
) -> None:
    c = admin_client
    file = make_file(tmp_path / f"a{suffix}", title="Own", artist="Band", comment="secret note")
    upload(c, file)
    c.post("/api/uploads/import", json={"private": False})
    run_worker(c)
    track = track_by_title(c, "Own")
    assert audio_files(settings) == [f"{track.youtube_id}.original"]
    assert (track.codec, track.duration_s) == ("aac", 3)
    filer.file_all()
    assert audio_files(settings) == []
    (name,) = files_in(settings.library_dir)
    assert (settings.library_dir / name).read_bytes() == file.read_bytes()
    kind = "stream" if suffix == ".m4a" else "stream.flac"
    answer = c.get(f"/api/tracks/{track.id}/{kind}")
    assert answer.status_code == 200 and b"secret note" not in answer.content
    assert suffix == ".flac" or len(answer.content) == track.file_size
    assert audio_files(settings) == []
    # The copy of a lossless one is only there while somebody needs it.
    assert c.get(f"/api/tracks/{track.id}/stream").status_code == 200
    assert audio_files(settings) == ([] if suffix == ".m4a" else [f"{track.youtube_id}.m4a"])
    for made in settings.audio_dir.rglob("*.m4a"):
        os.utime(made, (1000, 1000))
    settings.music_copies_gb = 0
    app.state.copies.tidy()
    assert audio_files(settings) == []


def test_the_cut_of_an_upload_is_taken_back(
    app: FastAPI, admin_client: TestClient, settings: Settings, filer: Filer, tmp_path: Path
) -> None:
    c = admin_client
    upload(c, make_file(tmp_path / "a.m4a", seconds=5, title="Own", comment="secret note"))
    c.post("/api/uploads/import", json={"private": False})
    run_worker(c)
    before = track_by_title(c, "Own")
    url = f"/api/tracks/{before.id}/cut"
    for is_filed in (False, True):
        if is_filed:
            filer.file_all()
        assert c.put(url, json={"start_ms": 1000, "end_ms": 3000}).json()["duration_s"] == 2
        assert len([name for name in audio_files(settings) if name.endswith(".m4a")]) == 1
        answer = c.put(url, json={"start_ms": 0})
        assert (answer.status_code, answer.json().get("duration_s")) == (200, 5), answer.text
        track = track_by_title(c, "Own")
        for name in (
            "youtube_id",
            "source_id",
            "file_size",
            "codec",
            "bitrate",
            "duration_s",
            "loudness_lufs",
        ):
            assert getattr(track, name) == getattr(before, name), name
        # Still one file.
        assert audio_files(settings) == ([] if is_filed else [f"{track.youtube_id}.original"])
        assert len(c.get(f"/api/tracks/{track.id}/stream").content) == track.file_size


def test_second_files_from_before_go(
    app: FastAPI, admin_client: TestClient, settings: Settings, filer: Filer, music: Path, scan: Scan
) -> None:
    c = admin_client
    for name in ("Own.m4a", "Own.flac", "Other.mp3"):
        upload(c, make_file(music.with_name(name), title=name, artist="Band"))
    c.post("/api/uploads/import", json={"private": False})
    run_worker(c)
    make_file(music / "Folder.m4a")
    use(c)
    scan()
    found = songs(c)
    folder = found["Folder"]
    assert folder["status"] == "ready"
    ids = {name: song["youtube_id"] for name, song in found.items()}
    aac, lossless = paths.audio_rel_path, paths.flac_rel_path
    with db_session(c) as db:
        for make, name in ((aac, "Own.m4a"), (lossless, "Own.flac"), (aac, "Folder")):
            original = originals.locate(db, settings, ids[name])
            assert original is not None
            target = paths.absolute(settings, make(ids[name]))
            assert not target.exists()
            target.parent.mkdir(parents=True, exist_ok=True)
            if make is aac:
                media.to_m4a(original.path, target)
            else:
                media.to_flac(original.path, target, copy=True)
    copies = app.state.copies
    # They were just used.
    copies.tidy()
    assert len(audio_files(settings)) == 7
    # Another song under the same id is kept.
    media.to_m4a(
        make_file(music.with_name("x.flac"), seconds=2),
        paths.absolute(settings, aac(ids["Folder"])),
    )
    for file in settings.audio_dir.rglob("*.*"):
        os.utime(file, (1000, 1000))
    assert remove_duplicates(settings, app.state.sessionmaker, lambda: False) > 0
    left = {f"{ids[name]}.original" for name in ("Own.m4a", "Own.flac", "Other.mp3")}
    assert set(audio_files(settings)) == left | {f"{ids['Other.mp3']}.m4a", f"{ids['Folder']}.m4a"}
    assert (music / "Folder.m4a").is_file()
    for song in found.values():
        assert c.get(f"/api/tracks/{song['id']}/stream").status_code == 200


def test_another_server_gets_the_song_without_the_tags(
    admin_client: TestClient, settings: Settings, filer: Filer, tmp_path: Path
) -> None:
    c = admin_client
    import_video(c, FakeDownloader())
    run_worker(c)
    before = paths.absolute(settings, paths.audio_rel_path(VIDEO_ID)).read_bytes()
    filer.file_all()
    with db_session(c) as db:
        found = dict(originals.elsewhere(db, settings))
        assert found == {paths.audio_rel_path(VIDEO_ID): len(before)}
        file = originals.file_of(db, settings, paths.audio_rel_path(VIDEO_ID))
        assert not isinstance(file, Path)
        file.write_to(tmp_path / "sent.m4a")
    assert (tmp_path / "sent.m4a").read_bytes() == before
