"""Songs as tagged files for other programs."""

import json
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from homejam import media, paths
from homejam.api import song_files
from homejam.config import Settings
from homejam.models import Track
from tests.helpers import create_track, db_session
from tests.media_helpers import make_image
from tests.test_uploads import make_file, run_worker, track_by_title, upload


def _look(content: bytes, file: Path) -> dict[str, Any]:
    file.write_bytes(content)
    command = ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(file)]
    return dict(json.loads(subprocess.run(command, check=True, capture_output=True, timeout=30).stdout))


def _check(content: bytes, file: Path, codec: str) -> None:
    found = _look(content, file)
    audio, picture = sorted(found["streams"], key=lambda stream: stream["codec_type"])
    assert (audio["codec_name"], picture["codec_name"]) == (codec, "mjpeg")
    tags = {name.lower(): value for name, value in found["format"]["tags"].items()}
    assert (tags["title"], tags["artist"]) == ("Söng; Two", "Singer")
    assert "comment" not in tags


def test_a_download_with_tags(admin_client: TestClient, settings: Settings, tmp_path: Path) -> None:
    c = admin_client
    with db_session(c) as db:
        track = create_track(db, settings, "abcdefghijk", "Söng; Two", "Singer")
        db.get_one(Track, track.id).cover_id = "abcdefghijk"
        db.commit()
        url = f"/api/tracks/{track.id}/file"
    answer = c.get(f"{url}.m4a")
    assert answer.headers["content-type"] == "audio/mp4"
    assert answer.headers["cache-control"] == "private, no-store"
    assert int(answer.headers["content-length"]) == len(answer.content)
    _check(answer.content, tmp_path / "song.m4a", "aac")
    own = paths.absolute(settings, paths.audio_rel_path("abcdefghijk"))
    assert media.audio_hash(tmp_path / "song.m4a") == media.audio_hash(own)
    # Apps go on with a download that was interrupted.
    part = c.get(f"{url}.m4a", headers={"Range": "bytes=100-199"})
    assert part.status_code == 206 and part.content == answer.content[100:200]

    answer = c.get(f"{url}.mp3")
    assert answer.headers["content-type"] == "audio/mpeg"
    _check(answer.content, tmp_path / "song.mp3", "mp3")
    assert c.get(f"{url}.flac").status_code == 404
    assert c.get(f"{url}.ogg").status_code == 422
    assert not list(paths.tmp_dir(settings).glob("file-*"))


def test_an_upload_only_gets_the_tags_of_the_library(
    admin_client: TestClient,
    client_factory: Callable[[str, str], TestClient],
    settings: Settings,
    tmp_path: Path,
) -> None:
    c, other = admin_client, client_factory("other", "user")
    cover = tmp_path / "cover.png"
    make_image(cover, 640, 640)
    file = make_file(tmp_path / "x.flac", cover=cover, title="Söng; Two", artist="Singer", comment="secret")
    upload(c, file)
    assert c.post("/api/uploads/import", json={"private": True}).is_success
    run_worker(c)
    url = f"/api/tracks/{track_by_title(c, 'Söng; Two').id}/file"
    for ending, codec in (("flac", "flac"), ("mp3", "mp3"), ("m4a", "aac")):
        answer = c.get(f"{url}.{ending}")
        assert b"secret" not in answer.content
        _check(answer.content, tmp_path / f"song.{ending}", codec)
        assert other.get(f"{url}.{ending}").status_code == 404
    assert media.audio_hash(tmp_path / "song.flac") == media.audio_hash(file)


def test_songs_that_cannot_be_sent(
    admin_client: TestClient, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    c = admin_client
    with db_session(c) as db:
        create_track(db, settings, "abcdefghijk")
        create_track(db, settings, "waiting-one", "Waiting", status="pending", with_file=False)
        ids = {track.youtube_id: track.id for track in db.scalars(select(Track))}
    assert c.get(f"/api/tracks/{ids['waiting-one']}/file.m4a").status_code == 409

    def broken(*args: object, **kwargs: object) -> None:
        raise media.MediaError("no")

    monkeypatch.setattr(media, "write_tagged", broken)
    url = f"/api/tracks/{ids['abcdefghijk']}/file.m4a"
    assert c.get(url).status_code == 422
    # The places are free again.
    monkeypatch.setattr(song_files, "_WAIT_S", 0.01)
    assert [c.get(url).status_code for _ in range(3)] == [422] * 3


def test_apps_can_ask_for_it(admin_client: TestClient) -> None:
    assert admin_client.get("/api/auth/me").json()["has_song_files"] is True
