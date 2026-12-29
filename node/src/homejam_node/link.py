"""Connection to the server. The node always calls: it listens to one event stream, does what comes in there,
and brings the answers with requests of its own."""

import asyncio
import contextlib
import json
import logging
import os
import time
from collections.abc import AsyncIterator, Callable, Iterator
from dataclasses import asdict
from functools import partial
from typing import Any

import httpx

from homejam_node import __version__
from homejam_node.config import Config
from homejam_node.delivery import Delivery
from homejam_node.loading import OPS, Loader, ytdlp_version
from homejam_node.music import MusicStore, SongWriter
from homejam_node.store import Store, StoreError, Writer

logger = logging.getLogger(__name__)

RETRY_S = (1, 2, 4, 8, 15, 30)
# A wrong token does not get better by asking often.
REFUSED_RETRY_S = 60
# The server sends a ping every 15 s.
SILENCE_S = 40
PARALLEL = 8
# restic never has more than a handful at once, and music is asked for by the threads of the server. A server
# that sends more, or lines without end, is not ours.
MAX_WAITING = 200
MAX_LINE_BYTES = 64 * 1024

REPORT_S = 60
DISK_S = 3600
SPEED_S = 3 * 3600
PROBE_BYTES = 4 * 1024**2
EXPIRE_S = 6 * 3600


class Refused(Exception):
    """The server does not accept the token, or does not know nodes yet."""


class Nonsense(Exception):
    """The server sends what no server of Homejam sends."""


