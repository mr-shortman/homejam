"""Deletes second files of songs that need only one, from before one was enough.

A song that is AAC or FLAC is played from its original (`originals.py`). Until 2026-12-29 every import made
another file for that, and some still appear, for example when a library comes over from an older server.
Downloads that get a name are not a matter of this: `filing.py` deletes the file it made the new one of."""

import logging
import time
from collections.abc import Callable
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from homejam import flac, m4a, media, originals, paths
from homejam.config import Settings
from homejam.file_view import FileView
from homejam.models import Track

logger = logging.getLogger(__name__)

# Pairs that are not the same after all, by their paths and sizes. They are compared once per start.
_different: set[tuple[str, int, str, int]] = set()


def remove_duplicates(
    settings: Settings,
    sessions: sessionmaker[Session],
    is_stopped: Callable[[], bool],
    *,
    unused_for_s: float = 0,
) -> int:
    """Returns how many bytes were freed. Files that were used just now stay until the next time."""
    newest = time.time() - unused_for_s
    freed = 0
    for second, kept in _pairs(settings, sessions):
        if is_stopped():
            break
        try:
            info = second.stat()
            pair = (str(second), info.st_size, str(kept), kept.stat().st_size)
            if max(info.st_atime, info.st_mtime) > newest or pair in _different:
                continue
            if media.audio_hash(second) != media.audio_hash(kept):
                _different.add(pair)
                continue
            second.unlink()
            freed += info.st_size
        except (OSError, media.MediaError) as exc:
            logger.warning("Two files of a song could not be compared: %s", type(exc).__name__)
    if freed:
        logger.info("Second files of songs were deleted, %d MB", freed // 1024**2)
    return freed


def _pairs(settings: Settings, sessions: sessionmaker[Session]) -> list[tuple[Path, Path]]:
    """What can go, and what stays instead."""
    whole = func.coalesce(Track.source_id, Track.youtube_id)
    pairs = []
    with sessions() as db:
        # PostgreSQL can compare the two values for DISTINCT, but not the whole JSON document.
        rows = db.execute(
            select(
                whole,
                Track.uploaded,
                Track.source_audio["flac"].as_boolean(),
                Track.source_audio["codec"].as_string(),
            )
            .where(Track.source_audio.is_not(None), Track.status == "ready")
            .distinct()
        ).all()
        for audio_id, uploaded, is_flac, codec in rows:
            if is_flac:
                rel_path, view = paths.flac_rel_path(audio_id), flac.view
            elif codec == "aac":
                rel_path, view = paths.audio_rel_path(audio_id), m4a.view
            else:
                continue
            made = paths.absolute(settings, rel_path)
            if not made.is_file():
                continue
            if uploaded:
                found = originals.locate(db, settings, audio_id)
                original = found.path if found is not None else None
                if original is not None and _has(view, original):
                    pairs.append((made, original))
            elif not is_flac:
                # Of a download the file without tags is the original, whatever YouTube packed it in.
                original = paths.absolute(settings, paths.original_rel_path(audio_id))
                if original.is_file() and _has(view, made):
                    pairs.append((original, made))
    return pairs


def _has(view: Callable[[Path], FileView | None], file: Path) -> bool:
    try:
        return view(file) is not None
    except OSError:
        return False
