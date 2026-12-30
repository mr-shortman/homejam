"""New releases of the artists a user likes.

An artist counts as liked through the heart on its page, a liked song or a favorite album. Once a day the
server looks at the releases of each on YouTube Music. The home page shows what came out lately; what came out
since an artist got the heart is also imported for the user."""

import logging
import threading
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import CompoundSelect, and_, case, delete, func, or_, select, union
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from homejam.catalog import normalize_name
from homejam.errors import AppError
from homejam.events import EventBus, changed, track_event
from homejam.importer import job_event
from homejam.matching import comparable_title
from homejam.models import (
    Album,
    AlbumFavorite,
    Artist,
    ArtistFavorite,
    Like,
    Track,
    User,
    YtMusicArtist,
    YtMusicArtistRelease,
    YtMusicReleaseTracks,
)
from homejam.schemas import ApiModel, UtcDateTime
from homejam.visibility import in_library, wants_private
from homejam.ytmusic import YtmAlbum, YtmArtist, YtmRelease, YtmTrack, YtMusicClient, YtMusicError
from homejam.ytmusic_import import import_album
from homejam.ytmusic_library import ArtistLibrary, is_outdated, remember_releases

logger = logging.getLogger(__name__)

# A bit less than a day: the scheduler comes by every hour.
CHECK_EVERY = timedelta(hours=23)
# Artists that YouTube Music does not have are looked for again after this time.
UNKNOWN_EVERY = timedelta(days=7)
# So many per hour, one after the other, so that searches and downloads do not feel it.
ARTISTS_PER_CHECK = 60
PAUSE_S = 1.0
# After so many failures in a row the rest waits for the next hour.
MAX_FAILURES = 3
# So long a release is new.
NEW_FOR = timedelta(days=60)
# So many unknown releases of an artist are read at once; the next day goes on with the older ones.
RELEASES_PER_CHECK = 10
ROW_LIMIT = 20
# Of an artist with ten remixes.
PER_ARTIST = 3
# The day a release came out can be one off, because it comes out at midnight everywhere.
DAY = timedelta(days=1)
# These are nobody.
_NOT_ARTISTS = tuple(
    normalize_name(name)
    for name in ("Various Artists", "Various", "Verschiedene Interpreten", "Unknown artist")
)


class NewReleaseOut(ApiModel):
    browse_id: str
    title: str
    artists: list[str]
    kind: str
    year: int | None
    thumbnail_url: str | None
    released_at: UtcDateTime
    # The album of the library with its songs; None: it is not there, or not all of it.
    album_id: int | None


def _liked_artists(user_id: int | None = None) -> CompoundSelect[tuple[int]]:
    """Ids of the artists a user likes, or anybody."""
    songs = select(Track.artist_id).join(Like, Like.track_id == Track.id)
    albums = select(Album.artist_id).join(AlbumFavorite, AlbumFavorite.album_id == Album.id)
    artists = select(ArtistFavorite.artist_id)
    if user_id is not None:
        songs = songs.where(Like.user_id == user_id, in_library(user_id))
        albums = albums.where(AlbumFavorite.user_id == user_id)
        artists = artists.where(ArtistFavorite.user_id == user_id)
    return union(songs, albums, artists)


def new_releases(db: Session, user: User, now: datetime) -> list[NewReleaseOut]:
    """What came out lately, the newest first."""
    rows = db.scalars(
        select(YtMusicArtistRelease)
        .join(Artist, Artist.name_normalized == YtMusicArtistRelease.name)
        .where(Artist.id.in_(_liked_artists(user.id)), YtMusicArtistRelease.released_at > now - NEW_FOR)
        .order_by(YtMusicArtistRelease.released_at.desc(), YtMusicArtistRelease.browse_id)
    )
    # A release of two liked artists is there twice.
    shown: dict[str, YtMusicArtistRelease] = {}
    of_artist: Counter[str] = Counter()
    for row in rows:
        if row.browse_id in shown or of_artist[row.name] == PER_ARTIST:
            continue
        of_artist[row.name] += 1
        shown[row.browse_id] = row
        if len(shown) == ROW_LIMIT:
            break
    albums = _library_albums(db, user.id, list(shown))
    return [
        NewReleaseOut(
            browse_id=row.browse_id,
            title=row.title,
            artists=row.artists,
            kind=row.kind,
            year=row.year,
            thumbnail_url=row.thumbnail_url,
            released_at=row.released_at,
            album_id=albums.get(row.browse_id),
        )
        for row in shown.values()
        if row.released_at is not None
    ]


