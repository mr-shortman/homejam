"""Adds a `Collection` to the library of a user.

Every song goes one of these ways: it is `known`, its `audio` came along, it can be `loaded` from the link in
the file, or it has to be searched on YouTube Music. Only the last ones wait for the user, as an import on the
review page; `review.py` puts them into their places then. Everything here can run twice: songs, likes and
plays that are there already are left alone."""

from __future__ import annotations

import contextlib
import logging
import shutil
import unicodedata
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import ColumnElement, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, sessionmaker

from homejam import catalog, explore, heard, media, paths, uploads
from homejam.config import Settings
from homejam.cover_color import set_cover_color
from homejam.cuts import MAX_CUT_MS, Cut, checked_cut, cut_id, set_cut
from homejam.db import begin_write
from homejam.downloader import Downloader, DownloadError, VideoInfo
from homejam.errors import AppError
from homejam.exchange import review
from homejam.exchange.archive import Archive
from homejam.exchange.model import YOUTUBE_ID, Collection, Entry, Named, Play, Song, SongList, moment, whole
from homejam.importer import detach_items, refresh_job
from homejam.metadata import title_with_guests
from homejam.models import (
    BRIGHTNESSES,
    COLORS,
    FILE_JOB_URL,
    LOCALES,
    RADIO_RESULTS,
    Album,
    AlbumFavorite,
    Artist,
    ArtistFavorite,
    Base,
    ImportJob,
    ImportJobItem,
    Like,
    PlayHistory,
    Playlist,
    PlaylistTrack,
    RadioFeedback,
    SpotifyTrackMatch,
    Track,
    User,
    utcnow,
)
from homejam.pictures import MAX_PICTURE_BYTES, is_supported_picture, picture_file
from homejam.track_covers import save_cover
from homejam.visibility import ID_CHUNK, in_library, usable_tracks

logger = logging.getLogger(__name__)

# Nobody else can write while a part is added, and others wait at most 30 seconds.
_PART = 200
_LISTS_PART = 50
_ENTRIES_PART = 5000
_INSERT_CHUNK = 1000

Way = Literal["known", "audio", "load", "search", "lost"]


class Choice(BaseModel):
    """What the user takes from the file."""

    lists: list[int] = Field(default_factory=list, max_length=100_000)
    likes: bool = False
    plays: bool = False
    albums: bool = False
    artists: bool = False
    settings: bool = False
    radio: bool = False
    # The songs of a collection that are in none of the lists.
    others: bool = False
    private: bool | None = None  # None: the default of the user
    same_name: Literal["merge", "new"] = "merge"


class ListPreview(BaseModel):
    index: int
    name: str
    songs: int
    # The playlist here that gets the songs, unless the user wants a new one. It may have another name.
    target: str | None
    # Which one that is, for the import after it.
    target_id: int | None = Field(default=None, exclude=True)
    ways: dict[Way, int]


class Preview(BaseModel):
    lists: list[ListPreview]
    likes: int
    likes_ways: dict[Way, int]
    plays: int
    # Those of songs in the library: the others are left out.
    plays_known: int
    albums: int
    artists: int
    settings: bool
    radio: int
    others: int
    others_ways: dict[Way, int]


class Result(BaseModel):
    # New songs that are loading now.
    songs: int = 0
    # Songs that wait for the search and then for the user.
    review: int = 0
    review_id: int | None = None
    # Neither found in the library nor with anything to search for.
    lost: int = 0
    playlists: int = 0
    # Playlists that were there and got songs.
    extended: int = 0
    # When it is only one.
    playlist_id: int | None = None
    likes: int = 0
    plays: int = 0
    plays_left_out: int = 0
    # Songs that count for the suggestions, whether they are in the library or not.
    songs_heard: int = 0
    albums: int = 0
    albums_left_out: int = 0
    artists: int = 0
    settings: bool = False


# --- comparing --------------------------------------------------------------------------------------------


def _chunks[T](values: Iterable[T], size: int = ID_CHUNK) -> Iterator[list[T]]:
    found = list(values)
    return (found[start : start + size] for start in range(0, len(found), size))


def _cut_of(song: Song) -> Cut | None:
    if song.cut is None:
        return None
    start, end = song.cut
    if start > MAX_CUT_MS or (end is not None and end > MAX_CUT_MS):
        return None
    try:
        return checked_cut(Cut(start_ms=start, end_ms=end), None)
    except AppError:
        return None


def _audio_id(song: Song) -> str | None:
    return cut_id(song.youtube_id, _cut_of(song)) if song.youtube_id is not None else None


