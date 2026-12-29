"""Fetches music for the server through the line of this node: songs and lists with yt-dlp, and requests to
the catalogs of YouTube Music and Spotify. So the work and the limits of these services are shared.

The server says what to fetch, but only within what is written here: a server somebody took over must not be
able to use the node as a way into the network it stands in, or to any other address.

An answer is a line of JSON, for a song after lines with the progress, and then the raw bytes. What went
wrong is told in the words of yt-dlp; the server knows what they mean."""

import asyncio
import contextlib
import importlib.metadata
import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
import threading
from collections.abc import AsyncGenerator, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

logger = logging.getLogger(__name__)

OPS = ("extract", "fetch")
# Songs and lists at the same time, and requests to the catalogs.
EXTRACTS = 3
FETCHES = 8
# Unfinished files lie in memory. The server loads longer recordings itself.
MAX_SONG_BYTES = 100 * 1024**2
MAX_RESPONSE_BYTES = 16 * 1024**2
# The server hears this often that the node is still at it.
PROGRESS_S = 1.0
CHUNK = 64 * 1024

_URLS = re.compile(
    r"https://www\.youtube\.com/watch\?v=[A-Za-z0-9_-]{11}"
    r"|https://www\.youtube\.com/playlist\?list=[A-Za-z0-9_-]{2,80}"
    r"|https://soundcloud\.com/[A-Za-z0-9_-]{1,200}/[A-Za-z0-9_-]{1,300}"
    r"|(?:yt|sc)search[1-9][0-9]{0,2}:.{1,1000}"
)
_HOSTS = frozenset(
    {"music.youtube.com", "open.spotify.com", "api-partner.spotify.com", "spclient.wg.spotify.com"}
)
_HEADERS = frozenset({"accept", "authorization", "content-type", "origin", "user-agent", "x-goog-visitor-id"})
_EXTRACTORS = ["youtube", "youtube:tab", "youtube:playlist", "youtube:search", "soundcloud"]
# The same client as in `downloader.py` of the server, which decides when it is used.
_FAST_CLIENT = {"youtube": {"player_client": ["visionos"], "skip": ["hls", "dash"]}}
_AUDIO_FORMAT = "bestaudio[ext=m4a]/bestaudio/best"
_IMAGES = ("jpg", "jpeg", "webp", "png")
# Large, and nobody asks for them. Some hold addresses that only work from here.
_UNUSED = (
    "automatic_captions",
    "formats",
    "fragments",
    "heatmap",
    "http_headers",
    "manifest_url",
    "requested_downloads",
    "requested_formats",
    "requested_subtitles",
    "subtitles",
    "url",
)
_COOKIES = "cookies.txt"
_LOUDNESS = re.compile(r"^\s*I:\s+(-?(?:[0-9.]+|inf)) LUFS", re.MULTILINE)


class NotAllowed(Exception):
    """No server of Homejam asks for this."""


class Stopped(Exception):
    """Nobody waits for it any more."""


class TooLarge(Exception):
    pass


@dataclass(frozen=True)
class Order:
    url: str
    download: bool
    fast: bool
    # Only the list and not its videos, and so many of them.
    flat: int | None


@dataclass(frozen=True)
class Loaded:
    info: dict[str, Any] | None = None
    # The song first, then its picture.
    files: tuple[Path, ...] = ()
    loudness: float | None = None
    # In the words of yt-dlp.
    error: str | None = None
    too_large: bool = False

    def head(self) -> dict[str, Any]:
        if self.info is None:
            return {"error": self.error or "Nothing was found", "too_large": self.too_large}
        files = [{"type": file.suffix[1:].lower(), "size": file.stat().st_size} for file in self.files]
        return {"info": self.info, "loudness": self.loudness, "files": files}


def parse_order(request: dict[str, Any]) -> Order:
    url, flat = request.get("url"), request.get("flat")
    if not isinstance(url, str) or not _URLS.fullmatch(url):
        raise NotAllowed("an address that is not for songs")
    if flat is not None and (type(flat) is not int or not 1 <= flat <= 5000):
        raise NotAllowed("a list of a strange length")
    return Order(url, request.get("download") is True, request.get("fast") is True, flat)


def ytdlp_version() -> str:
    return importlib.metadata.version("yt-dlp")


