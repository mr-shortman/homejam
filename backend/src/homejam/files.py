"""Files as answers of the API."""

import re
from email.utils import formatdate
from pathlib import Path

from fastapi import Request
from fastapi.responses import FileResponse, Response, StreamingResponse
from sqlalchemy.orm import Session

from homejam.flac import FlacView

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


def send_flac(db: Session, request: Request, flac: FlacView, cache_control: str) -> Response:
    """Like `send_file`, for a file that is put together while it is sent."""
    db.close()
    etag = f'"{flac.modified:.6f}-{flac.size}"'
    headers = {
        "Accept-Ranges": "bytes",
        "Cache-Control": cache_control,
        "ETag": etag,
        "Last-Modified": formatdate(flac.modified, usegmt=True),
    }
    start, end, status = 0, flac.size, 200
    match = _RANGE.fullmatch(request.headers.get("range", "").replace(" ", ""))
    unchanged = request.headers.get("if-range", etag) in (etag, headers["Last-Modified"])
    # Several ranges at once are answered with the whole file, which is allowed.
    if match and unchanged and any(match.groups()):
        first, last = match.groups()
        if first:
            start = int(first)
            end = min(flac.size, int(last) + 1) if last else flac.size
        else:
            start = max(0, flac.size - int(last))
        if start >= end:
            return Response(status_code=416, headers={"Content-Range": f"bytes */{flac.size}"})
        status = 206
        headers["Content-Range"] = f"bytes {start}-{end - 1}/{flac.size}"
    headers["Content-Length"] = str(end - start)
    return StreamingResponse(flac.read(start, end), status, headers, "audio/flac")
