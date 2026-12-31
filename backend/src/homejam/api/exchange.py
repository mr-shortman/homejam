"""Import and export of files for other servers and other apps (`homejam/exchange/`)."""

import secrets
import threading
import time
from collections import OrderedDict
from pathlib import Path as FilePath
from urllib.parse import quote

from fastapi import APIRouter, Depends, Path, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from homejam import paths
from homejam.api.uploads import receive_body, upload_slot
from homejam.db import get_db
from homejam.errors import AppError
from homejam.exchange.exporting import ExportChoice, Exporter, collect
from homejam.exchange.hub import PART_BYTES, ExchangeHub, IncomingOut
from homejam.exchange.importing import Choice
from homejam.models import User
from homejam.security import MAX_LIST_BYTES, LoginFirstRoute, current_user
from homejam.uplink import Paced, Uplink, is_at_home

router = APIRouter(prefix="/api/exchange", tags=["exchange"], route_class=LoginFirstRoute)

# How long the address of an export works, also a second time after a lost connection.
_KEEP_S = 600
_MAX_KEPT = 100
_KEY = Path(pattern=r"^[0-9a-f]{16}$")


def _hub(request: Request) -> ExchangeHub:
    hub: ExchangeHub = request.app.state.exchange
    return hub


# --- import -----------------------------------------------------------------------------------------------


class ImportIn(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    size: int = Field(ge=1, le=2**53)


@router.get("/import", response_model=IncomingOut | None)
def get_import(user: User = Depends(current_user), hub: ExchangeHub = Depends(_hub)) -> IncomingOut | None:
    """What the server has of the file of this user, and what it does with it."""
    return hub.get(user.id)


@router.post("/import", response_model=IncomingOut, status_code=201)
def begin_import(
    body: ImportIn, user: User = Depends(current_user), hub: ExchangeHub = Depends(_hub)
) -> IncomingOut:
    return hub.begin(user.id, body.name, body.size)


@router.delete("/import", status_code=204)
def discard_import(user: User = Depends(current_user), hub: ExchangeHub = Depends(_hub)) -> None:
    hub.discard(user.id)


# `receive_body` has the real limit; it reads the body only after the login was checked.
@router.put("/import/{key}/part", response_model=IncomingOut, max_body_size=2 * PART_BYTES)
async def put_part(
    request: Request,
    key: str = _KEY,
    offset: int = Query(ge=0),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    hub: ExchangeHub = Depends(_hub),
    _slot: None = Depends(upload_slot),
) -> IncomingOut:
    """The next piece of the file, as the body. After the last one the server reads the file by itself."""
    user_id = user.id
    db.close()
    hub.expects(user_id, key)
    part: FilePath = paths.tmp_dir(request.app.state.settings) / f"part-{secrets.token_hex(8)}"
    try:
        await receive_body(request, part, PART_BYTES)
        return await run_in_threadpool(hub.take_part, user_id, key, offset, part)
    finally:
        part.unlink(missing_ok=True)


@router.post("/import/{key}/add", response_model=IncomingOut, max_body_size=MAX_LIST_BYTES)
def add_import(
    body: Choice, key: str = _KEY, user: User = Depends(current_user), hub: ExchangeHub = Depends(_hub)
) -> IncomingOut:
    return hub.add(user.id, key, body)


# --- export -----------------------------------------------------------------------------------------------


class ExportOut(BaseModel):
    # The address of the file, only for this user and only for some minutes.
    url: str
    file_name: str
    count: int
    # About.
    bytes: int


class Waiting:
    """What users chose to export: the choice can be too long for the address of a download."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._choices: OrderedDict[str, tuple[float, int, ExportChoice]] = OrderedDict()

    def put(self, user_id: int, choice: ExportChoice) -> str:
        key = secrets.token_hex(8)
        with self._lock:
            self._choices[key] = (time.monotonic(), user_id, choice)
            while len(self._choices) > _MAX_KEPT:
                self._choices.popitem(last=False)
        return key

    def get(self, key: str, user_id: int) -> ExportChoice:
        with self._lock:
            since, owner, choice = self._choices.get(key, (0.0, None, None))
        if choice is None or owner != user_id or since < time.monotonic() - _KEEP_S:
            raise AppError(404, "exchange_not_found", "This export is not available any more")
        return choice


@router.post("/export", response_model=ExportOut, status_code=201)
def make_export(
    body: ExportChoice,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> ExportOut:
    export = collect(db, user, body)
    waiting: Waiting = request.app.state.exports
    key = waiting.put(user.id, body)
    return ExportOut(
        url=f"/api/exchange/export/{key}",
        file_name=export.file_name,
        count=export.count,
        bytes=export.bytes,
    )


@router.get("/export/{key}")
def download_export(
    request: Request,
    key: str = _KEY,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> Response:
    waiting: Waiting = request.app.state.exports
    export = collect(db, user, waiting.get(key, user.id))
    # It can take hours.
    db.close()
    exporter = Exporter(request.app.state.settings, request.app.state.sessionmaker, request.app.state.copies)
    answer = StreamingResponse(
        exporter.write(export),
        media_type=export.media_type,
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(export.file_name)}",
            "Cache-Control": "private, no-store",
        },
    )
    uplink: Uplink = request.app.state.uplink
    # Nobody listens to it now, so it takes what listeners leave of the line.
    return answer if is_at_home(request) else Paced(answer, uplink)
