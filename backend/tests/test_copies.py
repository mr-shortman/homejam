"""AAC copies of songs in music folders: made when somebody needs them, or all in advance."""

import json
import os
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from homejam import media, paths
from homejam.config import ConfigError, Settings, check_media_dir
from homejam.copies import COPY_KBPS, KEEP_S, Copies
from homejam.models import Track
from homejam.party import measured_ms
from tests.helpers import create_track, db_session
from tests.test_music_folders import Scan, music, scan, songs, state, use
from tests.test_uploads import make_file

__all__ = ["music", "scan"]
URL = "/api/admin/music-folders/copies"


@pytest.fixture
def copies(app: FastAPI) -> Copies:
    made: Copies = app.state.copies
    return made


def copy_of(settings: Settings, song: dict[str, Any]) -> Path:
    return paths.absolute(settings, paths.audio_rel_path(song["youtube_id"]))


def test_copy_is_made_when_somebody_needs_it(
    admin_client: TestClient, settings: Settings, music: Path, scan: Scan, monkeypatch: pytest.MonkeyPatch
) -> None:
    c = admin_client
    make_file(music / "One.flac", seconds=4)
    make_file(music / "Lossy.mp3", seconds=2)
    make_file(music / "Wave.wav", seconds=2)
    use(c)
    scan()
    found = songs(c)
    one = found["One"]
    assert (one["status"], one["duration_s"]) == ("ready", 4)
    assert (one["stream_codec"], one["stream_bitrate_kbps"]) == ("aac", COPY_KBPS)
    assert one["gain_db"] is not None
    assert not copy_of(settings, one).exists() and not copy_of(settings, found["Wave"]).exists()
    # Without a lossless stream every player needs it.
    assert copy_of(settings, found["Lossy"]).is_file()
    with db_session(c) as db:
        track = db.get(Track, one["id"])
        assert track is not None
        before = measured_ms(settings, track)

    made = []
    convert = media.to_m4a

    def slow(*args: Any, **options: Any) -> None:
        made.append(args)
        time.sleep(0.3)
        convert(*args, **options)

    monkeypatch.setattr(media, "to_m4a", slow)
    url = f"/api/tracks/{one['id']}/stream"
    with ThreadPoolExecutor(3) as pool:
        answers = list(pool.map(lambda _: c.get(url, headers={"Range": "bytes=0-99"}), range(3)))
    assert [answer.status_code for answer in answers] == [206] * 3 and len(made) == 1
    assert media.probe_audio(copy_of(settings, one)).codec == "aac"
    with db_session(c) as db:
        track = db.get(Track, one["id"])
        assert track is not None and before is not None
        assert abs((measured_ms(settings, track) or 0) - before) <= 1
    assert c.get(f"/api/tracks/{found['Wave']['id']}/stream").status_code == 200


def test_copies_that_nobody_uses_are_deleted(
    admin_client: TestClient, settings: Settings, copies: Copies, music: Path, scan: Scan
) -> None:
    c = admin_client
    for name in ("Old", "Older", "Gone", "New"):
        make_file(music / f"{name}.flac", seconds=2, title=name)
    use(c)
    scan()
    found = songs(c)
    files = {name: copy_of(settings, song) for name, song in found.items()}
    for song in found.values():
        assert c.get(f"/api/tracks/{song['id']}/stream").status_code == 200
    for name, hours in (("Old", 2), ("Older", 3), ("Gone", 4)):
        used = time.time() - hours * KEEP_S
        os.utime(files[name], (used, used))
    (music / "Gone.flac").unlink()

    # Its original is gone, so this is all that is left of the song.
    copies.trim(files["Old"].stat().st_size * 3.5)
    assert {name for name, file in files.items() if file.exists()} == {"Old", "Gone", "New"}
    # One that is played now stays, whatever the limit says.
    c.get(f"/api/tracks/{found['Old']['id']}/stream")
    copies.trim(0)
    assert {name for name, file in files.items() if file.exists()} == {"Old", "Gone", "New"}
    # What was deleted comes back.
    assert c.get(f"/api/tracks/{found['Older']['id']}/stream").status_code == 200

    # Without copy and original there is nothing to play.
    files["Gone"].unlink()
    answer = c.get(f"/api/tracks/{found['Gone']['id']}/stream")
    assert (answer.status_code, answer.json()["error"]["code"]) == (404, "track_not_found")


