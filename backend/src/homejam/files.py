"""Files as answers of the API."""

import re
from email.utils import formatdate
from pathlib import Path

from fastapi import Request
from fastapi.responses import FileResponse, Response, StreamingResponse
from sqlalchemy.orm import Session

from homejam.file_view import FileView

_RANGE = re.compile(r"bytes=(\d*)-(\d*)")


def send_file(
    db: Session, path: Path, media_type: str, cache_control: str | None = None, filename: str | None = None
) -> FileResponse:
    """Give the database connection back before the file is sent. The dependency `get_db` ends only after the
    answer, and a player reads a song as slowly as it plays: each of them would keep an open connection,
    with its memory, for that long."""
    db.close()
    headers = {"Cache-Control": cache_control} if cache_control is not None else None
    return FileResponse(path, media_type=media_type, headers=headers, filename=filename)


def send_audio(
    db: Session, request: Request, audio: Path | FileView, media_type: str, cache_control: str | None = None
) -> Response:
    """Like `send_file`, also for a file that is put together while it is sent."""
    if isinstance(audio, Path):
        return send_file(db, audio, media_type, cache_control)
    db.close()
    headers = {
        "Accept-Ranges": "bytes",
        "ETag": audio.etag,
        "Last-Modified": formatdate(audio.modified, usegmt=True),
    }
    if cache_control is not None:
        headers["Cache-Control"] = cache_control
    start, end, status = 0, audio.size, 200
    match = _RANGE.fullmatch(request.headers.get("range", "").replace(" ", ""))
    unchanged = request.headers.get("if-range", audio.etag) in (audio.etag, headers["Last-Modified"])
    # Several ranges at once are answered with the whole file, which is allowed.
    if match and unchanged and any(match.groups()):
        first, last = match.groups()
        if first:
            start = int(first)
            end = min(audio.size, int(last) + 1) if last else audio.size
        else:
            start = max(0, audio.size - int(last))
        if start >= end:
            return Response(status_code=416, headers={"Content-Range": f"bytes */{audio.size}"})
        status = 206
        headers["Content-Range"] = f"bytes {start}-{end - 1}/{audio.size}"
    headers["Content-Length"] = str(end - start)
    return StreamingResponse(audio.read(start, end), status, headers, media_type)
