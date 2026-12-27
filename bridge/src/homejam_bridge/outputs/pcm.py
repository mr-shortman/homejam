"""One stream of raw audio for snapserver, sent at the speed of the music.

snapserver connects to the port of the stream, or reads from a FIFO in a folder that both see. It would
take many seconds of audio in advance, and a pause or skip would be heard that much later, so the pace is kept
here.
"""

from __future__ import annotations

import asyncio
import fcntl
import logging
import os
import stat
import termios
from collections.abc import Callable
from contextlib import suppress
from urllib.parse import quote

from homejam_bridge.outputs.base import OutputError, Status
from homejam_bridge.outputs.mixer import CHUNK_MS, SAMPLE_RATE, Mixer, Source, remember

logger = logging.getLogger(__name__)

# snapserver reads 20 ms (`CHUNK_MS`) at once. Only whole pieces are sent, so that samples stay in step.
SAMPLE_FORMAT = f"{SAMPLE_RATE}:16:2"
# How much is sent in advance, for short delays on this computer. A pause is heard that much later.
LEAD_S = 0.06
FIFO_WAIT_S = 0.005


class FifoWriter:
    """The part of a `StreamWriter` that `PcmStream` needs, for a FIFO that snapserver has made."""

    def __init__(self, path: str) -> None:
        # Also for reading: only for writing it needs a reader, and snapserver looks for a writer only for a
        # moment every 100 ms. When snapserver is gone, writing therefore just stops without an error.
        self._fd: int | None = os.open(path, os.O_RDWR | os.O_NONBLOCK)
        self._data = bytearray()
        if not stat.S_ISFIFO(os.fstat(self._fd).st_mode):
            self.close()
            raise OSError(f"{path} is not a FIFO")

    def is_at(self, path: str) -> bool:
        return self._fd is not None and os.path.samestat(os.fstat(self._fd), os.stat(path))

    def write(self, data: bytes) -> None:
        self._data += data

    async def drain(self) -> None:
        while self._data:
            try:
                written = os.write(self._open_fd(), self._data)
            except BlockingIOError:
                await asyncio.sleep(FIFO_WAIT_S)
            else:
                del self._data[:written]

    async def taken(self) -> None:
        """Wait until snapserver has read everything."""
        while any(fcntl.ioctl(self._open_fd(), termios.FIONREAD, bytes(4))):
            await asyncio.sleep(FIFO_WAIT_S)

    def _open_fd(self) -> int:
        # The number may already belong to another file.
        if self._fd is None:
            raise OSError("the FIFO is closed")
        return self._fd

    def close(self) -> None:
        if self._fd is not None:
            os.close(self._fd)
            self._fd = None


