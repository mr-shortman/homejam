"""The connection, against a server that only exists here."""

import asyncio
import hashlib
import json
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from homejam_node import link as module
from homejam_node.config import Config
from homejam_node.delivery import Delivery
from homejam_node.link import Link, Nonsense, Refused
from homejam_node.loading import Loader
from homejam_node.music import MusicStore
from homejam_node.store import Store

NAME = hashlib.sha256(b"content").hexdigest()


class FakeServer:
    """Sends the given requests and keeps the answers."""

    def __init__(self, *requests: dict[str, Any], body: bytes = b"content", status: int = 200) -> None:
        self.requests = requests
        self.body = body
        self.status = status
        self.answers: dict[str, tuple[int, str | None, bytes]] = {}
        self.reports: list[dict[str, Any]] = []
        self.done = asyncio.Event()

    async def events(self) -> Any:
        yield b": connected\n\n"
        for request in self.requests:
            yield f"event: request\ndata: {json.dumps(request)}\n\n".encode()
        await self.done.wait()

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == "Bearer bd_x"
        path = request.url.path.removeprefix("/api/node")
        if path == "/events":
            return httpx.Response(self.status, content=self.events())
        if path == "/report":
            self.reports.append(json.loads(await request.aread()))
            self._look()
            return httpx.Response(204)
        if path == "/probe" and request.method == "GET":
            return httpx.Response(200, content=b"x" * int(request.url.params["size"]))
        if path.endswith("/body"):
            return httpx.Response(200, content=self.body)
        if path.endswith("/answer"):
            exchange = path.split("/")[2]
            content = await request.aread()
            self.answers[exchange] = (
                int(request.url.params["status"]),
                request.url.params.get("size"),
                content,
            )
            self._look()
        return httpx.Response(204)

    def _look(self) -> None:
        if len(self.answers) == len(self.requests) and self.reports:
            self.done.set()


def talk(
    tmp_path: Path,
    server: FakeServer,
    store: Store | None = None,
    loader: Loader | None = None,
    music: MusicStore | None = None,
    delivery: Delivery | None = None,
) -> None:
    async def main() -> None:
        config = Config("http://server", "bd_x")
        link = Link(config, store, httpx.MockTransport(server), loader, music, delivery)
        await asyncio.wait_for(link._listen(), 10)

    asyncio.run(main())


@pytest.fixture
def store(tmp_path: Path) -> Store:
    store = Store(tmp_path)
    store.create()
    return store


def test_the_requests_of_restic(tmp_path: Path, store: Store) -> None:
    talk(tmp_path, FakeServer({"id": "a", "op": "put", "kind": "data", "name": NAME, "size": 7}), store)
    assert store.files("data") == [(NAME, 7)]
    server = FakeServer(
        {"id": "a", "op": "list", "kind": "data"},
        {"id": "b", "op": "stat", "kind": "data", "name": NAME},
        {"id": "c", "op": "get", "kind": "data", "name": NAME, "offset": 3, "length": 2},
        {"id": "d", "op": "get", "kind": "data", "name": "0" * 64},
        {"id": "e", "op": "get", "kind": "data", "name": "../../secret"},
        {"id": "f", "op": "dance"},
    )
    talk(tmp_path, server, store)
    assert json.loads(server.answers["a"][2]) == [{"name": NAME, "size": 7}]
    assert server.answers["b"][:2] == (200, "7")
    assert server.answers["c"] == (200, "2", b"te")
    assert [server.answers[key][0] for key in "def"] == [404, 400, 501]
    server = FakeServer({"id": "a", "op": "delete", "kind": "data", "name": NAME})
    talk(tmp_path, server, store)
    assert store.files("data") == []


def test_a_damaged_body_is_refused(tmp_path: Path, store: Store) -> None:
    server = FakeServer({"id": "a", "op": "put", "kind": "data", "name": NAME, "size": 7}, body=b"CONTENT")
    talk(tmp_path, server, store)
    assert server.answers["a"][0] == 400 and store.files("data") == []


def test_without_a_folder_it_is_only_watched(tmp_path: Path) -> None:
    server = FakeServer({"id": "a", "op": "list", "kind": "data"})
    talk(tmp_path, server)
    assert server.answers["a"][0] == 503
    assert "storage" not in server.reports[0] and server.reports[0]["version"]


def test_it_loads_music_only_when_its_owner_wants_that(tmp_path: Path, store: Store) -> None:
    requests = (
        {"id": "a", "op": "fetch", "method": "GET", "url": "https://open.spotify.com/x", "headers": {}},
        {"id": "b", "op": "list", "kind": "data"},
    )
    server = FakeServer(*requests)
    talk(tmp_path, server, store)
    assert server.answers["a"][0] == 403 and "ytdlp" not in server.reports[0]

    server = FakeServer(*requests)
    seen: list[httpx.Request] = []

    async def page() -> AsyncIterator[bytes]:
        yield b"page"

    def web(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, content=page())

    talk(tmp_path, server, store, Loader(transport=httpx.MockTransport(web)))
    assert server.answers["a"][0] == 200 and server.answers["a"][2].endswith(b"\npage")
    assert server.answers["b"][0] == 200 and server.reports[0]["ytdlp"]
    # The token of the node is only for the server.
    assert "authorization" not in seen[0].headers


def test_what_it_reports(tmp_path: Path, store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(store, "measure", lambda: (5.0, 90.0))
    server = FakeServer()
    talk(tmp_path, server, store)
    report = server.reports[0]
    assert report["storage"]["free_bytes"] > 0 and report["storage_problem"] is None
    assert (report["disk_ms"], report["disk_mb_s"]) == (5, 90)
    assert min(report["rtt_ms"], report["up_mbit"], report["down_mbit"]) > 0


@pytest.mark.parametrize("status", [401, 404])
def test_a_wrong_token_or_an_old_server(tmp_path: Path, status: int) -> None:
    with pytest.raises(Refused):
        talk(tmp_path, FakeServer(status=status))


@pytest.mark.parametrize(
    "frame",
    [
        b"event: request\ndata: {broken\n\n",
        b"event: request\ndata: []\n\n",
        b'event: request\ndata: {"id": 1, "op": "list"}\n\n',
        b'event: request\ndata: {"id": "a", "op": "get", "offset": -1}\n\n',
        b'event: request\ndata: {"id": "a", "op": "get", "length": "x"}\n\n',
        b"x" * 100_000,
        b'event: request\ndata: {"id": "a", "op": "list", "kind": "data"}\n\n' * 500,
    ],
)
def test_nonsense_ends_the_connection_and_not_the_program(tmp_path: Path, store: Store, frame: bytes) -> None:
    server = FakeServer()

    async def events() -> Any:
        yield b": connected\n\n"
        yield frame
        await asyncio.sleep(5)

    server.events = events  # type: ignore[method-assign]
    with pytest.raises(Nonsense):
        talk(tmp_path, server, store)


def test_it_connects_again(monkeypatch: pytest.MonkeyPatch) -> None:
    waits: list[float] = []
    real: Callable[[float], Any] = asyncio.sleep

    async def sleep(seconds: float) -> None:
        waits.append(seconds)
        if len(waits) == 8:
            raise asyncio.CancelledError
        await real(0)

    def gone(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("gone")

    async def main() -> None:
        monkeypatch.setattr(module.asyncio, "sleep", sleep)
        await Link(Config("http://server", "bd_x"), None, httpx.MockTransport(gone)).run()

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(main())
    assert waits == [1, 2, 4, 8, 15, 30, 30, 30]
