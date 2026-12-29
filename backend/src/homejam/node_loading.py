"""Music through a node (`loading.py` in `node/`): the same downloader as that of the server, only that yt-dlp
runs on the node, and requests to the catalogs. Everything here runs in threads.

A node is somebody else's computer. It can send a wrong song, which nobody can tell, but nothing else: names
of files are made here, sizes have limits, and ffmpeg opens the files like those that users upload."""

import json
import logging
import math
import re
import time
import zlib
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Any

from homejam.config import Settings
from homejam.downloader import (
    LOUDNESS_KEY,
    DownloadError,
    DownloadPacer,
    YtDlpDownloader,
    classify_error,
    is_playable,
)
from homejam.nodes import Answer, NodeError, NodeHub

logger = logging.getLogger(__name__)

# The node says every second that it is still at it.
WAIT_S = 20.0
FETCH_WAIT_S = 30.0
# It also says so when yt-dlp hangs, so everything has an end: a song of 100 MB over a slow line, a question
# that somebody waits for, a page of a catalog.
SONG_S = 20 * 60.0
QUESTION_S = 90.0
FETCH_S = 60.0
MAX_FILE_BYTES = 110 * 1024**2
MAX_HEAD_BYTES = 8 * 1024**2
MAX_RESPONSE_BYTES = 16 * 1024**2
# One line of the event stream of the node, which ends the connection above 64 KB.
MAX_REQUEST_BYTES = 60_000

_FILE_TYPE = re.compile(r"[a-z0-9]{1,5}")
_SAFE_ID = re.compile(r"[A-Za-z0-9_-]{1,32}")

ByteProgress = Callable[[dict[str, Any]], None]


class NodeFailed(DownloadError):
    """It is about the node and not about the song."""

    def __init__(self, detail: str) -> None:
        super().__init__("network_error", detail)


class _TooSlow(Exception):
    """The node is still at it, but nobody waits any longer."""


class _Body:
    """The answer of a node, for a thread. `end` is when it has to be complete."""

    def __init__(self, hub: NodeHub, answer: Answer, end: float) -> None:
        self._hub = hub
        self._chunks = answer.chunks
        self._end = end
        self._rest = bytearray()

    def _more(self) -> bool:
        if time.monotonic() > self._end:
            raise _TooSlow

        async def following(chunks: AsyncIterator[bytes]) -> bytes | None:
            return await anext(chunks, None)

        chunk = self._hub.run(following(self._chunks), WAIT_S)
        if chunk is None:
            return False
        self._rest += chunk
        return True

    def line(self) -> dict[str, Any]:
        searched = 0
        while (end := self._rest.find(b"\n", searched)) < 0:
            searched = len(self._rest)
            if searched > MAX_HEAD_BYTES or not self._more():
                raise NodeFailed("The answer of the node has no end")
        line = bytes(self._rest[:end])
        del self._rest[: end + 1]
        try:
            value = json.loads(line)
        except (ValueError, RecursionError):
            value = None
        if not isinstance(value, dict):
            raise NodeFailed("The node sends something strange")
        return value

    def copy(self, target: Path, size: int) -> None:
        with target.open("wb") as file:
            while size > 0:
                if not self._rest and not self._more():
                    raise NodeFailed("The file of the node is too short")
                part = self._rest[:size]
                file.write(part)
                del self._rest[: len(part)]
                size -= len(part)

    def rest(self, limit: int) -> bytes:
        while self._more():
            if len(self._rest) > limit:
                raise NodeFailed("The answer of the node is too long")
        return bytes(self._rest)


class NodeClient:
    """What a node does for the music."""

    def __init__(self, hub: NodeHub, node_id: int) -> None:
        self._hub = hub
        self._id = node_id

    def fetch(self, method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, bytes]:
        """An `HttpFetch`."""
        request = {
            "method": method,
            "url": url,
            "headers": headers,
            # Not `body`: that is what a node fetches in a request of its own.
            "content": body.decode() if body is not None else None,
        }
        if len(json.dumps(request)) > MAX_REQUEST_BYTES:
            raise OSError("The request is too long for a node")
        try:
            answer, reader = self._ask("fetch", FETCH_WAIT_S, FETCH_S, **request)
            try:
                head = reader.line()
                status, encoding = head.get("status"), head.get("encoding")
                if type(status) is not int or not 100 <= status <= 599:
                    raise NodeFailed(f"The node could not ask: {head.get('error') or head.get('refused')}")
                data = reader.rest(MAX_RESPONSE_BYTES)
            finally:
                self._hub.close(answer)
        except _TooSlow as exc:
            raise ConnectionError("The node takes too long") from exc
        except (NodeError, NodeFailed) as exc:
            raise ConnectionError(str(exc)) from exc
        return status, _unpacked(data, encoding)

    def extract(
        self,
        url: str,
        *,
        fast: bool,
        flat: int | None,
        folder: Path | None,
        progress: ByteProgress | None,
    ) -> dict[str, Any]:
        """What yt-dlp says about `url`. With a `folder` the song is there afterwards."""
        limit = SONG_S if folder is not None else QUESTION_S
        try:
            answer, reader = self._ask(
                "extract", WAIT_S, limit, url=url, fast=fast, flat=flat, download=folder is not None
            )
            try:
                while "progress" in (head := reader.line()):
                    if progress is not None:
                        progress(_status(head["progress"]))
                info = head.get("info")
                if not isinstance(info, dict):
                    raise _error(head)
                if folder is not None:
                    _take_files(reader, info, head, folder)
            finally:
                self._hub.close(answer)
        except _TooSlow as exc:
            if folder is None:
                raise NodeFailed("The node takes too long") from exc
            # Perhaps only this song. When it happens again and again, `Sources.failed` notices.
            raise DownloadError("network_error", "The node takes too long for the song") from exc
        except NodeError as exc:
            raise NodeFailed(str(exc)) from exc
        return info

    def _ask(self, op: str, timeout: float, limit: float, **parameters: Any) -> tuple[Answer, _Body]:
        """`timeout` is for the beginning of the answer, `limit` for all of it."""
        end = time.monotonic() + limit
        answer = self._hub.run(self._hub.request(self._id, op, backup=False, **parameters), timeout)
        if answer.status != 200:
            self._hub.close(answer)
            raise NodeFailed(f"The node answered with status {answer.status}")
        return answer, _Body(self._hub, answer, end)


