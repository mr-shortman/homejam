"""Nodes: small programs elsewhere that keep encrypted backups and load music (`node/`).

A node always calls, so nobody has to open a port where it stands. It keeps one event stream open; when the
server wants something, it sends a request through the stream, and the node fetches the body or brings the
answer with a request of its own. `NodeHub` pairs the two. All of that is on the event loop.

The hub also knows how fast the nodes are, and `problems` says what an admin should look at. "Slow" compares
a node with itself: a Raspberry Pi behind a slow line is not a problem, one that became slow is."""

from __future__ import annotations

import asyncio
import logging
import secrets
import statistics
import time
from collections import Counter
from collections.abc import AsyncIterator, Callable, Coroutine, Sequence
from concurrent.futures import CancelledError
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from typing import Any, Literal

from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, sessionmaker

from homejam.events import Event, EventBus, changed
from homejam.models import BackupRun, Node, NodeSample, utcnow
from homejam.uplink import Budget

logger = logging.getLogger(__name__)

# No byte in either direction for this long. A disk that sleeps needs ten seconds to wake up.
IDLE_S = 120
# It reports every minute, and measures for a while before some reports.
SILENT_S = 180
QUEUED_CHUNKS = 8
SAMPLE_INTERVAL = timedelta(minutes=10)
SAMPLE_RETENTION = timedelta(days=30)

# Short failures of a line are normal.
OFFLINE_AFTER = timedelta(minutes=15)
BACKUP_MAX_AGE = timedelta(days=3)
PAUSE_MAX_AGE = timedelta(days=7)
MIN_FREE_BYTES = 2 * 1024**3
# What counts as normal, and how many values make a judgement.
NORM_PERIOD = timedelta(days=14)
MIN_VALUES = 12
RECENT_VALUES = 3
SLOWER = 3
# Below these nobody notices a difference.
HARMLESS_RTT_MS = 300
HARMLESS_MBIT = 20
HARMLESS_DISK_MS = 100
HARMLESS_DISK_MB_S = 40

MAX_NUMBER = 2**53


