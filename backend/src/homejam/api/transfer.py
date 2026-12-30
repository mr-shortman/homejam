"""Taking over the library of another server: what admins do, and the protocol between the two servers."""

import hashlib
import logging
import secrets
import sqlite3
from collections.abc import Callable
from pathlib import Path

from fastapi import APIRouter, Depends, Query, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from homejam import paths
from homejam.api.uploads import receive_body, upload_slot
from homejam.config import Settings
from homejam.db import get_db, nocase
from homejam.errors import AppError
from homejam.models import User
from homejam.schemas import UserRefOut
from homejam.security import require_admin, token_transfer
from homejam.storage_errors import storage_error
from homejam.transfer import Choices, PreviewOut, ResultOut
from homejam.transfer_receiver import PART_BYTES, ProgressOut, TransferReceiver, WantedFile, is_expired
from homejam.transfer_sender import TransferSender

logger = logging.getLogger(__name__)

router = APIRouter(tags=["transfer"])

MAX_LIBRARY_BYTES = 4 * 1024**3
# A lossless stream can be a little larger than the largest upload.
MAX_FILE_BYTES = 2 * 1024**3
Sha256 = Query(pattern="^[0-9a-f]{64}$")


def get_receiver(request: Request) -> TransferReceiver:
    receiver: TransferReceiver = request.app.state.transfer_receiver
    return receiver


def get_sender(request: Request) -> TransferSender:
    sender: TransferSender = request.app.state.transfer_sender
    return sender


# --- for admins -----------------------------------------------------------------------------------------


class IncomingOut(ProgressOut):
    # The address of the other server, once it sent something.
    source_url: str | None
    expired: bool
    choices: Choices
    preview: PreviewOut | None
    # The accounts here, to choose from.
    users: list[UserRefOut]
    free_bytes: int


class OutgoingOut(BaseModel):
    url: str
    status: str
    offline: bool
    done_files: int
    total_files: int
    done_bytes: int
    total_bytes: int
    result: ResultOut | None
    error_code: str | None
    can_retry: bool


class TransferOut(BaseModel):
    incoming: IncomingOut | None
    outgoing: OutgoingOut | None


class CodeOut(BaseModel):
    code: str


class CodeIn(BaseModel):
    code: str = Field(max_length=500)


def _transfer_out(request: Request, db: Session) -> TransferOut:
    settings: Settings = request.app.state.settings
    receiver = get_receiver(request)
    state = receiver.state
    incoming: IncomingOut | None = None
    if state is not None:
        progress = receiver.progress()
        incoming = IncomingOut(
            **progress.model_dump(),
            source_url=state.source_url,
            expired=is_expired(state),
            choices=state.choices,
            preview=receiver.preview(),
            users=[
                UserRefOut.model_validate(user)
                for user in db.scalars(select(User).order_by(nocase(User.username)))
            ],
            free_bytes=paths.free_space(settings),
        )
    outgoing = get_sender(request).state
    return TransferOut(
        incoming=incoming,
        # Without the code.
        outgoing=OutgoingOut.model_validate({**outgoing.model_dump(), "can_retry": outgoing.can_retry})
        if outgoing is not None
        else None,
    )


@router.get("/api/admin/transfer", response_model=TransferOut)
def get_transfer(
    request: Request, db: Session = Depends(get_db), _admin: User = Depends(require_admin)
) -> TransferOut:
    return _transfer_out(request, db)


@router.post("/api/admin/transfer/incoming", response_model=CodeOut, status_code=201)
def create_code(
    admin: User = Depends(require_admin), receiver: TransferReceiver = Depends(get_receiver)
) -> CodeOut:
    return CodeOut(code=receiver.create(admin))


