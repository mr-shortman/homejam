"""Nodes: who may do what, the exchange of requests, how fast they are and what admins are told."""

import asyncio
import json
import tempfile
from collections.abc import AsyncIterator, Callable
from datetime import timedelta
from pathlib import Path
from typing import Any

import httpx2 as httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from homejam.config import Settings
from homejam.events import Event
from homejam.models import BackupRun, Node, NodeSample, utcnow
from homejam.node_repository import NodeRepository, socket_path
from homejam.nodes import NodeError, NodeHub, clean_up, is_slow, read_all
from tests.helpers import db_session

Factory = Callable[..., TestClient]
GB = 1024**3
STORAGE = {"total_bytes": 100 * GB, "free_bytes": 50 * GB, "used_bytes": 1000}


def code(response: Any) -> tuple[int, str]:
    return response.status_code, str(response.json()["error"]["code"])


class FakeNode:
    def __init__(self, admin: TestClient, name: str = "Attic", place: str = "") -> None:
        created = admin.post("/api/nodes", json={"name": name, "place": place})
        assert created.status_code == 201, created.text
        self.admin = admin
        self.id: int = created.json()["id"]
        self.token: str = created.json()["token"]
        self.http = TestClient(admin.app, headers={"Authorization": f"Bearer {self.token}"})
        self.hub: NodeHub = admin.app.state.nodes  # type: ignore[attr-defined]

    def report(self, **values: Any) -> None:
        response = self.http.post("/api/node/report", json={"version": "1", **values})
        assert response.status_code == 204, response.text

    def shown(self) -> dict[str, Any]:
        nodes = self.admin.get("/api/nodes").json()["nodes"]
        shown: dict[str, Any] = next(node for node in nodes if node["id"] == self.id)
        return shown

    def change(self, **values: Any) -> None:
        with db_session(self.admin) as db:
            node = db.get(Node, self.id)
            assert node is not None
            for name, value in values.items():
                setattr(node, name, value)
            db.commit()

    def add_run(self, status: str, age: timedelta, **values: Any) -> None:
        at = utcnow() - age
        with db_session(self.admin) as db:
            db.add(BackupRun(node_id=self.id, status=status, started_at=at, finished_at=at, **values))
            db.commit()


# --- accounts -------------------------------------------------------------------------------------------


def test_only_admins_see_and_change_nodes(admin_client: TestClient, client_factory: Factory) -> None:
    node = FakeNode(admin_client)
    bob = client_factory("bob")
    for method, path in (
        ("GET", "/api/nodes"),
        ("POST", "/api/nodes"),
        ("PATCH", f"/api/nodes/{node.id}"),
        ("DELETE", f"/api/nodes/{node.id}"),
        ("POST", f"/api/nodes/{node.id}/token"),
        ("GET", f"/api/nodes/{node.id}/samples"),
        ("GET", f"/api/nodes/{node.id}/runs"),
        ("POST", f"/api/nodes/{node.id}/backup/start"),
        ("GET", "/api/node-backups/key"),
        ("POST", "/api/node-backups/key/saved"),
        ("POST", "/api/node-backups/key/restore"),
        ("POST", "/api/node-backups/key/forget"),
        ("PATCH", "/api/node-backups"),
    ):
        body = {"name": "x", "hour": 1} if method in ("POST", "PATCH") else None
        assert code(bob.request(method, path, json=body)) == (403, "forbidden"), path
        assert node.http.request(method, path, json=body).status_code == 401, path


def test_a_node_token_opens_only_its_own_protocol(admin_client: TestClient, app: FastAPI) -> None:
    node = FakeNode(admin_client)
    assert node.http.get("/api/node/ping").status_code == 204
    # The cookie of an admin is no node.
    assert code(admin_client.get("/api/node/ping")) == (401, "invalid_node_token")
    stranger = TestClient(app, headers={"Authorization": "Bearer bd_" + "x" * 43})
    assert code(stranger.get("/api/node/ping")) == (401, "invalid_node_token")
    renewed = admin_client.post(f"/api/nodes/{node.id}/token").json()
    assert renewed["id"] == node.id and renewed["token"] != node.token
    assert node.http.get("/api/node/ping").status_code == 401
    admin_client.delete(f"/api/nodes/{node.id}")
    gone = TestClient(app, headers={"Authorization": f"Bearer {renewed['token']}"})
    assert gone.get("/api/node/ping").status_code == 401


def test_the_token_is_not_stored(admin_client: TestClient) -> None:
    node = FakeNode(admin_client)
    with db_session(admin_client) as db:
        assert node.token not in db.scalars(select(Node.token_hash)).one()
    assert "token" not in node.shown()


