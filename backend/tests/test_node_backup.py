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

from homejam.config import Settings
from homejam.main import create_app
from homejam.models import BackupRun, MusicFolder, Node, set_server_state, utcnow
from homejam.node_backup import KEY_SAVED, BackupManager, backup_key, key_path, last_due
from homejam.nodes import Report, Storage
from homejam.restore import Restore, RestoreError, clean_key
from tests.helpers import db_session

NODE = Path(__file__).parents[2] / "node"
needs_restic = pytest.mark.skipif(shutil.which("restic") is None, reason="restic is not installed")


# --- the key --------------------------------------------------------------------------------------------


def test_the_key_is_made_once_and_only_for_us(settings: Settings) -> None:
    settings.data_dir.mkdir(parents=True)
    key = backup_key(settings)
    assert len(key) == 39 and key == backup_key(settings)
    assert key_path(settings).stat().st_mode & 0o777 == 0o600
    assert clean_key(key.lower().replace("-", " ")) == key
    assert clean_key(key.replace("-", "")) == key
    assert clean_key(" my own password \n") == "my own password"


def test_backups_begin_only_after_the_key_is_saved(admin_client: TestClient) -> None:
    node_id = admin_client.post("/api/nodes", json={"name": "a"}).json()["id"]
    refused = admin_client.post(f"/api/nodes/{node_id}/backup/start")
    assert (refused.status_code, refused.json()["error"]["code"]) == (409, "backup_key_not_saved")
    assert admin_client.get("/api/node-backups/key").json()["saved"] is False
    assert admin_client.post("/api/node-backups/key/saved").json()["key_saved"] is True
    assert admin_client.get("/api/node-backups/key").json()["saved"] is True


# --- when -----------------------------------------------------------------------------------------------


@pytest.fixture
def manager(admin_client: TestClient, app: FastAPI) -> BackupManager:
    backups: BackupManager = app.state.node_backups
    backups.restic = (sys.executable,)
    with db_session(admin_client) as db:
        set_server_state(db, KEY_SAVED, "x")
        db.add(Node(name="a", token_hash="a", created_at=utcnow()))
        db.commit()
    app.state.nodes.online = lambda _node_id: True
    storage = Storage(total_bytes=1, free_bytes=1, used_bytes=0)
    app.state.nodes.report_of = lambda _node_id: Report(version="1", storage=storage)
    return backups


NOW = datetime(2026, 12, 28, 12, 0)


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
    manager.now = lambda: NOW
    assert manager._next() == 1  # the first one, at once
    with db_session(admin_client) as db:
        db.add(BackupRun(node_id=1, status=status, started_at=started, error_code=error))
        db.commit()
    assert (manager._next() == 1) is due


def test_a_pause_holds_backups_back(admin_client: TestClient, manager: BackupManager) -> None:
    assert admin_client.post("/api/nodes/1/backup/pause").json()["nodes"][0]["paused_at"] is not None
    assert manager._next() is None
    shown = admin_client.post("/api/nodes/1/backup/start").json()["nodes"][0]
    assert (shown["paused_at"], shown["queued"]) == (None, True)
    # Twice is once.
    admin_client.post("/api/nodes/1/backup/start")
    assert manager.queue == [1]
    assert admin_client.post("/api/nodes/1/backup/cancel").json()["nodes"][0]["queued"] is False
    assert admin_client.post("/api/nodes/1/backup/explode").status_code == 422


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
        assert backups.sources() == parts
        with db_session(client) as db:
            row = db.get(MusicFolder, 1)
            assert row is not None
            row.backup = True
            db.commit()
        assert backups.sources() == [*parts, folder]
        excluded = backups.excludes()
        assert data / "homejam.db*" in excluded and data / "audio" in excluded


# --- everything together --------------------------------------------------------------------------------


