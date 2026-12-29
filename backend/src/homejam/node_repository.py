"""The storage of the nodes as restic sees it: its REST protocol on a socket that only this user can open.
https://restic.readthedocs.io/en/stable/REST_backend.html

restic runs next to the server and encrypts everything before it comes here. So neither this module nor a node
can read a backup."""

import contextlib
import hashlib
import json
import logging
import os
import re
import secrets
import tempfile
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import uvicorn
from starlette.applications import Starlette
from starlette.requests import ClientDisconnect, Request
from starlette.responses import Response, StreamingResponse
from starlette.routing import Route

from homejam.config import Settings
from homejam.nodes import NodeError, NodeHub, read_all

logger = logging.getLogger(__name__)

KINDS = "data|keys|locks|snapshots|index"
_LIST_V2 = "application/vnd.x.restic.rest.v2"
_NAME = re.compile(r"[0-9a-f]{64}")
# A key file is less than 1 KB. It is the only file restic uses before it can check who wrote it: it says how
# much memory opening it takes, and a node could write one that takes all there is. restic needs 32 MB.
_MAX_KEY_FILE = 16 * 1024
_MAX_KEY_MEMORY = 128 * 1024**2
_MAX_KEY_WORK = 2**27
_RANGE = re.compile(r"bytes=(\d+)-(\d*)")


def socket_path(settings: Settings) -> Path:
    """The same for every process with this data folder: `restore.py` finds the running server with it."""
    name = hashlib.sha256(str(settings.data_dir.resolve()).encode()).hexdigest()[:12]
    path = Path(tempfile.gettempdir()) / f"homejam-{name}" / "nodes.sock"
    # Longer ones are not possible for a socket.
    return path if len(os.fsencode(path)) < 100 else Path("/tmp") / f"homejam-{name}" / "nodes.sock"


def _secret_path(settings: Settings) -> Path:
    return socket_path(settings).with_name("secret")


def repository_url(settings: Settings, node_id: int) -> str:
    """Raises `FileNotFoundError` when no server runs."""
    return f"rest:http+unix://{socket_path(settings)}:/{_secret_path(settings).read_text()}/{node_id}/"


class _Server(uvicorn.Server):
    @contextlib.contextmanager
    def capture_signals(self) -> Iterator[None]:
        # They belong to the web server.
        yield


