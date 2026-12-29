"""Sends songs directly to the listeners, so that they do not all go through the line of the server.

The server signs an address for one song that works for some hours. The node only looks at the signature: it
does not know who listens. This speaks plain HTTP; a proxy in front of it makes HTTPS out of it."""

import hashlib
import hmac
import logging
import re
import threading
import time
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlsplit

from homejam_node.music import KINDS, MusicStore
from homejam_node.store import StoreError

logger = logging.getLogger(__name__)

MAX_CONNECTIONS = 200
CHUNK = 256 * 1024
_SONG = re.compile(r"/m/(\d{1,12})\.([0-9a-f]{64})/([A-Za-z0-9_-]{1,128})(\.m4a|\.flac)")
_CHECK = re.compile(r"/check/([0-9a-f]{32})")
_RANGE = re.compile(r"bytes=(\d{0,15})-(\d{0,15})")
_TYPES = {"aac": "audio/mp4", "flac": "audio/flac"}


def signature(key: str, text: str) -> str:
    return hmac.new(key.encode(), text.encode(), hashlib.sha256).hexdigest()


class Delivery:
    def __init__(self, music: MusicStore, clock: Callable[[], float] = time.time) -> None:
        self.music = music
        self.clock = clock
        # From the server, with every connection. Without it nothing is sent.
        self.key: str | None = None
        self.places = threading.BoundedSemaphore(MAX_CONNECTIONS)
        self._server: ThreadingHTTPServer | None = None

    def start(self, port: int, host: str = "") -> int:
        handler = type("Handler", (_Handler,), {"delivery": self})
        self._server = _Server((host, port), handler)
        threading.Thread(target=self._server.serve_forever, name="delivery", daemon=True).start()
        return int(self._server.server_address[1])

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 64

    def handle_error(self, request: Any, client_address: Any) -> None:
        # A listener that skips closes the connection in the middle of a song.
        logger.debug("A connection broke off", exc_info=True)


class _Handler(BaseHTTPRequestHandler):
    delivery: Delivery
    protocol_version = "HTTP/1.1"
    server_version = "homejam-node"
    sys_version = ""
    timeout = 60

    def do_GET(self) -> None:
        self._answer(body=True)

    def do_HEAD(self) -> None:
        self._answer(body=False)

    def do_OPTIONS(self) -> None:
        """A web page may ask first whether it can read a part of a file."""
        self.send_response(204)
        self._open_to_pages()
        self.send_header("Access-Control-Allow-Methods", "GET, HEAD")
        self.send_header("Access-Control-Allow-Headers", "Range")
        self.send_header("Access-Control-Max-Age", "86400")
        self.end_headers()

    def _open_to_pages(self) -> None:
        # The address is the secret, and there are no cookies here.
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Expose-Headers", "Content-Length, Content-Range")
        self.send_header("Cross-Origin-Resource-Policy", "cross-origin")
        self.send_header("X-Content-Type-Options", "nosniff")

    def _refuse(self, status: int, headers: dict[str, str] | None = None) -> None:
        self.send_response(status)
        self._open_to_pages()
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _answer(self, *, body: bool) -> None:
        path, key = urlsplit(self.path).path, self.delivery.key
        if key is not None and (check := _CHECK.fullmatch(path)):
            answer = signature(key, f"check/{check[1]}").encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(answer)))
            self.end_headers()
            if body:
                self.wfile.write(answer)
            return
        song = _SONG.fullmatch(path)
        if key is None or song is None:
            self._refuse(404)
            return
        until, given, audio_id, suffix = song.groups()
        if not hmac.compare_digest(given, signature(key, f"{until}/{audio_id}{suffix}")):
            self._refuse(403)
            return
        if int(until) < self.delivery.clock():
            self._refuse(410)
            return
        if not self.delivery.places.acquire(blocking=False):
            self._refuse(503, {"Retry-After": "5"})
            return
        try:
            self._send(audio_id, KINDS[suffix], body)
        finally:
            self.delivery.places.release()

    def _send(self, audio_id: str, kind: str, body: bool) -> None:
        music = self.delivery.music
        try:
            path = music.find(audio_id, kind)
            size = path.stat().st_size
            etag = f'"{audio_id}-{size}"'
            start, end, status = 0, size, 200
            wanted = _RANGE.fullmatch(self.headers.get("Range", "").replace(" ", ""))
            if wanted and any(wanted.groups()) and self.headers.get("If-Range", etag) == etag:
                first, last = wanted.groups()
                if first:
                    start, end = int(first), min(size, int(last) + 1) if last else size
                else:
                    start = max(0, size - int(last))
                if start >= end:
                    self._refuse(416, {"Content-Range": f"bytes */{size}"})
                    return
                status = 206
            _, chunks = music.read(audio_id, kind, start, end - start)
        except (StoreError, OSError):
            self._refuse(404)
            return
        self.send_response(status)
        self._open_to_pages()
        self.send_header("Content-Type", _TYPES[kind])
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("ETag", etag)
        self.send_header("Cache-Control", "private, max-age=21600")
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end - 1}/{size}")
        self.send_header("Content-Length", str(end - start))
        self.end_headers()
        if body:
            for chunk in chunks:
                self.wfile.write(chunk)

    def log_message(self, format: str, *args: Any) -> None:
        # The addresses are secrets, and nobody needs a list of who listened to what.
        logger.debug("%s", self.command)
