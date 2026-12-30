"""Backups to nodes with the real restic, a real server and the real node program, and bringing them back."""

import asyncio
import json
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import httpx2 as httpx
import pytest
import uvicorn
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import inspect, text

from homejam import node_backup
from homejam.config import ConfigError, Settings
from homejam.db import begin_write, make_engine
from homejam.library_file import write_file
from homejam.main import create_app
from homejam.models import BackupRun, FolderFile, MusicFolder, Node, utcnow
from homejam.node_backup import (
    BackupManager,
    Current,
    clean_key,
    confirm_key,
    key_path,
    last_due,
    make_key,
    read_key,
    restic_environment,
    write_key,
)
from homejam.nodes import Report, Storage
from homejam.restore import Restore, RestoreError
from tests.databases import new_database
from tests.helpers import db_session

NODE = Path(__file__).parents[2] / "node"
needs_restic = pytest.mark.skipif(shutil.which("restic") is None, reason="restic is not installed")


# --- the key --------------------------------------------------------------------------------------------


def test_the_key(settings: Settings) -> None:
    settings.data_dir.mkdir(parents=True)
    key = make_key()
    assert len(key) == 39 and key != make_key()
    write_key(settings, key)
    assert read_key(settings) == key
    assert key_path(settings).stat().st_mode & 0o777 == 0o600
    assert clean_key(key.lower().replace("-", " ")) == key
    assert clean_key(key.replace("-", "")) == key
    assert clean_key(" my own password \n") == "my own password"


def test_backups_begin_only_after_the_key_is_saved(admin_client: TestClient, app: FastAPI) -> None:
    node_id = admin_client.post("/api/nodes", json={"name": "a"}).json()["id"]
    refused = admin_client.post(f"/api/nodes/{node_id}/backup/start")
    assert (refused.status_code, refused.json()["error"]["code"]) == (409, "backup_key_not_saved")
    assert admin_client.get("/api/nodes").json()["key"] == "new"
    key = admin_client.get("/api/node-backups/key").json()["key"]
    assert admin_client.get("/api/node-backups/key").json()["key"] == key
    assert admin_client.post("/api/node-backups/key/saved", json={"key": "x"}).status_code == 409
    assert admin_client.post("/api/node-backups/key/saved", json={"key": key}).json()["key"] == "saved"
    assert admin_client.post(f"/api/nodes/{node_id}/backup/start").status_code == 200


def test_a_lost_key_is_never_replaced_in_silence(admin_client: TestClient, settings: Settings) -> None:
    key = admin_client.get("/api/node-backups/key").json()["key"]
    admin_client.post("/api/node-backups/key/saved", json={"key": key})
    node_id = admin_client.post("/api/nodes", json={"name": "a"}).json()["id"]
    for damage in (lambda: key_path(settings).unlink(), lambda: write_key(settings, make_key())):
        damage()
        assert admin_client.get("/api/nodes").json()["key"] == "missing"
        shown = admin_client.get("/api/node-backups/key")
        assert (shown.status_code, shown.json()["error"]["code"]) == (409, "backup_key_missing")
        assert admin_client.post(f"/api/nodes/{node_id}/backup/start").status_code == 409
        wrong = admin_client.post("/api/node-backups/key/restore", json={"key": make_key()})
        assert (wrong.status_code, wrong.json()["error"]["code"]) == (422, "wrong_backup_key")
        typed = key.lower().replace("-", " ")
        answer = admin_client.post("/api/node-backups/key/restore", json={"key": typed})
        assert answer.json()["key"] == "saved" and read_key(settings) == key
    # Giving up is only possible when it is lost.
    assert admin_client.post("/api/node-backups/key/forget").json()["key"] == "saved"
    key_path(settings).unlink()
    assert admin_client.post("/api/node-backups/key/forget").json()["key"] == "new"
    assert admin_client.get("/api/node-backups/key").json()["key"] != key


# --- when -----------------------------------------------------------------------------------------------


NOW = datetime(2026, 12, 28, 12, 0)


@pytest.fixture
def manager(admin_client: TestClient, app: FastAPI, settings: Settings) -> BackupManager:
    backups: BackupManager = app.state.node_backups
    backups.restic = (sys.executable,)
    backups.now = lambda: NOW
    key = make_key()
    write_key(settings, key)
    with db_session(admin_client) as db:
        confirm_key(db, key)
        db.add(Node(name="a", token_hash="a", created_at=NOW))
        db.commit()
    app.state.nodes.online = lambda _node_id: True
    storage = Storage(total_bytes=1, free_bytes=1, used_bytes=0)
    app.state.nodes.report_of = lambda _node_id: Report(version="1", storage=storage)
    return backups


def add_run(client: TestClient, status: str, started: datetime, error: str | None = None) -> None:
    with db_session(client) as db:
        db.add(BackupRun(node_id=1, status=status, started_at=started, error_code=error))
        db.commit()


@pytest.mark.parametrize(
    "status,error,started,due",
    [
        ("done", None, NOW - timedelta(hours=1), False),
        # 02:00 UTC was in between.
        ("done", None, NOW - timedelta(hours=11), True),
        ("interrupted", None, NOW - timedelta(minutes=1), True),
        ("cancelled", None, NOW - timedelta(hours=1), False),
        ("failed", "node_failed", NOW - timedelta(minutes=50), False),
        ("failed", "node_failed", NOW - timedelta(minutes=70), True),
        # An hour does not bring a disk back.
        ("failed", "backup_gone", NOW - timedelta(minutes=70), False),
        ("failed", "backup_gone", NOW - timedelta(hours=11), True),
        # The clock was set back by some minutes, or it was wrong by years.
        ("done", None, NOW + timedelta(minutes=10), False),
        ("done", None, NOW + timedelta(days=5000), True),
    ],
)
def test_when_a_backup_is_due(
    admin_client: TestClient,
    manager: BackupManager,
    status: str,
    error: str | None,
    started: datetime,
    due: bool,
) -> None:
    add_run(admin_client, status, started, error)
    assert (manager._claim() is not None) is due