class PcmStream:
    """`changed` is called when the status changed without a call from outside.

    `buffer_ms` is the time from snapserver to the ear.
    """

    def __init__(self, changed: Callable[[], None], buffer_ms: int) -> None:
        self.status: Status | None = None
        # What snapserver has to open, its name and format follow.
        self.uri = ""
        self._changed = changed
        self._delay_ms = buffer_ms + round(LEAD_S * 1000)
        self._server: asyncio.Server | None = None
        self._fifo: str | None = None
        self._writer: asyncio.StreamWriter | FifoWriter | None = None
        self._connected = asyncio.Event()
        self._task: asyncio.Task[None] | None = None
        self._mixer: Mixer | None = None
        self._sent_ms = 0
        # By key; the tracks that can be heard or come next.
        self._sources: dict[str, Source] = {}
        self._next: tuple[Source, int] | None = None
        # Track and position while nothing is sent.
        self._resting: tuple[str, int] = ("", 0)
        # Time at which the audio sent so far ends. Belongs to the connection, not to the track.
        self._lasts_until = 0.0
        # Since when a piece of audio is ready that snapserver has not taken yet.
        self._offered_at: float | None = None

    # --- connection -----------------------------------------------------------------------------------

    async def open(self, host: str) -> None:
        """Listen on a free port of the own address `host`."""
        try:
            self._server = await asyncio.start_server(self._accept, host, 0)
        except OSError as error:
            raise OutputError(f"no port for the audio: {error}") from error
        self.uri = f"tcp://{host}:{self._server.sockets[0].getsockname()[1]}?mode=client"

    def use_fifo(self, path: str) -> None:
        """Write to this FIFO instead. snapserver makes it when it opens `uri`; `connect` comes after that."""
        self._fifo = path
        self.uri = f"pipe://{quote(path)}?mode=create"

    def connect(self) -> None:
        """snapserver has opened `uri`. It connects by itself to a port, but a FIFO has to be opened here."""
        if self._fifo is None:
            return
        try:
            if isinstance(self._writer, FifoWriter) and self._writer.is_at(self._fifo):
                return
            self._use(FifoWriter(self._fifo))
        except FileNotFoundError as error:
            raise OutputError(
                f"snapserver has made {self._fifo}, but it is not here: both need the same folder"
            ) from error
        except OSError as error:
            raise OutputError(f"FIFO for the audio: {error}") from error

    async def _accept(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self._use(writer)
        with suppress(OSError):
            # snapserver never sends anything; this ends with the connection.
            while await reader.read(1024):
                pass
        self._disconnected(writer)

    def _use(self, writer: asyncio.StreamWriter | FifoWriter) -> None:
        if self._writer is not None:
            self._writer.close()
        self._writer = writer
        self._lasts_until = 0.0
        self._connected.set()

    def _disconnected(self, writer: asyncio.StreamWriter | FifoWriter) -> None:
        writer.close()
        if self._writer is writer:
            self._writer = None
            self._connected.clear()

    async def close(self) -> None:
        await self._halt()
        self.status = None
        if self._server is not None:
            self._server.close()
        if self._writer is not None:
            self._disconnected(self._writer)

    @property
    def ignored_s(self) -> float:
        """For how long snapserver has not taken the audio that is ready."""
        if self._offered_at is None:
            return 0.0
        return asyncio.get_running_loop().time() - self._offered_at

    # --- playing --------------------------------------------------------------------------------------

    @property
    def heard(self) -> tuple[str, int]:
        """Key and position of the track that can be heard now. After a pause everything that was sent is
        still played."""
        if self._mixer is None:
            return self._resting
        delay_ms = self._delay_ms if self.status is Status.PLAYING else 0
        return self._mixer.at(max(0, self._sent_ms - delay_ms))

    async def load(self, source: Source, position_ms: int) -> None:
        self._sources = {source.key: source}
        self._next = None
        await self._start(source.key, position_ms)

    async def set_next(self, source: Source | None, fade_ms: int) -> None:
        self._next = (source, fade_ms) if source is not None else None
        if source is not None:
            remember(self._sources, source.key, source, self.heard[0])
        if self._mixer is not None:
            await self._mixer.set_next(source, fade_ms)

    async def play(self) -> None:
        if self.status is Status.PAUSED:
            await self._start(*self.heard)

    async def pause(self) -> None:
        if self.status in (Status.LOADING, Status.PLAYING):
            self.status = Status.PAUSED
            await self._halt()

    async def seek(self, position_ms: int) -> None:
        key = self.heard[0]
        if self.status is Status.PAUSED:
            self._resting = key, position_ms
        else:
            await self._start(key, position_ms)

    async def _start(self, key: str, position_ms: int) -> None:
        await self._halt()
        self._resting = key, position_ms
        self.status = Status.LOADING
        self._mixer = mixer = Mixer(self._sources[key], position_ms)
        self._sent_ms = 0
        if self._next is not None and self._next[0].key != key:
            await mixer.set_next(*self._next)
        self._task = asyncio.create_task(self._run(mixer))

    async def _halt(self) -> None:
        """What was sent is still heard, so the position is the one behind it."""
        task, self._task = self._task, None
        if task is not None:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
        mixer, self._mixer = self._mixer, None
        if mixer is not None:
            self._resting = mixer.at(self._sent_ms)
            await mixer.close()

    async def _run(self, mixer: Mixer) -> None:
        while (chunk := await mixer.read()) is not None:
            self._offered_at = asyncio.get_running_loop().time()
            try:
                await self._send(chunk)
            finally:
                self._offered_at = None
        self._sent_ms = mixer.read_ms
        self.status = Status.ERROR if mixer.failed else Status.ENDED
        self._changed()

    async def _send(self, chunk: bytes) -> None:
        clock = asyncio.get_running_loop().time
        while True:
            await self._connected.wait()
            writer = self._writer
            if writer is None:
                continue
            early = self._lasts_until - LEAD_S - clock()
            if early > 0:
                await asyncio.sleep(early)
            try:
                writer.write(chunk)
                self._lasts_until = max(self._lasts_until, clock()) + CHUNK_MS / 1000
                self._sent_ms += CHUNK_MS
                await writer.drain()
                if self.status is Status.LOADING and isinstance(writer, FifoWriter):
                    await writer.taken()
            except OSError:
                self._disconnected(writer)
            break
        if self.status is Status.LOADING:
            self.status = Status.PLAYING
            self._changed()
