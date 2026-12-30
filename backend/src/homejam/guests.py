"""Looks up the other artists of songs whose import did not name them: all songs from before migration 0031
and videos whose page only has a title.

The answer comes from where the song came from: the Spotify import, the tags of an own file or YouTube Music.
A title is never read for it, because it says neither where a name ends nor whether it is an artist."""

import asyncio
import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from homejam import catalog, media, originals
from homejam.config import Settings
from homejam.events import EventBus, changed
from homejam.models import SpotifyImportTrack, Track
from homejam.uploads import read_metadata
from homejam.ytmusic import YtMusicClient, YtMusicError

logger = logging.getLogger(__name__)

# Slow on purpose: a large library asks YouTube Music for thousands of songs.
PAUSE_S = 3.0
POLL_S = 60.0
# After YouTube Music did not answer.
RETRY_S = 900.0
# Every notice makes the clients load their lists again.
NOTICE_EVERY = 20


@dataclass(frozen=True)
class _Source:
    # What is already known here, without asking anybody.
    artists: tuple[str, ...] | None = None
    file: Path | None = None
    video_id: str | None = None


class GuestLookup:
    def __init__(
        self,
        settings: Settings,
        session_factory: sessionmaker[Session],
        events: EventBus,
        music: Callable[[], YtMusicClient],
    ) -> None:
        self._settings = settings
        self._session_factory = session_factory
        self._events = events
        self._music = music
        self.pause = PAUSE_S

    async def run(self) -> None:
        while True:
            try:
                wait = POLL_S if await self.run_until_idle() else RETRY_S
            except Exception:
                logger.exception("The lookup of artists failed")
                wait = RETRY_S
            await asyncio.sleep(wait)

    async def run_until_idle(self) -> bool:
        """False when YouTube Music does not answer: the rest has to wait."""
        found = 0
        try:
            while (track_id := await asyncio.to_thread(self._next)) is not None:
                asked, has_guests = await asyncio.to_thread(self.look_up, track_id)
                found += has_guests
                if found >= NOTICE_EVERY:
                    self._events.publish(changed("library"))
                    found = 0
                if asked:
                    await asyncio.sleep(self.pause)
        except YtMusicError as exc:
            logger.info("The lookup of artists waits: %s", exc.detail)
            return False
        finally:
            if found:
                self._events.publish(changed("library"))
        return True

    def _next(self) -> int | None:
        with self._session_factory() as db:
            # The worker writes the metadata of the others itself.
            return db.scalar(
                select(Track.id)
                .where(Track.needs_guests, ~Track.needs_metadata)
                .order_by(Track.added_at.desc(), Track.id.desc())
                .limit(1)
            )

    def look_up(self, track_id: int) -> tuple[bool, bool]:
        """Whether YouTube Music was asked, and whether the song has more artists. Raises `YtMusicError`
        when it has to be tried again."""
        with self._session_factory() as db:
            track = db.get(Track, track_id)
            if track is None:
                return False, False
            source = self._source(db, track)
        # Nothing here may keep a database connection.
        artists: Sequence[str] = ()
        if source.artists is not None:
            artists = source.artists
        elif source.file is not None:
            artists = _artists_of_file(source.file)
        elif source.video_id is not None:
            artists = self._artists_of_video(source.video_id)
        with self._session_factory() as db:
            track = db.get(Track, track_id)
            if track is None or not track.needs_guests:
                return source.video_id is not None, False
            track.needs_guests = False
            # Otherwise somebody corrected the artist, or the source means another song.
            names = {catalog.normalize_name(name) for name in artists}
            if len(artists) > 1 and track.artist.name_normalized in names:
                catalog.set_guests(db, track, artists)
                catalog.reindex_tracks(db, [track.id])
            db.commit()
            return source.video_id is not None, bool(track.guests)

    def _source(self, db: Session, track: Track) -> _Source:
        audio_id = track.source_id or track.youtube_id
        if track.uploaded:
            original = originals.locate(db, self._settings, audio_id)
            return _Source(file=original.path) if original is not None else _Source()
        rows = (
            select(SpotifyImportTrack.artists)
            .where(SpotifyImportTrack.selected_youtube_id == audio_id)
            .order_by(SpotifyImportTrack.id)
        )
        for artists in db.scalars(rows):
            if artists and catalog.normalize_name(artists[0]) == track.artist.name_normalized:
                return _Source(artists=tuple(artists))
        return _Source() if track.soundcloud_url is not None else _Source(video_id=audio_id)

    def _artists_of_video(self, video_id: str) -> Sequence[str]:
        try:
            songs = self._music().radio(video_id).songs
        except YtMusicError as exc:
            if exc.code == "ytmusic_not_found":
                return ()
            raise
        # A radio begins with the song itself, unless YouTube Music does not know it as one.
        return next((song.track.artists for song in songs if song.track.youtube_id == video_id), ())


def _artists_of_file(file: Path) -> Sequence[str]:
    try:
        metadata = read_metadata(media.probe_upload(file).tags, file.name)
    except media.MediaError:
        logger.warning("The tags of %s could not be read", file.name, exc_info=True)
        return ()
    return (metadata.artist, *metadata.guests)