def _library_albums(db: Session, user_id: int, browse_ids: Sequence[str]) -> dict[str, int]:
    """The albums of the user that have all songs of a release."""
    songs = {
        row.browse_id: _available(row)
        for row in db.scalars(
            select(YtMusicReleaseTracks).where(YtMusicReleaseTracks.browse_id.in_(browse_ids))
        )
    }
    wanted = {youtube_id for ids in songs.values() for youtube_id in ids}
    album_of: dict[str, int] = {}
    for column in (Track.source_id, Track.youtube_id):
        found = db.execute(
            select(column, Track.album_id)
            .where(
                column.in_(wanted), Track.album_id.is_not(None), in_library(user_id), Track.status != "failed"
            )
            .order_by(Track.id)
        )
        album_of.update({youtube_id: album for youtube_id, album in found if youtube_id and album})
    return {
        browse_id: album_of[ids[0]]
        for browse_id, ids in songs.items()
        if ids and all(youtube_id in album_of for youtube_id in ids)
    }


def _available(row: YtMusicReleaseTracks) -> list[str]:
    return [youtube_id for youtube_id, *_ in row.tracks if youtube_id is not None]


@dataclass(frozen=True)
class _Artist:
    id: int
    # As it is written, and normalized.
    label: str
    name: str
    channel_id: str | None
    # A song that came from YouTube: it tells the artist from others with the same name.
    song: tuple[str, str] | None


