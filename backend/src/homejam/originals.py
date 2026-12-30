"""Where the original of a source lies, and the staging of the original and lossless files of a new one.

An original is in one of three places: under its id in the data folder, with a readable name in the library
folder (`filing.py`), or in a music folder of the operator, which is only read (`folders.py`).

Where it can be, the original is the only file of a song: `playable` and `lossless` leave out its tags while
it is sent. A download that is AAC never gets a second file: its original is what `media.to_m4a` made of it,
under the name of the AAC file until it is filed."""

import os
import re
import shutil
import stat
import threading
from collections.abc import Callable, Iterator
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from homejam import flac, m4a, media, paths
from homejam.config import Settings
from homejam.cuts import Cut
from homejam.downloader import DownloadError
from homejam.file_view import FileView
from homejam.models import FolderFile, LibraryFile, MusicFolder
from homejam.schemas import SourceAudio

# Held while a file of the library folder gets another name, until the database knows it.
MOVING = threading.Lock()


@dataclass(frozen=True)
class Original:
    path: Path
    # In a folder of the operator, which can disappear at any time.
    foreign: bool = False


def signature(path: Path) -> str:
    """Changes when somebody writes to the file. Without the inode: network drives make up new ones."""
    info = path.stat(follow_symlinks=False)
    return f"{info.st_size}:{info.st_mtime_ns}"


def locate(db: Session, settings: Settings, source_id: str) -> Original | None:
    """The unmodified input of a source, None when it is gone or was never kept."""
    return next(_places(db, settings, source_id), None)


def _places(db: Session, settings: Settings, source_id: str) -> Iterator[Original]:
    own = paths.absolute(settings, paths.original_rel_path(source_id))
    if own.is_file():
        yield Original(own)
    filed = db.get(LibraryFile, source_id, populate_existing=True)
    if filed is not None:
        path = settings.library_dir / filed.path
        if path.is_file():
            yield Original(path)
    file = locate_foreign(db, settings, source_id)
    if file is not None:
        yield Original(file, foreign=True)


def is_library_away(settings: Settings) -> bool:
    """A folder on another drive that is not mounted looks like an empty one."""
    try:
        return all(entry.name.startswith(".") for entry in os.scandir(settings.library_dir))
    except OSError:
        return True


def locate_foreign(db: Session, settings: Settings, source_id: str) -> Path | None:
    """The file in a music folder. One that changed since the last scan is another song until the next one."""
    rows = db.execute(
        select(MusicFolder.name, FolderFile.path, FolderFile.signature)
        .join(FolderFile, FolderFile.folder_id == MusicFolder.id)
        .where(FolderFile.source_id == source_id)
        .order_by(FolderFile.missing, FolderFile.id)
    ).all()
    for name, rel_path, expected in rows:
        root = settings.folders.get(name)
        if root is None:
            continue
        path = root / rel_path
        try:
            # Nothing in the folder may lead out of it.
            if path.resolve() == root.resolve() / rel_path and signature(path) == expected:
                return path
        except OSError:
            continue
    return None


def elsewhere(db: Session, settings: Settings) -> Iterator[tuple[str, int]]:
    """The files outside of the data folder, as another server knows them: by the path they would have
    there, with their size. An older one asks for the AAC file of every song that is not lossless."""

    def with_audio(source_id: str, file: Path) -> Iterator[tuple[str, int]]:
        yield paths.original_rel_path(source_id), file.stat().st_size
        song = m4a.view(file) if file.suffix.lower() == ".m4a" else None
        if song is not None:
            yield paths.audio_rel_path(source_id), song.size

    for source_id, path, tags in db.execute(
        select(LibraryFile.source_id, LibraryFile.path, LibraryFile.tags)
    ):
        file = settings.library_dir / path
        if file.is_file():
            found = dict(with_audio(source_id, file))
            if tags is not None and len(found) == 2:
                # The song itself, which gets a name and tags there as well.
                found.pop(paths.original_rel_path(source_id))
            yield from found.items()
    in_folders = select(FolderFile.source_id).where(FolderFile.source_id.is_not(None), ~FolderFile.missing)
    for foreign_id in db.scalars(in_folders.distinct()).all():
        foreign = locate_foreign(db, settings, foreign_id) if foreign_id is not None else None
        if foreign_id is not None and foreign is not None:
            yield from with_audio(foreign_id, foreign)


def file_of(db: Session, settings: Settings, rel_path: str) -> Path | FileView:
    """The file for a path below the data folder, wherever an original is now."""
    file = paths.absolute(settings, rel_path)
    if not file.is_file() and file.suffix == ".m4a":
        return playable(db, settings, file.stem) or file
    if not file.is_file() and file.suffix == ".original":
        original = locate(db, settings, file.stem)
        if original is not None:
            return original.path
    return file


_COVER_NAMES = ("cover", "folder", "front", "album")
_COVER_SUFFIXES = (".jpg", ".jpeg", ".png", ".webp")
_MAX_COVER_BYTES = 32 * 1024**2
_DISC = re.compile(r"(?:cd|dis[ck])[ _-]*(\d{1,2})\b.*", re.IGNORECASE)