def find_known(db: Session, user_id: int, songs: Sequence[Song]) -> dict[Song, int]:
    """The tracks in the library of the user that are these songs: by their source, else by the ids of the
    recording, else by title, artist and length."""
    known: dict[Song, int] = {}

    def look(of: Callable[[Song], str | None], column: Any, *where: ColumnElement[bool]) -> None:
        wanted: dict[str, list[Song]] = {}
        for song in songs:
            if song not in known and (value := of(song)) is not None:
                wanted.setdefault(value, []).append(song)
        for chunk in _chunks(wanted):
            rows = db.execute(
                select(column, Track.id)
                .where(column.in_(chunk), Track.status != "failed", in_library(user_id), *where)
                # The own private one first.
                .order_by(Track.private_to.is_(None), Track.id)
            )
            for value, track_id in rows:
                for song in wanted[value]:
                    known.setdefault(song, track_id)

    look(_audio_id, Track.youtube_id)
    look(
        lambda song: song.soundcloud_url if song.cut is None else None,
        Track.soundcloud_url,
        Track.source_id.is_(None),
    )
    parts: dict[tuple[str, int, int | None], list[Song]] = {}
    for song in songs:
        if song not in known and song.soundcloud_url is not None and (cut := _cut_of(song)) is not None:
            parts.setdefault((song.soundcloud_url, cut.start_ms, cut.end_ms), []).append(song)
    for chunk in _chunks({url for url, *_ in parts}):
        cuts = db.execute(
            select(Track.soundcloud_url, Track.cut_start_ms, Track.cut_end_ms, Track.id)
            .where(
                Track.soundcloud_url.in_(chunk),
                Track.source_id.is_not(None),
                Track.status != "failed",
                in_library(user_id),
            )
            .order_by(Track.private_to.is_(None), Track.id)
        )
        for url, start, end, track_id in cuts:
            for song in parts.get((url or "", start or 0, end), ()):
                known.setdefault(song, track_id)
    # Somebody confirmed this song of Spotify before.
    spotify_ids = {song.spotify_id for song in songs if song.spotify_id is not None}
    matches: dict[str, str] = {}
    for chunk in _chunks(spotify_ids):
        rows = db.execute(
            select(SpotifyTrackMatch.spotify_track_id, SpotifyTrackMatch.youtube_id).where(
                SpotifyTrackMatch.spotify_track_id.in_(chunk)
            )
        )
        matches.update(rows.all())
    look(lambda song: matches.get(song.spotify_id or ""), Track.youtube_id)
    look(lambda song: song.recording_id, Track.recording_id)
    look(lambda song: song.isrc, Track.isrc)
    # A cut of the video is what the library has of it. Of a part of another length nobody knows that.
    look(lambda song: song.youtube_id if song.cut is None else None, Track.source_id)
    look(lambda song: song.soundcloud_url if song.cut is None else None, Track.soundcloud_url)

    named = {
        song: uploads.Song(
            title=song.title,
            artist=song.artists[0],
            duration_s=round(song.duration_ms / 1000) if song.duration_ms else None,
            source_id="",
        )
        for song in songs
        if song not in known and song.title and song.artists
    }
    library = uploads.LibrarySongs(db, user_id, list(named.values()))
    for song, wanted_song in named.items():
        for track in library.matches(wanted_song):
            # Another part of the same audio is another song, whatever it is called.
            if track.status != "failed" and not _is_other_part(song, track):
                known[song] = track.id
                break
    return known


def _is_other_part(song: Song, track: Track) -> bool:
    is_same_url = song.soundcloud_url is not None and song.soundcloud_url == track.soundcloud_url
    is_same_video = song.youtube_id is not None and song.youtube_id in (track.youtube_id, track.source_id)
    cut = _cut_of(song) or Cut()
    is_same_part = (cut.start_ms, cut.end_ms) == (track.cut_start_ms or 0, track.cut_end_ms)
    return (is_same_url or is_same_video) and not is_same_part


def way_of(song: Song, known: dict[Song, int]) -> Way:
    if song in known:
        return "known"
    if song.audio is not None:
        return "audio"
    if song.is_link:
        return "load"
    return "search" if song.title and song.artists else "lost"


def _others(found: Collection) -> list[Song]:
    listed = {entry.song for item in found.lists for entry in item.entries}
    listed |= {entry.song for entry in found.likes}
    return [song for song in found.songs if song.collected and song not in listed]


def _list_key(name: str) -> str:
    return unicodedata.normalize("NFKC", " ".join(name.split())).casefold()


