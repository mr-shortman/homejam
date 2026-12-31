"""Adds a `Collection` to the library of a user.

Every song goes one of these ways: it is `known`, its `audio` came along, it can be `loaded` from the link in
the file, or it has to be searched on YouTube Music. Only the last ones wait for the user, as an import on the
review page; `review.py` puts them into their places then. Everything here can run twice: songs, likes and
plays that are there already are left alone."""

from __future__ import annotations

import contextlib
import logging
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import ColumnElement, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, sessionmaker

from homejam import catalog, media, paths, uploads
from homejam.config import Settings
from homejam.cover_color import set_cover_color
from homejam.cuts import MAX_CUT_MS, Cut, checked_cut, cut_id, set_cut
from homejam.db import begin_write
from homejam.downloader import Downloader, DownloadError, VideoInfo
from homejam.errors import AppError
from homejam.exchange.archive import Archive
from homejam.exchange.model import YOUTUBE_ID, Collection, Entry, Song, SongList, moment, whole
from homejam.importer import detach_items, refresh_job
from homejam.metadata import title_with_guests
from homejam.models import (
    BRIGHTNESSES,
    COLORS,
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
    SpotifyImport,
    SpotifyImportTrack,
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
    # There is one with this name already.
    exists: bool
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
    look(lambda song: song.soundcloud_url if song.cut is None else None, Track.soundcloud_url)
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
            if track.status != "failed":
                known[song] = track.id
                break
    return known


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


def preview(db: Session, user_id: int, found: Collection) -> Preview:
    known = find_known(db, user_id, found.songs)
    here = {
        name.strip().casefold()
        for name in db.scalars(select(Playlist.name).where(Playlist.owner_id == user_id))
    }

    def ways(songs: Iterable[Song]) -> dict[Way, int]:
        return dict(Counter(way_of(song, known) for song in dict.fromkeys(songs)))

    others = _others(found)
    return Preview(
        lists=[
            ListPreview(
                index=index,
                name=item.name,
                songs=len({entry.song for entry in item.entries}),
                exists=item.name.strip().casefold() in here,
                ways=ways(entry.song for entry in item.entries),
            )
            for index, item in enumerate(found.lists)
        ],
        likes=len({entry.song for entry in found.likes}),
        likes_ways=ways(entry.song for entry in found.likes),
        plays=len(found.plays),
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

    def run(self) -> Added:
        choice, found = self.choice, self.found
        lists = [found.lists[index] for index in dict.fromkeys(choice.lists) if 0 <= index < len(found.lists)]
        likes = found.likes if choice.likes else []
        songs = [entry.song for item in lists for entry in item.entries]
        songs += [entry.song for entry in likes]
        if choice.others:
            songs += _others(found)
        songs = list(dict.fromkeys(songs))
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
        waiting = [song for song in songs if song not in self.known and song.title and song.artists]
        self.added.result.lost = sum(song not in self.known for song in songs) - len(waiting)

        with self.sessions() as db:
            begin_write(db)
            rows = {song: position for position, song in enumerate(waiting)}
            plan: dict[str, Any] = {
                "lists": [self._add_list(db, item, rows) for item in lists],
                "likes": self._add_likes(db, likes, rows),
                "plays": self._add_plays(db, rows) if choice.plays else [],
            }
            self._add_favorites(db)
            if choice.settings and (values := _settings_of(found.settings)):
                user = db.get_one(User, self.user_id)
                for name, value in values.items():
                    setattr(user, name, value)
                self.added.result.settings = True
            if choice.radio:
                self._add_radio(db)
            if waiting:
                self._add_review(db, waiting, plan)
            db.commit()
        return self.added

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
                url=uploads.UPLOAD_JOB_URL if with_audio else self.name,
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
        """The track of this song whose download failed: the file is its audio now."""
        audio_id = _audio_id(song)
        if audio_id is None:
            return None
        same_kind = Track.private_to == self.user_id if self.private else Track.private_to.is_(None)
        return db.scalar(
            select(Track).where(Track.youtube_id == audio_id, Track.status == "failed", same_kind)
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

    def _add_list(self, db: Session, item: SongList, rows: dict[Song, int]) -> dict[str, Any]:
        """Returns what `review.py` needs to put the rest between the songs that are there now."""
        playlist = self._same_list(db, item) if self.choice.same_name == "merge" else None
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
        if playlist.cover_path is None and item.cover is not None:
            self._add_playlist_cover(playlist, item.cover)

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
            result.extended += 1
            playlist.updated_at = self.now
        self.added.playlists.append(playlist.id)
        result.playlist_id = playlist.id if len(self.added.playlists) == 1 else None
        return {"playlist_id": playlist.id, "order": order}

    def _same_list(self, db: Session, item: SongList) -> Playlist | None:
        """The playlist here that this one is: Homejam says when it was made, whatever it is called now.
        Others only have their names. Two lists of a file never become one."""
        own = select(Playlist).where(
            Playlist.owner_id == self.user_id, Playlist.id.not_in(self.added.playlists)
        )
        has_name = func.lower(Playlist.name) == item.name.lower()
        if item.created_at is not None:
            same = own.where(Playlist.created_at == item.created_at).order_by(has_name.desc(), Playlist.id)
            found = db.scalar(same.limit(1))
            if found is not None:
                return found
        return db.scalar(own.where(has_name).order_by(Playlist.id).limit(1))

    def _add_playlist_cover(self, playlist: Playlist, name: str) -> None:
        data = self._picture(name)
        if data is None:
            return
        path = paths.playlist_cover_rel_path(playlist.id)
        try:
            with picture_file(self.settings, data) as picture:
                media.square_jpeg(picture, paths.absolute(self.settings, path), 600)
        except media.MediaError:
            logger.warning("The cover of a playlist in the file is damaged")
            return
        playlist.cover_path = path

    def _add_likes(self, db: Session, likes: list[Entry], rows: dict[Song, int]) -> list[Any]:
        waiting: list[Any] = []
        new: list[dict[str, Any]] = []
        for place, entry in enumerate(likes):
            # Without dates the order of the file stays: the newest is always the first one.
            liked_at = self._date(entry.added_at or self.now - timedelta(milliseconds=place))
            track_id = self.known.get(entry.song)
            if track_id is not None:
                new.append({"user_id": self.user_id, "track_id": track_id, "created_at": liked_at})
            elif entry.song in rows:
                waiting.append([rows[entry.song], liked_at.isoformat()])
        self.added.result.likes = self._insert(db, Like, new)
        return waiting

    def _add_plays(self, db: Session, rows: dict[Song, int]) -> list[Any]:
        heard = [play.song for play in self.found.plays if play.song not in self.known]
        self.known |= find_known(db, self.user_id, list(dict.fromkeys(heard)))
        lengths = dict(db.execute(select(Track.id, Track.duration_s)).all())
        heard_at = select(PlayHistory.track_id, PlayHistory.played_at)
        rows_here = db.execute(heard_at.where(PlayHistory.user_id == self.user_id))
        done = {(track_id, played_at) for track_id, played_at in rows_here}
        waiting: list[Any] = []
        new: list[dict[str, Any]] = []
        for play in self.found.plays:
            if play.played_at > self.now:
                continue
            track_id = self.known.get(play.song)
            if track_id is None:
                if play.song in rows:
                    waiting.append([rows[play.song], play.played_at.isoformat(), play.played_ms])
                else:
                    self.added.result.plays_left_out += 1
                continue
            if (track_id, play.played_at) in done:
                continue
            done.add((track_id, play.played_at))
            context = self._keys.get(play.list_key) if play.list_key is not None else None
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
        new.sort(key=lambda row: row["played_at"])
        self.added.result.plays = self._insert(db, PlayHistory, new)
        return waiting

    def _add_favorites(self, db: Session) -> None:
        result = self.added.result
        if self.choice.albums and self.found.albums:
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
                    new.append(
                        {
                            "user_id": self.user_id,
                            "album_id": here[key],
                            "created_at": self._date(one.added_at),
                        }
                    )
                else:
                    result.albums_left_out += 1
            result.albums = self._insert(db, AlbumFavorite, new)
        if self.choice.artists and self.found.artists:
            ids = dict.fromkeys(catalog.get_or_create_artist(db, one.artist).id for one in self.found.artists)
            # From now on: a heart loads what came out since then, and an old one would load years.
            result.artists = self._insert(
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

    def _add_review(self, db: Session, songs: list[Song], plan: dict[str, Any]) -> None:
        plan["lists"] = [
            item for item in plan["lists"] if any(isinstance(one, list) for one in item["order"])
        ]
        lists = {item["playlist_id"] for item in plan["lists"]}
        review = SpotifyImport(
            user_id=self.user_id,
            source="file",
            url=self.name,
            name=self.name,
            status="searching",
            total=len(songs),
            searched=0,
            truncated=False,
            playlist_id=lists.pop() if len(lists) == 1 else None,
            plan=plan,
            created_at=self.now,
        )
        review.tracks = [
            SpotifyImportTrack(
                position=position,
                spotify_track_id=song.spotify_id,
                title=song.title,
                artists=list(song.artists),
                album=song.album,
                year=song.year,
                duration_ms=song.duration_ms,
                source_added_at=song.added_at,
                search_status="pending",
                candidates=[],
            )
            for position, song in enumerate(songs)
        ]
        db.add(review)
        db.flush()
        self.added.result.review = len(songs)
        self.added.result.review_id = review.id
