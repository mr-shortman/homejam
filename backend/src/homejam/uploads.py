"""Own music files. An uploaded file waits in `uploads` until its user imports it; the import is
a normal job whose items the worker makes from the files instead of downloads."""

import hashlib
import re
import time
from base64 import urlsafe_b64encode
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path, PurePosixPath
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from homejam import catalog, media, originals, paths
from homejam.config import Settings
from homejam.errors import AppError
from homejam.importer import detach_items, refresh_job
from homejam.matching import comparable_title, strip_featuring
from homejam.metadata import title_with_guests
from homejam.models import (
    Album,
    Artist,
    FolderFile,
    ImportJob,
    ImportJobItem,
    Track,
    Upload,
    User,
    utcnow,
)
from homejam.schemas import SourceAudio
from homejam.visibility import in_library, usable_tracks, visible_to

# `import_jobs.url` of an import of own files.
UPLOAD_JOB_URL = "upload:"
MAX_FILE_BYTES = 1024**3
MAX_NAME_LENGTH = 200
# Two recordings with the same title and artist may be the same song up to this difference. The user decides.
SAME_SONG_TOLERANCE_S = 5
# A file that belongs to nothing is deleted when it is older than this.
UNUSED_FILE_AGE_S = 3600
# Discs of one album follow each other: `track_number` only orders the album.
DISC_OFFSET = 1000
UNKNOWN_ARTIST = "Unknown artist"
# Folders of these names hold songs of many artists.
_SAMPLERS = frozenset(("various artists", "various", "va", "compilations", "soundtracks", "sampler"))

_NUMBER_PREFIX = re.compile(r"^(?:\d{1,3}\s*[-._)]\s*|0\d\s+)(?=\S)")
# "1999 - Album" and "Album (1999)", as folders are called.
_YEAR_FIRST = re.compile(r"[\[(]?((?:19|20)\d\d)[\])]?\s*[-._]?\s+(?=\S)(.+)")
_YEAR_LAST = re.compile(r"(.+?)\s*[\[(]((?:19|20)\d\d)[\])]")
# "2-03 Title": the disc, then the number.
_DISC_PREFIX = re.compile(r"^(\d)-(\d\d)\b\s*[-._)]?\s*(?=\S)")
_ARTIST_SEPARATOR = re.compile(r"\s*[,;&/]\s*|\s+(?:x|and|und|vs\.?)\s+", re.IGNORECASE)


# --- metadata -------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class FileMetadata:
    title: str
    artist: str
    guests: list[str]
    album: str | None
    album_artist: str | None  # only when it is not `artist`
    track_number: int | None
    year: int | None


def _clean(value: str | None) -> str | None:
    """One line without control characters, at most 200 characters; None when nothing is left."""
    if value is None:
        return None
    text = "".join(char if char.isprintable() else " " for char in value)
    return " ".join(text.split())[:MAX_NAME_LENGTH].strip() or None


def _names(value: str | None) -> list[str]:
    """Several artists in one tag are joined with `;` by ffmpeg."""
    return [name for part in (value or "").split(";") if (name := _clean(part))]


def _first_name(value: str | None) -> str | None:
    return next(iter(_names(value)), None)


def _leading_int(value: str | None) -> int | None:
    match = re.match(r"\s*(\d{1,4})", value or "")
    return int(match[1]) or None if match is not None else None


@dataclass(frozen=True)
class PathNames:
    """What the place of a file says: `Artist/Album/01 - Title.flac`, with `CD 1` between the last two."""

    artist: str | None = None
    album: str | None = None
    year: int | None = None
    disc: int | None = None


def read_path(path: PurePosixPath) -> PathNames:
    """`path` begins below the folder of the music."""
    folders = [name for folder in path.parent.parts if (name := _clean(folder.replace("_", " ")))]
    disc = originals.disc_of(folders[-1]) if len(folders) > 1 else None
    if disc is not None:
        folders.pop()
    if len(folders) < 2:
        return PathNames(artist=folders[0] if folders else None, disc=disc)
    artist, album = folders[-2:]
    year = None
    if match := _YEAR_LAST.fullmatch(album):
        album, year = match[1], int(match[2])
    elif match := _YEAR_FIRST.fullmatch(album):
        year, album = int(match[1]), match[2]
    prefix = f"{artist} - ".casefold()
    if album.casefold().startswith(prefix) and len(album) > len(prefix):
        album = album[len(prefix) :]
    return PathNames(artist, album.strip(), year, disc)