def test_the_first_backup_begins_at_once(manager: BackupManager) -> None:
    assert manager._claim() is not None


def test_failures_rest_whatever_the_clock_says(manager: BackupManager) -> None:
    assert manager._claim() is not None
    # Nobody asked for the next one, so it waits. "Interrupted" alone would begin at once, again and again.
    manager._ended_at[1] = time.monotonic()
    assert manager._claim() is None
    manager._ended_at[1] = time.monotonic() - 61
    assert manager._claim() is not None


def test_a_pause_holds_backups_back(admin_client: TestClient, manager: BackupManager) -> None:
    assert admin_client.post("/api/nodes/1/backup/pause").json()["nodes"][0]["paused_at"] is not None
    assert manager._claim() is None
    shown = admin_client.post("/api/nodes/1/backup/start").json()["nodes"][0]
    assert (shown["paused_at"], shown["queued"]) == (None, True)
    assert manager._claim() is not None
    assert admin_client.get("/api/nodes").json()["nodes"][0]["queued"] is False
    assert admin_client.post("/api/nodes/1/backup/explode").status_code == 422


def test_what_was_asked_for_survives_a_restart(admin_client: TestClient, manager: BackupManager) -> None:
    add_run(admin_client, "done", NOW)
    assert manager._claim() is None
    admin_client.post("/api/nodes/1/backup/start")
    again = BackupManager(manager._settings, manager._engine, manager._sessions, manager._hub)
    again.restic, again.now = manager.restic, manager.now
    assert again._claim() is not None


def test_a_cancelled_backup_waits_for_the_next_night(
    admin_client: TestClient, manager: BackupManager
) -> None:
    # It waited, and nothing was ever backed up: without the wish of the admin it would begin at once.
    admin_client.post("/api/nodes/1/backup/start")
    assert admin_client.post("/api/nodes/1/backup/cancel").json()["nodes"][0]["queued"] is False
    assert manager._claim() is None
    # Begun before two and cancelled after it: this night is over.
    add_run(admin_client, "cancelled", NOW.replace(hour=1, minute=58))
    assert manager._claim() is None
    manager.now = lambda: NOW + timedelta(hours=13)
    assert manager._claim() is None
    manager.now = lambda: NOW + timedelta(hours=14)
    assert manager._claim() is not None


def test_an_answered_pause_is_a_pause(admin_client: TestClient, manager: BackupManager) -> None:
    """Whatever happens at the same moment: before the choice, after it, and in a server that then ends."""
    claimed = manager._claim()
    assert claimed is not None
    admin_client.post("/api/nodes/1/backup/pause")
    assert manager._write_phase(claimed.run_id, "snapshot") == "paused"
    # The server ends here. The next one does not go on.
    assert manager._claim() is None
    with db_session(admin_client) as db:
        run = db.get(BackupRun, claimed.run_id)
        assert run is not None and (run.status, run.steps) == ("paused", [])
    # "Go on" while the last one is still being stopped is not lost either.
    admin_client.post("/api/nodes/1/backup/start")
    claimed = manager._claim()
    assert claimed is not None
    admin_client.post("/api/nodes/1/backup/pause")
    shown = admin_client.post("/api/nodes/1/backup/start").json()["nodes"][0]
    assert shown["queued"] is True and shown["paused_at"] is None
    assert manager._write_phase(claimed.run_id, "snapshot") == "paused"
    assert manager._claim() is not None


def test_progress_never_makes_nonsense() -> None:
    current = Current(1, 1, NOW)
    current.progress({"bytes_done": 208, "total_bytes": 180, "seconds_remaining": 1415690675285})
    assert (current.bytes_done, current.bytes_total, current.seconds_left) == (208, 208, None)
    current.progress({"bytes_done": 10, "total_bytes": 180, "seconds_remaining": 60})
    assert (current.bytes_done, current.bytes_total, current.seconds_left) == (10, 180, 60)


def test_the_hour_of_the_backup(admin_client: TestClient) -> None:
    answer = admin_client.patch("/api/node-backups", json={"hour": 23}).json()
    assert answer["hour"] == 23 and answer["next_at"][11:16] == "23:00"
    assert admin_client.patch("/api/node-backups", json={"hour": 24}).status_code == 422
    with db_session(admin_client) as db:
        assert last_due(db, datetime(2026, 12, 28, 22, 59)) == datetime(2026, 12, 27, 23)
        assert last_due(db, datetime(2026, 12, 28, 23, 0)) == datetime(2026, 12, 28, 23)