class NodeError(Exception):
    """The node did not do it. `status` as in HTTP."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


class Storage(BaseModel):
    total_bytes: int = Field(ge=0, le=MAX_NUMBER)
    # What backups may still take: with a limit less than what the disk has.
    free_bytes: int = Field(ge=0, le=MAX_NUMBER)
    used_bytes: int = Field(ge=0, le=MAX_NUMBER)
    # Deleted files that are kept for a while; part of `used_bytes`.
    deleted_bytes: int = Field(default=0, ge=0, le=MAX_NUMBER)


class MusicReport(BaseModel):
    """What the node does with songs that can be played (`node_music.py`)."""

    # Which songs it takes: whoever runs it decides. null: it stores none.
    takes: Literal["all", "own"] | None = None
    storage: Storage | None = None
    problem: str | None = Field(default=None, max_length=50)
    # It also reads the folder of another Homejam server.
    library: bool = False
    # Where listeners reach it.
    url: str | None = Field(default=None, max_length=300, pattern=r"^https://[A-Za-z0-9.-]+(:\d{1,5})?$")


class Report(BaseModel):
    """What a node says about itself every minute. Values are null while it is busy or has none yet."""

    version: str = Field(max_length=50)
    # null: it has no folder for backups, or the folder is not there.
    storage: Storage | None = None
    storage_problem: str | None = Field(default=None, max_length=50)
    rtt_ms: float | None = Field(default=None, ge=0, le=MAX_NUMBER)
    up_mbit: float | None = Field(default=None, ge=0, le=MAX_NUMBER)
    down_mbit: float | None = Field(default=None, ge=0, le=MAX_NUMBER)
    disk_ms: float | None = Field(default=None, ge=0, le=MAX_NUMBER)
    disk_mb_s: float | None = Field(default=None, ge=0, le=MAX_NUMBER)
    # The version of its yt-dlp. null: whoever runs it does not want that it loads music.
    ytdlp: str | None = Field(default=None, max_length=50)
    # null: it has nothing to do with songs, or is too old for that.
    music: MusicReport | None = None


@dataclass
class Exchange:
    """One request to a node and its answer."""

    id: str
    node_id: int
    body: AsyncIterator[bytes] | None
    started: asyncio.Future[tuple[int, int | None]]
    chunks: asyncio.Queue[bytes | None] = field(default_factory=lambda: asyncio.Queue(QUEUED_CHUNKS))
    touched: float = field(default_factory=time.monotonic)
    # Part of a backup. Music would make its speed and its errors wrong.
    backup: bool = True
    # The one who asked is gone.
    closed: bool = False
    error: NodeError | None = None

    def fail(self, error: NodeError) -> None:
        self.error = self.error or error
        if not self.started.done():
            self.started.set_exception(self.error)
        self.close()

    def close(self) -> None:
        """Whoever waits on the queue goes on and sees that it is over."""
        self.closed = True
        while not self.chunks.empty():
            self.chunks.get_nowait()
        self.chunks.put_nowait(None)


@dataclass(frozen=True)
class Answer:
    status: int
    size: int | None
    chunks: AsyncIterator[bytes]
    # For an answer that nobody reads to the end.
    close: Callable[[], None]


class NodeHub:
    def __init__(self, sessions: sessionmaker[Session], events: EventBus, node_events: EventBus) -> None:
        self._sessions = sessions
        self._events = events
        # Requests to the nodes; a "user id" there is the id of a node.
        self._node_events = node_events
        self._exchanges: dict[str, Exchange] = {}
        self._connections: dict[int, object] = {}
        self._reports: dict[int, Report] = {}
        self._reported_at: dict[int, float] = {}
        self._sampled_at: dict[int, datetime] = {}
        self.disconnected_at: dict[int, float] = {}
        # Why a node is not to be trusted any more: it handed out something no honest one has.
        self.hostile: dict[int, str] = {}
        # Bytes that backups moved, for the speed.
        self.moved: Counter[int] = Counter()
        # The last refusal, because restic only knows that something failed.
        self.refusals: dict[int, int] = {}
        # The backups look whether there is something to do now.
        self.wake: Callable[[], None] = lambda: None
        # Bytes per second for backups to a node. Counts at once, also for one that runs.
        self.limits: dict[int, float] = {}
        self._next_at: dict[int, float] = {}
        # The line of the server, for what goes to nodes in other places. Listeners come first.
        self.uplink = Budget()
        # Nodes next to the server.
        self.near: set[int] = set()
        self._loop: asyncio.AbstractEventLoop | None = None

    # --- connection -----------------------------------------------------------------------------------------

    def connect(self, node_id: int) -> object:
        connection = object()
        self._loop = asyncio.get_running_loop()
        self._connections[node_id] = connection
        self.disconnected_at.pop(node_id, None)
        self.publish()
        return connection

    def disconnect(self, node_id: int, connection: object) -> None:
        # An old stream may end after the new one began.
        if self._connections.get(node_id) is not connection:
            return
        self._gone(node_id)

    def _gone(self, node_id: int) -> None:
        self._connections.pop(node_id, None)
        self.disconnected_at[node_id] = time.monotonic()
        for exchange in list(self._exchanges.values()):
            if exchange.node_id == node_id:
                exchange.fail(NodeError(502, "The node is gone"))
        self.publish()

    def forget(self, node_id: int) -> None:
        """It was removed, or has another token. Thread-safe."""
        if self._loop is not None and not self._loop.is_closed():
            self._loop.call_soon_threadsafe(self._forget, node_id)

    def _forget(self, node_id: int) -> None:
        self._node_events.close_streams(node_id)
        if node_id in self._connections:
            self._gone(node_id)
        self._reports.pop(node_id, None)
        self._sampled_at.pop(node_id, None)

    def connection_of(self, node_id: int) -> object | None:
        """Another one after every interruption."""
        return self._connections.get(node_id)

    def online(self, node_id: int) -> bool:
        return node_id in self._connections

    def alive(self, node_id: int) -> bool:
        """Online, and heard of lately: after a power cut the connection seems to be there for a while."""
        reported = self._reported_at.get(node_id)
        return self.online(node_id) and reported is not None and time.monotonic() - reported < SILENT_S

    def publish(self) -> None:
        """Tells the admins, and nobody else, that something about the nodes changed. Thread-safe."""
        self.wake()
        self._events.publish(replace(changed("devices"), user_id=0))

    def tell_listeners(self) -> None:
        """Whether a node can send them songs is a part of what an app knows about its user. Thread-safe."""
        self._events.publish(changed("me"))

    # --- requests -------------------------------------------------------------------------------------------

    async def request(
        self,
        node_id: int,
        op: str,
        *,
        body: AsyncIterator[bytes] | None = None,
        backup: bool = True,
        **parameters: Any,
    ) -> Answer:
        """The answer as soon as it begins. It has to be read to the end or closed."""
        if not self.online(node_id):
            raise NodeError(503, "The node is not connected")
        exchange = Exchange(
            secrets.token_urlsafe(18),
            node_id,
            body,
            asyncio.get_running_loop().create_future(),
            backup=backup,
        )
        self._exchanges[exchange.id] = exchange
        try:
            self._node_events.publish(
                Event("request", {"id": exchange.id, "op": op, **parameters}, user_id=node_id)
            )
            while not exchange.started.done():
                await asyncio.wait({exchange.started}, timeout=5)
                if not exchange.started.done() and time.monotonic() - exchange.touched > IDLE_S:
                    raise NodeError(504, "The node does not answer")
            status, size = exchange.started.result()
        except BaseException:
            self._drop(exchange)
            raise
        if backup and status >= 400 and status != 404:
            self.refusals[node_id] = status
        return Answer(status, size, self._read(exchange), lambda: self._drop(exchange))

    def run[T](self, work: Coroutine[Any, Any, T], timeout: float) -> T:
        """For threads: does it on the event loop and waits for the result."""
        loop = self._loop
        if loop is None or loop.is_closed():
            work.close()
            raise NodeError(503, "The node is not connected")
        waiting = asyncio.run_coroutine_threadsafe(work, loop)
        try:
            return waiting.result(timeout)
        except TimeoutError:
            waiting.cancel()
            raise NodeError(504, "The node does not answer") from None
        except CancelledError:
            raise NodeError(503, "The server stops") from None

    def close(self, answer: Answer) -> None:
        """For threads."""
        if self._loop is not None and not self._loop.is_closed():
            self._loop.call_soon_threadsafe(answer.close)

    async def _read(self, exchange: Exchange) -> AsyncIterator[bytes]:
        try:
            while True:
                try:
                    chunk = await asyncio.wait_for(exchange.chunks.get(), IDLE_S)
                except TimeoutError:
                    raise NodeError(504, "The node does not go on") from None
                if chunk is None:
                    break
                yield chunk
            if exchange.error is not None:
                raise exchange.error
        finally:
            self._drop(exchange)

    def _drop(self, exchange: Exchange) -> None:
        exchange.close()
        self._exchanges.pop(exchange.id, None)

    def _exchange(self, node_id: int, exchange_id: str) -> Exchange:
        exchange = self._exchanges.get(exchange_id)
        if exchange is None or exchange.node_id != node_id or exchange.closed:
            raise NodeError(410, "Nobody waits for this any more")
        exchange.touched = time.monotonic()
        return exchange

    def body(self, node_id: int, exchange_id: str) -> AsyncIterator[bytes]:
        """What belongs to a request, for the node. Only once."""
        exchange = self._exchange(node_id, exchange_id)
        body, exchange.body = exchange.body, None
        if body is None:
            raise NodeError(410, "This request has no body")

        async def chunks() -> AsyncIterator[bytes]:
            try:
                async for chunk in body:
                    await self._pace(node_id, len(chunk))
                    exchange.touched = time.monotonic()
                    if exchange.backup:
                        self.moved[node_id] += len(chunk)
                    yield chunk
            except NodeError as exc:
                # restic ended, for example because of a pause. The node gets a file that is too short.
                exchange.fail(exc)

        return chunks()

    async def _pace(self, node_id: int, size: int) -> None:
        if node_id not in self.near:
            await self.uplink.pace(size)
        limit = self.limits.get(node_id)
        if limit is None:
            return
        now = time.monotonic()
        begin = max(self._next_at.get(node_id, now), now)
        self._next_at[node_id] = begin + size / limit
        await asyncio.sleep(begin - now)

    async def answer(
        self, node_id: int, exchange_id: str, status: int, size: int | None, chunks: AsyncIterator[bytes]
    ) -> None:
        exchange = self._exchange(node_id, exchange_id)
        if exchange.started.done():
            raise NodeError(410, "There is an answer already")
        exchange.started.set_result((status, size))
        try:
            async for chunk in chunks:
                if not chunk:
                    continue
                exchange.touched = time.monotonic()
                async with asyncio.timeout(IDLE_S):
                    await exchange.chunks.put(chunk)
                if exchange.backup:
                    self.moved[node_id] += len(chunk)
                if exchange.closed:
                    raise NodeError(410, "Nobody waits for this any more")
        except NodeError:
            raise
        except BaseException:
            exchange.fail(NodeError(502, "The answer of the node broke off"))
            self._exchanges.pop(exchange_id, None)
            raise
        if not exchange.closed:
            async with asyncio.timeout(IDLE_S):
                await exchange.chunks.put(None)

    # --- how it is ------------------------------------------------------------------------------------------

    def report_of(self, node_id: int) -> Report | None:
        return self._reports.get(node_id)

    def report(self, node_id: int, report: Report, *, busy: bool, now: datetime | None = None) -> None:
        """Runs in a thread."""
        now = now or utcnow()
        before = self._reports.get(node_id)
        self._reported_at[node_id] = time.monotonic()
        if busy:
            # The line is full with the backup, that says nothing about it.
            report = report.model_copy(
                update=dict.fromkeys(("rtt_ms", "up_mbit", "down_mbit", "disk_ms", "disk_mb_s"))
            )
        self._reports[node_id] = report
        if (
            before is None
            or (before.storage is None) != (report.storage is None)
            or before.ytdlp != report.ytdlp
            or (before.music is None) != (report.music is None)
        ):
            self.publish()
        measured = report.up_mbit is not None or report.disk_mb_s is not None
        last = self._sampled_at.get(node_id)
        if last is not None and now - last < SAMPLE_INTERVAL and not measured:
            return
        self._sampled_at[node_id] = now
        with self._sessions() as db:
            db.add(
                NodeSample(
                    node_id=node_id,
                    at=now,
                    rtt_ms=report.rtt_ms,
                    up_mbit=report.up_mbit,
                    down_mbit=report.down_mbit,
                    disk_ms=report.disk_ms,
                    disk_mb_s=report.disk_mb_s,
                    free_bytes=report.storage.free_bytes if report.storage is not None else None,
                )
            )
            db.commit()


def clean_up(db: Session, now: datetime) -> None:
    db.execute(delete(NodeSample).where(NodeSample.at < now - SAMPLE_RETENTION))
    db.commit()


# --- what an admin should look at ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Speeds:
    """The median of the last values of a node."""

    rtt_ms: float | None
    up_mbit: float | None
    down_mbit: float | None
    disk_ms: float | None
    disk_mb_s: float | None
    slow: tuple[str, ...]


def speeds(db: Session, node_id: int, now: datetime) -> Speeds:
    rows = db.scalars(
        select(NodeSample)
        .where(NodeSample.node_id == node_id, NodeSample.at > now - NORM_PERIOD)
        .order_by(NodeSample.at)
    ).all()
    recent: dict[str, float | None] = {}
    slow = []
    for name, problem, harmless, more_is_better in (
        ("rtt_ms", "slow_connection", HARMLESS_RTT_MS, False),
        ("up_mbit", "slow_connection", HARMLESS_MBIT, True),
        ("down_mbit", "slow_connection", HARMLESS_MBIT, True),
        ("disk_ms", "slow_disk", HARMLESS_DISK_MS, False),
        ("disk_mb_s", "slow_disk", HARMLESS_DISK_MB_S, True),
    ):
        values = [value for row in rows if (value := getattr(row, name)) is not None]
        last = values[-RECENT_VALUES:]
        recent[name] = statistics.median(last) if last else None
        if is_slow(values, harmless, more_is_better=more_is_better) and problem not in slow:
            slow.append(problem)
    return Speeds(**recent, slow=tuple(slow))


def is_slow(values: Sequence[float], harmless: float, *, more_is_better: bool) -> bool:
    if len(values) < MIN_VALUES + RECENT_VALUES:
        return False
    recent, norm = statistics.median(values[-RECENT_VALUES:]), statistics.median(values[:-RECENT_VALUES])
    if more_is_better:
        return recent < harmless and recent * SLOWER < norm
    return recent > harmless and recent > norm * SLOWER


def last_runs(db: Session, node_id: int) -> tuple[BackupRun | None, BackupRun | None]:
    """The last one that ended, and the last one with every file. By the id: the clock may have been wrong."""
    ended = select(BackupRun).where(BackupRun.node_id == node_id, BackupRun.status != "running")
    last = db.scalar(ended.order_by(BackupRun.id.desc()).limit(1))
    complete = ended.where(BackupRun.status == "done", ~BackupRun.unreadable)
    return last, db.scalar(complete.order_by(BackupRun.id.desc()).limit(1))


# After these nobody can tell whether the older backups are still there.
_LOST = ("backup_gone", "other_key", "untrusted", "damaged")


def has_copy(node: Node, last: BackupRun | None, done: BackupRun | None, report: Report | None) -> bool:
    """Whether everything could be brought back from this node, as far as anybody knows."""
    if done is None or node.last_check_ok is False:
        return False
    if report is not None and report.storage_problem is not None:
        return False
    return not (last is not None and last.status == "failed" and last.error_code in _LOST)


def problems(
    node: Node,
    *,
    online: bool,
    report: Report | None,
    slow: Sequence[str],
    last: BackupRun | None,
    done: BackupRun | None,
    now: datetime,
    loads_nothing: bool = False,
) -> list[str]:
    """Codes for the app, the most important first. A node that never connected is still being set up."""
    if node.last_seen_at is None:
        return []
    found = []
    if not online and node.last_seen_at < now - OFFLINE_AFTER:
        found.append("offline")
    if node.last_check_ok is False:
        found.append("damaged")
    if online and report is not None:
        if report.storage_problem is not None:
            found.append("storage_gone")
        elif report.storage is not None and report.storage.free_bytes < MIN_FREE_BYTES:
            found.append("storage_full")
    keeps_backups = done is not None or (report is not None and report.storage is not None)
    if last is not None and last.status == "failed":
        found.append("backup_failed")
    if last is not None and last.status == "done" and last.unreadable:
        found.append("files_missing")
    if node.paused_at is not None:
        if node.paused_at < now - PAUSE_MAX_AGE:
            found.append("paused_long")
    elif keeps_backups:
        since = done.finished_at if done is not None and done.finished_at is not None else node.created_at
        if since < now - BACKUP_MAX_AGE:
            found.append("backup_old")
    if loads_nothing:
        found.append("loads_nothing")
    if online:
        found.extend(slow)
    return found


async def read_all(answer: Answer, limit: int = 32 * 1024**2) -> bytes:
    data = bytearray()
    async for chunk in answer.chunks:
        data += chunk
        if len(data) > limit:
            answer.close()
            raise NodeError(502, "The answer of the node is too long")
    return bytes(data)