def read_metadata(tags: Mapping[str, str], file_name: str, place: PathNames | None = None) -> FileMetadata:
    """The tags of the file; what they do not say comes from its place, or for the artist and the title from a
    name like `01 - Artist - Title.mp3`."""
    place = place or PathNames()

    def tag(*names: str) -> str | None:
        return next((tags[name] for name in names if tags.get(name, "").strip()), None)

    stem = _clean(Path(file_name).stem.replace("_", " ")) or "Unknown title"
    number_of_name: int | None = None
    if place.album is not None and (match := _DISC_PREFIX.match(stem)):
        name = stem[match.end() :]
        number_of_name = (int(match[1]) - 1) * DISC_OFFSET + int(match[2])
    else:
        name = _NUMBER_PREFIX.sub("", stem)
        if place.album is not None and name != stem:
            number_of_name = _leading_int(stem)
            if number_of_name is not None and place.disc:
                number_of_name += (place.disc - 1) * DISC_OFFSET
    left, separator, right = name.partition(" - ")
    artist_of_name = left.strip() if separator and right.strip() else None
    # "Song - Live" in the folder of an artist has no second artist in its name. A sampler does.
    if (
        place.artist is not None
        and artist_of_name is not None
        and artist_of_name.casefold() != place.artist.casefold()
        and catalog.normalize_name(place.artist) not in _SAMPLERS
    ):
        artist_of_name = None

    title = _clean(tag("title"))
    # Picard lists the artists one by one in `ARTISTS`; `ARTIST` is then a text like `A & B`.
    artists = _names(tag("artists")) or _names(tag("artist"))
    artist = artists[0] if artists else None
    if title is None:
        title = right.strip() if artist_of_name is not None else name
    if artist is None:
        artist = _first_name(tag("album_artist", "albumartist", "album artist")) or artist_of_name
    artist = artist or place.artist or UNKNOWN_ARTIST

    album_artist = _first_name(tag("album_artist", "albumartist", "album artist"))
    if album_artist is None and tags.get("compilation", "").strip() == "1":
        album_artist = "Various Artists"
    album = _clean(tag("album"))
    if album is None and place.album is not None:
        album = place.album
        album_artist = album_artist or place.artist
    number = _leading_int(tag("track", "tracknumber"))
    disc = _leading_int(tag("disc", "discnumber")) or place.disc
    if number is not None and disc is not None:
        number += (disc - 1) * DISC_OFFSET
    if number is None:
        number = number_of_name
    year = _leading_int(tag("date", "year")) or place.year
    return FileMetadata(
        title=title,
        artist=artist,
        guests=artists[1:],
        album=album,
        album_artist=album_artist if album_artist != artist else None,
        track_number=number,
        year=year if year is not None and 1900 <= year <= 2100 else None,
    )


# --- files ----------------------------------------------------------------------------------------------


def recording_tags(tags: Mapping[str, str]) -> tuple[str | None, str | None]:
    """Picard's MUSICBRAINZ_TRACKID identifies the recording, not the track of a release."""
    tags = {key.lower().replace(" ", "").replace("_", ""): value for key, value in tags.items()}
    mbid = tags.get("musicbrainzrecordingid") or tags.get("musicbrainztrackid", "")
    try:
        recording = str(UUID(mbid.strip()))
    except ValueError:
        recording = None
    isrc = (tags.get("isrc") or tags.get("tsrc", "")).upper().replace("-", "").strip()
    return recording, isrc if re.fullmatch(r"[A-Z]{2}[A-Z0-9]{3}[0-9]{7}", isrc) else None