def test_a_node_is_renamed_and_limited(admin_client: TestClient) -> None:
    node = FakeNode(admin_client)
    path = f"/api/nodes/{node.id}"
    answer = admin_client.patch(path, json={"name": " My   node ", "place": "Mum", "limit_mbit": 20})
    assert answer.status_code == 200
    shown = node.shown()
    assert (shown["name"], shown["place"], shown["limit_mbit"]) == ("My node", "Mum", 20)
    # What is not named stays.
    admin_client.patch(path, json={"limit_mbit": None})
    shown = node.shown()
    assert (shown["name"], shown["place"], shown["limit_mbit"]) == ("My node", "Mum", None)
    for wrong in ({"name": " "}, {"name": "x" * 51}, {"limit_mbit": 0}, {"place": "x" * 51}):
        assert admin_client.patch(path, json=wrong).status_code == 422, wrong
    assert code(admin_client.patch("/api/nodes/99", json={"name": "x"})) == (404, "node_not_found")


def test_only_admins_hear_of_nodes(admin_client: TestClient, client_factory: Factory, app: FastAPI) -> None:
    client_factory("bob")
    bus = app.state.events
    admin, bob = bus.subscribe(1, is_admin=True), bus.subscribe(2, is_admin=False)
    FakeNode(admin_client)
    assert [event.data["topic"] for event in _drain(admin)] == ["devices"]
    assert _drain(bob) == []


def _drain(subscriber: Any) -> list[Event]:
    events = []
    while not subscriber.queue.empty():
        events.append(subscriber.queue.get_nowait())
    return events


# --- requests and answers -------------------------------------------------------------------------------


def run_with_node(app: FastAPI, node: FakeNode, scenario: Callable[..., Any]) -> None:
    """`scenario(hub, asked, http)`: `asked` waits for the next request to the node."""

    async def main() -> None:
        hub: NodeHub = app.state.nodes
        bus = app.state.node_events
        # The one of the test client is another one.
        bus.bind_loop(asyncio.get_running_loop())
        subscriber = bus.subscribe(node.id, is_admin=False)
        hub.connect(node.id)
        transport = httpx.ASGITransport(app=app)
        headers = {"Authorization": f"Bearer {node.token}"}

        async def asked() -> dict[str, Any]:
            event = await asyncio.wait_for(subscriber.queue.get(), 5)
            return dict(event.data)

        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver", headers=headers
        ) as http:
            await asyncio.wait_for(scenario(hub, asked, http), 20)

    asyncio.run(main())


def test_an_answer_comes_back_to_the_one_who_asked(admin_client: TestClient, app: FastAPI) -> None:
    node = FakeNode(admin_client)

    async def scenario(hub: NodeHub, asked: Any, http: httpx.AsyncClient) -> None:
        asking = asyncio.create_task(hub.request(node.id, "get", kind="data", name="a", offset=3))
        request = await asked()
        assert (request["op"], request["name"], request["offset"]) == ("get", "a", 3)
        path = f"/api/node/requests/{request['id']}/answer?status=200&size=300000"
        sending = asyncio.create_task(http.post(path, content=b"x" * 300_000))
        answer = await asking
        assert (answer.status, answer.size) == (200, 300_000)
        assert await read_all(answer) == b"x" * 300_000
        assert (await sending).status_code == 204
        # It is over: nobody can answer again, and an unknown one was never asked.
        assert (await http.post(path, content=b"y")).status_code == 410
        assert (await http.post("/api/node/requests/none/answer?status=200")).status_code == 410

    run_with_node(app, node, scenario)
    assert node.hub.moved[node.id] == 300_000
    assert node.hub._exchanges == {}


def test_a_body_goes_to_the_node_once(admin_client: TestClient, app: FastAPI) -> None:
    node = FakeNode(admin_client)

    async def body() -> AsyncIterator[bytes]:
        yield b"one"
        yield b"two"

    async def scenario(hub: NodeHub, asked: Any, http: httpx.AsyncClient) -> None:
        asking = asyncio.create_task(hub.request(node.id, "put", kind="data", name="a", body=body()))
        request = await asked()
        path = f"/api/node/requests/{request['id']}"
        assert (await http.get(f"{path}/body")).content == b"onetwo"
        assert (await http.get(f"{path}/body")).status_code == 410
        assert (await http.post(f"{path}/answer?status=507")).status_code == 204
        answer = await asking
        assert answer.status == 507
        assert await read_all(answer) == b""

    run_with_node(app, node, scenario)
    # restic does not say why, the page has to.
    assert node.hub.refusals[node.id] == 507