class Installation:
    """A server with its background tasks and the node as a program of its own."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.disk = folder / "disk"
        self.disk.mkdir(parents=True)
        with socket.socket() as free:
            free.bind(("127.0.0.1", 0))
            self.port = free.getsockname()[1]
        self.url = f"http://localhost:{self.port}"
        self.settings = Settings(
            data_dir=folder / "data",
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
            self.http.post("/api/node-backups/key/saved")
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

    def restic(self, *arguments: str) -> str:
        environment = {
            **os.environ,
            "RESTIC_PASSWORD": backup_key(self.settings),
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
        assert "aa0" not in name and sound not in content and b"aa0.m4a" not in content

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
    new = Settings(data_dir=tmp_path / "new", media_dir=tmp_path / "media", public_url="http://testserver")
    (tmp_path / "new").mkdir()
    (tmp_path / "new" / "homejam.db").write_text("the empty library of the new server")
    (tmp_path / "media" / "audio").mkdir(parents=True)
    (tmp_path / "media" / "audio" / "old.m4a").write_text("old")
    restore = Restore(new)
    with pytest.raises(RestoreError, match="key does not fit"):
        restore.fetch(str(installation.disk), "wrong")
    with pytest.raises(RestoreError, match="Nothing was fetched"):
        restore.apply(NOW)
    assert restore.fetch(str(installation.disk), backup_key(installation.settings).lower()) == []
    before = restore.apply(NOW)
    assert before == tmp_path / "new" / "before-2026-12-28-120000"
    assert (before / "homejam.db").read_text() == "the empty library of the new server"
    assert (tmp_path / "media" / before.name / "audio" / "old.m4a").read_text() == "old"
    assert contents(new.audio_dir) == contents(installation.settings.audio_dir)
    assert not (tmp_path / "new" / "audio").exists() and not restore.folder.exists()
    with closing(sqlite3.connect(new.db_path)) as db:
        assert db.execute("SELECT username FROM users").fetchall() == [("admin",)]
    with TestClient(create_app(new.model_copy(update={"run_background_tasks": False}))) as client:
        assert client.get("/api/auth/status").json() == {"setup_required": False}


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


# --- apply ----------------------------------------------------------------------------------------------


def prepared(tmp_path: Path) -> Restore:
    settings = Settings(data_dir=tmp_path / "data", public_url="http://testserver")
    restore = Restore(settings)
    data = restore.folder / "data"
    (data / "backups").mkdir(parents=True)
    (data / "audio").mkdir()
    (data / "audio" / "new.m4a").write_text("new")
    with closing(sqlite3.connect(data / "backups" / "latest.db")) as db:
        db.execute("CREATE TABLE t (x)")
        db.commit()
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


def test_a_damaged_database_changes_nothing(tmp_path: Path) -> None:
    restore = prepared(tmp_path)
    (restore.folder / "data" / "backups" / "latest.db").write_bytes(b"SQLite format 3\0" + b"x" * 5000)
    with pytest.raises(RestoreError, match="damaged"):
        restore.apply(NOW)
    assert (restore.settings.data_dir / "audio" / "old.m4a").read_text() == "old"


def test_restic_gets_no_secrets_of_the_server(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    from homejam.node_backup import restic_environment

    monkeypatch.setenv("SESSION_SECRET", "abc123")
    settings.data_dir.mkdir(parents=True)
    environment = restic_environment(settings, 3)
    assert "abc123" not in str(environment) and "SESSION_SECRET" not in environment
    assert backup_key(settings) not in str(environment)


def test_the_loop_survives_errors(manager: BackupManager) -> None:
    async def main() -> None:
        calls = 0

        def broken() -> int | None:
            nonlocal calls
            calls += 1
            if calls == 1:
                raise OSError("disk")
            return None

        manager._next = broken  # type: ignore[method-assign]
        running = asyncio.create_task(manager.run())
        await asyncio.sleep(0.2)
        manager.wake()
        await asyncio.sleep(0.2)
        assert calls == 2
        running.cancel()

    asyncio.run(main())