def source_id_of(digest: bytes) -> str:
    """The id of a file, in the form of a YouTube id because covers, bridges and apps expect one."""
    return urlsafe_b64encode(digest).decode()[:11]


def hash_file(path: Path) -> str:
    with path.open("rb") as file:
        return source_id_of(hashlib.file_digest(file, "sha256").digest())


def _is_needed(db: Session, source_id: str) -> bool:
    """Whether the file still waits for its import, or its job item could still use it."""
    if db.scalar(select(Upload.id).where(Upload.source_id == source_id).limit(1)) is not None:
        return True
    item = select(ImportJobItem.id).where(
        ImportJobItem.youtube_id == source_id,
        ImportJobItem.track_id.is_not(None),
        ImportJobItem.status.in_(("queued", "downloading", "processing", "failed")),
    )
    return db.scalar(item.limit(1)) is not None


def delete_unneeded(db: Session, settings: Settings, source_ids: Iterable[str]) -> None:
    for source_id in source_ids:
        if not _is_needed(db, source_id):
            paths.absolute(settings, paths.upload_rel_path(source_id)).unlink(missing_ok=True)


def clean_up(db: Session, settings: Settings, created_before: datetime) -> int:
    """Forget uploads that nobody imported and delete files that belong to nothing; returns the number of
    forgotten uploads. Commits."""
    old = db.scalars(
        select(Upload).where(Upload.created_at < created_before, Upload.auto_private.is_(None))
    ).all()
    for upload in old:
        db.delete(upload)
    db.commit()
    if settings.uploads_dir.is_dir():
        newest = time.time() - UNUSED_FILE_AGE_S
        unused = [file.name for file in settings.uploads_dir.iterdir() if file.stat().st_mtime < newest]
        delete_unneeded(db, settings, unused)
    return len(old)


# --- uploads --------------------------------------------------------------------------------------------


def restores_original(track: Track, source_id: str) -> bool:
    """The same file can bring back the original of an old upload, even after a rename."""
    return track.youtube_id == source_id and track.lacks_original


def add_upload(
    db: Session,
    settings: Settings,
    user_id: int,
    file: Path,
    file_name: str,
    *,
    auto_private: bool | None = None,
    place: PathNames | None = None,
) -> Upload:
    """Take over the received `file`. A file that already waits is not added twice. Commits."""
    try:
        info = media.probe_upload(file)
    except media.MediaError as exc:
        raise AppError(400, "invalid_audio", "Not a readable audio file") from exc
    source_id = hash_file(file)
    track = db.scalar(
        select(Track)
        .where(
            or_(Track.youtube_id == source_id, Track.source_id == source_id),
            Track.status != "failed",
            visible_to(user_id),
        )
        .order_by(Track.id)
        .limit(1)
    )
    if track is not None and not (track.status == "ready" and restores_original(track, source_id)):
        raise AppError(
            409, "already_in_library", "This file is already in the library", {"other_id": track.id}
        )

    target = paths.absolute(settings, paths.upload_rel_path(source_id))
    target.parent.mkdir(parents=True, exist_ok=True)
    file.replace(target)
    waiting = db.scalar(select(Upload).where(Upload.user_id == user_id, Upload.source_id == source_id))
    if waiting is not None:
        if auto_private is None and waiting.auto_private is not None:
            raise AppError(409, "awaiting_review", "The file is waiting under Audio quality")
        return waiting
    metadata = read_metadata(info.tags, file_name, place)
    upload = new_upload(
        user_id, source_id, file_name, info, info.audio.source(target), metadata, auto_private
    )
    db.add(upload)
    try:
        db.commit()
    except IntegrityError:
        # Two copies of the file arrived at the same time.
        db.rollback()
        return db.scalars(
            select(Upload).where(Upload.user_id == user_id, Upload.source_id == source_id)
        ).one()
    return upload