class Link:
    """`loader` is only there when the node loads music. `transport` replaces the network in tests."""

    def __init__(
        self,
        config: Config,
        store: Store | None,
        transport: httpx.AsyncBaseTransport | None = None,
        loader: Loader | None = None,
        music: MusicStore | None = None,
        delivery: Delivery | None = None,
    ) -> None:
        self._config = config
        self._store = store
        self._music = music
        self._delivery = delivery
        self._loader = loader
        self._slots = asyncio.Semaphore(PARALLEL)
        self._music_slots = asyncio.Semaphore(PARALLEL)
        self._tasks: set[asyncio.Task[None]] = set()
        self._measured: dict[str, float] = {}
        self._last: dict[str, float] = {}
        self._http = httpx.AsyncClient(
            base_url=f"{config.server_url}/api/node",
            headers={"Authorization": f"Bearer {config.token}"},
            # Writing waits for the disk of the server, reading for restic.
            timeout=httpx.Timeout(120, connect=15),
            limits=httpx.Limits(max_connections=2 * PARALLEL + 8),
            transport=transport,
        )

    # --- connection -----------------------------------------------------------------------------------------

    async def run(self) -> None:
        attempt = 0
        try:
            while True:
                started = time.monotonic()
                try:
                    await self._listen()
                except Refused as error:
                    logger.error("%s", error)
                    await asyncio.sleep(REFUSED_RETRY_S)
                    continue
                except Nonsense as error:
                    logger.error("The server sends something strange: %s", error)
                except (httpx.HTTPError, httpx.InvalidURL) as error:
                    logger.warning("No connection to the server: %s", error or type(error).__name__)
                if time.monotonic() - started > 60:
                    attempt = 0
                await asyncio.sleep(RETRY_S[min(attempt, len(RETRY_S) - 1)])
                attempt += 1
        finally:
            await self._http.aclose()
            if self._loader is not None:
                await self._loader.close()

    async def _listen(self) -> None:
        reporting: asyncio.Task[None] | None = None
        try:
            async with self._http.stream(
                "GET", "/events", timeout=httpx.Timeout(15, read=SILENCE_S)
            ) as stream:
                if stream.status_code == 401:
                    raise Refused("The server does not know this NODE_TOKEN. Was the node removed?")
                if stream.status_code == 404:
                    raise Refused("This server does not know nodes yet. Update it.")
                stream.raise_for_status()
                async for event, data in sse_events(lines_of(stream.aiter_bytes())):
                    if reporting is None:
                        logger.info("Connected to the server")
                        reporting = asyncio.create_task(self._report())
                    if event == "request":
                        if len(self._tasks) >= MAX_WAITING:
                            raise Nonsense("too many requests at once")
                        task = asyncio.create_task(self._serve(parse_request(data)))
                        self._tasks.add(task)
                        task.add_done_callback(self._tasks.discard)
        finally:
            # The server has given up on them.
            for task in (*self._tasks, *([reporting] if reporting is not None else [])):
                task.cancel()

    # --- requests of the server -----------------------------------------------------------------------------

    async def _serve(self, request: dict[str, Any]) -> None:
        loader = self._loader if request["op"] in OPS else None
        # A backup and the music never wait for each other: the loader has slots of its own.
        slots = self._music_slots if request["op"].startswith("music_") else self._slots
        async with slots if loader is None else contextlib.nullcontext():
            try:
                if loader is None:
                    await self._answer(request)
                else:
                    async with contextlib.aclosing(loader.answer(request)) as parts:
                        await self._send(request["id"], 200, body=parts)
            except httpx.HTTPError as error:
                logger.warning("The answer did not arrive: %s", error or type(error).__name__)
            except Exception:
                logger.exception("A request of the server failed")
                await self._send(request["id"], 500)

    async def _answer(self, request: dict[str, Any]) -> None:
        exchange, op = request["id"], request["op"]
        if op in OPS:
            # Whoever runs this node does not want it.
            await self._send(exchange, 403)
            return
        if op.startswith("music_"):
            await self._answer_music(exchange, op, request)
            return
        store = self._store
        if store is None:
            await self._send(exchange, 503)
            return
        kind, name = request.get("kind", ""), request.get("name", "")
        try:
            if op == "create":
                await asyncio.to_thread(store.create)
                await self._send(exchange, 200)
            elif op == "list":
                files = await asyncio.to_thread(store.files, kind)
                body = json.dumps([{"name": name, "size": size} for name, size in files]).encode()
                await self._send(exchange, 200, len(body), _once(body))
            elif op == "stat":
                await self._send(exchange, 200, await asyncio.to_thread(store.size, kind, name))
            elif op == "get":
                size, chunks = await asyncio.to_thread(
                    store.read, kind, name, request.get("offset", 0), request.get("length")
                )
                await self._send(exchange, 200, size, _in_thread(chunks))
            elif op == "put":
                await self._store_file(store, exchange, kind, name, request.get("size"))
                await self._send(exchange, 200)
            elif op == "delete":
                await asyncio.to_thread(store.delete, kind, name)
                await self._send(exchange, 200)
            else:
                # A newer server.
                await self._send(exchange, 501)
        except StoreError as error:
            if error.status != 404:
                logger.warning("%s of %s refused: %s", op, kind, error)
            await self._send(exchange, error.status)

    async def _answer_music(self, exchange: str, op: str, request: dict[str, Any]) -> None:
        music = self._music
        if music is None:
            # Whoever runs this node does not want it.
            await self._send(exchange, 403)
            return
        kind, name = request.get("kind", ""), request.get("name", "")
        try:
            if op in ("music_list", "music_find"):
                found = (
                    await asyncio.to_thread(music.listing)
                    if op == "music_list"
                    else await asyncio.to_thread(music.known, _texts(request.get("ids")))
                )
                body = json.dumps(found).encode()
                await self._send(exchange, 200, len(body), _once(body))
            elif op == "music_get":
                size, chunks = await asyncio.to_thread(
                    music.read, name, kind, request.get("offset") or 0, request.get("length")
                )
                await self._send(exchange, 200, size, _in_thread(chunks))
            elif op == "music_put":
                path, sha256 = _texts([request.get("path"), request.get("sha256")])
                writer = await asyncio.to_thread(
                    music.writer, name, kind, path, request.get("size") or 0, sha256
                )
                await self._receive(exchange, writer)
                await self._send(exchange, 200)
            elif op == "music_drop":
                forget = request.get("forget") is True
                await asyncio.to_thread(partial(music.delete, name, kind, forget=forget))
                await self._send(exchange, 200)
            elif op == "music_key" and self._delivery is not None:
                (self._delivery.key,) = _texts([request.get("key")])
                await self._send(exchange, 200)
            else:
                await self._send(exchange, 501)
        except StoreError as error:
            if error.status != 404:
                logger.warning("%s refused: %s", op, error)
            await self._send(exchange, error.status)

    async def _store_file(self, store: Store, exchange: str, kind: str, name: str, size: int | None) -> None:
        await self._receive(exchange, await asyncio.to_thread(store.writer, kind, name, size))

    async def _receive(self, exchange: str, writer: Writer | SongWriter) -> None:
        try:
            async with self._http.stream("GET", f"/requests/{exchange}/body") as response:
                response.raise_for_status()
                async for chunk in response.aiter_bytes(1024**2):
                    await asyncio.to_thread(writer.write, chunk)
            await asyncio.to_thread(writer.finish)
        finally:
            await asyncio.to_thread(writer.discard)

    async def _send(
        self, exchange: str, status: int, size: int | None = None, body: AsyncIterator[bytes] | None = None
    ) -> None:
        parameters = {"status": status} if size is None else {"status": status, "size": size}
        response = await self._http.post(f"/requests/{exchange}/answer", params=parameters, content=body)
        # 410: nobody waits for it any more, for example because the backup was paused.
        if response.status_code != 410:
            response.raise_for_status()

    # --- reports --------------------------------------------------------------------------------------------

    async def _report(self) -> None:
        while True:
            try:
                response = await self._http.post("/report", json=await self._state())
                response.raise_for_status()
            except httpx.HTTPError as error:
                logger.info("Report not sent: %s", error or type(error).__name__)
            except Exception:
                logger.exception("The report failed")
            await asyncio.sleep(REPORT_S)

    async def _state(self) -> dict[str, Any]:
        state: dict[str, Any] = {"version": __version__}
        if self._loader is not None:
            state["ytdlp"] = ytdlp_version()
        if self._store is not None:
            state["storage_problem"] = await asyncio.to_thread(self._store.problem)
            if state["storage_problem"] is None:
                if self._due("expire", EXPIRE_S):
                    await asyncio.to_thread(self._store.expire)
                state["storage"] = asdict(await asyncio.to_thread(self._store.usage))
        if self._music is not None:
            state["music"] = await self._music_state(self._music)
        # Busy: the values would say more about the backup than about the line and the disk.
        if not self._tasks:
            state["rtt_ms"] = await self._ping()
        if not self._tasks and state.get("storage") is not None and self._due("disk", DISK_S):
            assert self._store is not None
            measured = await asyncio.to_thread(self._store.measure)
            if measured is not None:
                state["disk_ms"], state["disk_mb_s"] = measured
        if not self._tasks and self._due("speed", SPEED_S):
            state["up_mbit"], state["down_mbit"] = await self._speed()
        return state

    async def _music_state(self, music: MusicStore) -> dict[str, Any]:
        state: dict[str, Any] = {
            "takes": self._config.keep_music,
            "library": self._config.library is not None,
            "url": self._config.public_url if self._delivery is not None else None,
            "problem": await asyncio.to_thread(music.problem),
        }
        if state["problem"] is None:
            if self._due("expire_music", EXPIRE_S):
                await asyncio.to_thread(music.expire)
            usage = await asyncio.to_thread(music.usage)
            state["storage"] = asdict(usage) if usage is not None else None
        return state

    def _due(self, what: str, interval: float) -> bool:
        now, last = time.monotonic(), self._last.get(what)
        if last is not None and now - last < interval:
            return False
        self._last[what] = now
        return True

    async def _ping(self) -> float:
        """The second one: the first may have to open a connection."""
        elapsed = 0.0
        for _ in range(2):
            start = time.perf_counter()
            (await self._http.get("/ping")).raise_for_status()
            elapsed = time.perf_counter() - start
        return elapsed * 1000

    async def _speed(self) -> tuple[float, float]:
        """Mbit/s to the server and from it."""
        start = time.perf_counter()
        (await self._http.get("/probe", params={"size": PROBE_BYTES})).raise_for_status()
        down = time.perf_counter() - start
        data = os.urandom(PROBE_BYTES)
        start = time.perf_counter()
        (await self._http.post("/probe", content=data)).raise_for_status()
        up = time.perf_counter() - start
        bits = PROBE_BYTES * 8 / 1000**2
        return bits / up, bits / down


