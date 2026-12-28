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
_RANGE = re.compile(r"bytes=(\d+)-(\d*)")


def socket_path(settings: Settings) -> Path:
    """The same for every process with this data folder: `restore.py` finds the running server with it."""
    name = hashlib.sha256(str(settings.data_dir.resolve()).encode()).hexdigest()[:12]
    return Path(tempfile.gettempdir()) / f"homejam-{name}" / "nodes.sock"


def repository_url(settings: Settings, node_id: int) -> str:
    return f"rest:http+unix://{socket_path(settings)}:/{node_id}/"


class _Server(uvicorn.Server):
    @contextlib.contextmanager
    def capture_signals(self) -> Iterator[None]:
        # They belong to the web server.
        yield


class NodeRepository:
    def __init__(self, settings: Settings, hub: NodeHub) -> None:
        self._settings = settings
        self._hub = hub
        self.app = Starlette(
            routes=[
                Route("/{node:int}/", self._create, methods=["POST"]),
                Route("/{node:int}/config", self._blob, methods=["GET", "HEAD", "POST"]),
                Route("/{node:int}/{kind}/", self._list, methods=["GET"]),
                Route("/{node:int}/{kind}/{name}", self._blob, methods=["GET", "HEAD", "POST", "DELETE"]),
            ],
            exception_handlers={NodeError: _refused},
        )

    async def run(self) -> None:
        path = socket_path(self._settings)
        path.parent.mkdir(mode=0o700, exist_ok=True)
        info = path.parent.lstat()
        if info.st_uid != os.getuid() or info.st_mode & 0o077 or not path.parent.is_dir():
            raise RuntimeError(f"{path.parent} belongs to somebody else")
        path.unlink(missing_ok=True)
        config = uvicorn.Config(
            self.app, uds=str(path), lifespan="off", log_config=None, access_log=False, ws="none"
        )
        server = _Server(config)
        try:
            await server.serve()
        finally:
            path.unlink(missing_ok=True)

    async def _create(self, request: Request) -> Response:
        answer = await self._hub.request(request.path_params["node"], "create")
        await read_all(answer)
        return Response(status_code=answer.status)

    async def _list(self, request: Request) -> Response:
        node, kind = request.path_params["node"], request.path_params["kind"]
        if not re.fullmatch(KINDS, kind):
            return Response(status_code=404)
        answer = await self._hub.request(node, "list", kind=kind)
        data = await read_all(answer)
        if answer.status != 200:
            return Response(status_code=answer.status)
        # The names come from another computer, and restic trusts this one.
        files = [
            {"name": str(file["name"]), "size": int(file["size"])}
            for file in json.loads(data)
            if _NAME.fullmatch(str(file["name"]))
        ]
        if request.headers.get("accept") == _LIST_V2:
            return Response(json.dumps(files), media_type=_LIST_V2)
        return Response(json.dumps([file["name"] for file in files]), media_type="application/json")

    async def _blob(self, request: Request) -> Response:
        node = request.path_params["node"]
        kind, name = request.path_params.get("kind", "config"), request.path_params.get("name", "config")
        if kind != "config" and not (re.fullmatch(KINDS, kind) and _NAME.fullmatch(name)):
            return Response(status_code=404)
        if request.method == "POST":
            size = request.headers.get("content-length", "")
            answer = await self._hub.request(
                node,
                "put",
                kind=kind,
                name=name,
                size=int(size) if size.isdecimal() else None,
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
        headers = {"Content-Length": str(answer.size)} if answer.size is not None else {}
        return StreamingResponse(answer.chunks, 206 if match else 200, headers, "application/octet-stream")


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