def test_what_is_backed_up(tmp_path: Path) -> None:
    data, media, folder = tmp_path / "data", tmp_path / "media", tmp_path / "collection"
    settings = Settings(
        data_dir=data,
        database_url=new_database(),
        media_dir=media,
        music_folders=f"{folder};{tmp_path / 'other'}",
        public_url="http://testserver",
        run_background_tasks=False,
    )
    app = create_app(settings)
    for path in (media / "audio", media / "music", media / "tmp", folder, tmp_path / "other"):
        path.mkdir(parents=True, exist_ok=True)
    with TestClient(app) as client:
        backups: BackupManager = app.state.node_backups
        with db_session(client) as db:
            db.add(MusicFolder(name=str(folder), created_at=utcnow()))
            db.add(MusicFolder(name=str(tmp_path / "other"), created_at=utcnow()))
            db.commit()
        # `uploads` was made at the start; the rest of the media folder belongs to somebody else.
        parts = [data, media / "audio", media / "music", media / "uploads"]
        assert backups.sources() == (parts, [])
        with db_session(client) as db:
            row = db.get(MusicFolder, 1)
            assert row is not None
            row.backup = True
            db.commit()
        assert backups.sources() == ([*parts, folder], [])
        # An empty folder is all right until there were songs in it: then its disk is not mounted.
        with db_session(client) as db:
            db.add(FolderFile(folder_id=1, path="a.flac", signature="1"))
            db.commit()
        (folder / ".hidden").touch()
        # Or it belongs into a folder further down.
        (folder / "disk" / "@eaDir").mkdir(parents=True)
        (folder / "disk" / "cover.jpg").touch()
        assert backups.sources() == (parts, [str(folder)])
        (folder / "disk" / "b.FLAC").touch()
        assert backups.sources() == ([*parts, folder], [])
        shutil.rmtree(folder)
        assert backups.sources() == (parts, [str(folder)])
        excluded = backups.excludes()
        assert f"{data}/homejam.db*" in excluded and f"{data}/audio" in excluded
        assert f"{data}/transfer-library" in excluded and f"{data}/postgres" in excluded
        library = tmp_path / "library"
        library.mkdir()
        settings.library_folder = library
        assert backups.sources() == ([*parts, library], [str(folder)])
        old = library / "before-2026-12-30-102030"
        assert any(old.match(pattern) for pattern in backups.excludes())
        assert not any((library / "before-sunrise").match(pattern) for pattern in backups.excludes())


# --- everything together --------------------------------------------------------------------------------


class Installation:
    """A server with its background tasks and the node as a program of its own."""

    def __init__(self, folder: Path, data: str = "data") -> None:
        self.folder = folder
        self.disk = folder / "disk"
        self.disk.mkdir(parents=True)
        with socket.socket() as free:
            free.bind(("127.0.0.1", 0))
            self.port = free.getsockname()[1]
        self.url = f"http://localhost:{self.port}"
        self.settings = Settings(
            data_dir=folder / data,
            database_url=new_database(),
            public_url=self.url,
            session_secret="s" * 40,
            sound_search=False,
            download_pause_s=0,
        )
        self.process: subprocess.Popen[bytes] | None = None
        self.server: uvicorn.Server | None = None
        self.token = ""

    def start(self) -> None:
        self.app = create_app(self.settings)
        self.server = uvicorn.Server(
            uvicorn.Config(self.app, port=self.port, log_config=None, ws="none", timeout_graceful_shutdown=1)
        )
        self.thread = threading.Thread(target=self.server.run, daemon=True)
        self.thread.start()
        self.http = httpx.Client(base_url=self.url, headers={"Origin": self.url}, timeout=30)
        self.wait(lambda: self.server is not None and self.server.started)
        if not self.token:
            account = {"username": "admin", "password": "adminpass1", "code": self.app.state.setup_code.value}
            assert self.http.post("/api/auth/setup", json=account).status_code == 201
            self.token = self.http.post("/api/nodes", json={"name": "Attic"}).json()["token"]
            key = self.http.get("/api/node-backups/key").json()
            assert self.http.post("/api/node-backups/key/saved", json=key).status_code == 200
        else:
            login = {"username": "admin", "password": "adminpass1"}
            assert self.http.post("/api/auth/login", json=login).status_code == 200

    def stop(self) -> None:
        assert self.server is not None
        self.server.should_exit = True
        self.thread.join(20)
        assert not self.thread.is_alive()
        self.http.close()

    def start_node(self, **environment: str) -> None:
        self.process = subprocess.Popen(
            [NODE / ".venv" / "bin" / "python", "-m", "homejam_node"],
            env={
                "PATH": os.defpath,
                "SERVER_URL": self.url,
                "NODE_TOKEN": self.token,
                "BACKUP_FOLDER": str(self.disk),
                **environment,
            },
        )

    def stop_node(self) -> None:
        if self.process is not None:
            self.process.terminate()
            assert self.process.wait(10) == 0
            self.process = None

    def node(self) -> dict[str, Any]:
        node: dict[str, Any] = self.http.get("/api/nodes").json()["nodes"][0]
        return node

    def runs(self) -> list[dict[str, Any]]:
        runs: list[dict[str, Any]] = self.http.get("/api/nodes/1/runs").json()
        return runs

    def do(self, action: str) -> None:
        assert self.http.post(f"/api/nodes/1/backup/{action}").status_code == 200

    def wait(self, condition: Callable[[], Any], seconds: float = 40) -> None:
        end = time.monotonic() + seconds
        while not condition():
            assert time.monotonic() < end, "It took too long"
            time.sleep(0.05)

    def finish(self, runs: int) -> dict[str, Any]:
        """Until so many backups have ended."""
        self.wait(lambda: len(self.runs()) >= runs and self.runs()[0]["status"] != "running")
        return self.runs()[0]

    @property
    def key(self) -> str:
        key = read_key(self.settings)
        assert key is not None
        return key

    def restic(self, *arguments: str) -> str:
        environment = {
            **os.environ,
            "RESTIC_PASSWORD": self.key,
            "RESTIC_REPOSITORY": str(self.disk),
        }
        result = subprocess.run(
            ["restic", "--no-cache", *arguments], env=environment, capture_output=True, text=True, check=True
        )
        return result.stdout


