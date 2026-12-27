"""Taking over the library of another server: what admins do, and the protocol between the two servers."""

import hashlib
import secrets
from collections.abc import Callable
from pathlib import Path

from fastapi import APIRouter, Depends, Query, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from homejam import paths
from homejam.api.uploads import receive_body, upload_slot
from homejam.config import Settings
from homejam.db import get_db
from homejam.errors import AppError
from homejam.models import User
from homejam.schemas import UserRefOut
from homejam.security import require_admin, token_transfer
from homejam.transfer import Choices, PreviewOut, ResultOut
from homejam.transfer_receiver import ProgressOut, TransferReceiver, WantedFile, is_expired
from homejam.transfer_sender import TransferSender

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
                UserRefOut.model_validate(user) for user in db.scalars(select(User).order_by(User.username))
            ],
            free_bytes=paths.free_space(settings),
        )
    outgoing = get_sender(request).state
    return TransferOut(
        incoming=incoming,
        # Without the code.
        outgoing=OutgoingOut.model_validate(outgoing.model_dump()) if outgoing is not None else None,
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


async def _receive(request: Request, sha256: str, max_bytes: int, take: Callable[[Path], None]) -> None:
    settings: Settings = request.app.state.settings
    temporary = paths.tmp_dir(settings) / f"transfer-{secrets.token_hex(8)}"

    def store() -> None:
        with temporary.open("rb") as file:
            if hashlib.file_digest(file, "sha256").hexdigest() != sha256:
                raise AppError(408, "upload_incomplete", "The file did not arrive completely")
        with request.app.state.sessionmaker() as session:
            # The admin may have cancelled during the transfer.
            token_transfer(request, session)
        take(temporary)

    try:
        await receive_body(request, temporary, max_bytes)
        await run_in_threadpool(store)
    finally:
        temporary.unlink(missing_ok=True)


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
    await _receive(request, sha256, MAX_LIBRARY_BYTES, receiver.take_library)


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
        await _receive(request, sha256, MAX_FILE_BYTES, lambda file: receiver.take_file(path, file))
    # Sent twice after a lost answer, or no longer needed: nothing to do.


@router.post("/api/transfer/missing", status_code=204)
def report_missing(
    body: MissingIn,
    _token: None = Depends(token_transfer),
    receiver: TransferReceiver = Depends(get_receiver),
) -> None:
    receiver.lacks(body.paths)