def new_upload(
    user_id: int,
    source_id: str,
    file_name: str,
    info: media.UploadInfo,
    quality: SourceAudio,
    metadata: FileMetadata,
    auto_private: bool | None,
) -> Upload:
    recording_id, isrc = recording_tags(info.tags)
    return Upload(
        user_id=user_id,
        source_id=source_id,
        file_name=file_name,
        recording_id=recording_id,
        isrc=isrc,
        source_audio=quality.model_dump(),
        auto_private=auto_private,
        file_size=quality.size_bytes,
        title=metadata.title,
        artist=metadata.artist,
        guests=metadata.guests,
        album=metadata.album,
        album_artist=metadata.album_artist,
        track_number=metadata.track_number,
        year=metadata.year,
        duration_s=info.duration_s,
        created_at=utcnow(),
    )


def _album_order(upload: Upload) -> tuple[str, str, int, str, int]:
    return (
        (upload.album_artist or upload.artist).casefold(),
        (upload.album or "").casefold(),
        upload.track_number or 0,
        upload.file_name.casefold(),
        upload.id,
    )


def waiting_uploads(db: Session, user_id: int, *, automatic: bool = False) -> list[Upload]:
    """In the order of albums, so that new tracks are added in it."""
    group = Upload.auto_private.is_not(None) if automatic else Upload.auto_private.is_(None)
    uploads = db.scalars(select(Upload).where(Upload.user_id == user_id, group)).all()
    return sorted(uploads, key=_album_order)


# --- songs that are already in the library --------------------------------------------------------------


def _title_key(title: str) -> str:
    return comparable_title(title) or title.strip().casefold()


def _artist_keys(name: str) -> set[str]:
    """The whole name and the first of several artists: the library only keeps the first one."""
    names = {name, strip_featuring(name)}
    names |= {_ARTIST_SEPARATOR.split(value)[0] for value in names}
    return {key for key in map(catalog.normalize_name, names) if key}


@dataclass(frozen=True)
class Song:
    """What `LibrarySongs` compares, for songs that are not an upload."""

    title: str
    artist: str
    # None: nobody knows, so any length fits.
    duration_s: int | None
    source_id: str
    recording_id: str | None = None


def _in_folders(db: Session, source_ids: Sequence[str] | None) -> set[str]:
    """Which of these sources, or which of all, lie in a music folder."""
    statement = select(FolderFile.source_id).where(FolderFile.source_id.is_not(None))
    if source_ids is None:
        return {source_id for source_id in db.scalars(statement) if source_id}
    found: set[str] = set()
    for start in range(0, len(source_ids), catalog.ID_CHUNK):
        chunk = source_ids[start : start + catalog.ID_CHUNK]
        found |= {id for id in db.scalars(statement.where(FolderFile.source_id.in_(chunk))) if id}
    return found