class NodeRepository:
    def __init__(self, settings: Settings, hub: NodeHub) -> None:
        self._settings = settings
        self._hub = hub
        # Another one after every start: a restic that outlived the last server cannot go on in this one.
        self.secret = secrets.token_hex(16)
        self.app = Starlette(
            routes=[
                Route("/{secret}/{node:int}/", self._create, methods=["POST"]),
                Route("/{secret}/{node:int}/config", self._blob, methods=["GET", "HEAD", "POST"]),
                Route("/{secret}/{node:int}/{kind}/", self._list, methods=["GET"]),
                Route(
                    "/{secret}/{node:int}/{kind}/{name}",
                    self._blob,
                    methods=["GET", "HEAD", "POST", "DELETE"],
                ),
            ],
            exception_handlers={NodeError: _refused},
        )

    def _node(self, request: Request) -> int:
        if not secrets.compare_digest(request.path_params["secret"], self.secret):
            raise NodeError(404, "Unknown repository")
        node: int = request.path_params["node"]
        return node

    async def run(self) -> None:
        try:
            await self._serve()
        except (OSError, RuntimeError) as exc:
            # The music plays without it.
            logger.error("Backups to nodes are not possible: %s", exc)

    async def _serve(self) -> None:
        path = socket_path(self._settings)
        path.parent.mkdir(mode=0o700, exist_ok=True)
        info = path.parent.lstat()
        if info.st_uid != os.getuid() or info.st_mode & 0o077 or not path.parent.is_dir():
            raise RuntimeError(f"{path.parent} belongs to somebody else")
        path.unlink(missing_ok=True)
        secret = _secret_path(self._settings)
        secret.unlink(missing_ok=True)
        secret.touch(mode=0o600)
        secret.write_text(self.secret)
        config = uvicorn.Config(
            self.app, uds=str(path), lifespan="off", log_config=None, access_log=False, ws="none"
        )
        server = _Server(config)
        try:
            await server.serve()
        finally:
            # Unless another server has begun meanwhile.
            with contextlib.suppress(FileNotFoundError):
                if secret.read_text() == self.secret:
                    secret.unlink()
                    path.unlink(missing_ok=True)

    async def _create(self, request: Request) -> Response:
        answer = await self._hub.request(self._node(request), "create")
        await read_all(answer)
        return Response(status_code=answer.status)

    async def _list(self, request: Request) -> Response:
        node, kind = self._node(request), request.path_params["kind"]
        if not re.fullmatch(KINDS, kind):
            return Response(status_code=404)
        answer = await self._hub.request(node, "list", kind=kind)
        data = await read_all(answer)
        if answer.status != 200:
            return Response(status_code=answer.status)
        # The names come from another computer, and restic trusts this one.
        try:
            files = [
                {"name": file["name"], "size": max(0, int(file["size"]))}
                for file in json.loads(data)
                if _NAME.fullmatch(file["name"])
            ]
        except (ValueError, TypeError, KeyError, RecursionError):
            raise NodeError(502, "The node sent no list") from None
        if request.headers.get("accept") == _LIST_V2:
            return Response(json.dumps(files), media_type=_LIST_V2)
        return Response(json.dumps([file["name"] for file in files]), media_type="application/json")

    async def _blob(self, request: Request) -> Response:
        node = self._node(request)
        kind, name = request.path_params.get("kind", "config"), request.path_params.get("name", "config")
        if kind != "config" and not (re.fullmatch(KINDS, kind) and _NAME.fullmatch(name)):
            return Response(status_code=404)
        if request.method == "POST":
            size = request.headers.get("content-length", "")
            if not size.isdecimal():
                # Without it nobody would notice a file that broke off.
                return Response(status_code=411)
            answer = await self._hub.request(
                node,
                "put",
                kind=kind,
                name=name,
                size=int(size),
                body=_body(request),
            )
        elif request.method == "DELETE":
            answer = await self._hub.request(node, "delete", kind=kind, name=name)
        elif request.method == "HEAD":
            answer = await self._hub.request(node, "stat", kind=kind, name=name)
        else:
            return await self._read(request, node, kind, name)
        await read_all(answer)
        # The size of the file, which is not in the answer to HEAD itself.
        headers = {"Content-Length": str(answer.size)} if request.method == "HEAD" and answer.size else {}
        return Response(status_code=answer.status, headers=headers)

    async def _read(self, request: Request, node: int, kind: str, name: str) -> Response:
        offset, length = 0, None
        match = _RANGE.fullmatch(request.headers.get("range", ""))
        if match:
            offset = int(match[1])
            length = int(match[2]) - offset + 1 if match[2] else None
        answer = await self._hub.request(node, "get", kind=kind, name=name, offset=offset, length=length)
        if answer.status != 200:
            answer.close()
            return Response(status_code=answer.status)
        if kind == "keys":
            content = await read_all(answer, _MAX_KEY_FILE)
            if not is_harmless_key(content):
                self._hub.hostile[node] = "The node has a key file that would take all memory of the server"
                raise NodeError(403, "This key file is not used")
            return Response(content, 206 if match else 200, media_type="application/octet-stream")
        headers = {"Content-Length": str(answer.size)} if answer.size is not None else {}
        return StreamingResponse(answer.chunks, 206 if match else 200, headers, "application/octet-stream")


def is_harmless_key(content: bytes) -> bool:
    """Whether opening it takes no more than a key of restic should."""
    try:
        key = json.loads(content)
        n, r, p = int(key["N"]), int(key["r"]), int(key["p"])
    except (ValueError, TypeError, KeyError, RecursionError):
        # A part of one, or nothing restic can read.
        return False
    return min(n, r, p) > 0 and 128 * n * r <= _MAX_KEY_MEMORY and n * r * p <= _MAX_KEY_WORK


async def _body(request: Request) -> AsyncIterator[bytes]:
    try:
        async for chunk in request.stream():
            if chunk:
                yield chunk
    except ClientDisconnect:
        raise NodeError(499, "restic ended") from None


def _refused(_request: Request, error: Exception) -> Response:
    assert isinstance(error, NodeError)
    return Response(str(error), status_code=error.status)