def test_another_node_cannot_answer(admin_client: TestClient, app: FastAPI) -> None:
    node, other = FakeNode(admin_client), FakeNode(admin_client, "Other")

    async def scenario(hub: NodeHub, asked: Any, http: httpx.AsyncClient) -> None:
        asking = asyncio.create_task(hub.request(node.id, "get", kind="keys", name="a"))
        request = await asked()
        path = f"/api/node/requests/{request['id']}/answer?status=200"
        strange = {"Authorization": f"Bearer {other.token}"}
        assert (await http.post(path, content=b"evil", headers=strange)).status_code == 410
        assert (await http.post(path, content=b"good")).status_code == 204
        assert await read_all(await asking) == b"good"

    run_with_node(app, node, scenario)


def test_a_lost_node_ends_its_requests_at_once(admin_client: TestClient, app: FastAPI) -> None:
    node = FakeNode(admin_client)

    async def scenario(hub: NodeHub, asked: Any, http: httpx.AsyncClient) -> None:
        asking = asyncio.create_task(hub.request(node.id, "get", kind="data", name="a"))
        await asked()
        connection = hub._connections[node.id]
        # The end of an old stream does not count.
        hub.disconnect(node.id, object())
        assert hub.online(node.id)
        hub.disconnect(node.id, connection)
        with pytest.raises(NodeError) as error:
            await asking
        assert error.value.status == 502
        with pytest.raises(NodeError) as error:
            await hub.request(node.id, "list", kind="data")
        assert error.value.status == 503
        assert hub._exchanges == {}

    run_with_node(app, node, scenario)


def test_an_answer_nobody_reads_does_not_hold_the_node(admin_client: TestClient, app: FastAPI) -> None:
    node = FakeNode(admin_client)

    async def endless() -> AsyncIterator[bytes]:
        while True:
            yield b"x" * 65536
            await asyncio.sleep(0)

    async def scenario(hub: NodeHub, asked: Any, http: httpx.AsyncClient) -> None:
        asking = asyncio.create_task(hub.request(node.id, "get", kind="data", name="a"))
        request = await asked()
        path = f"/api/node/requests/{request['id']}/answer?status=200"
        sending = asyncio.create_task(http.post(path, content=endless()))
        answer = await asking
        await asyncio.sleep(0.05)
        answer.close()
        assert (await sending).status_code == 410

    run_with_node(app, node, scenario)


def test_names_from_a_node_are_checked(admin_client: TestClient, app: FastAPI) -> None:
    node = FakeNode(admin_client)

    async def scenario(hub: NodeHub, asked: Any, http: httpx.AsyncClient) -> None:
        repository = NodeRepository(app.state.settings, hub)
        transport = httpx.ASGITransport(app=repository.app)
        base_url = f"http://restic/{repository.secret}"
        async with httpx.AsyncClient(transport=transport, base_url=base_url) as restic:
            asking = asyncio.create_task(restic.get(f"/{node.id}/keys/"))
            request = await asked()
            files = [{"name": "../../etc/passwd", "size": 1}, {"name": "a" * 64, "size": 2}]
            await http.post(f"/api/node/requests/{request['id']}/answer?status=200", json=files)
            assert (await asking).json() == ["a" * 64]
            for wrong in ("/other/", "/data/..%2f..%2fetc", "/data/abc"):
                assert (await restic.get(f"/{node.id}{wrong}")).status_code == 404, wrong
            asking = asyncio.create_task(restic.get(f"/{node.id}/keys/"))
            request = await asked()
            await http.post(f"/api/node/requests/{request['id']}/answer?status=200", content=b'[{"no": 1}]')
            assert (await asking).status_code == 502
            # restic retries this, so it has to be an error and not an empty list.
            assert (await restic.get("/99/data/")).status_code == 503

    run_with_node(app, node, scenario)


def test_a_key_file_that_takes_all_memory_never_reaches_restic(
    admin_client: TestClient, app: FastAPI
) -> None:
    node = FakeNode(admin_client)
    honest = {"N": 32768, "r": 8, "p": 13, "data": "x"}

    async def scenario(hub: NodeHub, asked: Any, http: httpx.AsyncClient) -> None:
        repository = NodeRepository(app.state.settings, hub)
        transport = httpx.ASGITransport(app=repository.app)
        base_url = f"http://restic/{repository.secret}"
        async with httpx.AsyncClient(transport=transport, base_url=base_url) as restic:

            async def key(content: bytes) -> int:
                asking = asyncio.create_task(restic.get(f"/{node.id}/keys/{'a' * 64}"))
                request = await asked()
                await http.post(f"/api/node/requests/{request['id']}/answer?status=200", content=content)
                return (await asking).status_code

            assert await key(json.dumps(honest).encode()) == 200
            assert hub.hostile == {}
            for wrong in ({"N": 2**24}, {"r": 2**20}, {"p": 2**20}, {"N": -1}, {"N": "x"}, {"N": None}):
                assert await key(json.dumps({**honest, **wrong}).encode()) == 403, wrong
                assert hub.hostile.pop(node.id)
            assert await key(b"[" * 10_000) == 403
            assert await key(b"x" * 20_000) == 502

    run_with_node(app, node, scenario)


