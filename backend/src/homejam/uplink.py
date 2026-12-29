"""Shares out the upload of a line: whoever listens comes first.

The upload of a home is small. A listener needs little of it for a long time, a download for offline, a backup
or a copy for a node takes everything there is for a short time. So listeners reserve what their song needs
for as long as it lasts, and everything else gets what is left. When there is no room for one more lossless
song, that listener gets AAC. An admin says how fast the line is; without that nothing is held back.

A node that sends songs to listeners has a budget of its own (`node_music.py`)."""

import asyncio
import ipaddress
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy.orm import Session
from starlette.requests import HTTPConnection
from starlette.responses import Response
from starlette.types import Message, Receive, Scope, Send

from homejam.models import get_server_state, set_server_state

STATE_KEY = "uplink_mbit"
# Of the line for listeners. The rest is for others on it, and for songs that load faster than they play.
SHARE = 0.85
# Everything else goes on slowly, also while many listen.
LEAST = 0.1
# Loading ahead, pauses, and a listener who starts a bit later.
GRACE_S = 60.0
AAC_KBPS = 160
FLAC_KBPS = 1000
# Longest wait for one piece, so that nobody thinks that the connection is dead.
MAX_WAIT_S = 10.0


@dataclass
class _Listener:
    song: str
    rate: float
    until: float
    # Players load the beginning of the next song while this one still comes in.
    other_song: str | None = None


def kbps(value: float) -> float:
    """In bytes per second."""
    return value * 1000 / 8


class Budget:
    """Thread-safe. `limit` in bytes per second, None = nobody knows."""

    def __init__(self, limit: float | None = None, clock: Callable[[], float] = time.monotonic) -> None:
        self.limit = limit
        self._clock = clock
        self._lock = threading.Lock()
        self._listeners: dict[str, _Listener] = {}
        self._next_at = 0.0

    def _others(self, who: str) -> float:
        now = self._clock()
        self._listeners = {key: one for key, one in self._listeners.items() if one.until > now}
        return sum(one.rate for key, one in self._listeners.items() if key != who)

    def listeners(self) -> int:
        with self._lock:
            self._others("")
            return len(self._listeners)

    def reserved(self) -> float:
        with self._lock:
            return self._others("")

    def listen(self, who: str, song: str, rate: float, seconds: float, *, must: bool = True) -> bool:
        """`must`: there is nothing smaller, so it goes in any case. A song that has begun goes on."""
        with self._lock:
            others = self._others(who)
            before = self._listeners.get(who)
            goes_on = before is not None and song in (before.song, before.other_song)
            other_song = None
            if before is not None:
                other_song = before.other_song if before.song == song else before.song
            fits = self.limit is None or others + rate <= self.limit * SHARE
            if not (must or goes_on or fits):
                return False
            self._listeners[who] = _Listener(song, rate, self._clock() + seconds + GRACE_S, other_song)
            return True

    def room(self) -> float | None:
        """Bytes per second for everything that nobody listens to."""
        if self.limit is None:
            return None
        return max(self.limit * LEAST, self.limit * SHARE - self.reserved())

    def wait_for(self, size: int) -> float:
        """How long a piece of this size has to wait. It counts as sent."""
        room = self.room()
        if room is None:
            return 0.0
        with self._lock:
            now = self._clock()
            begin = max(self._next_at, now)
            self._next_at = min(begin + size / room, now + MAX_WAIT_S)
            return begin - now

    async def pace(self, size: int) -> None:
        wait = self.wait_for(size)
        if wait > 0:
            await asyncio.sleep(wait)


class Uplink(Budget):
    """The line of the server."""

    def load(self, db: Session) -> None:
        value = get_server_state(db, STATE_KEY)
        self.set_mbit(float(value) if value else None)

    def save(self, db: Session, mbit: float | None) -> None:
        set_server_state(db, STATE_KEY, str(mbit) if mbit is not None else "")
        self.set_mbit(mbit)

    def set_mbit(self, mbit: float | None) -> None:
        self.limit = mbit * 1_000_000 / 8 if mbit else None

    @property
    def mbit(self) -> float | None:
        return round(self.limit * 8 / 1_000_000, 1) if self.limit is not None else None


_AT_HOME = [
    ipaddress.ip_network(network)
    for network in ("127.0.0.0/8", "10.0.0.0/8", "192.168.0.0/16", "::1/128", "fc00::/7", "fe80::/10")
]


def is_at_home(request: HTTPConnection) -> bool:
    """Whoever is in the network of the server does not use its line. Not 172.16.0.0/12: when Docker cannot
    say where a request comes from, it names an address of its own there."""
    try:
        address = ipaddress.ip_address(request.client.host if request.client is not None else "")
    except ValueError:
        return False
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        address = address.ipv4_mapped
    return any(address in network for network in _AT_HOME)


class Paced(Response):
    """Another answer, as fast as the listeners leave room."""

    def __init__(self, inner: Response, budget: Budget) -> None:
        self._inner = inner
        self._budget = budget
        self.status_code = inner.status_code
        self.background = None

    @property
    def headers(self):  # type: ignore[no-untyped-def]
        return self._inner.headers

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        # Otherwise the server in front would send the file by itself, without this.
        scope = {**scope, "extensions": {}}

        async def paced(message: Message) -> None:
            if message["type"] == "http.response.body" and (body := message.get("body")):
                await self._budget.pace(len(body))
            await send(message)

        await self._inner(scope, receive, paced)
