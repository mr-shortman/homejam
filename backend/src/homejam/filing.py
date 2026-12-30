"""Readable names for originals: `Artist/Album/01 - Title.flac` in the library folder.

Imports know nothing of it: the worker keeps an original under its id in the data folder, and this loop
compares what the library says with where the files are. So the first run also moves everything from before,
and a new title, another cover or a merged artist needs no code of its own to reach the files.

A download that is AAC has only one file. It is played from here without its tags (`m4a.py`), so the one under
its id goes when it is filed. That includes those from before originals were kept.

What stays under its id: private songs, because everybody with access to the folder could see them, and the
whole audio of cut songs, which is not the song. Files of users keep every byte. Downloads have no tags of
their own and get those of the library, so that other programs know what they are."""

import asyncio
import hashlib
import json
import logging
import os
import re
import secrets
import shutil
import threading
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload, sessionmaker

from homejam import m4a, media, originals, paths
from homejam.config import Settings
from homejam.db import begin_write
from homejam.models import Album, LibraryFile, Track
from homejam.uploads import DISC_OFFSET

logger = logging.getLogger(__name__)

INTERVAL_S = 60.0
# The first run may have thousands of files, and others need the disk as well.
PAUSE_S = 0.05
# Bytes of a name: file systems allow 255, and there are endings and numbers.
MAX_NAME_BYTES = 180
_FORBIDDEN = re.compile(r'[<>:"/\\|?*\x00-\x1f\x7f]')
# Windows cannot open these, also with an ending.
_RESERVED = re.compile(r"(?:con|prn|aux|nul|com\d|lpt\d)(?:\..*)?", re.IGNORECASE)
_NUMBERED = re.compile(r"(.+) \(\d+\)")
# How a file begins, and what it is called then. The rest is decided by the codec.
_MAGIC = (
    (0, b"fLaC", ".flac"),
    (0, b"RIFF", ".wav"),
    (0, b"RF64", ".wav"),
    (0, b"FORM", ".aiff"),
    (0, b"wvpk", ".wv"),
    (0, b"MAC ", ".ape"),
    (0, b"TTA", ".tta"),
    (0, b"DSD ", ".dsf"),
    (0, b"MP+", ".mpc"),
    (0, b"MPCK", ".mpc"),
    (0, b"caff", ".caf"),
    (0, b"\x30\x26\xb2\x75", ".wma"),
    (0, b"\x1a\x45\xdf\xa3", ".mka"),
    (4, b"ftyp", ".m4a"),
)


@dataclass(frozen=True)
class _Song:
    """What the name and the tags of a file are made of."""

    track_id: int
    source_id: str
    uploaded: bool
    codec: str
    title: str
    artists: tuple[str, ...]
    album: str | None
    album_artist: str | None
    track_number: int | None
    year: int | None
    cover_id: str | None

    @property
    def is_single(self) -> bool:
        """The original is what listeners get, only with tags."""
        return not self.uploaded and self.codec == "aac"

    @property
    def number(self) -> tuple[int, int] | None:
        """Disc and number, as `track_number` holds both."""
        if self.album is None or self.track_number is None:
            return None
        disc, number = divmod(self.track_number, DISC_OFFSET)
        return disc + 1, number

    @property
    def stem(self) -> PurePosixPath:
        """The path without its ending."""
        name = self.title
        if self.number is not None:
            disc, number = self.number
            name = f"{number:02d} - {name}" if disc == 1 else f"{disc}-{number:02d} - {name}"
        folders = [self.album_artist or self.artists[0]]
        if self.album is not None:
            folders.append(self.album)
        return PurePosixPath(*map(safe_name, folders), safe_name(name))

    @property
    def tags(self) -> dict[str, str]:
        tags = {"title": self.title, "artist": "; ".join(self.artists)}
        if self.album is not None:
            tags["album"] = self.album
            tags["album_artist"] = self.album_artist or self.artists[0]
        if self.number is not None:
            disc, number = self.number
            tags["track"] = str(number)
            if disc > 1:
                tags["disc"] = str(disc)
        if self.year is not None:
            tags["date"] = str(self.year)
        return tags

    @property
    def tags_hash(self) -> str:
        return hashlib.sha256(json.dumps([self.tags, self.cover_id]).encode()).hexdigest()[:16]


def safe_name(text: str) -> str:
    """One part of a path that Linux, macOS, Windows and network drives accept."""
    name = " ".join(_FORBIDDEN.sub("_", text).split())
    # A dot in front hides a file, and Windows cuts dots and spaces at the end off.
    name = re.sub(r"^\.+", lambda dots: "_" * len(dots[0]), name).rstrip(". ")
    encoded = name.encode("utf-8", "replace")
    if len(encoded) > MAX_NAME_BYTES:
        name = encoded[:MAX_NAME_BYTES].decode("utf-8", "ignore").rstrip(". ")
    if not name or _RESERVED.fullmatch(name):
        name = f"_{name}"
    return name