def disc_of(folder: str) -> int | None:
    """The number of a folder like "CD 2", which is only a part of an album."""
    match = _DISC.fullmatch(folder.strip())
    return int(match[1]) if match else None


def find_cover(file: Path) -> Path | None:
    """`cover.jpg` or the like next to a song, or one folder up when it lies in "CD 1"."""
    folders = [file.parent]
    if disc_of(file.parent.name) is not None:
        folders.append(file.parent.parent)
    for folder in folders:
        found: dict[str, Path] = {}
        try:
            for path in folder.iterdir():
                name, suffix = path.stem.casefold(), path.suffix.casefold()
                if name in _COVER_NAMES and suffix in _COVER_SUFFIXES:
                    info = path.stat(follow_symlinks=False)
                    if stat.S_ISREG(info.st_mode) and 0 < info.st_size <= _MAX_COVER_BYTES:
                        found[name] = path
        except OSError:
            continue
        for name in _COVER_NAMES:
            if name in found:
                return found[name]
    return None


def lossless(db: Session, settings: Settings, audio_id: str) -> Path | FileView | None:
    """What `/stream.flac` sends: the file made for it, or an original without what may be private in it."""
    made = paths.absolute(settings, paths.flac_rel_path(audio_id))
    if made.is_file():
        return made
    return _view_of_original(db, settings, audio_id, flac.view)


def playable(db: Session, settings: Settings, audio_id: str) -> Path | FileView | None:
    """What `/stream` sends, in the same way. None: `copies.py` has to make it."""
    made = paths.absolute(settings, paths.audio_rel_path(audio_id))
    with suppress(FileNotFoundError):
        # With a view the player notices nothing when the file is filed while it plays.
        return m4a.view(made) or made
    return _view_of_original(db, settings, audio_id, m4a.view)


def _view_of_original(
    db: Session, settings: Settings, audio_id: str, view: Callable[[Path], FileView | None]
) -> FileView | None:
    for original in _places(db, settings, audio_id):
        with suppress(OSError):
            found = view(original.path)
            if found is not None:
                return found
    return None


@dataclass
class PreparedSource:
    audio: SourceAudio
    files: list[tuple[Path, Path]]

    def install(self) -> None:
        """Called under the worker's write lock. Another user may just have imported the same source."""
        for staged, target in self.files:
            if not target.is_file():
                target.parent.mkdir(parents=True, exist_ok=True)
                staged.replace(target)


def prepare(
    db: Session,
    settings: Settings,
    source: Path,
    source_id: str,
    info: SourceAudio,
    work_dir: Path,
    audio_id: str,
    cut: Cut | None,
    *,
    keeps_bytes: bool,
) -> PreparedSource:
    """Hard-link the immutable input when possible. A failed conversion only leaves files in the job
    directory, which the worker removes. The upload stays available for a retry. `keeps_bytes`: it is a file
    of a user, which nobody changes."""
    original = paths.absolute(settings, paths.original_rel_path(source_id))
    files: list[tuple[Path, Path]] = []
    known = locate(db, settings, source_id)
    if known is not None:
        source = known.path
        info = media.probe_audio(source).source(source)
    else:
        staged = work_dir / "source.original"
        try:
            os.link(source, staged)
        except OSError:
            if not paths.has_space(settings, info.size_bytes):
                raise DownloadError("storage_full", "No space for original") from None
            shutil.copyfile(source, staged)
        files.append((staged, original))
        source = staged

    # A FLAC file needs no second copy for the streams, unless it gets other tags in the library folder: that
    # may change more than the tags.
    if info.flac and not (keeps_bytes and flac.is_flac(source)):
        whole = paths.absolute(settings, paths.flac_rel_path(source_id))
        if not whole.is_file():
            if not paths.has_space(settings, info.size_bytes):
                raise DownloadError("storage_full", "No space for lossless audio")
            staged = work_dir / "source.flac"
            media.to_flac(source, staged, copy=info.codec == "flac")
            files.append((staged, whole))
            whole = staged
        if cut is not None:
            target = paths.absolute(settings, paths.flac_rel_path(audio_id))
            if not target.is_file():
                staged = work_dir / "cut.flac"
                media.to_flac(whole, staged, start_ms=cut.start_ms, end_ms=cut.end_ms)
                files.append((staged, target))
    return PreparedSource(info, files)


def cut_flac(db: Session, settings: Settings, source_id: str, audio_id: str, cut: Cut) -> None:
    whole = paths.absolute(settings, paths.flac_rel_path(source_id))
    target = paths.absolute(settings, paths.flac_rel_path(audio_id))
    if target.is_file():
        return
    if not whole.is_file():
        original = locate(db, settings, source_id)
        if original is None:
            raise media.MediaError("The original file cannot be read at the moment")
        whole = original.path
    media.to_flac(whole, target, start_ms=cut.start_ms, end_ms=cut.end_ms)