class LibrarySongs:
    """Finds tracks in the library of the user that may be the same song as an upload: same title and artist,
    nearly the same length."""

    def __init__(self, db: Session, user_id: int, uploads: Sequence[Upload | Song]) -> None:
        self._tracks: dict[tuple[str, str], list[Track]] = {}
        self._recordings: dict[str, list[Track]] = {}
        self._restore: dict[str, Track] = {}
        # A collection has a song on the album and on a sampler, and both belong into the library: files in
        # music folders are only compared with songs from elsewhere.
        self._foreign: set[str] = set()
        if not uploads:
            return
        ids_of_uploads = [upload.source_id for upload in uploads if isinstance(upload, Upload)]
        if ids_of_uploads and _in_folders(db, ids_of_uploads):
            self._foreign = _in_folders(db, None)
        wanted = {key for upload in uploads for key in _artist_keys(upload.artist)}
        artists = db.execute(select(Artist.id, Artist.name)).all()
        ids = [artist_id for artist_id, name in artists if _artist_keys(name) & wanted]
        recordings = {item.recording_id for item in uploads if item.recording_id}
        sources = {item.source_id for item in uploads if isinstance(item, Upload)}
        query = select(Track).where(
            or_(Track.artist_id.in_(ids), Track.recording_id.in_(recordings), Track.youtube_id.in_(sources)),
            in_library(user_id),
        )
        for track in db.scalars(query.options(selectinload(Track.artist))):
            self.add(track)

    def add(self, track: Track) -> None:
        if restores_original(track, track.youtube_id) and (
            track.private_to is not None or track.youtube_id not in self._restore
        ):
            self._restore[track.youtube_id] = track
        if track.recording_id:
            self._recordings.setdefault(track.recording_id, []).append(track)
        for artist in _artist_keys(track.artist.name):
            self._tracks.setdefault((_title_key(track.title), artist), []).append(track)

    def find(self, upload: Upload | Song) -> Track | None:
        if isinstance(upload, Upload) and upload.source_id in self._restore:
            return self._restore[upload.source_id]
        return next(iter(self.matches(upload)), None)

    def matches(self, upload: Upload | Song) -> list[Track]:
        """The best one first."""
        title = _title_key(upload.title)

        def difference(track: Track) -> int:
            if track.duration_s is None or upload.duration_s is None:
                return 0
            return abs(track.duration_s - upload.duration_s)

        found = {
            track.id: track
            for artist in _artist_keys(upload.artist)
            for track in self._tracks.get((title, artist), ())
            if track.youtube_id != upload.source_id and difference(track) <= SAME_SONG_TOLERANCE_S
        }
        is_foreign = upload.source_id in self._foreign
        if upload.recording_id:
            found = {key: t for key, t in found.items() if not t.recording_id}
            for t in self._recordings.get(upload.recording_id, []):
                if t.youtube_id != upload.source_id and difference(t) <= SAME_SONG_TOLERANCE_S:
                    found[t.id] = t
        # One without audio only counts when there is nothing better, and the user's own copy comes first.
        return sorted(
            (
                track
                for track in found.values()
                if not (is_foreign and (track.source_id or track.youtube_id) in self._foreign)
            ),
            key=lambda track: (
                track.status == "failed",
                bool(upload.recording_id) and track.recording_id != upload.recording_id,
                track.private_to is None,
                difference(track),
                track.id,
            ),
        )


# --- import ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class UploadImport:
    job: ImportJob | None  # None when nothing could be imported
    tracks: list[Track]  # created or reset
    waiting: int


def is_busy(db: Session, track: Track) -> bool:
    """The track is being loaded, or another own file is about to replace its audio."""
    if track.status in ("downloading", "processing"):
        return True
    queued = (
        select(ImportJobItem.id)
        .join(ImportJob, ImportJob.id == ImportJobItem.job_id)
        .where(
            ImportJobItem.track_id == track.id,
            ImportJobItem.status == "queued",
            ImportJob.url == UPLOAD_JOB_URL,
        )
    )
    return db.scalar(queued.limit(1)) is not None


def _album_of(db: Session, upload: Upload) -> Album | None:
    if upload.album is None:
        return None
    owner = catalog.get_or_create_artist(db, upload.album_artist or upload.artist)
    return catalog.get_or_create_album(db, owner, upload.album, upload.year)


def _complete(db: Session, track: Track, upload: Upload) -> None:
    """Fill what an existing track does not know about its album; everything else stays as it is."""
    if track.album is None:
        track.album = _album_of(db, upload)
        if track.album is not None:
            track.track_number = upload.track_number
    elif track.track_number is None and catalog.normalize_name(track.album.title) == catalog.normalize_name(
        upload.album or ""
    ):
        track.track_number = upload.track_number
    if track.year is None:
        track.year = upload.year


def _reset(track: Track) -> None:
    track.status = "pending"
    track.error_code = None
    track.error = None


def _new_track(db: Session, user: User, upload: Upload, private: bool) -> Track:
    artist = catalog.get_or_create_artist(db, upload.artist)
    album = _album_of(db, upload)
    track = Track(
        youtube_id=upload.source_id,
        uploaded=True,
        recording_id=upload.recording_id,
        isrc=upload.isrc,
        title=title_with_guests(upload.title, upload.artist),
        artist=artist,
        album=album,
        track_number=upload.track_number if album is not None else None,
        year=upload.year,
        duration_s=upload.duration_s,
        status="pending",
        source_title=upload.file_name,
        source_channel=upload.artist,
        added_by=user.id,
        added_at=utcnow(),
        private_to=user.id if private else None,
    )
    db.add(track)
    catalog.set_guests(db, track, upload.guests)
    return track