def test_all_copies_in_advance(
    admin_client: TestClient, settings: Settings, copies: Copies, music: Path, scan: Scan
) -> None:
    c = admin_client
    settings.music_copies_gb = 0
    make_file(music / "One.flac", seconds=2)
    use(c)
    scan()
    one = songs(c)["One"]
    assert c.get(URL).json() == {"ahead": False, "limit_bytes": 0, "all_bytes": 64000}
    copies.tidy()
    assert not copy_of(settings, one).exists()

    assert c.put(URL, json={"ahead": True}).json()["ahead"] is True
    copies.tidy()
    assert copy_of(settings, one).is_file()
    # The import makes those of new songs.
    make_file(music / "Two.flac", seconds=3)
    scan()
    two = songs(c)["Two"]
    assert copy_of(settings, two).is_file()

    c.put(URL, json={"ahead": False})
    for song in (one, two):
        os.utime(copy_of(settings, song), (1000, 1000))
    copies.tidy()
    assert not copy_of(settings, one).exists() and not copy_of(settings, two).exists()


def test_only_admins_choose(admin_client: TestClient, client_factory: Any) -> None:
    anna = client_factory("anna", "user")
    assert anna.get(URL).status_code == 403
    assert anna.put(URL, json={"ahead": True}).status_code == 403


