"""Protocol between the server and an analyzer. The analyzer always calls, the server never does.

Authentication is only the bearer token of the analyzer, so the prefix is exempt from the Origin check."""

import hashlib
import secrets
from pathlib import Path as FilePath
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from starlette.background import BackgroundTask

from homejam import media, originals, paths
from homejam.api.uploads import receive_body, upload_slot
from homejam.config import Settings
from homejam.db import get_db
from homejam.errors import AppError
from homejam.files import send_audio
from homejam.models import Analyzer, Track
from homejam.security import token_analyzer
from homejam.sound import (
    MODELS,
    SoundHub,
    analyzable_track,
    has_text_half,
    model_file,
    model_of,
    progress,
    unit_vector,
)
from homejam.uplink import Paced, Uplink, is_at_home

router = APIRouter(prefix="/api/analyzer", tags=["analyzer"])

MAX_SONGS = 20
MAX_MODEL_BYTES = 2 * 1024**3
MAX_VALUES = 8192


class ModelOut(BaseModel):
    key: str
    kind: str
    dimension: int
    # Whether the server has the files for search texts.
    text_half: bool


class WorkIn(BaseModel):
    model: str
    limit: int = Field(default=5, ge=1, le=MAX_SONGS)


class WorkOut(BaseModel):
    audio_ids: list[str]
    # Songs that still need this model, with those reserved now.
    remaining: int


class ResultIn(BaseModel):
    audio_id: str = Field(max_length=100)
    model: str
    vector: list[float] = Field(max_length=MAX_VALUES)
    description: str | None = Field(default=None, max_length=4000)


class FailureIn(BaseModel):
    audio_id: str = Field(max_length=100)
    model: str


def get_sound(request: Request) -> SoundHub:
    hub: SoundHub = request.app.state.sound
    return hub


def _track(db: Session, analyzer: Analyzer, audio_id: str) -> Track:
    """The same answer for songs that do not exist and for private ones nobody allowed."""
    track = analyzable_track(db, analyzer.owner_id, audio_id)
    if track is None:
        raise AppError(404, "track_not_found", "Track not found")
    return track


@router.get("/models", response_model=list[ModelOut])
def list_models(request: Request, _analyzer: Analyzer = Depends(token_analyzer)) -> list[ModelOut]:
    settings: Settings = request.app.state.settings
    return [
        ModelOut(
            key=model.key,
            kind=model.kind,
            dimension=model.dimension,
            text_half=has_text_half(settings, model.key),
        )
        for model in MODELS
    ]


@router.post("/work", response_model=WorkOut)
def take_work(
    body: WorkIn,
    analyzer: Analyzer = Depends(token_analyzer),
    db: Session = Depends(get_db),
    hub: SoundHub = Depends(get_sound),
) -> WorkOut:
    """Reserve songs for ten minutes; what is not done then goes to whoever asks next."""
    model = model_of(body.model)
    audio_ids = hub.take(db, analyzer.id, analyzer.owner_id, model.key, body.limit)
    state = next(state for state in progress(db, analyzer.owner_id) if state.kind == model.kind)
    if not audio_ids:
        hub.switch_models(db)
    return WorkOut(audio_ids=audio_ids, remaining=state.total - state.done - state.failed)


@router.get("/audio/{audio_id}", response_class=FileResponse)
def get_audio(
    audio_id: str,
    request: Request,
    analyzer: Analyzer = Depends(token_analyzer),
    db: Session = Depends(get_db),
) -> Response:
    track = _track(db, analyzer, audio_id)
    settings: Settings = request.app.state.settings
    at_home = is_at_home(request)
    audio = originals.playable(db, settings, track.youtube_id)
    if audio is not None and at_home:
        return send_audio(db, request, audio, "audio/mp4")
    original = originals.locate(db, settings, audio_id)
    db.close()
    if original is not None:
        source = original.path
    else:
        if audio is None:
            # Only a node has it.
            audio = request.app.state.copies.audio(audio_id)
            if at_home:
                return send_audio(db, request, audio, "audio/mp4")
        source = audio if isinstance(audio, FilePath) else audio.path
    # An analyzer hears every song, and the line of a home is small. An AAC copy of the whole library is what
    # `copies.py` avoids, so this file goes at once.
    packed = paths.tmp_dir(settings) / f"analyzer-{secrets.token_hex(8)}.mp4"
    try:
        if not paths.has_space(settings, source.stat().st_size):
            raise AppError(507, "storage_full", "No space for the audio file")
        media.to_small_mono(source, packed)
    except (AppError, media.MediaError, OSError) as exc:
        packed.unlink(missing_ok=True)
        if audio is not None:
            return _paced(request, send_audio(db, request, audio, "audio/mp4"))
        if isinstance(exc, AppError):
            raise
        raise AppError(404, "track_not_found", "The audio file is missing") from exc
    return _paced(
        request,
        FileResponse(packed, media_type="audio/mp4", background=BackgroundTask(packed.unlink, True)),
    )


def _paced(request: Request, answer: Response) -> Response:
    uplink: Uplink = request.app.state.uplink
    return answer if is_at_home(request) else Paced(answer, uplink)


@router.post("/results", status_code=204)
def put_result(
    body: ResultIn,
    analyzer: Analyzer = Depends(token_analyzer),
    db: Session = Depends(get_db),
    hub: SoundHub = Depends(get_sound),
) -> None:
    model = model_of(body.model)
    vector = unit_vector(body.vector, model.dimension)
    _track(db, analyzer, body.audio_id)
    hub.store(db, body.audio_id, model, vector, body.description)
    hub.switch_models(db)


@router.post("/failures", status_code=204)
def put_failure(
    body: FailureIn,
    analyzer: Analyzer = Depends(token_analyzer),
    db: Session = Depends(get_db),
    hub: SoundHub = Depends(get_sound),
) -> None:
    """The song could not be analyzed; after three times it is skipped."""
    model = model_of(body.model)
    _track(db, analyzer, body.audio_id)
    hub.failed(db, body.audio_id, model)


def _sha256(path: FilePath) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


# `receive_body` has the real limit; it reads the body only after the token was checked.
@router.put("/models/{key}/{name}", status_code=204, max_body_size=2 * MAX_MODEL_BYTES)
async def put_model_file(
    key: str,
    name: Literal["text.onnx", "tokenizer.json"],
    request: Request,
    sha256: str = Query(pattern="^[0-9a-f]{64}$"),
    _analyzer: Analyzer = Depends(token_analyzer),
    _slot: None = Depends(upload_slot),
    db: Session = Depends(get_db),
    hub: SoundHub = Depends(get_sound),
) -> None:
    """The half of a model that understands search texts. The analyzer makes it, because that needs far more
    memory than using it."""
    model = model_of(key)
    settings: Settings = request.app.state.settings
    db.close()
    temporary = paths.tmp_dir(settings) / f"model-{secrets.token_hex(8)}"

    def store() -> None:
        if _sha256(temporary) != sha256:
            raise AppError(400, "bad_request", "The file did not arrive completely")
        with request.app.state.sessionmaker() as session:
            # The admin may have revoked access during the transfer.
            token_analyzer(request, session)
            target = model_file(settings, model.key, name)
            paths.move(temporary, target)
            hub.switch_models(session)

    try:
        await receive_body(request, temporary, MAX_MODEL_BYTES)
        await run_in_threadpool(store)
    finally:
        temporary.unlink(missing_ok=True)