def _error(head: dict[str, Any]) -> DownloadError:
    message = head.get("error")
    if not isinstance(message, str):
        return NodeFailed(f"The node refuses: {str(head.get('refused'))[:200]}")
    code = "too_large" if head.get("too_large") is True else classify_error(message)
    return DownloadError(code, "The provider could not deliver the track")


def _status(progress: Any) -> dict[str, Any]:
    """As yt-dlp tells its hooks."""
    try:
        done, total = (max(0, int(value)) for value in progress)
    except (ValueError, TypeError, OverflowError):
        raise NodeFailed("The node sends something strange") from None
    return {"status": "downloading", "downloaded_bytes": done, "total_bytes": total}


def _take_files(reader: _Body, info: dict[str, Any], head: dict[str, Any], folder: Path) -> None:
    name, files = info.get("id"), head.get("files")
    if not isinstance(name, str) or not _SAFE_ID.fullmatch(name):
        raise NodeFailed("The node sends a strange id")
    if not isinstance(files, list) or not 1 <= len(files) <= 2:
        raise NodeFailed("The node sends no song")
    paths = []
    for file in files:
        kind, size = (file.get("type"), file.get("size")) if isinstance(file, dict) else (None, None)
        if not isinstance(kind, str) or not _FILE_TYPE.fullmatch(kind):
            raise NodeFailed("The node sends a strange file")
        if type(size) is not int or not 0 < size <= MAX_FILE_BYTES:
            raise NodeFailed("The node sends a file of a strange size")
        path = folder / f"{name}.{kind}"
        if path in paths:
            raise NodeFailed("The node sends the same file twice")
        reader.copy(path, size)
        paths.append(path)
    info["requested_downloads"] = [{"filepath": str(paths[0])}]
    info[LOUDNESS_KEY] = _loudness(head.get("loudness"))


def _loudness(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value) if math.isfinite(value) and -70 <= value <= 10 else None


def _unpacked(data: bytes, encoding: Any) -> bytes:
    if encoding != "gzip":
        if encoding:
            raise ConnectionError("The answer is packed in an unknown way")
        return data
    unpacker = zlib.decompressobj(zlib.MAX_WBITS | 16)
    try:
        plain = unpacker.decompress(data, MAX_RESPONSE_BYTES)
    except zlib.error as exc:
        raise ConnectionError("The answer is damaged") from exc
    if not unpacker.eof:
        raise ConnectionError("The answer is damaged or too large")
    return plain


class NodeDownloader(YtDlpDownloader):
    """Everything as on the server, also what an error means and which client is asked, only that yt-dlp runs
    on the node. Searches on YouTube Music are not for it: `ytmusic.py` spreads those by itself."""

    def __init__(self, settings: Settings, client: NodeClient, pacer: DownloadPacer) -> None:
        super().__init__(settings, pacer=pacer)
        self._client = client

    def _use_fast_client(self) -> bool:
        # The cookies of the server stay there.
        return self._fast_client.usable()

    def _extract(
        self, url: str, options: dict[str, Any], *, download: bool = False, only: type[Any] | None = None
    ) -> dict[str, Any]:
        hooks = options.get("progress_hooks") or [None]
        info = self._client.extract(
            url,
            fast="extractor_args" in options,
            flat=options.get("playlistend"),
            folder=Path(options["outtmpl"]).parent if download else None,
            progress=hooks[0],
        )
        if only is not None:
            entries = [entry for entry in info.get("entries") or [] if isinstance(entry, dict)]
            info["entries"] = [{**entry, "playable": is_playable(entry)} for entry in entries]
        return info