def parse_request(data: str) -> dict[str, Any]:
    try:
        request = json.loads(data)
        texts = [request["id"], request["op"], request.get("kind", ""), request.get("name", "")]
        numbers = [request.get(key) for key in ("size", "offset", "length")]
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
        raise Nonsense("a request that cannot be read") from None
    if not all(isinstance(text, str) for text in texts):
        raise Nonsense("a request that cannot be read")
    if not all(number is None or (type(number) is int and number >= 0) for number in numbers):
        raise Nonsense("a request that cannot be read")
    checked: dict[str, Any] = request
    return checked


def _texts(values: Any) -> list[str]:
    if not isinstance(values, list) or not all(isinstance(value, str) for value in values):
        raise StoreError(400, "a request that cannot be read")
    return values


async def _once(body: bytes) -> AsyncIterator[bytes]:
    yield body


async def _in_thread(chunks: Iterator[bytes]) -> AsyncIterator[bytes]:
    """The disk may be slow, and the connection must not wait for it."""
    following: Callable[[], bytes | None] = lambda: next(chunks, None)  # noqa: E731
    while (chunk := await asyncio.to_thread(following)) is not None:
        yield chunk


async def lines_of(chunks: AsyncIterator[bytes]) -> AsyncIterator[str]:
    rest = b""
    async for chunk in chunks:
        *lines, rest = (rest + chunk).split(b"\n")
        if len(rest) > MAX_LINE_BYTES or any(len(line) > MAX_LINE_BYTES for line in lines):
            raise Nonsense("a line without an end")
        for line in lines:
            yield line.removesuffix(b"\r").decode(errors="replace")


async def sse_events(lines: AsyncIterator[str]) -> AsyncIterator[tuple[str | None, str]]:
    """Events of a stream; comments come as an event without a name."""
    name: str | None = None
    data: list[str] = []
    async for line in lines:
        if line.startswith(":"):
            yield None, line[1:].strip()
        elif not line:
            if data:
                yield name or "message", "\n".join(data)
            name, data = None, []
        else:
            field, _, value = line.partition(":")
            value = value.removeprefix(" ")
            if field == "event":
                name = value
            elif field == "data":
                data.append(value)
