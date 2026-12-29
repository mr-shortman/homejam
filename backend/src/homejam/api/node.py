"""Protocol between the server and a node (`nodes.py`). The node always calls, the server never does.

Authentication is only the bearer token of the node, so the prefix is exempt from the Origin check."""

import os
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request
from fastapi.responses import Response, StreamingResponse
from fastapi.sse import EventSourceResponse, ServerSentEvent
from sqlalchemy.orm import Session

from homejam.db import get_db
from homejam.errors import AppError
from homejam.events import EventBus, event_stream
from homejam.models import Node
from homejam.node_backup import BackupManager
from homejam.nodes import NodeError, NodeHub, Report
from homejam.security import token_node

router = APIRouter(prefix="/api/node", tags=["node"])

# A pack of restic has 16 MB, more only for a very large file or index.
MAX_ANSWER_BYTES = 256 * 1024**2
MAX_PROBE_BYTES = 8 * 1024**2
ExchangeId = Annotated[str, Path(max_length=64)]


@router.get("/events", response_class=EventSourceResponse)
async def node_events(
    request: Request, node: Node = Depends(token_node), db: Session = Depends(get_db)
) -> AsyncIterator[ServerSentEvent]:
    bus: EventBus = request.app.state.node_events
    hub: NodeHub = request.app.state.nodes
    node_id = node.id
    request.app.state.sources.adopt(node)
    # The stream stays open for days; it must not keep a database connection for that long.
    db.close()
    bus.close_streams(node_id)
    subscriber = bus.subscribe(node_id, is_admin=False)
    connection = hub.connect(node_id)
    try:
        yield ServerSentEvent(comment="connected")
        async for sse in event_stream(bus, subscriber):
            yield sse
    finally:
        bus.unsubscribe(subscriber)
        hub.disconnect(node_id, connection)


@router.get("/ping", status_code=204)
async def ping(node: Node = Depends(token_node)) -> None:
    """The node measures how long this takes."""


@router.post("/report", status_code=204)
def report(body: Report, request: Request, node: Node = Depends(token_node)) -> None:
    backups: BackupManager = request.app.state.node_backups
    hub: NodeHub = request.app.state.nodes
    hub.report(node.id, body, busy=backups.busy_with(node.id))


@router.get("/probe")
def download_probe(
    size: Annotated[int, Query(ge=1, le=MAX_PROBE_BYTES)], node: Node = Depends(token_node)
) -> Response:
    """Random, so that no proxy can make it smaller."""
    return Response(os.urandom(size), media_type="application/octet-stream")


@router.post("/probe", status_code=204, max_body_size=MAX_PROBE_BYTES)
async def upload_probe(
    request: Request, node: Node = Depends(token_node), db: Session = Depends(get_db)
) -> None:
    db.close()
    async for _chunk in request.stream():
        pass


@router.get("/requests/{exchange_id}/body")
async def request_body(
    exchange_id: ExchangeId,
    request: Request,
    node: Node = Depends(token_node),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    node_id = node.id
    db.close()
    hub: NodeHub = request.app.state.nodes
    try:
        return StreamingResponse(hub.body(node_id, exchange_id), media_type="application/octet-stream")
    except NodeError as exc:
        raise _gone(exc) from exc


@router.post("/requests/{exchange_id}/answer", status_code=204, max_body_size=MAX_ANSWER_BYTES)
async def request_answer(
    exchange_id: ExchangeId,
    request: Request,
    status: Annotated[int, Query(ge=200, le=599)],
    size: Annotated[int | None, Query(ge=0)] = None,
    node: Node = Depends(token_node),
    db: Session = Depends(get_db),
) -> None:
    node_id = node.id
    db.close()
    hub: NodeHub = request.app.state.nodes
    try:
        await hub.answer(node_id, exchange_id, status, size, request.stream())
    except NodeError as exc:
        raise _gone(exc) from exc


def _gone(error: NodeError) -> AppError:
    return AppError(410, "request_gone", str(error))