@router.put("/api/admin/transfer/incoming/choices", response_model=TransferOut)
def choose(
    body: Choices,
    request: Request,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> TransferOut:
    get_receiver(request).choose(body)
    return _transfer_out(request, db)


@router.post("/api/admin/transfer/incoming/start", response_model=TransferOut)
def start(
    request: Request, db: Session = Depends(get_db), _admin: User = Depends(require_admin)
) -> TransferOut:
    get_receiver(request).start()
    return _transfer_out(request, db)


@router.delete("/api/admin/transfer/incoming", status_code=204)
def discard_incoming(
    _admin: User = Depends(require_admin), receiver: TransferReceiver = Depends(get_receiver)
) -> None:
    receiver.discard()


@router.post("/api/admin/transfer/outgoing", response_model=TransferOut, status_code=201)
def send(
    body: CodeIn, request: Request, db: Session = Depends(get_db), admin: User = Depends(require_admin)
) -> TransferOut:
    get_sender(request).begin(body.code, admin)
    return _transfer_out(request, db)


@router.post("/api/admin/transfer/outgoing/retry", response_model=TransferOut)
def retry(
    request: Request, db: Session = Depends(get_db), _admin: User = Depends(require_admin)
) -> TransferOut:
    get_sender(request).retry()
    return _transfer_out(request, db)


@router.delete("/api/admin/transfer/outgoing", status_code=204)
def discard_outgoing(
    _admin: User = Depends(require_admin), sender: TransferSender = Depends(get_sender)
) -> None:
    sender.discard()


# --- for the other server --------------------------------------------------------------------------------


class MissingIn(BaseModel):
    paths: list[str]


@router.get("/api/transfer", response_model=ProgressOut)
def get_progress(
    _token: None = Depends(token_transfer), receiver: TransferReceiver = Depends(get_receiver)
) -> ProgressOut:
    return receiver.progress()


class ReceivedOut(BaseModel):
    # The other server goes on from here; all of it when nothing more is needed.
    received: int


async def _receive[T](
    request: Request, folder: Path, max_bytes: int, take: Callable[[Path], T], sha256: str | None = None
) -> T:
    """`folder` has to be on the disk where the file stays."""
    settings: Settings = request.app.state.settings
    temporary = folder / f"transfer-{secrets.token_hex(8)}"

    def store() -> T:
        if sha256 is not None:
            with temporary.open("rb") as file:
                if hashlib.file_digest(file, "sha256").hexdigest() != sha256:
                    raise AppError(408, "upload_incomplete", "The file did not arrive completely")
        with request.app.state.sessionmaker() as session:
            # The admin may have cancelled during the transfer.
            token_transfer(request, session)
        return take(temporary)

    try:
        await run_in_threadpool(folder.mkdir, parents=True, exist_ok=True)
        if folder != paths.tmp_dir(settings) and not paths.has_space(settings, covers=_length(request)):
            raise AppError(507, "storage_full", "No space left on the server")
        await receive_body(request, temporary, max_bytes)
        return await run_in_threadpool(store)
    except (OSError, sqlite3.Error, SQLAlchemyError) as exc:
        known = storage_error(exc)
        if known is None:
            raise
        logger.warning("Cannot store what the other server sent", exc_info=exc)
        raise known from exc
    finally:
        temporary.unlink(missing_ok=True)


def _length(request: Request) -> int:
    length = request.headers.get("content-length", "0")
    # `receive_body` refuses everything else.
    return int(length) if length.isdecimal() and len(length) <= 20 else 0


# `receive_body` has the real limits; it reads the body only after the code was checked.
@router.put("/api/transfer/library", status_code=204, max_body_size=2 * MAX_LIBRARY_BYTES)
async def put_library(
    request: Request,
    sha256: str = Sha256,
    _token: None = Depends(token_transfer),
    _slot: None = Depends(upload_slot),
    db: Session = Depends(get_db),
    receiver: TransferReceiver = Depends(get_receiver),
) -> None:
    db.close()
    await _receive(request, receiver.library_folder, MAX_LIBRARY_BYTES, receiver.take_library, sha256)


@router.get("/api/transfer/files", response_model=list[WantedFile])
def list_files(
    _token: None = Depends(token_transfer), receiver: TransferReceiver = Depends(get_receiver)
) -> list[WantedFile]:
    return receiver.wanted()


@router.put("/api/transfer/files", status_code=204, max_body_size=2 * MAX_FILE_BYTES)
async def put_file(
    request: Request,
    path: str = Query(max_length=300),
    sha256: str = Sha256,
    _token: None = Depends(token_transfer),
    _slot: None = Depends(upload_slot),
    db: Session = Depends(get_db),
    receiver: TransferReceiver = Depends(get_receiver),
) -> None:
    db.close()
    if await run_in_threadpool(receiver.expects, path):
        folder = paths.tmp_dir(request.app.state.settings)
        await _receive(request, folder, MAX_FILE_BYTES, lambda file: receiver.take_file(path, file), sha256)
    # Sent twice after a lost answer, or no longer needed: nothing to do.


@router.get("/api/transfer/parts", response_model=ReceivedOut)
def get_received(
    size: int = Query(ge=1),
    path: str | None = Query(default=None, max_length=300),
    sha256: str = Sha256,
    _token: None = Depends(token_transfer),
    receiver: TransferReceiver = Depends(get_receiver),
) -> ReceivedOut:
    if path is not None and not receiver.expects(path):
        return ReceivedOut(received=size)
    return ReceivedOut(received=receiver.received(path, sha256, size))


@router.put("/api/transfer/parts", response_model=ReceivedOut, max_body_size=2 * PART_BYTES)
async def put_part(
    request: Request,
    size: int = Query(ge=1),
    offset: int = Query(ge=0),
    path: str | None = Query(default=None, max_length=300),
    sha256: str = Sha256,
    _token: None = Depends(token_transfer),
    _slot: None = Depends(upload_slot),
    db: Session = Depends(get_db),
    receiver: TransferReceiver = Depends(get_receiver),
) -> ReceivedOut:
    """A piece of a file, or of the library when there is no path. The hash is the one of the whole file."""
    db.close()
    if size > (MAX_LIBRARY_BYTES if path is None else MAX_FILE_BYTES):
        raise AppError(413, "too_large", "The file is too large")
    if path is not None and not await run_in_threadpool(receiver.expects, path):
        return ReceivedOut(received=size)
    folder = receiver.library_folder if path is None else paths.tmp_dir(request.app.state.settings)
    received = await _receive(
        request, folder, PART_BYTES, lambda piece: receiver.take_part(path, sha256, size, offset, piece)
    )
    return ReceivedOut(received=received)


@router.post("/api/transfer/missing", status_code=204)
def report_missing(
    body: MissingIn,
    _token: None = Depends(token_transfer),
    receiver: TransferReceiver = Depends(get_receiver),
) -> None:
    receiver.lacks(body.paths)