def suffix_of(file: Path, codec: str) -> str:
    with file.open("rb") as opened:
        begin = opened.read(16)
    for offset, magic, suffix in _MAGIC:
        if begin[offset:].startswith(magic):
            return suffix
    if begin.startswith(b"OggS"):
        return ".opus" if codec == "opus" else ".ogg"
    return {"mp3": ".mp3", "aac": ".aac", "flac": ".flac"}.get(codec, ".mka")


class Filer:
    """`version` changes with the shared library, so that most of the time there is nothing to compare."""

    def __init__(
        self, settings: Settings, sessions: sessionmaker[Session], version: Callable[[], int]
    ) -> None:
        self.settings = settings
        self.sessions = sessions
        self.version = version
        self.stop = threading.Event()
        self.pause = PAUSE_S
        # What went wrong is not tried again until it changes or the server restarts.
        self._failed: dict[str, str] = {}
        self._complained = False

    async def run(self) -> None:
        try:
            seen: int | None = None
            while True:
                version = self.version()
                if version != seen:
                    try:
                        await asyncio.to_thread(self.file_all)
                        # A drive that is away may come back.
                        seen = None if self._complained else version
                    except Exception:
                        logger.exception("The originals could not be sorted into the library folder")
                await asyncio.sleep(INTERVAL_S)
        finally:
            self.stop.set()

    @property
    def _root(self) -> Path:
        return self.settings.library_dir

    def _is_ready(self, *, has_files: bool) -> bool:
        """A folder on another drive that is not mounted looks like an empty one."""
        root = self._root
        try:
            if self.settings.library_folder is None:
                root.mkdir(parents=True, exist_ok=True)
            ready = root.is_dir() and os.access(root, os.W_OK | os.X_OK)
            if ready and has_files:
                ready = not originals.is_library_away(self.settings)
        except OSError:
            ready = False
        if not ready and not self._complained:
            logger.warning("The library folder cannot be used, originals stay in the data folder")
        self._complained = not ready
        return ready

    def file_all(self) -> int:
        """Returns how many files were moved, written or deleted."""
        with self.sessions() as db:
            filed = {row.source_id: row for row in db.scalars(select(LibraryFile))}
            songs = self._songs(db)
            in_use = set(db.scalars(select(func.coalesce(Track.source_id, Track.youtube_id))))
        if not self._is_ready(has_files=bool(filed)):
            return 0
        for leftover in self._root.glob(".homejam-*"):
            leftover.unlink(missing_ok=True)
        done = 0
        for source_id, song in songs.items():
            row = filed.get(source_id)
            state = f"{song.stem} {song.tags_hash}"
            if self.stop.is_set() or self._failed.get(source_id) == state:
                continue
            if not self._needs_work(song, row):
                continue
            try:
                done += self._file(song, row)
            except (OSError, media.MediaError) as exc:
                self._failed[source_id] = state
                logger.warning(
                    "The original of track %s was not filed: %s", song.track_id, type(exc).__name__
                )
            self.stop.wait(self.pause)
        for source_id, row in filed.items():
            if source_id in songs or self.stop.is_set():
                continue
            try:
                done += self._withdraw(source_id, row, keep=source_id in in_use)
            except OSError as exc:
                logger.warning("The original %s stays in the library: %s", source_id, type(exc).__name__)
        return done

    # --- what should be ----------------------------------------------------------------------------------

    def _songs(self, db: Session, source_id: str | None = None) -> dict[str, _Song]:
        """The songs whose originals belong into the library folder, by source. Of an upload from before
        originals were kept there is none, and its AAC file must not be taken for it."""
        from_before = and_(Track.uploaded.is_(False), Track.codec == "aac", Track.file_path.is_not(None))
        statement = (
            select(Track)
            .where(
                Track.private_to.is_(None),
                Track.temporary_until.is_(None),
                Track.source_id.is_(None),
                or_(Track.source_audio.is_not(None), from_before),
                Track.status != "failed",
            )
            .options(
                joinedload(Track.artist),
                joinedload(Track.album).joinedload(Album.artist),
                selectinload(Track.guests),
            )
            .order_by(Track.id)
        )
        if source_id is not None:
            statement = statement.where(Track.youtube_id == source_id)
        songs = {}
        for track in db.scalars(statement):
            album = track.album
            songs[track.youtube_id] = _Song(
                track_id=track.id,
                source_id=track.youtube_id,
                uploaded=track.uploaded,
                codec=(track.source_audio or {"codec": track.codec}).get("codec") or "",
                title=track.title,
                artists=(track.artist.name, *(guest.name for guest in track.guests)),
                album=album.title if album is not None else None,
                album_artist=album.artist.name if album is not None else None,
                track_number=track.track_number,
                year=track.year,
                cover_id=track.cover_id,
            )
        return songs

    def _own(self, source_id: str, *, is_single: bool) -> Path:
        rel_path = paths.audio_rel_path if is_single else paths.original_rel_path
        return paths.absolute(self.settings, rel_path(source_id))

    def _gets_tags(self, song: _Song) -> bool:
        return not song.uploaded and media.tagged_suffix(song.codec) is not None

    def _needs_work(self, song: _Song, row: LibraryFile | None) -> bool:
        # Songs in music folders and those from before originals were kept have none.
        if self._own(song.source_id, is_single=song.is_single).is_file():
            return True
        if row is None:
            return song.is_single and self._is_lost(song)
        if self._gets_tags(song) and row.tags != song.tags_hash:
            return True
        return not _is_place(row.path, song.stem)

    # --- moving -------------------------------------------------------------------------------------------

    def _file(self, song: _Song, row: LibraryFile | None) -> int:
        root = self._root
        if song.is_single and row is None and self._find_again(song):
            # The server stopped before it was remembered.
            with self.sessions() as db:
                row = db.get(LibraryFile, song.source_id)
        own = self._own(song.source_id, is_single=song.is_single)
        before = root / row.path if row is not None else None
        if before is not None and not before.is_file():
            before = None
        # What listeners have got until now decides about the bytes of an AAC song.
        source = own if song.is_single and own.is_file() else before or own
        if not source.is_file():
            return self._find_again(song)
        writes = self._gets_tags(song) and (
            before is None
            or row is None
            or row.tags != song.tags_hash
            or (source == own and not _is_same_song(own, before))
        )
        staged = root / f".homejam-{secrets.token_hex(6)}"
        try:
            if writes:
                self._require_space(source)
                cover = None
                if song.cover_id is not None:
                    cover = paths.absolute(self.settings, paths.cover_rel_path(song.cover_id, 600))
                    cover = cover if cover.is_file() else None
                if not song.is_single:
                    media.write_tagged(source, staged, song.codec, song.tags, cover)
                elif not m4a.write_tagged(source, staged, song.tags, cover, song.source_id):
                    raise media.MediaError("The song cannot be sent without its tags")
            elif before is None:
                self._stage(source, staged)
            suffix = suffix_of(staged if before is None or writes else before, song.codec)
            with self.sessions() as db:
                begin_write(db)
                # That took a while: the song may have been changed, made private or deleted meanwhile.
                if self._songs(db, song.source_id).get(song.source_id) != song:
                    return 0
                stored = db.get(LibraryFile, song.source_id)
                if (stored.path if stored is not None else None) != (row.path if row is not None else None):
                    return 0
                now = row.path if row is not None and before is not None else None
                rel_path = self._free_path(db, song, suffix, now)
                target = root / rel_path
                self._make_folder(target.parent)
                if staged.exists():
                    # Other programs may read them, whatever the server keeps to itself elsewhere.
                    staged.chmod(0o644)
                if stored is None:
                    stored = LibraryFile(source_id=song.source_id)
                    db.add(stored)
                stored.path = rel_path
                stored.tags = song.tags_hash if self._gets_tags(song) else None
                with originals.MOVING:
                    if before is None:
                        os.replace(staged, target)
                    else:
                        if writes:
                            os.replace(staged, before)
                        if before != target:
                            os.rename(before, target)
                    db.commit()
            if song.is_single:
                _sync_folder(target.parent)
                self._own(song.source_id, is_single=False).unlink(missing_ok=True)
            own.unlink(missing_ok=True)
            if before is not None:
                self._remove_empty(before.parent)
            self._failed.pop(song.source_id, None)
            return 1
        finally:
            staged.unlink(missing_ok=True)

    def _make_folder(self, folder: Path) -> None:
        missing = []
        while folder != self._root and not folder.is_dir():
            missing.append(folder)
            folder = folder.parent
        for new in reversed(missing):
            new.mkdir(exist_ok=True)
            new.chmod(0o755)

    def _stage(self, source: Path, staged: Path) -> None:
        """The same file under another name, or a copy when it lies on another drive."""
        try:
            os.link(source, staged)
        except OSError:
            self._require_space(source)
            shutil.copyfile(source, staged)
            shutil.copystat(source, staged)

    def _require_space(self, source: Path) -> None:
        needed = self.settings.min_free_space_mb * 1024**2 + source.stat().st_size
        if shutil.disk_usage(self._root).free < needed:
            raise OSError("Not enough free space in the library folder")

    def _free_path(self, db: Session, song: _Song, suffix: str, now: str | None) -> str:
        """The name of the song, with a number when another file has it. Network drives and Windows see no
        difference between upper and lower case, so the names of the library do not either."""
        for number in range(1, 1000):
            name = f"{song.stem.name} ({number})" if number > 1 else song.stem.name
            rel_path = (song.stem.parent / f"{name}{suffix}").as_posix()
            if rel_path == now:
                return rel_path
            taken = select(LibraryFile.source_id).where(
                func.lower(LibraryFile.path) == func.lower(rel_path), LibraryFile.source_id != song.source_id
            )
            target = self._root / rel_path
            is_itself = now is not None and _is_same_file(target, self._root / now)
            if db.scalar(taken.limit(1)) is None and (is_itself or not os.path.lexists(target)):
                return rel_path
        raise OSError("No free name")

    def _is_lost(self, song: _Song) -> bool:
        """The power failed after the song got its name, and the database forgot it."""
        file = self._root / song.stem.with_name(f"{song.stem.name}.m4a")
        try:
            return m4a.id_of(file) is not None
        except OSError:
            return False

    def _find_again(self, song: _Song) -> int:
        """The file is not where it was. When the server stopped between moving and remembering, it already
        has its new name; otherwise somebody took it away."""
        parent = self._root / song.stem.parent
        if not parent.is_dir():
            return 0
        with self.sessions() as db:
            begin_write(db)
            stored = db.get(LibraryFile, song.source_id)
            for file in sorted(parent.iterdir()):
                rel_path = file.relative_to(self._root).as_posix()
                if not file.is_file() or not _is_place(rel_path, song.stem):
                    continue
                if (stored is None or song.is_single) and m4a.id_of(file) != song.source_id:
                    continue
                if db.scalar(select(LibraryFile.source_id).where(LibraryFile.path == rel_path)) is None:
                    if stored is None:
                        stored = LibraryFile(source_id=song.source_id)
                        db.add(stored)
                    stored.path = rel_path
                    stored.tags = None
                    db.commit()
                    return 1
        return 0

    def _withdraw(self, source_id: str, row: LibraryFile, *, keep: bool) -> int:
        """Nobody has the song any more, or it became private or cut: then the original goes back under its
        id."""
        file = self._root / row.path
        # One that got tags here and is the only file of its song.
        song = m4a.view(file) if row.tags is not None and file.suffix == ".m4a" and file.is_file() else None
        own = self._own(source_id, is_single=song is not None)
        if keep and file.is_file() and not own.is_file():
            own.parent.mkdir(parents=True, exist_ok=True)
            part = own.with_name(f"{own.name}.{secrets.token_hex(4)}.part")
            try:
                if song is not None:
                    self._require_own_space(file)
                    song.write_to(part)
                else:
                    try:
                        os.link(file, part)
                    except OSError:
                        self._require_own_space(file)
                        shutil.copyfile(file, part)
                os.replace(part, own)
            finally:
                part.unlink(missing_ok=True)
        with self.sessions() as db:
            begin_write(db)
            if self._songs(db, source_id):
                # It is shared again.
                return 0
            stored = db.get(LibraryFile, source_id)
            if stored is not None:
                db.delete(stored)
            db.commit()
        file.unlink(missing_ok=True)
        self._remove_empty(file.parent)
        return 1

    def _require_own_space(self, file: Path) -> None:
        if not paths.has_space(self.settings, file.stat().st_size):
            raise OSError("Not enough free space in the data folder")

    def _remove_empty(self, folder: Path) -> None:
        while folder != self._root and folder.is_relative_to(self._root):
            try:
                folder.rmdir()
            except OSError:
                return
            folder = folder.parent


def _is_place(rel_path: str, stem: PurePosixPath) -> bool:
    """Whether the file has the name it should have, apart from the ending and a number for a second one."""
    path = PurePosixPath(rel_path)
    if path.parent != stem.parent:
        return False
    # A title may have a dot itself, so only the last ending is cut off.
    name = path.name[: -len(path.suffix)] if path.suffix else path.name
    match = _NUMBERED.fullmatch(name)
    return name == stem.name or (match is not None and match[1] == stem.name)


def _is_same_song(first: Path, second: Path) -> bool:
    """Whether listeners get the same bytes of both."""
    ours, theirs = m4a.view(first), m4a.view(second)
    return ours is not None and theirs is not None and ours.etag == theirs.etag


def _sync_folder(folder: Path) -> None:
    """The new name is on the disk before the old file goes, also when the power fails then."""
    with suppress(OSError):
        opened = os.open(folder, os.O_RDONLY)
        try:
            os.fsync(opened)
        finally:
            os.close(opened)


def _is_same_file(first: Path, second: Path) -> bool:
    try:
        return os.path.samefile(first, second)
    except OSError:
        return False