@pytest.fixture(scope="session")
def node_program() -> None:
    """The node has dependencies of its own."""
    subprocess.run(["uv", "sync", "--frozen", "--quiet", "--project", str(NODE)], check=True)


@pytest.fixture
def installation(node_program: None, tmp_path: Path) -> Iterator[Installation]:
    installation = Installation(tmp_path / "old")
    audio = installation.settings.audio_dir / "aa"
    audio.mkdir(parents=True)
    for number in range(3):
        (audio / f"aa{number}.m4a").write_bytes(os.urandom(3_000_000))
    installation.start()
    yield installation
    installation.stop_node()
    if installation.server is not None and installation.thread.is_alive():
        installation.stop()


def contents(folder: Path) -> dict[str, bytes]:
    return {str(file.relative_to(folder)): file.read_bytes() for file in folder.rglob("*") if file.is_file()}


@needs_restic
def test_a_backup_and_the_way_back(installation: Installation, tmp_path: Path) -> None:
    installation.start_node()
    run = installation.finish(1)
    assert run["status"] == "done", run
    assert [step["phase"] for step in run["steps"]] == ["snapshot", "connect", "upload", "expire", "check"]
    assert run["added_bytes"] > 9_000_000 and run["files"] >= 5
    node = installation.node()
    assert node["last_check_ok"] is True and node["problems"] == [] and node["current"] is None
    # The node knows nothing: no name and no sound of the music.
    sound = (installation.settings.audio_dir / "aa" / "aa0.m4a").read_bytes()[:64]
    for name, content in contents(installation.disk).items():
        assert ".m4a" not in name and sound not in content and b"aa0.m4a" not in content

    # Only what is new goes over the line.
    (installation.settings.audio_dir / "aa" / "aa9.m4a").write_bytes(os.urandom(1_000_000))
    installation.do("start")
    run = installation.finish(2)
    assert run["status"] == "done" and 1_000_000 < run["added_bytes"] < 2_000_000
    assert "repair" not in [step["phase"] for step in run["steps"]]
    assert (
        installation.restic("check") and len(json.loads(installation.restic("snapshots", "--json"))) == 1 + 1
    )

    # On a new computer, with the audio on a disk of its own, and something that was there already.
    new = local_settings(tmp_path, "new", media_dir=tmp_path / "media")
    (tmp_path / "new").mkdir()
    (tmp_path / "new" / "homejam.db").write_text("a library that waits")
    (tmp_path / "media" / "audio").mkdir(parents=True)
    (tmp_path / "media" / "audio" / "old.m4a").write_text("old")
    restore = Restore(new)
    with pytest.raises(RestoreError, match="key does not fit"):
        restore.fetch(str(installation.disk), "wrong")
    with pytest.raises(RestoreError, match="Nothing was fetched"):
        restore.apply(NOW)
    assert restore.fetch(str(installation.disk), installation.key.lower()) == []
    before = restore.apply(NOW)
    assert before == tmp_path / "new" / "before-2026-12-28-120000"
    assert (before / "homejam.db").read_text() == "a library that waits"
    with closing(sqlite3.connect(before / "library.db")) as db:
        assert db.execute("SELECT count(*) FROM users").fetchone() == (0,)
    assert (tmp_path / "media" / before.name / "audio" / "old.m4a").read_text() == "old"
    assert contents(new.audio_dir) == contents(installation.settings.audio_dir)
    assert not (tmp_path / "new" / "audio").exists() and not restore.folder.exists()
    with closing(sqlite3.connect(new.library_file)) as db:
        assert db.execute("SELECT username FROM users").fetchall() == [("admin",)]
    with TestClient(create_app(new.model_copy(update={"run_background_tasks": False}))) as client:
        assert client.get("/api/auth/status").json() == {"setup_required": False}
    assert not new.library_file.exists() and len(list((tmp_path / "new").glob("before-*.db"))) == 1


@needs_restic
def test_pause_restart_and_go_on(installation: Installation) -> None:
    for number in range(12):
        path = installation.settings.audio_dir / "aa" / f"bb{number}.m4a"
        path.write_bytes(os.urandom(4_000_000))
    installation.http.patch("/api/nodes/1", json={"limit_mbit": 80})
    installation.start_node()

    def uploading() -> bool:
        """At least one pack with music, and the backup still runs."""
        packs = (installation.disk / "data").rglob("?" * 64)
        return any(pack.stat().st_size > 4_000_000 for pack in packs)

    installation.wait(uploading)
    installation.do("pause")
    run = installation.finish(1)
    assert run["status"] == "paused"
    # restic took its lock back.
    assert list((installation.disk / "locks").iterdir()) == []
    there = sum(file.stat().st_size for file in (installation.disk / "data").rglob("*") if file.is_file())
    time.sleep(1)
    assert installation.node()["current"] is None and len(installation.runs()) == 1

    # The pause survives a restart, and then it goes on with what is there.
    installation.stop()
    installation.start()
    installation.wait(lambda: installation.node()["online"])
    assert installation.node()["paused_at"] is not None and installation.node()["current"] is None
    installation.http.patch("/api/nodes/1", json={"limit_mbit": None})
    installation.do("start")
    run = installation.finish(2)
    assert run["status"] == "done", run
    assert [step["phase"] for step in run["steps"]][:3] == ["snapshot", "connect", "repair"]
    assert there > 0 and run["added_bytes"] < 57_000_000 - there * 0.9
    installation.restic("check", "--read-data")