class ReleaseWatch:
    """Looks for new releases. `check` blocks and belongs into a thread."""

    def __init__(
        self,
        sessionmaker: Callable[[], Session],
        bus: EventBus,
        music: Callable[[], YtMusicClient],
        wake_worker: Callable[[], None],
        pause_s: float = PAUSE_S,
    ) -> None:
        self._sessionmaker = sessionmaker
        self._bus = bus
        self._music = music
        self._wake_worker = wake_worker
        self._pause_s = pause_s
        self._stopped = threading.Event()
        self._importing = threading.Lock()

    def stop(self) -> None:
        self._stopped.set()

    def check(self, now: datetime, artist_id: int | None = None) -> None:
        """All artists that were not looked at for a day, or only this one."""
        with self._sessionmaker() as db:
            if artist_id is None:
                self._forget_unliked(db)
            artists = self._due(db, now, artist_id)
        failures = 0
        news: set[int] = set()
        for index, artist in enumerate(artists):
            if self._stopped.wait(self._pause_s if index else 0):
                break
            try:
                if self._check(artist, now):
                    news.add(artist.id)
                self._import(artist, now)
                failures = 0
            except YtMusicError as exc:
                logger.info("New releases could not be looked up: %s", exc.code)
                if exc.code == "ytmusic_rate_limited":
                    break
                self._postpone(artist, now)
                failures += 1
                if failures == MAX_FAILURES:
                    break
        if news:
            self._tell(news)

    def _forget_unliked(self, db: Session) -> None:
        liked = select(Artist.name_normalized).where(Artist.id.in_(_liked_artists()))
        db.execute(delete(YtMusicArtist).where(YtMusicArtist.name.not_in(liked)))
        db.commit()

    def _due(self, db: Session, now: datetime, artist_id: int | None) -> list[_Artist]:
        hearts = select(ArtistFavorite.artist_id)
        statement = (
            select(Artist, YtMusicArtist.channel_id)
            .outerjoin(YtMusicArtist, YtMusicArtist.name == Artist.name_normalized)
            .where(Artist.name_normalized.not_in(_NOT_ARTISTS))
            .order_by(
                case((Artist.id.in_(hearts), 0), else_=1),
                YtMusicArtist.checked_at.asc().nulls_first(),
                Artist.id,
            )
            .limit(ARTISTS_PER_CHECK)
        )
        if artist_id is None:
            statement = statement.where(
                Artist.id.in_(_liked_artists()),
                or_(
                    YtMusicArtist.checked_at.is_(None),
                    YtMusicArtist.checked_at <= now - UNKNOWN_EVERY,
                    and_(
                        YtMusicArtist.channel_id.is_not(None), YtMusicArtist.checked_at <= now - CHECK_EVERY
                    ),
                ),
            )
        else:
            statement = statement.where(Artist.id == artist_id)
        artists = []
        for artist, channel_id in db.execute(statement):
            song = db.execute(
                select(Track.youtube_id, Track.title)
                .where(
                    Track.artist_id == artist.id,
                    Track.uploaded.is_(False),
                    Track.soundcloud_url.is_(None),
                    Track.source_id.is_(None),
                )
                .order_by(Track.album_id.is_(None), Track.id)
                .limit(1)
            ).first()
            artists.append(
                _Artist(
                    id=artist.id,
                    label=artist.name,
                    name=artist.name_normalized,
                    channel_id=channel_id,
                    song=(song.youtube_id, song.title) if song is not None else None,
                )
            )
        return artists

    def _check(self, artist: _Artist, now: datetime) -> bool:
        """Read what is not known yet; whether something new came out."""
        client = self._music()
        channel_id = artist.channel_id or self._find(client, artist)
        found: YtmArtist | None = None
        if channel_id is not None:
            try:
                found = client.artist(channel_id)
            except YtMusicError as exc:
                if exc.code != "ytmusic_not_found":
                    raise
                channel_id = None
        releases = self._read(client, artist, found, now) if found is not None else []
        self._save(artist, channel_id, now, releases)
        return any(date is not None and date > now - NEW_FOR for _, date in releases)

    @staticmethod
    def _find(client: YtMusicClient, artist: _Artist) -> str | None:
        """The channel of the artist: of several with the name the one that has a song of the library."""
        if artist.song is not None:
            youtube_id, title = artist.song
            for track in client.search_songs(f"{artist.label} {title}"):
                if track.youtube_id != youtube_id and comparable_title(track.title) != comparable_title(
                    title
                ):
                    continue
                for name, channel_id in zip(track.artists, track.artist_ids, strict=False):
                    if channel_id is not None and normalize_name(name) == artist.name:
                        return channel_id
        for ref in client.search_artists(artist.label):
            if normalize_name(ref.name) == artist.name:
                return ref.channel_id
        return None

    def _read(
        self, client: YtMusicClient, artist: _Artist, found: YtmArtist, now: datetime
    ) -> list[tuple[YtmAlbum, datetime | None]]:
        """New ones with their dates. YouTube Music lists the newest first: the first old one is the end."""
        oldest = now - NEW_FOR
        ids = [release.browse_id for release in found.releases]
        with self._sessionmaker() as db:
            dates = {
                row.browse_id: row.released_at
                for row in db.scalars(
                    select(YtMusicArtistRelease).where(YtMusicArtistRelease.name == artist.name)
                )
            }
            # Songs that were not available yet may have appeared.
            again = {
                row.browse_id
                for row in db.scalars(
                    select(YtMusicReleaseTracks).where(YtMusicReleaseTracks.browse_id.in_(ids))
                )
                if is_outdated(row)
            }
        result: list[tuple[YtmAlbum, datetime | None]] = []
        for release in found.releases:
            if (release.year is not None and release.year < oldest.year) or len(result) == RELEASES_PER_CHECK:
                break
            if release.browse_id in dates and release.browse_id not in again:
                date = dates[release.browse_id]
            else:
                try:
                    tracks = client.release_tracks(release)
                except YtMusicError as exc:
                    if exc.code != "ytmusic_not_found":
                        raise
                    continue
                date = self._date(client, release, tracks)
                result.append((YtmAlbum(release, tracks), date))
            if date is not None and date <= oldest:
                break
        return result

    @staticmethod
    def _date(client: YtMusicClient, release: YtmRelease, tracks: Sequence[YtmTrack]) -> datetime | None:
        """An album may begin with a single from months ago, so the last song is asked as well."""
        ids = [track.youtube_id for track in tracks if track.youtube_id is not None]
        asked = ids[:1] if release.kind == "single" else dict.fromkeys([*ids[:1], *ids[-1:]])
        dates = [date for youtube_id in asked if (date := client.published_at(youtube_id)) is not None]
        return max(dates, default=None)

    def _save(
        self,
        artist: _Artist,
        channel_id: str | None,
        now: datetime,
        releases: Sequence[tuple[YtmAlbum, datetime | None]],
    ) -> None:
        with self._sessionmaker() as db:
            values = {"channel_id": channel_id, "checked_at": now}
            db.execute(
                insert(YtMusicArtist)
                .values(name=artist.name, **values)
                .on_conflict_do_update(index_elements=["name"], set_=values)
            )
            for album, date in releases:
                release = album.release
                about = {
                    "title": release.title,
                    "artists": list(release.artists),
                    "kind": release.kind,
                    "year": release.year,
                    "thumbnail_url": release.thumbnail_url,
                    "released_at": date,
                }
                db.execute(
                    insert(YtMusicArtistRelease)
                    .values(name=artist.name, browse_id=release.browse_id, **about)
                    .on_conflict_do_update(index_elements=["name", "browse_id"], set_=about)
                )
            remember_releases(db, [album for album, _ in releases])
            db.commit()

    def _postpone(self, artist: _Artist, now: datetime) -> None:
        """Tomorrow again, so that one artist does not hold up the others."""
        with self._sessionmaker() as db:
            row = db.get(YtMusicArtist, artist.name)
            if row is None:
                row = YtMusicArtist(name=artist.name)
                db.add(row)
            # Without a channel it would take as long as for one that does not exist.
            row.checked_at = now if row.channel_id is not None else now - UNKNOWN_EVERY + CHECK_EVERY
            db.commit()

    def _import(self, artist: _Artist, now: datetime) -> None:
        """For everybody who gave the artist a heart, what came out since then."""
        with self._importing, self._sessionmaker() as db:
            for favorite in list(
                db.scalars(select(ArtistFavorite).where(ArtistFavorite.artist_id == artist.id))
            ):
                user = db.get_one(User, favorite.user_id)
                for browse_id, songs in self._missing(db, artist, favorite, now):
                    if browse_id not in _library_albums(db, user.id, [browse_id]):
                        self._import_release(db, user, artist, browse_id)
                    favorite.imported = {**favorite.imported, browse_id: songs}
                    db.commit()

    @staticmethod
    def _missing(
        db: Session, artist: _Artist, favorite: ArtistFavorite, now: datetime
    ) -> list[tuple[str, int]]:
        """Releases with songs that were not imported yet, albums first: singles leave out what they have.
        Whatever the user deletes later does not come back."""
        kinds = case({"album": 0, "ep": 1}, value=YtMusicArtistRelease.kind, else_=2)
        rows = db.execute(
            select(YtMusicArtistRelease.browse_id, YtMusicReleaseTracks)
            .join(YtMusicReleaseTracks, YtMusicReleaseTracks.browse_id == YtMusicArtistRelease.browse_id)
            .where(
                YtMusicArtistRelease.name == artist.name,
                YtMusicArtistRelease.released_at > now - NEW_FOR,
                YtMusicArtistRelease.released_at >= favorite.created_at - DAY,
            )
            .order_by(kinds, YtMusicArtistRelease.released_at)
        ).all()
        songs = [(browse_id, len(_available(row))) for browse_id, row in rows]
        return [
            (browse_id, count) for browse_id, count in songs if count > favorite.imported.get(browse_id, 0)
        ]

    def _import_release(self, db: Session, user: User, artist: _Artist, browse_id: str) -> None:
        try:
            album = self._music().album(browse_id)
            library = ArtistLibrary(db, user.id, artist.label)
            job, tracks = import_album(db, user, album, wants_private(user, None), library.has_elsewhere)
        except YtMusicError as exc:
            if exc.code != "ytmusic_not_found":
                raise
            return
        except AppError:
            # Nothing of it is missing.
            db.rollback()
            return
        self._bus.publish(job_event(job))
        for track in tracks:
            self._bus.publish(track_event(track))
        self._wake_worker()

    def _tell(self, artist_ids: set[int]) -> None:
        with self._sessionmaker() as db:
            for user_id in db.scalars(select(User.id)).all():
                liked = _liked_artists(user_id).subquery()
                count = select(func.count()).select_from(liked).where(liked.c[0].in_(artist_ids))
                if db.scalar(count):
                    self._bus.publish(changed("library", user_id))