class Loader:
    """`cookies` is where the guest that YouTube knows is kept, so that not every song is asked for by a new
    one. `transport` replaces the network in tests, `load` yt-dlp."""

    def __init__(
        self,
        cookies: Path | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        load: Callable[[Order, Path, Callable[[int, int], None]], "Loaded"] | None = None,
    ) -> None:
        self._cookies = cookies
        self._load = load or load_with_ytdlp
        self._extracts = asyncio.Semaphore(EXTRACTS)
        self._fetches = asyncio.Semaphore(FETCHES)
        # Not the client that talks to the server: that one sends the token of the node.
        self._web = httpx.AsyncClient(timeout=20, follow_redirects=False, transport=transport)

    async def close(self) -> None:
        await self._web.aclose()

    async def answer(self, request: dict[str, Any]) -> AsyncGenerator[bytes]:
        try:
            parts = (
                self._extract(parse_order(request)) if request["op"] == "extract" else self._fetch(request)
            )
            async with contextlib.aclosing(parts):
                async for part in parts:
                    yield part
        except NotAllowed as error:
            logger.warning("The server asked for %s", error)
            yield _line({"refused": str(error)})

    # --- songs and lists ------------------------------------------------------------------------------------

    async def _extract(self, order: Order) -> AsyncGenerator[bytes]:
        stop = threading.Event()
        state = [0, 0]

        def progress(done: int, total: int) -> None:
            if stop.is_set():
                raise Stopped
            state[:] = done, total

        async def load(folder: str) -> Loaded:
            async with self._extracts:
                if stop.is_set():
                    raise Stopped
                return await asyncio.to_thread(self._with_cookies, order, Path(folder), progress)

        with tempfile.TemporaryDirectory(prefix="homejam-") as folder:
            # Also says that it is there while it waits for its turn.
            working = asyncio.create_task(load(folder))
            try:
                while not working.done():
                    await asyncio.wait({working}, timeout=PROGRESS_S)
                    if not working.done():
                        yield _line({"progress": state})
                loaded = working.result()
                yield _line(loaded.head())
                for file in loaded.files:
                    with file.open("rb") as opened:
                        while chunk := opened.read(CHUNK):
                            yield chunk
            finally:
                stop.set()
                await asyncio.wait({working})
                working.exception()  # Nobody else asks for it any more.

    def _with_cookies(self, order: Order, folder: Path, progress: Callable[[int, int], None]) -> Loaded:
        """yt-dlp writes the file anew each time, so everyone gets a copy."""
        copy = folder / _COOKIES
        if self._cookies is not None:
            with contextlib.suppress(OSError):
                shutil.copyfile(self._cookies, copy)
        loaded = self._load(order, folder, progress)
        if self._cookies is not None and loaded.info is not None and copy.is_file():
            part = self._cookies.with_name(f"{self._cookies.name}.{threading.get_ident()}")
            try:
                shutil.copyfile(copy, part)
                os.replace(part, self._cookies)
            except OSError as error:
                logger.warning("The cookies cannot be kept: %s", error)
                part.unlink(missing_ok=True)
        return loaded

    # --- catalogs -------------------------------------------------------------------------------------------

    async def _fetch(self, request: dict[str, Any]) -> AsyncGenerator[bytes]:
        method, address, headers, body = (request.get(key) for key in ("method", "url", "headers", "content"))
        if method not in ("GET", "POST") or not isinstance(address, str):
            raise NotAllowed("a strange request")
        if not isinstance(headers, dict) or not all(isinstance(value, str) for value in headers.values()):
            raise NotAllowed("strange headers")
        if unknown := {name.lower() for name in headers} - _HEADERS:
            raise NotAllowed(f"the headers {sorted(unknown)}")
        if body is not None and not isinstance(body, str):
            raise NotAllowed("a strange body")
        try:
            url = httpx.URL(address)
        except httpx.InvalidURL:
            raise NotAllowed("a strange address") from None
        if url.scheme != "https" or url.host not in _HOSTS or url.port is not None or url.userinfo:
            raise NotAllowed(f"{url.host}, which is no catalog")
        # Packed all the way, because homes send slower than they receive.
        sent = {**headers, "Accept-Encoding": "gzip"}
        try:
            async with (
                self._fetches,
                self._web.stream(method, url, headers=sent, content=body) as response,
            ):
                data = bytearray()
                async for chunk in response.aiter_raw():
                    data += chunk
                    if len(data) > MAX_RESPONSE_BYTES:
                        raise httpx.DecodingError("The answer is too large")
        except httpx.HTTPError as error:
            yield _line({"error": str(error) or type(error).__name__})
            return
        finally:
            # Every request is one of a stranger, as on the server.
            self._web.cookies.clear()
        yield _line(
            {"status": response.status_code, "encoding": response.headers.get("content-encoding", "")}
        )
        yield bytes(data)


def _line(value: dict[str, Any]) -> bytes:
    return json.dumps(value).encode() + b"\n"


# --- yt-dlp -------------------------------------------------------------------------------------------------