@needs_restic
def test_a_restart_in_the_middle_goes_on_by_itself(installation: Installation) -> None:
    installation.http.patch("/api/nodes/1", json={"limit_mbit": 8})
    installation.start_node()
    installation.wait(lambda: (installation.node()["current"] or {}).get("phase") == "upload")
    installation.stop()
    installation.start()
    installation.http.patch("/api/nodes/1", json={"limit_mbit": None})
    installation.wait(lambda: len(installation.runs()) >= 2)
    assert installation.runs()[1]["status"] == "interrupted"
    assert installation.finish(2)["status"] == "done"


@needs_restic
def test_a_full_node_says_so(installation: Installation) -> None:
    # The limit is 1 GB, and more is there already.
    with (installation.disk / "other").open("wb") as file:
        file.truncate(1024**3)
    installation.start_node(BACKUP_MAX_GB="1")
    run = installation.finish(1)
    assert (run["status"], run["error_code"]) == ("failed", "storage_full")
    assert set(installation.node()["problems"]) == {"backup_failed", "storage_full"}


@needs_restic
def test_a_full_node_does_not_stop_the_next_backup(
    installation: Installation, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_latest = node_backup.write_latest

    def slowly(*arguments: Any) -> None:
        # As on a Raspberry Pi. Meanwhile the backup is watched every second.
        time.sleep(2.5)
        write_latest(*arguments)

    monkeypatch.setattr(node_backup, "write_latest", slowly)
    installation.app.state.nodes.refusals[1] = 507
    installation.start_node()
    run = installation.finish(1)
    assert run["status"] == "done", run


@needs_restic
def test_a_music_folder_that_is_not_mounted(installation: Installation, tmp_path: Path) -> None:
    folders = [tmp_path / "collection", tmp_path / "vinyl"]
    for folder in folders:
        folder.mkdir()
        (folder / "a.flac").write_text(folder.name)
    installation.settings.music_folders = ";".join(map(str, folders))
    with installation.app.state.sessionmaker() as db:
        for number, folder in enumerate(folders, start=1):
            db.add(MusicFolder(name=str(folder), created_at=utcnow(), backup=True))
            db.flush()
            db.add(FolderFile(folder_id=number, path="a.flac", signature="1"))
        db.commit()
    installation.start_node()
    run = installation.finish(1)
    assert (run["status"], run["unreadable"]) == ("done", False), run
    folders[0].rename(tmp_path / "unmounted")
    folders[0].mkdir()
    (folders[1] / "a.flac").write_text("new vinyl")
    installation.do("start")
    run = installation.finish(2)
    assert (run["status"], run["unreadable"]) == ("done", True) and str(folders[0]) in run["error_text"]
    assert "expire" not in [step["phase"] for step in run["steps"]]
    assert installation.node()["problems"] == ["files_missing"]
    # The folder comes from the night before, and the other one is not there twice.
    restore = Restore(local_settings(tmp_path, "new"))
    assert restore.fetch(str(installation.disk), installation.key) == ["vinyl", "collection"]
    assert contents(restore.folder / "folders") == {
        "1-vinyl/a.flac": b"new vinyl",
        "2-collection/a.flac": b"collection",
    }


@needs_restic
def test_a_line_that_breaks_after_an_incomplete_backup(installation: Installation, tmp_path: Path) -> None:
    folder = tmp_path / "collection"
    folder.mkdir()
    installation.settings.music_folders = str(folder)
    with installation.app.state.sessionmaker() as db:
        db.add(MusicFolder(name=str(folder), created_at=utcnow(), backup=True))
        db.flush()
        db.add(FolderFile(folder_id=1, path="a.flac", signature="1"))
        db.commit()
    backups: BackupManager = installation.app.state.node_backups
    real = backups._restic

    async def breaking(node_id: int, *arguments: str, **options: Any) -> tuple[int, str]:
        if arguments[0] == "tag":
            return 1, "The line is broken"
        return await real(node_id, *arguments, **options)

    backups._restic = breaking  # type: ignore[method-assign]
    installation.start_node()
    run = installation.finish(1)
    assert (run["status"], run["unreadable"]) == ("done", True), run
    snapshots = json.loads(installation.restic("snapshots", "--json"))
    assert [snapshot["tags"] for snapshot in snapshots] == [["homejam", "incomplete"]]


class Repository:
    """Backups of the old server, made with restic itself."""

    def __init__(self, tmp_path: Path) -> None:
        self.folder = tmp_path / "repository"
        self.data, self.music = tmp_path / "old", [tmp_path / "vinyl", tmp_path / "tapes"]
        (self.data / "backups").mkdir(parents=True)
        self.places = {"data_dir": str(self.data), "media_dir": str(self.data), "library_dir": "/none"}
        self.write_settings()
        self.restic("init")
        self.new = Restore(local_settings(tmp_path, "new"))

    def write_settings(self) -> None:
        (self.data / "backups" / "settings.json").write_text(json.dumps(self.places))

    def restic(self, *arguments: str) -> None:
        environment = {**os.environ, "RESTIC_PASSWORD": "key", "RESTIC_REPOSITORY": str(self.folder)}
        subprocess.run(["restic", "--no-cache", *arguments], env=environment, capture_output=True, check=True)

    def backup(self, files: dict[Path, bytes], *, complete: bool = False) -> None:
        """One night with these files and no others."""
        for folder in self.music:
            shutil.rmtree(folder, ignore_errors=True)
        for path, content in files.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        sources = [str(folder) for folder in (self.data, *self.music) if folder.exists()]
        tags = ["--tag", "homejam"] + ([] if complete else ["--tag", "incomplete"])
        self.restic("backup", "--host", "homejam", *tags, *sources)

    def fetch(self) -> tuple[list[str], dict[str, bytes]]:
        names = self.new.fetch(str(self.folder), "key")
        folders = self.new.folder / "folders"
        return names, contents(folders) if folders.exists() else {}


@needs_restic
def test_every_backup_is_incomplete(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    old = Repository(tmp_path)
    vinyl, tapes = old.music
    old.backup({tapes / "a.flac": b"old", tapes / "b.flac": b"b"})
    old.backup({vinyl / "a.flac": b"vinyl"})
    # The settings of one night could not be read.
    (old.data / "backups" / "settings.json").unlink()
    old.backup({tapes / "c.flac": b"c"})
    old.write_settings()
    old.backup({tapes / "a.flac": b"new"})
    names, files = old.fetch()
    assert names == ["tapes", "vinyl"]
    assert files == {
        "1-tapes/a.flac": b"new",
        "1-tapes/b.flac": b"b",
        "1-tapes/c.flac": b"c",
        "2-vinyl/a.flac": b"vinyl",
    }
    assert "files were missing in every backup" in capsys.readouterr().err
    # Nothing is left of the work.
    assert contents(tmp_path / "new" / "tmp") == {}


@needs_restic
def test_only_what_is_needed_comes_from_older_backups(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    old = Repository(tmp_path)
    vinyl, tapes = old.music
    old.backup({vinyl / "older.flac": b"x"}, complete=True)
    old.backup({vinyl / "a.flac": b"old"}, complete=True)
    old.backup({tapes / "b.flac": b"b"})
    old.backup({tapes / "b.flac": b"b"})
    plan = old.new._plan(old.new._environment(str(old.folder), "key"))
    assert (len(plan.steps), plan.complete, plan.folders) == (2, True, [tapes, vinyl])
    assert old.fetch() == (["tapes", "vinyl"], {"1-tapes/b.flac": b"b", "2-vinyl/a.flac": b"old"})
    assert "missing" not in capsys.readouterr().err


@needs_restic
def test_the_space_for_all_backups_that_are_needed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    old = Repository(tmp_path)
    vinyl, tapes = old.music
    old.backup({vinyl / "a.flac": os.urandom(3_000_000), tapes / "b.flac": b"b"}, complete=True)
    old.backup({tapes / "b.flac": os.urandom(1_000_000)})
    usage = shutil.disk_usage(tmp_path)
    monkeypatch.setattr(shutil, "disk_usage", lambda _path: usage._replace(free=2_000_000))
    with pytest.raises(RestoreError, match="has 4 MB, only 2 MB are free"):
        old.fetch()
    assert contents(old.new.folder) == {}
    monkeypatch.setattr(shutil, "disk_usage", lambda _path: usage._replace(free=4_100_000))
    old.fetch()


@needs_restic
def test_a_disk_that_is_gone_is_no_new_beginning(installation: Installation) -> None:
    installation.start_node()
    assert installation.finish(1)["status"] == "done"
    installation.stop_node()
    installation.disk.rename(installation.folder / "unmounted")
    installation.disk.mkdir()
    installation.start_node()
    installation.wait(lambda: installation.node()["online"])
    installation.do("start")
    run = installation.finish(2)
    assert (run["status"], run["error_code"]) == ("failed", "backup_gone")
    assert not (installation.disk / "config").exists()


@needs_restic
def test_damage_is_found(installation: Installation) -> None:
    installation.start_node()
    assert installation.finish(1)["status"] == "done"
    pack = max((installation.disk / "data").rglob("?" * 64), key=lambda path: path.stat().st_size)
    content = bytearray(pack.read_bytes())
    content[len(content) // 3] ^= 1
    pack.chmod(0o600)
    pack.write_bytes(content)
    with installation.app.state.sessionmaker() as db:
        node = db.get(Node, 1)
        node.last_check_at = utcnow() - timedelta(days=8)
        db.commit()
    installation.do("start")
    run = installation.finish(2)
    assert (run["status"], run["error_code"]) == ("failed", "damaged")
    assert "damaged" in installation.node()["problems"]
    assert installation.http.get("/api/nodes").json()["copies"] == 0


@needs_restic
def test_the_backup_of_another_server_is_not_touched(installation: Installation, tmp_path: Path) -> None:
    environment = {**os.environ, "RESTIC_PASSWORD": "another", "RESTIC_REPOSITORY": str(installation.disk)}
    subprocess.run(["restic", "init", "--no-cache"], env=environment, check=True, capture_output=True)
    before = contents(installation.disk)
    installation.start_node()
    run = installation.finish(1)
    assert (run["status"], run["error_code"]) == ("failed", "other_key")
    after = contents(installation.disk)
    assert {name: after[name] for name in before} == before


@needs_restic
def test_files_that_cannot_be_read(installation: Installation, tmp_path: Path) -> None:
    installation.start_node()
    assert installation.finish(1)["status"] == "done"
    precious = installation.settings.audio_dir / "aa" / "aa1.m4a"
    content = precious.read_bytes()
    (installation.settings.audio_dir / "aa" / "new.m4a").write_bytes(b"new")
    # Changed as well: otherwise restic knows it from the last time and does not read it.
    os.utime(precious, (1, 1))
    precious.chmod(0)
    installation.do("start")
    run = installation.finish(2)
    assert (run["status"], run["unreadable"]) == ("done", True) and "aa1.m4a" in run["error_text"]
    # The old complete one may not be sorted out now.
    assert "expire" not in [step["phase"] for step in run["steps"]]
    answer = installation.http.get("/api/nodes").json()
    assert answer["copies"] == 1 and answer["nodes"][0]["problems"] == ["files_missing"]
    # Bringing it back takes the song from the night before, and the rest from the last one.
    restore = Restore(local_settings(tmp_path, "new"))
    restore.fetch(str(installation.disk), installation.key)
    restore.apply(NOW)
    audio = restore.settings.audio_dir / "aa"
    assert (audio / "aa1.m4a").read_bytes() == content and (audio / "new.m4a").read_bytes() == b"new"
    with closing(sqlite3.connect(restore.settings.library_file)) as db:
        assert db.execute("SELECT count(*) FROM backup_runs").fetchone() == (2,)
    precious.chmod(0o600)
    installation.do("start")
    assert installation.finish(3)["unreadable"] is False
    assert installation.node()["problems"] == []


@needs_restic
def test_a_lock_that_a_crash_left(installation: Installation) -> None:
    installation.start_node()
    assert installation.finish(1)["status"] == "done"
    # `prune` locks everything for itself. Ended like by a power cut, it takes nothing back.
    pruning = subprocess.Popen(
        ["restic", "--no-cache", "prune", "--max-unused", "0"],
        env={**os.environ, "RESTIC_PASSWORD": installation.key, "RESTIC_REPOSITORY": str(installation.disk)},
        stdout=subprocess.DEVNULL,
    )
    installation.wait(lambda: any((installation.disk / "locks").iterdir()))
    pruning.kill()
    pruning.wait()
    if not any((installation.disk / "locks").iterdir()):
        pytest.skip("restic was faster")
    installation.do("start")
    assert installation.finish(2)["status"] == "done"
    assert list((installation.disk / "locks").iterdir()) == []


@needs_restic
def test_removing_a_node_that_is_busy(installation: Installation) -> None:
    installation.http.patch("/api/nodes/1", json={"limit_mbit": 4})
    installation.start_node()
    installation.wait(lambda: (installation.node()["current"] or {}).get("phase") == "upload")
    assert installation.http.delete("/api/nodes/1").status_code == 204
    assert installation.http.get("/api/nodes").json()["nodes"] == []
    # restic could take its lock back before the connection ended.
    assert list((installation.disk / "locks").iterdir()) == []
    # A new one in its place begins at once.
    installation.stop_node()
    installation.token = installation.http.post("/api/nodes", json={"name": "New"}).json()["token"]
    installation.start_node()
    installation.wait(lambda: installation.node()["current"] is not None, 10)


@needs_restic
def test_a_new_limit_counts_at_once(installation: Installation) -> None:
    installation.http.patch("/api/nodes/1", json={"limit_mbit": 2})
    installation.start_node()
    installation.wait(lambda: (installation.node()["current"] or {}).get("phase") == "upload")
    time.sleep(3)
    # 9 MB would need 36 seconds.
    assert installation.node()["current"] is not None
    installation.http.patch("/api/nodes/1", json={"limit_mbit": None})
    start = time.monotonic()
    assert installation.finish(1)["status"] == "done"
    assert time.monotonic() - start < 12


@needs_restic
def test_a_check_that_could_not_look_proves_nothing(installation: Installation, tmp_path: Path) -> None:
    fake = tmp_path / "restic"
    fake.write_text(
        '#!/bin/sh\n[ "$1" = check ] && { echo "Fatal: no luck" >&2; exit 1; }\nexec restic "$@"\n'
    )
    fake.chmod(0o700)
    installation.app.state.node_backups.restic = (str(fake),)
    installation.start_node()
    run = installation.finish(1)
    assert (run["status"], run["error_code"]) == ("failed", "check_failed")
    assert installation.node()["last_check_ok"] is None


@needs_restic
def test_a_folder_with_signs_that_restic_reads_as_patterns(tmp_path: Path) -> None:
    installation = Installation(tmp_path / "old", "da[ta] *?")
    (installation.settings.audio_dir / "aa").mkdir(parents=True)
    installation.start()
    try:
        installation.start_node()
        assert installation.finish(1)["status"] == "done"
        names = installation.restic("ls", "latest")
        assert "latest.db" in names and "homejam.db" not in names and "restic-cache" not in names
    finally:
        installation.stop_node()
        installation.stop()


@needs_restic
def test_the_music_plays_while_the_database_is_busy(installation: Installation) -> None:
    """Another writer holds the database for seconds. Requests that only read must not notice."""
    installation.start_node()
    assert installation.finish(1)["status"] == "done"
    slowest = 0.0
    with installation.app.state.sessionmaker() as other:
        begin_write(other)
        pausing = threading.Thread(target=installation.do, args=("pause",))
        installation.app.state.node_backups.wake()
        pausing.start()
        with httpx.Client(base_url=installation.url, timeout=30) as http:
            for _ in range(40):
                start = time.monotonic()
                assert http.get("/api/health").status_code == 200
                slowest = max(slowest, time.monotonic() - start)
                time.sleep(0.05)
        other.rollback()
        pausing.join()
    assert slowest < 0.5
    assert installation.node()["paused_at"] is not None


# --- apply ----------------------------------------------------------------------------------------------


def local_settings(folder: Path, name: str, **more: Any) -> Settings:
    return Settings(
        data_dir=folder / name, database_url=new_database(), public_url="http://testserver", **more
    )


def write_library(file: Path) -> None:
    engine = make_engine(Settings(database_url=new_database()))
    write_file(engine, file)
    engine.dispose()


def test_a_database_of_somebody_else_stays_as_it_is(tmp_path: Path) -> None:
    restore = prepared(tmp_path)
    restore.settings.database_url = new_database(empty=True)
    engine = make_engine(restore.settings)
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE users (name text)"))
    with pytest.raises(ConfigError, match="another program"):
        restore.apply(NOW)
    assert (restore.settings.data_dir / "audio" / "old.m4a").read_text() == "old"
    assert inspect(engine).get_table_names() == ["users"]
    engine.dispose()


def prepared(tmp_path: Path) -> Restore:
    settings = local_settings(tmp_path, "data")
    restore = Restore(settings)
    data = restore.folder / "data"
    (data / "backups").mkdir(parents=True)
    (data / "audio").mkdir()
    (data / "audio" / "new.m4a").write_text("new")
    write_library(data / "backups" / "latest.db")
    (restore.folder / "state.json").write_text('{"complete": true}')
    (settings.data_dir / "audio").mkdir()
    (settings.data_dir / "audio" / "old.m4a").write_text("old")
    return restore


def test_apply_goes_on_after_an_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    restore = prepared(tmp_path)
    data = restore.settings.data_dir
    real, calls = os.replace, 0

    def fail_later(source: Any, target: Any) -> None:
        nonlocal calls
        calls += 1
        if calls == crash_at:
            raise KeyboardInterrupt
        real(source, target)

    for crash_at in range(1, 20):
        calls = 0
        monkeypatch.setattr(os, "replace", fail_later)
        try:
            restore.apply(NOW + timedelta(seconds=crash_at))
        except KeyboardInterrupt:
            continue
        break
    assert calls < crash_at
    before = [entry for entry in data.iterdir() if entry.name.startswith("before-")]
    assert len(before) == 1 and (before[0] / "audio" / "old.m4a").read_text() == "old"
    assert contents(data / "audio") == {"new.m4a": b"new"}
    assert (data / "homejam.db").is_file()


def test_files_of_a_running_database_do_not_count(tmp_path: Path) -> None:
    restore = prepared(tmp_path)
    for name in ("homejam.db", "homejam.db-wal", "homejam.db-shm"):
        (restore.folder / "data" / name).write_text("from the running server")
    restore.apply(NOW)
    data = restore.settings.data_dir
    assert (data / "homejam.db").read_bytes().startswith(b"SQLite format 3")
    assert not (data / "homejam.db-wal").exists() and not (data / "homejam.db-shm").exists()


def test_a_folder_of_its_own_for_the_originals(tmp_path: Path) -> None:
    restore = prepared(tmp_path)
    library = tmp_path / "library"
    (library / "Old").mkdir(parents=True)
    (library / "Old" / "1.flac").write_text("old")
    for artist in ("New", "postgres", "before-sunrise", "before-2025-01-01-120000"):
        folder = restore.folder / "data" / "music" / artist
        folder.mkdir(parents=True)
        (folder / "1.flac").write_text("new")
    restore.settings = restore.settings.model_copy(update={"library_folder": library})
    before = restore.apply(NOW)
    assert before is not None
    assert contents(library) == {
        "New/1.flac": b"new",
        "postgres/1.flac": b"new",
        "before-sunrise/1.flac": b"new",
        f"{before.name}/Old/1.flac": b"old",
    }


def test_a_second_restore_keeps_the_first(tmp_path: Path) -> None:
    restore = prepared(tmp_path)
    first = restore.apply(NOW)
    data = restore.folder / "data"
    (data / "backups").mkdir(parents=True)
    write_library(data / "backups" / "latest.db")
    (restore.folder / "state.json").write_text('{"complete": true}')
    second = restore.apply(NOW + timedelta(minutes=1))
    assert first is not None and second is not None
    assert (first / "audio" / "old.m4a").read_text() == "old"
    assert (second / "audio" / "new.m4a").read_text() == "new"


def test_a_damaged_database_changes_nothing(tmp_path: Path) -> None:
    restore = prepared(tmp_path)
    (restore.folder / "data" / "backups" / "latest.db").write_bytes(b"SQLite format 3\0" + b"x" * 5000)
    with pytest.raises(RestoreError, match="damaged"):
        restore.check_ready()
    with pytest.raises(RestoreError, match="damaged"):
        restore.apply(NOW)
    assert (restore.settings.data_dir / "audio" / "old.m4a").read_text() == "old"


def test_restic_gets_no_secrets_of_the_server(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SESSION_SECRET", "abc123")
    settings.data_dir.mkdir(parents=True)
    monkeypatch.setattr(node_backup, "repository_url", lambda _settings, node_id: f"rest:{node_id}")
    write_key(settings, "the-key")
    environment = restic_environment(settings, 3)
    assert "abc123" not in str(environment) and "SESSION_SECRET" not in environment
    assert "the-key" not in str(environment)


def test_the_loop_survives_errors(manager: BackupManager) -> None:
    async def main() -> None:
        calls = 0

        def broken() -> None:
            nonlocal calls
            calls += 1
            if calls == 1:
                raise OSError("disk")

        manager._claim = broken  # type: ignore[method-assign]
        running = asyncio.create_task(manager.run())
        await asyncio.sleep(0.2)
        manager.wake()
        await asyncio.sleep(0.2)
        assert calls == 2
        running.cancel()

    asyncio.run(main())
