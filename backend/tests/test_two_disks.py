"""The database on one disk and the audio on another one, where no file can be renamed to the other."""

import errno
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from homejam import media, paths
from homejam.config import Settings
from homejam.models import LibraryFile, Track
from homejam.transfer_sender import make_snapshot
from tests.databases import new_database
from tests.fakes import FakeDownloader
from tests.helpers import create_track, db_session
from tests.media_helpers import make_image
from tests.test_transfer import FLAC, Pipe, Server, add, connect, finish, old  # noqa: F401
from tests.test_uploads import make_file, run_worker, upload
from tests.test_worker import VIDEO_ID, import_video


def separate(monkeypatch: pytest.MonkeyPatch, ssd: Path, hdd: Path) -> None:
    def crosses(source: Any, target: Any) -> bool:
        first, second = Path(source), Path(target)
        return first.is_relative_to(hdd) != second.is_relative_to(hdd) and (
            first.is_relative_to(ssd) or second.is_relative_to(ssd)
        )

    for name in ("replace", "rename", "link"):
        real = getattr(os, name)

        def guarded(source: Any, target: Any, *args: Any, real: Any = real, **more: Any) -> None:
            if crosses(source, target):
                raise OSError(errno.EXDEV, "Invalid cross-device link", str(source))
            real(source, target, *args, **more)

        monkeypatch.setattr(os, name, guarded)


@pytest.fixture
def settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Settings:
    ssd, hdd = tmp_path / "ssd", tmp_path / "hdd"
    separate(monkeypatch, ssd, hdd)
    return Settings(
        data_dir=ssd,
        database_url=new_database(),
        media_dir=hdd,
        public_url="http://testserver",
        session_secret="test-secret",
        run_background_tasks=False,
    )


def folders(folder: Path) -> set[str]:
    return {path.name for path in folder.iterdir() if path.is_dir() and any(path.iterdir())}


def test_songs_go_to_the_large_disk(admin_client: TestClient, settings: Settings, tmp_path: Path) -> None:
    import_video(admin_client, FakeDownloader())
    upload(admin_client, make_file(tmp_path / "a.flac", title="Own", artist="Band"))
    assert admin_client.post("/api/uploads/import", json={"private": False}).is_success
    run_worker(admin_client)
    admin_client.app.state.filer.file_all()  # type: ignore[attr-defined]
    assert settings.media_dir is not None
    assert folders(settings.media_dir) == {"audio", "music"}
    assert folders(settings.data_dir) == {"covers"}
    assert not (settings.media_dir / "audio" / "dQ" / f"{VIDEO_ID}.m4a").exists()
    assert (settings.media_dir / "music" / "Band" / "Own.flac").is_file()
    assert len(list((settings.media_dir / "music").rglob("*.m4a"))) == 1

    with db_session(admin_client) as db:
        assert set(db.scalars(select(Track.status))) == {"ready"}
        ids = list(db.scalars(select(Track.id)))
    for track_id in ids:
        assert admin_client.get(f"/api/tracks/{track_id}/stream").status_code == 200
    picture = make_image(tmp_path / "cover.png", 700, 700).read_bytes()
    answer = admin_client.post(f"/api/tracks/{ids[0]}/cover", files={"file": ("a.png", picture, "image/png")})
    assert answer.is_success, answer.text
    assert admin_client.get(f"/api/covers/{answer.json()['cover_id']}").status_code == 200
    assert list(paths.tmp_dir(settings).iterdir()) == []


def test_each_disk_keeps_its_reserve(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    free = {settings.data_dir: 100, settings.media_dir: 1000}
    monkeypatch.setattr(
        "homejam.paths.shutil.disk_usage", lambda folder: type("", (), {"free": free[folder] * 1024**2})
    )
    settings.min_free_space_mb = 50
    assert paths.free_space(settings) == 950 * 1024**2
    assert paths.has_space(settings, 900 * 1024**2, covers=50 * 1024**2)
    assert not paths.has_space(settings, 960 * 1024**2)
    assert not paths.has_space(settings, 900 * 1024**2, covers=60 * 1024**2)
    free[settings.data_dir] = 40
    assert not paths.has_space(settings)


def test_another_library_arrives_in_two_disks(
    old: Server,  # noqa: F811
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """What is on one disk there finds its place on two here, originals with their readable names."""
    ssd, hdd = tmp_path / "ssd", tmp_path / "hdd"
    separate(monkeypatch, ssd, hdd)
    add(old, "onlyold0000", "Only old", album="Album", artist="Band", source_audio=FLAC, uploaded=True)
    original = make_file(tmp_path / "a.flac")
    target = old.file(paths.original_rel_path("onlyold0000"))
    target.write_bytes(original.read_bytes())

    new = Server(ssd, "2222", media=hdd)
    with new.client:
        new.login("pablo")
        with new.db() as db:
            create_track(db, new.settings, "onlynew0000", "Only new")
        stranger = TestClient(new.app, base_url=new.url)
        old.sender.connect = lambda url, token: Pipe(stranger, token)
        connect(old, new)
        # SQLite may not work where the audio is.
        assert (ssd / "transfer-library" / "incoming" / "library.db").is_file()
        assert "transfer-library" not in folders(hdd) and not (ssd / "transfer").exists()
        finish(old, new)
        new.app.state.filer.file_all()
        assert folders(hdd) == {"audio", "music"}
        assert folders(ssd) == {"backups", "covers"}
        named = hdd / "music" / "Band" / "Album" / "Only old.flac"
        assert media.audio_hash(named) == media.audio_hash(original)
        with new.db() as db:
            assert db.scalars(select(LibraryFile.path)).all() == ["Band/Album/Only old.flac"]
            track = db.scalar(select(Track).where(Track.youtube_id == "onlyold0000"))
            assert track is not None
            cover, track_id = track.cover_id, track.id
        assert new.client.get(f"/api/tracks/{track_id}/stream").status_code == 200
        assert new.client.get(f"/api/covers/{cover}").status_code == 200
        # The new server can send its library on just as well.
        make_snapshot(new.app.state.engine, new.settings, 1, tmp_path / "snapshot.db")
        with closing(sqlite3.connect(tmp_path / "snapshot.db")) as copy:
            sent = {path for (path,) in copy.execute("SELECT path FROM transfer_files")}
        assert {
            "audio/on/onlyold0000.m4a",
            "audio/on/onlyold0000.original",
            "covers/onlyold0000_600.jpg",
        } <= sent