def find_lists(db: Session, user_id: int, lists: Sequence[SongList]) -> dict[int, tuple[int, str]]:
    """The playlists of the user that the ones of a file are, by their places in the file: id and name.
    Homejam says when it was made, whatever it is called now; others only have their names. Two lists of a
    file never become one."""
    own = db.execute(
        select(Playlist.id, Playlist.name, Playlist.created_at)
        .where(Playlist.owner_id == user_id)
        .order_by(Playlist.id)
    ).all()
    names = {playlist_id: name for playlist_id, name, _ in own}
    result: dict[int, tuple[int, str]] = {}
    taken: set[int] = set()

    def look(key_of_list: Callable[[SongList], object], keys: dict[int, object]) -> None:
        free: dict[object, list[int]] = {}
        for playlist_id, key in keys.items():
            if playlist_id not in taken:
                free.setdefault(key, []).append(playlist_id)
        for index, item in enumerate(lists):
            if index not in result and (ids := free.get(key_of_list(item))):
                result[index] = (ids[0], names[ids[0]])
                taken.add(ids.pop(0))

    look(
        lambda item: (item.created_at, _list_key(item.name)),
        {playlist_id: (made_at, _list_key(name)) for playlist_id, name, made_at in own},
    )
    look(lambda item: item.created_at, {playlist_id: made_at for playlist_id, _, made_at in own})
    look(lambda item: _list_key(item.name), {playlist_id: _list_key(name) for playlist_id, name, _ in own})
    return result


def preview(db: Session, user_id: int, found: Collection) -> Preview:
    known = find_known(db, user_id, found.songs)
    targets = find_lists(db, user_id, found.lists)

    def ways(songs: Iterable[Song]) -> dict[Way, int]:
        return dict(Counter(way_of(song, known) for song in dict.fromkeys(songs)))

    others = _others(found)
    return Preview(
        lists=[
            ListPreview(
                index=index,
                name=item.name,
                songs=len({entry.song for entry in item.entries}),
                target=targets[index][1] if index in targets else None,
                target_id=targets[index][0] if index in targets else None,
                ways=ways(entry.song for entry in item.entries),
            )
            for index, item in enumerate(found.lists)
        ],
        likes=len({entry.song for entry in found.likes}),
        likes_ways=ways(entry.song for entry in found.likes),
        # A file of Homejam may only have what it remembered from other apps.
        plays=len(found.plays) or sum(sum(song.months.values()) for song in found.heard),
        plays_known=sum(play.song in known for play in found.plays),
        albums=len(found.albums),
        artists=len(found.artists),
        settings=bool(_settings_of(found.settings)),
        radio=len(found.radio),
        others=len(others),
        others_ways=ways(others),
    )


# --- settings ---------------------------------------------------------------------------------------------


class _Settings(BaseModel):
    locale: Literal["en", "de"] | None = None
    brightness: Literal["system", "dark", "light"] | None = None
    color: str | None = None
    normalize_volume: bool | None = None
    crossfade_s: int | None = Field(default=None, ge=0, le=12)
    import_private: bool | None = None
    show_radios: bool | None = None
    smart_shuffle_every: int | None = Field(default=None, ge=1, le=10)


SETTINGS = tuple(_Settings.model_fields)


def _settings_of(values: dict[str, Any]) -> dict[str, Any]:
    """Only what this server knows. Another version may have other choices."""
    result: dict[str, Any] = {}
    for name in SETTINGS:
        if values.get(name) is None:
            continue
        with contextlib.suppress(ValidationError):
            result[name] = getattr(_Settings.model_validate({name: values[name]}), name)
    for name, allowed in (("color", COLORS), ("locale", LOCALES), ("brightness", BRIGHTNESSES)):
        if result.get(name) not in allowed:
            result.pop(name, None)
    return result


# --- adding -----------------------------------------------------------------------------------------------


@dataclass
class _File:
    """The audio of a song that lies unpacked in the folder of the import."""

    path: Path
    source_id: str
    info: media.UploadInfo


@dataclass
class Added:
    result: Result
    # For the events.
    jobs: list[int] = field(default_factory=list)
    playlists: list[int] = field(default_factory=list)


