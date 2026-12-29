"""File locations below DATA_DIR and MEDIA_DIR. The database stores them without the folder, `audio/…` or
`covers/…`, so they stay right when the audio moves to another disk."""

import errno
import os
import re
import secrets
import shutil
from contextlib import suppress
from pathlib import Path

from homejam.config import Settings

COVER_SIZES = (600, 120)
_MEDIA_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")


def _check_id(value: str) -> None:
    # Includes numeric SoundCloud ids and hashes of uploads and cuts.
    if not _MEDIA_ID.fullmatch(value):
        raise ValueError("Invalid media id")


def audio_rel_path(youtube_id: str) -> str:
    _check_id(youtube_id)
    return f"audio/{youtube_id[:2]}/{youtube_id}.m4a"


def original_rel_path(source_id: str) -> str:
    """The unmodified input, including potentially private tags. Never served directly."""
    _check_id(source_id)
    return f"audio/{source_id[:2]}/{source_id}.original"


def flac_rel_path(audio_id: str) -> str:
    _check_id(audio_id)
    return f"audio/{audio_id[:2]}/{audio_id}.flac"


def cover_rel_path(youtube_id: str, size: int) -> str:
    _check_id(youtube_id)
    if size not in COVER_SIZES:
        raise ValueError(f"unsupported cover size {size}")
    return f"covers/{youtube_id}_{size}.jpg"


def playlist_cover_rel_path(playlist_id: int) -> str:
    return f"covers/playlist_{playlist_id}.jpg"


def upload_rel_path(source_id: str) -> str:
    """The original of an own music file until it is processed."""
    _check_id(source_id)
    return f"uploads/{source_id}"


def absolute(settings: Settings, rel_path: str) -> Path:
    """Only media files belong here. The same volume holds cookies, the database and backups."""
    relative = Path(rel_path)
    if len(relative.parts) < 2 or relative.parts[0] not in {"audio", "covers", "uploads"}:
        raise ValueError("Invalid media path")
    # Covers are small and needed all the time, so they stay next to the database.
    root = settings.data_dir if relative.parts[0] == "covers" else settings.media_root
    target = root / relative
    if ".." in relative.parts or target.resolve() != root.resolve() / relative:
        raise ValueError("Invalid media path")
    return target


def move(source: Path, target: Path) -> None:
    """Like `os.replace`, also to another disk: `target` is the old or the whole new file at any moment."""
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.replace(source, target)
        return
    except OSError as exc:
        if exc.errno != errno.EXDEV:
            raise
    part = target.with_name(f"{target.name}.{secrets.token_hex(4)}.part")
    try:
        shutil.copyfile(source, part)
        os.replace(part, target)
    finally:
        part.unlink(missing_ok=True)
    source.unlink(missing_ok=True)


def _free(settings: Settings, folder: Path) -> int:
    return shutil.disk_usage(folder).free - settings.min_free_space_mb * 1024**2


def free_space(settings: Settings) -> int:
    """Bytes that new songs may take."""
    return max(0, _free(settings, settings.media_root))


def has_space(settings: Settings, incoming: int = 0, *, covers: int = 0) -> bool:
    """`covers` is the part of it that ends up next to the database. That disk always needs its reserve."""
    return _free(settings, settings.media_root) >= incoming and _free(settings, settings.data_dir) >= covers


def tmp_dir(settings: Settings) -> Path:
    """On the disk of the audio, which is finished here and then only renamed."""
    return settings.media_root / "tmp"


def transfer_library_dir(settings: Settings) -> Path:
    """For the databases of a transfer, next to the own one: SQLite does not work on every network
    drive, where the audio may lie."""
    return settings.data_dir / "transfer-library"


def remove_transfer_library(folder: Path) -> None:
    """One of the two folders in there, and the one around it when the other side does not need it."""
    shutil.rmtree(folder, ignore_errors=True)
    with suppress(OSError):
        folder.parent.rmdir()