def _job_title(uploads: Sequence[Upload]) -> str:
    first = uploads[0]
    if len(uploads) == 1:
        return first.title
    albums = {(upload.album_artist or upload.artist, upload.album) for upload in uploads}
    if len(albums) == 1 and first.album is not None:
        return f"{first.album_artist or first.artist} - {first.album}"
    return f"{first.title} + {len(uploads) - 1}"


def import_uploads(
    db: Session,
    settings: Settings,
    user: User,
    *,
    private: bool = False,
    replace: Collection[int] = (),
    skip: Collection[int] = (),
    keep: Collection[int] = (),
    only: Collection[Upload] | None = None,
    targets: Mapping[str, Track] | None = None,
) -> UploadImport:
    """Import what waits for `user`. A file whose song is already in the library is only imported when its id
    is in `replace` (the track gets the file as its audio) and dropped when it is in `skip`; without a
    decision it keeps waiting, and so does one whose track is busy. A track whose download failed has no audio
    to lose, so it gets the file without a decision.

    A private import never touches a shared track, because its file would be heard by everybody: instead of
    `replace` there is `keep`, a private track next to the shared one. `targets` are the tracks whose own file
    in a music folder has other audio now, by the new source; they get it without a decision. Commits."""
    targets = targets or {}
    if only is None:
        uploads = waiting_uploads(db, user.id)
    else:
        if any(upload.user_id != user.id or (upload.auto_private and not private) for upload in only):
            raise AppError(403, "forbidden", "Cannot change the owner or share a private import")
        uploads = sorted(only, key=_album_order)
    dropped = [upload for upload in uploads if upload.id in skip]
    uploads = [upload for upload in uploads if upload.id not in skip]
    known = usable_tracks(db, user.id, [upload.source_id for upload in uploads], private)
    songs = LibrarySongs(db, user.id, uploads)
    created: list[Track] = []
    reset: list[Track] = []
    completed: list[Track] = []
    taken: list[tuple[Upload, Track, str]] = []
    for upload in uploads:
        status = "queued"
        track = known.get(upload.source_id)
        if track is not None and not restores_original(track, upload.source_id):
            # Another user imported the same file meanwhile, or its first import failed.
            if track.status == "failed":
                detach_items(db, track)
                _reset(track)
                reset.append(track)
            else:
                status = "reused"
        else:
            target = targets.get(upload.source_id)
            track = target or songs.find(upload)
            if private and track is not None and track.private_to is None:
                if track.status != "failed" and upload.id not in keep:
                    continue
                track = None
            if track is None:
                track = _new_track(db, user, upload, private)
                created.append(track)
                songs.add(track)
            elif (upload.id not in replace and target is None and track.status != "failed") or is_busy(
                db, track
            ):
                continue
            else:
                detach_items(db, track)
                _complete(db, track, upload)
                completed.append(track)
                if track.status == "failed":
                    _reset(track)
                    reset.append(track)
        taken.append((upload, track, status))
        db.flush()

    job = None
    if taken:
        job = ImportJob(
            user_id=user.id,
            url=UPLOAD_JOB_URL,
            type="video" if len(taken) == 1 else "playlist",
            title=_job_title([upload for upload, _, _ in taken]),
            status="queued",
            private=private,
            created_at=utcnow(),
        )
        db.add(job)
        db.flush()
        for position, (upload, track, status) in enumerate(taken):
            db.add(
                ImportJobItem(
                    job_id=job.id,
                    position=position,
                    youtube_id=upload.source_id,
                    title=upload.title,
                    track_id=track.id,
                    status=status,
                )
            )
        db.flush()
        refresh_job(job)
    gone = [*dropped, *(upload for upload, _, _ in taken)]
    for upload in gone:
        db.delete(upload)
    catalog.reindex_tracks(db, [track.id for track in [*created, *completed]])
    db.commit()
    delete_unneeded(db, settings, [upload.source_id for upload in gone])
    return UploadImport(job=job, tracks=[*created, *reset], waiting=len(uploads) - len(taken))