def test_restic_that_ends_in_the_middle_leaves_nothing(admin_client: TestClient, app: FastAPI) -> None:
    node = FakeNode(admin_client)

    async def broken() -> AsyncIterator[bytes]:
        yield b"x" * 1000
        raise NodeError(499, "restic ended")

    async def scenario(hub: NodeHub, asked: Any, http: httpx.AsyncClient) -> None:
        asking = asyncio.create_task(hub.request(node.id, "put", kind="data", name="a", body=broken()))
        request = await asked()
        # Too short, which the node notices. No error in the log of the server.
        assert (await http.get(f"/api/node/requests/{request['id']}/body")).content == b"x" * 1000
        with pytest.raises(NodeError) as error:
            await asyncio.wait_for(asking, 1)
        assert error.value.status == 499
        assert hub._exchanges == {}

    run_with_node(app, node, scenario)


def test_the_socket_has_a_short_path(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tempfile, "tempdir", "/short")
    usual = socket_path(settings)
    assert usual.is_relative_to("/short")
    monkeypatch.setattr(tempfile, "tempdir", "/long" * 30)
    assert socket_path(settings) == Path("/tmp") / usual.relative_to("/short")


# --- how it is ------------------------------------------------------------------------------------------


def test_reports_become_samples(admin_client: TestClient) -> None:
    node = FakeNode(admin_client)
    node.report(storage=STORAGE, rtt_ms=20, up_mbit=40, down_mbit=100, disk_ms=5, disk_mb_s=150)
    # A minute later there is nothing to add.
    node.report(storage=STORAGE, rtt_ms=21)
    shown = node.shown()
    assert shown["storage"]["free_bytes"] == 50 * GB
    assert shown["speeds"] == {
        "rtt_ms": 20,
        "up_mbit": 40,
        "down_mbit": 100,
        "disk_ms": 5,
        "disk_mb_s": 150,
    }
    samples = admin_client.get(f"/api/nodes/{node.id}/samples").json()
    assert [sample["rtt_ms"] for sample in samples] == [20]
    node.hub.report(node.id, node.hub._reports[node.id], busy=False, now=utcnow() + timedelta(minutes=11))
    with db_session(admin_client) as db:
        assert db.scalar(select(func.count(NodeSample.id))) == 2


def test_a_backup_does_not_look_like_a_slow_node(admin_client: TestClient, app: FastAPI) -> None:
    node = FakeNode(admin_client)
    app.state.node_backups.busy_with = lambda _node_id: True
    node.report(storage=STORAGE, rtt_ms=5000, disk_mb_s=1)
    assert node.shown()["speeds"]["rtt_ms"] is None
    assert node.shown()["storage"] is not None


@pytest.mark.parametrize("wrong", [{"rtt_ms": -1}, {"rtt_ms": "NaN"}, {"storage": {"total_bytes": -1}}])
def test_impossible_reports_are_refused(admin_client: TestClient, wrong: dict[str, Any]) -> None:
    node = FakeNode(admin_client)
    assert node.http.post("/api/node/report", json={"version": "1", **wrong}).status_code == 422


def test_long_periods_show_the_worst_values(admin_client: TestClient) -> None:
    node = FakeNode(admin_client)
    now = utcnow()
    with db_session(admin_client) as db:
        for minute in range(0, 24 * 60, 10):
            at = now - timedelta(days=20) + timedelta(minutes=minute)
            slow = minute == 700
            db.add(
                NodeSample(node_id=node.id, at=at, rtt_ms=900 if slow else 20, disk_mb_s=3 if slow else 90)
            )
        db.commit()
    samples = admin_client.get(f"/api/nodes/{node.id}/samples?days=30").json()
    assert len(samples) < 12
    assert max(sample["rtt_ms"] for sample in samples) == 900
    assert min(sample["disk_mb_s"] for sample in samples) == 3
    assert admin_client.get(f"/api/nodes/{node.id}/samples?days=1").json() == []
    with db_session(admin_client) as db:
        clean_up(db, now + timedelta(days=11))
        assert db.scalar(select(func.count(NodeSample.id))) == 0