def options(order: Order, folder: Path, progress: Callable[[int, int], None]) -> dict[str, Any]:
    """The same as `YtDlpDownloader.build_options` of the server, only the cookies are those of this node."""

    def hook(status: dict[str, Any]) -> None:
        done = status.get("downloaded_bytes") or 0
        if done > MAX_SONG_BYTES:
            raise TooLarge
        total = status.get("total_bytes") or status.get("total_bytes_estimate") or 0
        progress(int(done), int(total))

    chosen: dict[str, Any] = {
        "quiet": True,
        "no_warnings": True,
        "logger": logging.getLogger("yt_dlp"),
        "allowed_extractors": _EXTRACTORS,
        "enable_file_urls": False,
        "remote_components": [],
        "socket_timeout": 30,
        "max_filesize": MAX_SONG_BYTES,
        "fixup": "never",
        "cachedir": False,
        "cookiefile": str(folder / _COOKIES),
    }
    if order.fast:
        chosen["extractor_args"] = _FAST_CLIENT
    if order.flat is not None:
        chosen |= {"extract_flat": "in_playlist", "playlistend": order.flat}
    else:
        chosen["noplaylist"] = True
    if order.download:
        chosen |= {
            "format": _AUDIO_FORMAT,
            "outtmpl": str(folder / "%(id)s.%(ext)s"),
            "writethumbnail": True,
            "progress_hooks": [hook],
        }
    return chosen


def load_with_ytdlp(order: Order, folder: Path, progress: Callable[[int, int], None]) -> Loaded:
    # Only here: a node that only keeps backups does without its 60 MB of memory.
    import yt_dlp

    search = order.url.startswith("scsearch")
    try:
        with yt_dlp.YoutubeDL(options(order, folder, progress), auto_init=not search) as ydl:
            if search:
                ydl.add_info_extractor(_soundcloud_search()())
            info = ydl.extract_info(order.url, download=order.download)
            # Also turns the entries of a list into a real one.
            info = ydl.sanitize_info(info)
    except TooLarge:
        return Loaded(error="The song is too large for a node", too_large=True)
    except (yt_dlp.utils.DownloadError, yt_dlp.utils.ExtractorError) as error:
        return Loaded(error=str(error)[:2000])
    if not isinstance(info, dict):
        return Loaded()
    files: tuple[Path, ...] = ()
    if order.download:
        found = [path for path in sorted(folder.iterdir()) if path.suffix not in (".part", ".ytdl")]
        found = [path for path in found if path.name != _COOKIES]
        songs = [path for path in found if path.suffix[1:].lower() not in _IMAGES]
        if not songs:
            # yt-dlp skips a file above `max_filesize` without an error.
            size = info.get("filesize") or info.get("filesize_approx") or 0
            return Loaded(error="No audio file was downloaded", too_large=size > MAX_SONG_BYTES)
        pictures = [path for path in found if path.suffix[1:].lower() in _IMAGES]
        files = (songs[0], *pictures[:1])
    loudness = measure_loudness(files[0]) if files and str(info.get("acodec")).startswith("mp4a") else None
    entries = info.get("entries")
    info = _used(info)
    if isinstance(entries, list):
        info["entries"] = [_used(entry) for entry in entries if isinstance(entry, dict)]
    return Loaded(info, files, loudness)


def _used(info: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in info.items() if key not in _UNUSED}


def _soundcloud_search() -> Any:
    from yt_dlp.extractor.soundcloud import SoundcloudSearchIE

    class SoundcloudSearch(SoundcloudSearchIE):
        """As in `downloader.py` of the server: yt-dlp would ask for the cover of every result. `media` says
        whether a song can be downloaded, which the server looks at."""

        def _extract_info_dict(self, info: dict[str, Any], *args: Any, **kwargs: Any) -> dict[str, Any]:
            return {**super()._extract_info_dict(info, *args, **kwargs), "media": info.get("media")}

        def _extract_thumbnails(self, info: dict[str, Any]) -> list[dict[str, Any]]:
            url = info.get("artwork_url") or (info.get("user") or {}).get("avatar_url")
            return [{"url": re.sub(r"-large\.\w+$", "-t300x300.jpg", url)}] if isinstance(url, str) else []

    return SoundcloudSearch


def measure_loudness(path: Path) -> float | None:
    """As `media.measure_loudness` of the server, where this takes the longest on a small computer."""
    command = ["ffmpeg", "-hide_banner", "-nostdin", "-protocol_whitelist", "file", "-i", str(path)]
    command += ["-map", "0:a:0", "-af", "ebur128=framelog=quiet", "-f", "null", "-"]
    try:
        done = subprocess.run(command, capture_output=True, text=True, errors="replace", timeout=300)
    except (OSError, subprocess.TimeoutExpired):
        logger.warning("ffmpeg could not measure the loudness")
        return None
    values = _LOUDNESS.findall(done.stderr)
    return max(float(values[-1]), -70.0) if done.returncode == 0 and values else None