def test_problems_of_a_copy(
    admin_client: TestClient,
    settings: Settings,
    copies: Copies,
    music: Path,
    scan: Scan,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    c = admin_client
    make_file(music / "One.flac", seconds=2)
    make_file(music / "Two.flac", seconds=3)
    use(c)
    scan()
    one, two = songs(c)["One"], songs(c)["Two"]
    url = f"/api/tracks/{one['id']}/stream"
    monkeypatch.setattr(paths, "has_space", lambda *_args, **_options: False)
    assert c.get(url).json()["error"]["code"] == "storage_full"
    monkeypatch.undo()

    def broken(*_args: Any, **_options: Any) -> None:
        raise media.MediaError("broken")

    monkeypatch.setattr(media, "to_m4a", broken)
    assert c.get(url).json()["error"]["code"] == "processing_failed"
    monkeypatch.undo()

    # Somebody deletes the song meanwhile: its file must not stay.
    convert = media.to_m4a
    started, deleted = threading.Event(), threading.Event()

    def interrupted(*args: Any, **options: Any) -> None:
        started.set()
        assert deleted.wait(10)
        convert(*args, **options)

    monkeypatch.setattr(media, "to_m4a", interrupted)
    with ThreadPoolExecutor(1) as pool:
        answer = pool.submit(c.get, url)
        assert started.wait(10)
        assert c.delete(f"/api/tracks/{one['id']}").status_code == 204
        deleted.set()
        assert answer.result().status_code == 404
    assert not copy_of(settings, one).exists()
    monkeypatch.undo()

    # Not every waiting player may keep a thread of the server.
    monkeypatch.setattr(copies, "_places", threading.BoundedSemaphore(1))
    with copies._place():
        assert c.get(f"/api/tracks/{two['id']}/stream").status_code == 503
    assert c.get(f"/api/tracks/{two['id']}/stream").status_code == 200


def test_speakers_get_their_copy_early(
    app: FastAPI, admin_client: TestClient, settings: Settings, music: Path, scan: Scan
) -> None:
    make_file(music / "One.flac", seconds=2)
    use(admin_client)
    scan()
    one = songs(admin_client)["One"]
    with db_session(admin_client) as db:
        app.state.player.prepare(db.get(Track, one["id"]))
        app.state.player.prepare(None)
    deadline = time.monotonic() + 10
    while not copy_of(settings, one).is_file() and time.monotonic() < deadline:
        time.sleep(0.02)
    assert copy_of(settings, one).is_file()


def test_cut_of_a_song_without_a_copy(
    admin_client: TestClient, settings: Settings, copies: Copies, music: Path, scan: Scan
) -> None:
    c = admin_client
    make_file(music / "One.flac", seconds=4)
    use(c)
    scan()
    one = songs(c)["One"]
    cut = c.put(f"/api/tracks/{one['id']}/cut", json={"start_ms": 1000, "end_ms": 3000}).json()
    assert cut["duration_s"] == 2 and copy_of(settings, cut).is_file()
    # The whole audio may go again, the cut stays, and both can be played.
    os.utime(copy_of(settings, one), (1000, 1000))
    os.utime(copy_of(settings, cut), (1000, 1000))
    copies.trim(0)
    assert copy_of(settings, cut).is_file() and not copy_of(settings, one).exists()
    url = f"/api/tracks/{one['id']}/stream"
    assert c.get(url, params={"v": cut["youtube_id"]}).status_code == 200
    assert not copy_of(settings, one).exists()
    assert c.get(url, params={"v": one["youtube_id"]}).status_code == 200
    copy_of(settings, one).unlink()
    assert c.put(f"/api/tracks/{one['id']}/cut", json={"start_ms": 0}).json()["duration_s"] == 4


def test_analyzers_get_a_copy_that_nobody_keeps(
    admin_client: TestClient, settings: Settings, music: Path, scan: Scan, tmp_path: Path
) -> None:
    c = admin_client
    make_file(music / "One.flac", seconds=3, comment="my-private-tag")
    use(c)
    scan()
    one = songs(c)["One"]
    token = c.post("/api/analyzers", json={"name": "PC"}).json()["token"]
    url = f"/api/analyzer/audio/{one['youtube_id']}"
    answer = c.get(url, headers={"Authorization": f"Bearer {token}"})
    assert answer.status_code == 200 and b"my-private-tag" not in answer.content
    packed = tmp_path / "song"
    packed.write_bytes(answer.content)
    assert channels_and_rate(packed) == (1, 24000)
    # The way `analyzer/` opens it.
    command = ["ffmpeg", "-v", "error", "-f", "mov", "-i", str(packed), "-ar", "8000", "-f", "f32le", "-"]
    done = subprocess.run(command, capture_output=True, check=True, timeout=60)
    assert abs(len(done.stdout) / 4 / 8000 - 3) < 0.1
    assert media.probe_audio(packed).codec == "aac"
    assert not copy_of(settings, one).exists()
    assert not list(paths.tmp_dir(settings).glob("analyzer-*"))
    (music / "One.flac").unlink()
    assert c.get(url, headers={"Authorization": f"Bearer {token}"}).status_code == 404


def channels_and_rate(file: Path) -> tuple[int, int]:
    shown = "stream=channels,sample_rate"
    command = ["ffprobe", "-v", "error", "-show_entries", shown, "-of", "json", str(file)]
    done = subprocess.run(command, capture_output=True, check=True, timeout=60)
    stream = json.loads(done.stdout)["streams"][0]
    return stream["channels"], int(stream["sample_rate"])


def test_analyzers_far_away_get_small_files(
    app: FastAPI,
    admin_client: TestClient,
    settings: Settings,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    c = admin_client
    with db_session(c) as db:
        audio_id = create_track(db, settings, "song0000001").youtube_id
    own = paths.absolute(settings, paths.audio_rel_path(audio_id))
    make_file(own, "-b:a", "192k", "-ac", "2", "-ar", "44100", seconds=4)
    token = c.post("/api/analyzers", json={"name": "PC"}).json()["token"]
    url = f"/api/analyzer/audio/{audio_id}"
    headers = {"Authorization": f"Bearer {token}"}
    received = tmp_path / "received"

    def get(address: str) -> tuple[int, int]:
        answer = TestClient(app, client=(address, 1)).get(url, headers=headers)
        assert (answer.status_code, answer.headers["content-type"]) == (200, "audio/mp4")
        assert len(answer.content) == int(answer.headers["content-length"])
        received.write_bytes(answer.content)
        assert abs(media.probe_audio(received).duration_s - 4) < 0.2
        return channels_and_rate(received)

    assert get("88.1.2.3") == (1, 24000)
    # In the network of the server the line does not matter, and the file is ready.
    assert get("192.168.1.5") == (2, 44100)
    # Rather the large file than none: without space for another one, and when ffmpeg cannot make it.
    with monkeypatch.context() as patch:
        patch.setattr(paths, "has_space", lambda *_args, **_kw: False)
        assert get("88.1.2.3") == (2, 44100)

    def broken(_src: Path, dest: Path) -> None:
        dest.write_bytes(b"half")
        raise media.MediaError("broken")

    monkeypatch.setattr(media, "to_small_mono", broken)
    assert get("88.1.2.3") == (2, 44100)
    assert not list(paths.tmp_dir(settings).glob("analyzer-*"))


def test_media_folder_without_any_audio(
    admin_client: TestClient, settings: Settings, music: Path, scan: Scan, tmp_path: Path
) -> None:
    """All songs are in a music folder and none has a copy: that is not a missing disk."""
    make_file(music / "One.flac", seconds=2)
    use(admin_client)
    scan()
    assert state(admin_client)["songs"] == 1
    settings.media_dir = settings.data_dir
    check_media_dir(settings, has_songs=True)
    settings.media_dir = tmp_path / "not-mounted"
    with pytest.raises(ConfigError, match="no audio"):
        check_media_dir(settings, has_songs=True)