def test_slow_means_slower_than_usual() -> None:
    usual = [50.0] * 20
    assert not is_slow([*usual, 900, 50, 50], 300, more_is_better=False)  # once is nothing
    assert is_slow([*usual, 900, 900, 900], 300, more_is_better=False)
    assert not is_slow([*usual, 200, 200, 200], 300, more_is_better=False)  # nobody notices
    assert not is_slow([900.0] * 23, 300, more_is_better=False)  # always like that
    assert is_slow([*usual, 5, 5, 5], 20, more_is_better=True)
    assert not is_slow([*usual, 25, 25, 25], 20, more_is_better=True)
    assert not is_slow([50, 900, 900, 900], 300, more_is_better=False)  # too little is known


def test_what_admins_are_told(admin_client: TestClient) -> None:
    node = FakeNode(admin_client)
    old = timedelta(days=5)
    node.change(created_at=utcnow() - old)
    # Still being set up.
    assert node.shown()["problems"] == []
    node.report(storage=STORAGE)
    assert node.shown()["problems"] == ["backup_old"]
    node.add_run("done", timedelta(hours=5))
    assert node.shown()["problems"] == []
    node.add_run("failed", timedelta(hours=1), error_code="node_failed")
    assert node.shown()["problems"] == ["backup_failed"]
    node.add_run("done", timedelta(minutes=1))
    node.change(last_seen_at=utcnow() - timedelta(minutes=14))
    assert node.shown()["problems"] == []
    node.change(last_seen_at=utcnow() - timedelta(minutes=16), last_check_ok=False)
    assert node.shown()["problems"] == ["offline", "damaged"]
    node.change(last_check_ok=True, last_seen_at=utcnow(), paused_at=utcnow() - timedelta(days=6))
    assert node.shown()["problems"] == []
    node.change(paused_at=utcnow() - timedelta(days=8))
    assert node.shown()["problems"] == ["paused_long"]


def test_storage_problems_of_a_connected_node(admin_client: TestClient) -> None:
    node = FakeNode(admin_client)
    node.hub._connections[node.id] = object()
    node.report(storage={**STORAGE, "free_bytes": GB})
    assert node.shown()["problems"] == ["storage_full"]
    node.report(storage_problem="not_mounted")
    assert node.shown()["problems"] == ["storage_gone"]


def test_copies_and_places(admin_client: TestClient) -> None:
    def seen() -> tuple[int, int, int]:
        answer = admin_client.get("/api/nodes").json()
        return answer["copies"], answer["away"], answer["places"]

    here, mum, aunt = (
        FakeNode(admin_client, name, place) for name, place in (("a", ""), ("b", "Mum"), ("c", "mum"))
    )
    assert seen() == (0, 0, 0)
    here.add_run("done", timedelta(hours=1))
    assert seen() == (1, 0, 0)
    mum.add_run("done", timedelta(hours=1))
    aunt.add_run("done", timedelta(hours=1))
    assert seen() == (3, 2, 1)
    # A damaged one is none.
    aunt.change(last_check_ok=False)
    assert seen() == (2, 1, 1)
    mum.change(last_seen_at=utcnow())
    # One night without every file changes nothing, a folder that is gone does.
    mum.add_run("done", timedelta(minutes=9), unreadable=True)
    assert seen() == (2, 1, 1) and mum.shown()["problems"] == ["files_missing"]
    mum.add_run("failed", timedelta(minutes=8), error_code="node_failed")
    assert seen() == (2, 1, 1)
    mum.add_run("failed", timedelta(minutes=7), error_code="backup_gone")
    assert seen() == (1, 0, 0)
    here.report(storage_problem="not_mounted")
    assert seen() == (0, 0, 0)


def test_an_incomplete_backup_is_no_copy(admin_client: TestClient) -> None:
    node = FakeNode(admin_client)
    node.add_run("done", timedelta(hours=1), unreadable=True)
    assert admin_client.get("/api/nodes").json()["copies"] == 0
    assert node.shown()["last_backup_at"] is None


def test_removing_a_node_removes_what_belongs_to_it(admin_client: TestClient) -> None:
    node = FakeNode(admin_client)
    node.report(storage=STORAGE, rtt_ms=1)
    node.add_run("done", timedelta(hours=1))
    assert admin_client.delete(f"/api/nodes/{node.id}").status_code == 204
    with db_session(admin_client) as db:
        assert db.scalar(select(func.count(NodeSample.id))) == 0
        assert db.scalar(select(func.count(BackupRun.id))) == 0
