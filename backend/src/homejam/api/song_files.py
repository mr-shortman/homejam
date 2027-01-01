"""Songs as files for other programs: with tags and a cover, in the format the user chose. The downloads in a
folder of the user are such files, because players and DJ software open them without this app.

The tags are those of the library, never what else was in the file of a user. A file is made for each request
and exists only while it is sent."""

import logging
import secrets
import threading
from pathlib import Path as FilePath
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session

from homejam import filing, media, originals, paths
from homejam.config import Settings
from homejam.copies import Copies
from homejam.db import get_db
from homejam.errors import AppError
from homejam.file_view import FileView
from homejam.files import send_audio
from homejam.models import User
from homejam.security import current_user
from homejam.uplink import Paced, Uplink, is_at_home
from homejam.visibility import get_visible_track

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/tracks", tags=["tracks"])

MAX_ID = 2**63 - 1
MP3_KBPS = 320
# Apps give up a request without an answer after a minute.
_WAIT_S = 40
_HEAD_BYTES = 4096
# A Raspberry Pi needs a whole core for one MP3 file.
_places = threading.BoundedSemaphore(2)

Format = Literal["m4a", "flac", "mp3"]
_TYPES: dict[Format, tuple[str, str]] = {
    "m4a": ("aac", "audio/mp4"),
    "flac": ("flac", "audio/flac"),
    "mp3": ("mp3", "audio/mpeg"),
}


def _open_and_forget(file: FilePath) -> FileView:
    """The file goes when nobody reads it any more, also when the connection breaks."""
    opened = file.open("rb", buffering=0)
    file.unlink()
    head = opened.read(_HEAD_BYTES)
    size = opened.seek(0, 2)
    return FileView(file, opened, head, len(head), size)


def _path_of(audio: FilePath | FileView) -> FilePath:
    return audio if isinstance(audio, FilePath) else audio.path


@router.get("/{track_id}/file.{ending}")
def song_file(
    request: Request,
    ending: Format,
    track_id: Annotated[int, Path(ge=0, le=MAX_ID)],
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> Response:
    """FLAC only when the song has it, `source_audio.flac` says so. MP3 is made of the best there is."""
    settings: Settings = request.app.state.settings
    copies: Copies = request.app.state.copies
    uplink: Uplink = request.app.state.uplink
    track = get_visible_track(db, track_id, user.id)
    if track.status != "ready":
        raise AppError(409, "track_not_ready", "Track is not ready for streaming")
    song = filing.song_of(track)
    audio_id = track.youtube_id
    has_flac = bool(track.source_audio and track.source_audio["flac"])
    if ending == "flac" and not has_flac:
        raise AppError(404, "track_not_found", "No lossless file of this song")
    lossless = originals.lossless(db, settings, audio_id) if has_flac and ending != "m4a" else None
    db.close()

    if lossless is not None:
        source = _path_of(lossless)
    elif ending == "flac":
        source = _path_of(copies.flac(audio_id))
    else:
        source = copies.path(audio_id)
    codec, media_type = _TYPES[ending]
    cover = paths.absolute(settings, paths.cover_rel_path(song.cover_id, 600)) if song.cover_id else None
    file = paths.tmp_dir(settings) / f"file-{secrets.token_hex(8)}.{ending}"
    if not _places.acquire(timeout=_WAIT_S):
        raise AppError(503, "track_not_ready", "Too many songs are being converted")
    try:
        # Without the pictures a source may have; an MP3 file is never much larger than its AAC source.
        if not paths.has_space(settings, 2 * source.stat().st_size + 16 * 1024**2):
            raise AppError(507, "storage_full", "No space for the audio file")
        media.write_tagged(
            source,
            file,
            codec,
            song.tags,
            cover if cover is not None and cover.is_file() else None,
            mp3_kbps=MP3_KBPS if ending == "mp3" else None,
            check=False,
        )
        view = _open_and_forget(file)
    except (media.MediaError, OSError) as exc:
        logger.warning("No %s file of track %s: %s", ending, track_id, type(exc).__name__)
        raise AppError(422, "processing_failed", "Could not process the media file") from exc
    finally:
        file.unlink(missing_ok=True)
        _places.release()
    answer = send_audio(db, request, view, media_type, "private, no-store")
    # Nobody listens to it now, so it takes what listeners leave of the line.
    return answer if is_at_home(request) else Paced(answer, uplink)