class Importer:
    """One import of one user. `folder` is for its files, on the disk of the audio."""

    def __init__(
        self,
        settings: Settings,
        sessions: sessionmaker[Session],
        downloader: Downloader,
        folder: Path,
        user_id: int,
        name: str,
        found: Collection,
        choice: Choice,
        archive: Archive | None,
        targets: Mapping[int, int],
        progress: Callable[[int, int], None],
    ) -> None:
        self.settings = settings
        self.sessions = sessions
        self.downloader = downloader
        self.folder = folder
        self.user_id = user_id
        self.name = name
        self.found = found
        self.choice = choice
        self.archive = archive
        # The playlists that the user saw in the preview, by the places of the lists in the file.
        self.targets = targets if choice.same_name == "merge" else {}
        self.progress = progress
        self.now = utcnow()
        self.private = False
        self.added = Added(Result())
        # Track ids. Grows with every part that is added.
        self.known: dict[Song, int] = {}
        self._files: dict[Song, _File] = {}
        self._videos: dict[Song, VideoInfo] = {}
        self._covers: dict[str, str | None] = {}
        # The ids of the playlists by what the file calls them.
        self._keys: dict[str | None, int] = {}
        self._pictures: dict[str, Path] = {}
        self._extended: set[int] = set()

    def run(self) -> Added:
        choice, found = self.choice, self.found
        chosen = [index for index in dict.fromkeys(choice.lists) if 0 <= index < len(found.lists)]
        likes = found.likes if choice.likes else []
        songs = [entry.song for index in chosen for entry in found.lists[index].entries]
        songs += [entry.song for entry in likes]
        if choice.others:
            songs += _others(found)
        songs = list(dict.fromkeys(songs))
        heard = list(dict.fromkeys(play.song for play in found.plays)) if choice.plays else []
        with self.sessions() as db:
            user = db.get_one(User, self.user_id)
            self.private = user.import_private if choice.private is None else choice.private
            self.known = find_known(db, self.user_id, songs)

        new = [song for song in songs if way_of(song, self.known) in ("audio", "load")]
        for done, song in enumerate(new):
            self.progress(done, len(new))
            self._prepare(song)
        self.progress(len(new), len(new))
        ready = [song for song in new if song in self._files or song in self._videos or song.youtube_id]
        for with_audio in (True, False):
            self._add_songs([song for song in ready if (song in self._files) is with_audio], with_audio)

        # Everything slow comes before the parts: nobody else can write during one. When something stops the
        # import between two of them, the same file goes on from there.
        for index in chosen:
            self._prepare_picture(found.lists[index].cover)
        with self.sessions() as db:
            self.known |= find_known(db, self.user_id, [song for song in heard if song not in self.known])
            # It took a while. Somebody may have deleted a song meanwhile, or made it private.
            self._forget_lost(db, self.known)
        file = found.fingerprint()
        with self._part(songs) as db:
            self._settle(db, songs, file)
        waiting = [song for song in songs if song not in self.known and song.title and song.artists]
        self.added.result.lost = sum(song not in self.known for song in songs) - len(waiting)
        rows = {song: position for position, song in enumerate(waiting)}
        plan: dict[str, Any] = {"lists": [], "likes": [], "plays": []}
        for part in self._list_parts(chosen):
            with self._part([entry.song for index in part for entry in found.lists[index].entries]) as db:
                for index in part:
                    target = self.targets.get(index)
                    plan["lists"].append(self._add_list(db, found.lists[index], target, rows))
        for start in range(0, len(likes), _INSERT_CHUNK):
            entries = likes[start : start + _INSERT_CHUNK]
            with self._part([entry.song for entry in entries]) as db:
                plan["likes"] += self._add_likes(db, entries, start, rows)
        plays = sorted(found.plays, key=lambda play: play.played_at) if choice.plays else []
        for plays_part in _chunks(plays, _INSERT_CHUNK):
            with self._part([play.song for play in plays_part]) as db:
                plan["plays"] += self._add_plays(db, plays_part, rows)
        if choice.plays:
            self._add_heard()
        if choice.albums and found.albums:
            with self._part([]) as db:
                self._add_albums(db)
        for artists in _chunks(found.artists if choice.artists else [], _PART):
            with self._part([]) as db:
                self._add_artists(db, artists)
        with self._part(songs) as db:
            if choice.settings and (values := _settings_of(found.settings)):
                user = db.get_one(User, self.user_id)
                for name, value in values.items():
                    setattr(user, name, value)
                self.added.result.settings = True
            if choice.radio:
                self._add_radio(db)
            if waiting:
                self._add_review(db, waiting, plan, file)
        self.added.playlists += [one for one in self._extended if one not in self.added.playlists]
        return self.added

    def _list_parts(self, chosen: list[int]) -> Iterator[list[int]]:
        part: list[int] = []
        entries = 0
        for index in chosen:
            part.append(index)
            entries += len(self.found.lists[index].entries)
            if len(part) == _LISTS_PART or entries >= _ENTRIES_PART:
                yield part
                part, entries = [], 0
        if part:
            yield part

    @contextmanager
    def _part(self, songs: Iterable[Song]) -> Iterator[Session]:
        """A short transaction. `known` is true for `songs` until it ends."""
        with self.sessions() as db:
            begin_write(db)
            self._forget_lost(db, songs)
            yield db
            db.commit()

    def _forget_lost(self, db: Session, songs: Iterable[Song]) -> None:
        wanted = {song: self.known[song] for song in dict.fromkeys(songs) if song in self.known}
        here: set[int] = set()
        for chunk in _chunks(set(wanted.values())):
            here.update(db.scalars(select(Track.id).where(Track.id.in_(chunk), in_library(self.user_id))))
        for song, track_id in wanted.items():
            if track_id not in here:
                del self.known[song]

    # --- songs --------------------------------------------------------------------------------------------

    def _prepare(self, song: Song) -> None:
        """Everything slow, before anything is written. What fails here goes the next possible way."""
        if song.audio is not None and self.archive is not None:
            self._unpack(song, song.audio)
        if song not in self._files and song.soundcloud_url is not None:
            # The id of the audio is not in the address, and nobody has to believe what a file says about it.
            try:
                self._videos[song] = self.downloader.fetch_video_info(song.soundcloud_url)
            except DownloadError:
                logger.info("A song of SoundCloud in the file cannot be found")
                return
        if song.cover is not None and song.cover not in self._covers and self.archive is not None:
            self._covers[song.cover] = None
            data = self._picture(song.cover)
            if data is not None:
                with contextlib.suppress(AppError):
                    self._covers[song.cover] = save_cover(self.settings, data)

    def _picture(self, name: str) -> bytes | None:
        data = self.archive.picture(name, MAX_PICTURE_BYTES) if self.archive is not None else None
        return data if data is not None and is_supported_picture(data) else None

    def _unpack(self, song: Song, name: str) -> None:
        assert self.archive is not None
        if not paths.has_space(self.settings, self.archive.members[name].file_size):
            raise AppError(507, "storage_full", "No space left on the server")
        file = self.folder / f"song-{len(self._files)}"
        if not self.archive.unpack(name, file, uploads.MAX_FILE_BYTES):
            logger.warning("A song in the file is damaged")
            file.unlink(missing_ok=True)
            return
        try:
            info = media.probe_upload(file)
        except media.MediaError:
            logger.warning("A song in the file is no audio")
            file.unlink(missing_ok=True)
            return
        self._files[song] = _File(file, uploads.hash_file(file), info)

    def _add_songs(self, songs: list[Song], with_audio: bool) -> None:
        """New tracks and the job that loads them, or that makes them from the files."""
        if not songs:
            return
        with self.sessions() as db:
            job = ImportJob(
                user_id=self.user_id,
                url=uploads.UPLOAD_JOB_URL if with_audio else FILE_JOB_URL,
                type="playlist",
                title=self.name,
                status="queued",
                private=self.private,
                created_at=utcnow(),
            )
            db.add(job)
            db.commit()
            job_id = job.id
        position = 0
        for part in _chunks(songs, _PART):
            with self.sessions() as db:
                begin_write(db)
                position = self._add_part(db, job_id, part, position)
                db.commit()
        if position:
            self.added.jobs.append(job_id)
            return
        with self.sessions() as db:
            db.delete(db.get_one(ImportJob, job_id))
            db.commit()

    def _source_id(self, song: Song) -> str:
        """The id of the audio the track will have."""
        if song in self._files:
            return self._files[song].source_id
        whole_id = self._videos[song].youtube_id if song in self._videos else song.youtube_id
        assert whole_id is not None
        return cut_id(whole_id, _cut_of(song))

    def _add_part(self, db: Session, job_id: int, songs: list[Song], position: int) -> int:
        ids = {song: self._source_id(song) for song in songs}
        existing = usable_tracks(db, self.user_id, list(ids.values()), self.private, cuts=False)
        touched: list[int] = []
        for song, audio_id in ids.items():
            track = existing.get(audio_id)
            if track is None and song in self._files:
                track = self._without_audio(db, song)
            if track is None:
                track = self._new_track(db, song, audio_id)
            elif track.status == "failed":
                detach_items(db, track)
                track.status, track.error_code, track.error = "pending", None, None
            else:
                self.known[song] = track.id
                continue
            if song in self._files:
                target = paths.absolute(self.settings, paths.upload_rel_path(audio_id))
                paths.move(self._files[song].path, target)
            existing[audio_id] = track
            self.known[song] = track.id
            touched.append(track.id)
            db.add(
                ImportJobItem(
                    job_id=job_id,
                    position=position,
                    youtube_id=audio_id,
                    title=track.title,
                    track_id=track.id,
                    status="queued",
                )
            )
            position += 1
        catalog.reindex_tracks(db, touched)
        db.flush()
        refresh_job(db.get_one(ImportJob, job_id))
        self.added.result.songs += len(touched)
        return position

    def _without_audio(self, db: Session, song: Song) -> Track | None:
        """The track of this song whose download failed: the file is its audio now. Only one that the user
        brought: the id is all that the file says about it, and others would hear what is in the file."""
        audio_id = _audio_id(song)
        if audio_id is None:
            return None
        same_kind = Track.private_to == self.user_id if self.private else Track.private_to.is_(None)
        return db.scalar(
            select(Track).where(
                Track.youtube_id == audio_id,
                Track.status == "failed",
                Track.added_by == self.user_id,
                same_kind,
            )
        )

    def _new_track(self, db: Session, song: Song, audio_id: str) -> Track:
        file, video = self._files.get(song), self._videos.get(song)
        is_named = bool(song.title and song.artists)
        artist_name = song.artists[0] if song.artists else uploads.UNKNOWN_ARTIST
        title = song.title or song.source_title or audio_id
        artist = catalog.get_or_create_artist(db, artist_name)
        album = None
        if song.album is not None:
            owner = catalog.get_or_create_artist(db, song.album_artist) if song.album_artist else artist
            album = catalog.get_or_create_album(db, owner, song.album, song.year)
        length = song.duration_ms
        track = Track(
            youtube_id=audio_id,
            soundcloud_url=song.soundcloud_url if video is not None else None,
            uploaded=file is not None,
            title=title_with_guests(title, artist_name),
            artist=artist,
            album=album,
            track_number=song.track_number if album is not None else None,
            year=song.year,
            duration_s=file.info.duration_s if file is not None else round(length / 1000) if length else None,
            isrc=song.isrc,
            recording_id=song.recording_id,
            status="pending",
            # The source says what it is once it is loaded.
            needs_metadata=not is_named,
            # Other apps name only one artist, or all of them as one text.
            needs_guests=file is None and self.found.format != "homejam" and len(song.artists) < 2,
            source_title=(video.title if video is not None else song.source_title) or title,
            source_channel=(video.channel if video is not None else song.source_channel) or artist_name,
            added_by=self.user_id,
            added_at=min(song.added_at or self.now, self.now),
            private_to=self.user_id if self.private else None,
            cover_id=self._covers.get(song.cover) if song.cover is not None else None,
        )
        if file is None:
            whole_id = video.youtube_id if video is not None else song.youtube_id
            assert whole_id is not None
            set_cut(track, whole_id, _cut_of(song))
        set_cover_color(self.settings, track)
        db.add(track)
        catalog.set_guests(db, track, song.artists[1:])
        return track

    # --- what the songs are in ----------------------------------------------------------------------------

    def _insert(self, db: Session, model: type[Base], rows: list[dict[str, Any]]) -> int:
        """What is here already stays; returns how many rows are new."""
        added = 0
        for chunk in _chunks(rows, _INSERT_CHUNK):
            statement = insert(model).values(chunk).on_conflict_do_nothing()
            options = {"preserve_rowcount": True}
            added += db.connection().execute(statement, execution_options=options).rowcount
        return added

    def _date(self, value: datetime | None) -> datetime:
        return min(value, self.now) if value is not None else self.now

    def _add_list(
        self, db: Session, item: SongList, target: int | None, rows: dict[Song, int]
    ) -> dict[str, Any]:
        """Returns what `review.py` needs to put the rest between the songs that are there now."""
        playlist = db.get(Playlist, target) if target is not None else None
        if playlist is not None and playlist.owner_id != self.user_id:
            playlist = None
        is_new = playlist is None
        if playlist is None:
            # The moment tells the next import which playlist this is, so no two may have the same one, also
            # not a second copy.
            made_at = item.created_at if self.choice.same_name == "merge" else None
            playlist = Playlist(
                owner_id=self.user_id,
                name=item.name,
                description=item.description,
                visibility="private",
                created_at=self._date(made_at)
                if made_at is not None
                else self.now + timedelta(microseconds=len(self.added.playlists)),
                updated_at=self.now,
            )
            db.add(playlist)
            db.flush()
        self._keys[item.key] = playlist.id
        if playlist.cover_path is None and item.cover in self._pictures:
            path = paths.playlist_cover_rel_path(playlist.id)
            target_file = paths.absolute(self.settings, path)
            target_file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(self._pictures[item.cover], target_file)
            playlist.cover_path = path

        order: list[Any] = []
        there = select(PlaylistTrack.track_id, PlaylistTrack.position).where(
            PlaylistTrack.playlist_id == playlist.id
        )
        existing = dict(db.execute(there).all())
        position = max(existing.values(), default=-1) + 1
        new: list[dict[str, Any]] = []
        for entry in item.entries:
            added_at = self._date(entry.added_at)
            track_id = self.known.get(entry.song)
            if track_id is None:
                if entry.song in rows:
                    order.append([rows[entry.song], added_at.isoformat()])
                continue
            order.append(track_id)
            if track_id in existing:
                continue
            existing[track_id] = position + len(new)
            new.append(
                {
                    "playlist_id": playlist.id,
                    "track_id": track_id,
                    "position": existing[track_id],
                    "added_by": self.user_id,
                    "added_at": added_at,
                }
            )
        self._insert(db, PlaylistTrack, new)
        result = self.added.result
        if is_new:
            result.playlists += 1
        elif new:
            self._extended.add(playlist.id)
            result.extended = len(self._extended)
            playlist.updated_at = self.now
        self.added.playlists.append(playlist.id)
        result.playlist_id = playlist.id if len(self.added.playlists) == 1 else None
        return {"playlist_id": playlist.id, "order": order}

    def _prepare_picture(self, name: str | None) -> None:
        """The cover of a playlist, ready to be moved to its place."""
        if name is None or name in self._pictures or (data := self._picture(name)) is None:
            return
        target = self.folder / f"cover-{len(self._pictures)}.jpg"
        try:
            with picture_file(self.settings, data) as picture:
                media.square_jpeg(picture, target, 600)
        except media.MediaError:
            logger.warning("The cover of a playlist in the file is damaged")
            return
        self._pictures[name] = target

    def _add_likes(self, db: Session, likes: list[Entry], start: int, rows: dict[Song, int]) -> list[Any]:
        waiting: list[Any] = []
        new: list[dict[str, Any]] = []
        for place, entry in enumerate(likes, start):
            # Without dates the order of the file stays: the newest is always the first one.
            liked_at = self._date(entry.added_at or self.now - timedelta(milliseconds=place))
            track_id = self.known.get(entry.song)
            if track_id is not None:
                new.append({"user_id": self.user_id, "track_id": track_id, "created_at": liked_at})
            elif entry.song in rows:
                waiting.append([rows[entry.song], liked_at.isoformat()])
        self.added.result.likes += self._insert(db, Like, new)
        return waiting

    def _add_plays(self, db: Session, plays: list[Play], rows: dict[Song, int]) -> list[Any]:
        """`plays` is a part of the history, in the order of time."""
        ids = {self.known[play.song] for play in plays if play.song in self.known}
        lengths = dict(db.execute(select(Track.id, Track.duration_s).where(Track.id.in_(ids))).all())
        there = select(PlayHistory).where(
            PlayHistory.user_id == self.user_id,
            PlayHistory.played_at.between(plays[0].played_at, plays[-1].played_at),
        )
        before = {(play.track_id, play.played_at): play for play in db.scalars(there)}
        done = set(before)
        waiting: list[Any] = []
        new: list[dict[str, Any]] = []
        for play in plays:
            if play.played_at > self.now:
                continue
            track_id = self.known.get(play.song)
            context = self._keys.get(play.list_key) if play.list_key is not None else None
            if track_id is None:
                if play.song in rows:
                    waiting.append([rows[play.song], play.played_at.isoformat(), play.played_ms, context])
                else:
                    self.added.result.plays_left_out += 1
                continue
            if (track_id, play.played_at) in done:
                heard = before.get((track_id, play.played_at))
                if context is not None and heard is not None and heard.context_id is None:
                    # An import before this one did not have the playlist yet.
                    heard.context_type, heard.context_id = "playlist", context
                continue
            done.add((track_id, play.played_at))
            new.append(
                {
                    "user_id": self.user_id,
                    "track_id": track_id,
                    "played_at": play.played_at,
                    "played_ms": play.played_ms or (lengths.get(track_id) or 0) * 1000,
                    "context_type": "playlist" if context is not None else None,
                    "context_id": context,
                }
            )
        self.added.result.plays += self._insert(db, PlayHistory, new)
        return waiting

    def _add_heard(self) -> None:
        """All songs of the history, also those that are not here: they tell what the user likes."""
        keys: dict[Song, str] = {}
        songs: dict[str, heard.Heard] = {}
        seen: set[tuple[str, datetime]] = set()
        for play in self.found.plays:
            song = play.song
            if not song.title or not song.artists or play.played_at > self.now:
                continue
            if song not in keys:
                one = heard.Heard(song.title, song.artists[0], {}, song.album, song.youtube_id)
                keys[song] = one.key
                same = songs.setdefault(one.key, one)
                same.album = same.album or one.album
                same.youtube_id = same.youtube_id or one.youtube_id
            key = keys[song]
            # The archive of Spotify can have the last year twice, once without the seconds.
            minute = play.played_at.replace(second=0, microsecond=0)
            if (key, minute) in seen:
                continue
            seen.add((key, minute))
            months = songs[key].months
            month = heard.month_of(play.played_at)
            months[month] = months.get(month, 0) + 1
        # What another Homejam remembered from other apps may count the same plays, so it comes after them.
        for one in self.found.heard:
            songs.setdefault(one.key, one)
        self.added.result.songs_heard = len(songs)
        for part in _chunks([*songs.values(), *self.found.heard], _INSERT_CHUNK):
            with self._part([]) as db:
                heard.remember(db, self.user_id, part)
        if songs:
            with self._part([]) as db:
                explore.renew(db, self.user_id)

    def _add_albums(self, db: Session) -> None:
        result = self.added.result
        rows = db.execute(
            select(Artist.name_normalized, Album.title_normalized, Album.id)
            .join(Artist, Artist.id == Album.artist_id)
            .where(select(Track.id).where(Track.album_id == Album.id, in_library(self.user_id)).exists())
        )
        here = {(artist, title): album_id for artist, title, album_id in rows}
        new = []
        for one in self.found.albums:
            key = (catalog.identity(one.artist), catalog.identity(one.album or ""))
            if key in here:
                date = self._date(one.added_at)
                new.append({"user_id": self.user_id, "album_id": here[key], "created_at": date})
            else:
                result.albums_left_out += 1
        result.albums = self._insert(db, AlbumFavorite, new)

    def _add_artists(self, db: Session, artists: list[Named]) -> None:
        ids = dict.fromkeys(catalog.get_or_create_artist(db, one.artist).id for one in artists)
        # From now on: a heart loads what came out since then, and an old one would load years.
        self.added.result.artists += self._insert(
            db,
            ArtistFavorite,
            [
                {"user_id": self.user_id, "artist_id": id, "created_at": self.now, "imported": {}}
                for id in ids
            ],
        )

    def _add_radio(self, db: Session) -> None:
        new: dict[str, dict[str, Any]] = {}
        for item in self.found.radio:
            video, seed, result = item.get("youtube_id"), item.get("seed_id"), item.get("result")
            if not isinstance(video, str) or not YOUTUBE_ID.fullmatch(video) or result not in RADIO_RESULTS:
                continue
            new[video] = {
                "user_id": self.user_id,
                "youtube_id": video,
                "seed_id": seed if isinstance(seed, str) and YOUTUBE_ID.fullmatch(seed) else None,
                "result": result,
                "played_ms": whole(item.get("played_ms")) or 0,
                "updated_at": self._date(moment(item.get("updated_at"))),
            }
        self._insert(db, RadioFeedback, list(new.values()))

    def _settle(self, db: Session, songs: list[Song], file: str) -> None:
        known = {review.identity(**_row(song)): self.known[song] for song in songs if song in self.known}
        placed = review.settle(db, self.user_id, file, known)
        self._extended = set(placed.playlists)
        result = self.added.result
        result.extended, result.likes, result.plays = len(self._extended), placed.likes, placed.plays

    def _add_review(self, db: Session, waiting: list[Song], plan: dict[str, Any], file: str) -> None:
        rows = [_row(song) for song in waiting]
        found = review.join(db, self.user_id, self.name, file, rows, plan, self.now)
        self.added.result.review = len(waiting)
        self.added.result.review_id = found.id


def _row(song: Song) -> dict[str, Any]:
    return {
        "spotify_track_id": song.spotify_id,
        "title": song.title,
        "artists": list(song.artists),
        "album": song.album,
        "year": song.year,
        "duration_ms": song.duration_ms,
        "source_added_at": song.added_at,
    }
