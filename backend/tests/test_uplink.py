"""Listeners come first on the line of the server."""

import time
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.requests import Request

from homejam.config import Settings
from homejam.uplink import Budget, Uplink, is_at_home, kbps
from tests.helpers import create_track, db_session
from tests.test_uploads import make_file, run_worker, upload


class Clock:
    now = 0.0

    def __call__(self) -> float:
        return self.now


def test_lossless_only_while_there_is_room() -> None:
    clock = Clock()
    budget = Budget(kbps(13_000), clock)
    who = [f"listener {n}" for n in range(12)]
    allowed = [one for one in who if budget.listen(one, "song", kbps(1000), 200, must=False)]
    assert len(allowed) == 11
    # A song that has begun goes on, and the smaller one always works.
    assert budget.listen(who[0], "song", kbps(1000), 200, must=False)
    assert not budget.listen(who[11], "song", kbps(1000), 200, must=False)
    assert budget.listen(who[11], "song", kbps(160), 200)
    assert budget.listeners() == 12
    clock.now = 300
    assert budget.listeners() == 0 and budget.listen(who[11], "song", kbps(1000), 200, must=False)


def test_the_next_song_loads_while_this_one_goes_on() -> None:
    budget = Budget(kbps(2000), Clock())
    assert budget.listen("a", "this", kbps(1000), 200, must=False)
    budget.listen("a", "next", kbps(160), 200)
    budget.listen("b", "song", kbps(1000), 200)
    # Both come in pieces, and neither of them ends in the middle because of somebody who came later.
    assert budget.listen("a", "this", kbps(1000), 200, must=False)
    assert budget.listen("a", "next", kbps(1000), 200, must=False)
    assert not budget.listen("a", "third", kbps(1000), 200, must=False)


def test_everything_else_gets_what_is_left() -> None:
    clock = Clock()
    budget = Budget(1000, clock)
    assert budget.room() == 850
    budget.listen("a", "song", 600, 100)
    assert budget.room() == 250
    assert budget.wait_for(500) == 0 and budget.wait_for(500) == 2.0
    budget.listen("b", "song", 600, 100)
    assert budget.room() == 100
    assert Budget().wait_for(10**9) == 0 and Budget().room() is None


@pytest.mark.parametrize(
    ("address", "expected"),
    [
        ("192.168.1.5", True),
        ("::ffff:10.0.0.1", True),
        ("fd00::1", True),
        ("172.18.0.1", False),
        ("88.1.2.3", False),
        ("testclient", False),
    ],
)
def test_who_is_at_home(address: str, expected: bool) -> None:
    request = Request({"type": "http", "client": (address, 1), "headers": []})
    assert is_at_home(request) == expected


def test_a_full_line_answers_with_aac(app: FastAPI, admin_client: TestClient, settings: Settings) -> None:
    c = admin_client
    upload(c, make_file(settings.data_dir.parent / "Own.flac", seconds=3))
    c.post("/api/uploads/import", json={"private": False})
    run_worker(c)
    song = c.get("/api/tracks").json()["items"][0]["id"]
    assert c.get("/api/admin/network").json()["uplink_mbit"] is None
    shown = c.patch("/api/admin/network", json={"uplink_mbit": 13}).json()
    assert (shown["uplink_mbit"], shown["music_limit_gb"]) == (13, None)
    uplink: Uplink = app.state.uplink
    assert c.get(f"/api/tracks/{song}/stream.flac").status_code == 200
    for n in range(20):
        uplink.listen(f"other {n}", "song", kbps(700), 200)
    uplink._listeners = {key: one for key, one in uplink._listeners.items() if key.startswith("other")}
    refused = c.get(f"/api/tracks/{song}/stream.flac")
    assert (refused.status_code, refused.json()["error"]["code"]) == (503, "line_busy")
    assert c.get(f"/api/tracks/{song}/stream").status_code == 200
    assert c.get("/api/admin/network").json()["listeners"] == 21
    # It is still there after a restart.
    again = Uplink()
    with db_session(c) as db:
        again.load(db)
    assert again.mbit == 13


def test_downloads_for_offline_are_slower(app: FastAPI, admin_client: TestClient, settings: Settings) -> None:
    with db_session(admin_client) as db:
        track = create_track(db, settings, "song0000001")
        file = settings.media_root / (track.file_path or "")
        file.write_bytes(b"x" * 300_000)
        track_id = track.id
    app.state.uplink.limit = 1_000_000
    app.state.uplink.listen("other", "song", 600_000, 200)
    url = f"/api/tracks/{track_id}/stream"
    start = time.monotonic()
    assert len(admin_client.get(url).content) == 300_000
    assert time.monotonic() - start < 0.5
    answer = admin_client.get(url, params={"offline": True}, headers={"Range": "bytes=0-299998"})
    assert answer.status_code == 206 and len(answer.content) == 299_999
    # 64 KB at a time with 250 KB per second.
    assert time.monotonic() - start > 0.9


def test_only_admins_see_the_line(admin_client: TestClient, client_factory: Any) -> None:
    anna = client_factory("anna", "user")
    assert anna.get("/api/admin/network").status_code == 403
    assert anna.patch("/api/admin/network", json={"uplink_mbit": 1}).status_code == 403
    assert admin_client.patch("/api/admin/network", json={"uplink_mbit": 0}).status_code == 422
