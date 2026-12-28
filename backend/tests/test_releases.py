"""New releases of liked artists: the daily look, the home page and the import. No network."""

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any, cast

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from homejam import catalog
from homejam.config import Settings
from homejam.models import (
    AlbumFavorite,
    Artist,
    ArtistFavorite,
    ImportJob,
    Like,
    Track,
    User,
    YtMusicArtist,
    YtMusicArtistRelease,
    YtMusicReleaseTracks,
    utcnow,
)
from homejam.releases import CHECK_EVERY, ReleaseWatch
from homejam.ytmusic import ReleaseKind, YtmAlbum, YtmArtist, YtmArtistRef, YtmRelease, YtmTrack, YtMusicError
from tests.helpers import create_track, create_user, db_session

NAME = "Daft Punk"
CHANNEL = "UC" + "d" * 22
OTHER_CHANNEL = "UC" + "x" * 22
NOW = utcnow()


def vid(n: int) -> str:
    return f"rel{n:08d}"


def browse(n: int) -> str:
    return f"MPREb_{n:011d}"


class FakeMusic:
    """`releases` are the newest first, as on YouTube Music."""

    def __init__(self) -> None:
        self.releases: list[YtmAlbum] = []
        self.dates: dict[str, datetime] = {}
        self.songs: tuple[YtmTrack, ...] = ()
        self.artists: tuple[YtmArtistRef, ...] = (YtmArtistRef(CHANNEL, NAME, None),)
        self.error: YtMusicError | None = None
        self.calls: list[str] = []

    def add(
        self,
        n: int,
        title: str,
        days_ago: int,
        *titles: str | None,
        kind: ReleaseKind = "album",
        first_days_ago: int | None = None,
    ) -> None:
        """Songs without a title are not available. The first one can be older than the rest."""
        date = NOW - timedelta(days=days_ago)
        tracks = tuple(
            YtmTrack(
                youtube_id=vid(n * 100 + index) if song is not None else None,
                title=song or "Soon",
                artists=(NAME,),
                album=title,
                duration_s=200 + index,
                thumbnail_url=None,
            )
            for index, song in enumerate(titles or (title,))
        )
        for index, track in enumerate(tracks):
            if track.youtube_id is not None:
                old = index == 0 and first_days_ago is not None
                self.dates[track.youtube_id] = NOW - timedelta(days=first_days_ago or 0) if old else date
        release = YtmRelease(browse(n), f"OLAK5uy_{n}", title, (NAME,), kind, date.year, None, (CHANNEL,))
        self.releases = [r for r in self.releases if r.release.browse_id != release.browse_id]
        self.releases.append(YtmAlbum(release, tracks))
        self.releases.sort(
            key=lambda album: self.dates.get(album.tracks[-1].youtube_id or "", NOW), reverse=True
        )

    def _call(self, name: str) -> None:
        self.calls.append(name)
        if self.error is not None:
            raise self.error

    def search_songs(self, query: str) -> tuple[YtmTrack, ...]:
        self._call(f"songs {query}")
        return self.songs

    def search_artists(self, query: str) -> tuple[YtmArtistRef, ...]:
        self._call(f"artists {query}")
        return self.artists

    def artist(self, channel_id: str) -> YtmArtist:
        self._call(f"artist {channel_id}")
        releases = tuple(album.release for album in self.releases) if channel_id == CHANNEL else ()
        return YtmArtist(channel_id, NAME, releases, truncated=False)

    def album(self, browse_id: str) -> YtmAlbum:
        self._call(f"album {browse_id}")
        return next(album for album in self.releases if album.release.browse_id == browse_id)

    def release_tracks(self, release: YtmRelease) -> tuple[YtmTrack, ...]:
        self._call(f"tracks {release.browse_id}")
        return next(album for album in self.releases if album.release == release).tracks

    def published_at(self, video_id: str) -> datetime | None:
        self._call(f"date {video_id}")
        return self.dates.get(video_id)


@pytest.fixture
def music(client: TestClient) -> FakeMusic:
    fake = FakeMusic()
    state = cast(FastAPI, client.app).state
    state.ytmusic = fake
    state.release_watch._pause_s = 0
    return fake


@pytest.fixture
def alice(client_factory: Callable[..., TestClient]) -> TestClient:
    return client_factory("alice")


def check(client: TestClient, days: float = 0) -> None:
    watch: ReleaseWatch = cast(FastAPI, client.app).state.release_watch
    watch.check(NOW + timedelta(days=days))


def add_song(client: TestClient, settings: Settings, title: str = "One More Time", **values: Any) -> Track:
    with db_session(client) as db:
        return create_track(db, settings, vid(1), title, NAME, with_file=False, **values)


def like(client: TestClient, track_id: int) -> None:
    assert client.put(f"/api/likes/{track_id}").status_code in (200, 204)


def heart(client: TestClient, artist_id: int, days_ago: int = 0) -> None:
    """Without the look at the artist that follows it."""
    with db_session(client) as db:
        user_id = db.scalars(select(User.id).where(User.username == "alice")).one()
        created_at = NOW - timedelta(days=days_ago)
        db.add(ArtistFavorite(user_id=user_id, artist_id=artist_id, created_at=created_at))
        db.commit()


def row(client: TestClient) -> list[tuple[str, bool]]:
    """Title, and whether it is in the library."""
    releases = client.get("/api/home").json()["new_releases"]
    return [(release["title"], release["album_id"] is not None) for release in releases]


def jobs(client: TestClient) -> list[str]:
    with db_session(client) as db:
        return list(db.scalars(select(ImportJob.title).order_by(ImportJob.id)))


def test_home_shows_what_came_out_lately_of_liked_artists(
    alice: TestClient, client_factory: Callable[..., TestClient], music: FakeMusic, settings: Settings
) -> None:
    track = add_song(alice, settings)
    music.add(3, "New single", 2, kind="single")
    music.add(2, "New album", 30, "A", "B")
    music.add(1, "Old album", 100)
    check(alice)
    assert music.calls == [] and row(alice) == []

    like(alice, track.id)
    check(alice)
    assert row(alice) == [("New single", False), ("New album", False)]
    assert row(client_factory("bob")) == []
    # A liked song is no reason to download anything.
    assert jobs(alice) == []
    release = alice.get("/api/home").json()["new_releases"][0]
    assert release["browse_id"] == browse(3) and release["artists"] == [NAME] and release["kind"] == "single"


def test_favorite_albums_count_too(alice: TestClient, music: FakeMusic, settings: Settings) -> None:
    track = add_song(alice, settings, album="Discovery")
    assert alice.put(f"/api/albums/{track.album_id}/favorite").status_code == 204
    music.add(1, "New", 1)
    check(alice)
    assert row(alice) == [("New", False)]


def test_known_releases_are_not_read_again(alice: TestClient, music: FakeMusic, settings: Settings) -> None:
    like(alice, add_song(alice, settings).id)
    music.add(2, "New", 2)
    music.add(1, "Old", 100)
    check(alice)
    check(alice, days=0.5)
    first = len(music.calls)
    check(alice, days=1)
    assert music.calls[first:] == [f"artist {CHANNEL}"]
    music.add(3, "Newer", -1)
    check(alice, days=2)
    assert music.calls[first + 1 :] == [f"artist {CHANNEL}", f"tracks {browse(3)}", f"date {vid(300)}"]
    assert row(alice) == [("Newer", False), ("New", False)]


def test_an_album_is_as_new_as_its_last_song(alice: TestClient, music: FakeMusic, settings: Settings) -> None:
    like(alice, add_song(alice, settings).id)
    music.add(1, "Album", 3, "Known single", "Rest", first_days_ago=90)
    check(alice)
    assert row(alice) == [("Album", False)]


def test_a_song_of_the_library_tells_artists_with_the_same_name_apart(
    alice: TestClient, music: FakeMusic, settings: Settings
) -> None:
    track = add_song(alice, settings)
    like(alice, track.id)
    music.add(1, "New", 1)
    music.artists = (YtmArtistRef(OTHER_CHANNEL, NAME, None),)
    music.songs = (YtmTrack(vid(1), "One More Time", (NAME,), None, 200, None, (CHANNEL,)),)
    check(alice)
    assert row(alice) == [("New", False)]


def test_unknown_artists_are_rarely_looked_for(
    alice: TestClient, music: FakeMusic, settings: Settings
) -> None:
    like(alice, add_song(alice, settings).id)
    music.artists = ()
    check(alice)
    calls = len(music.calls)
    check(alice, days=2)
    assert len(music.calls) == calls
    check(alice, days=8)
    assert len(music.calls) > calls


def test_a_heart_imports_what_comes_out_from_now_on(
    alice: TestClient, client_factory: Callable[..., TestClient], music: FakeMusic, settings: Settings
) -> None:
    artist_id = add_song(alice, settings).artist_id
    music.add(1, "Last week", 7)
    assert alice.put(f"/api/artists/{artist_id}/favorite").status_code == 204
    assert row(alice) == [("Last week", False)] and jobs(alice) == []

    music.add(2, "Today", -1, "A", "B")
    check(alice, days=1)
    assert jobs(alice) == ["Daft Punk - Today"]
    assert row(alice) == [("Today", True), ("Last week", False)]
    album_id = alice.get("/api/home").json()["new_releases"][0]["album_id"]
    assert [track["title"] for track in alice.get(f"/api/albums/{album_id}").json()["tracks"]] == ["A", "B"]

    # Deleted songs do not come back.
    with db_session(alice) as db:
        catalog.delete_tracks(db, settings, list(db.scalars(select(Track).where(Track.album_id == album_id))))
        db.commit()
    check(alice, days=2)
    assert jobs(alice) == ["Daft Punk - Today"]
    assert row(alice) == [("Today", False), ("Last week", False)]


def test_import_follows_the_setting_for_private_songs(
    alice: TestClient, music: FakeMusic, settings: Settings
) -> None:
    heart(alice, add_song(alice, settings).artist_id, days_ago=5)
    assert alice.patch("/api/me", json={"import_private": True}).status_code == 200
    music.add(1, "New", 1)
    check(alice)
    with db_session(alice) as db:
        assert db.scalars(select(Track).where(Track.youtube_id == vid(100))).one().private_to is not None


def test_a_single_of_an_imported_album_is_left_out(
    alice: TestClient, music: FakeMusic, settings: Settings
) -> None:
    heart(alice, add_song(alice, settings).artist_id, days_ago=30)
    music.add(2, "Album", 1, "A", "B")
    music.add(1, "A", 10, kind="single")
    check(alice)
    assert jobs(alice) == ["Daft Punk - Album"]


def test_songs_that_appear_later_are_imported_as_well(
    alice: TestClient, music: FakeMusic, settings: Settings
) -> None:
    heart(alice, add_song(alice, settings).artist_id, days_ago=30)
    music.add(1, "Album", 10, "A", None)
    check(alice)
    with db_session(alice) as db:
        db.get_one(YtMusicReleaseTracks, browse(1)).fetched_at -= timedelta(days=2)
        db.commit()
    music.add(1, "Album", 0, "A", "B")
    check(alice, days=1)
    with db_session(alice) as db:
        titles = select(Track.title).where(Track.title.in_(("A", "B"))).order_by(Track.title)
        assert list(db.scalars(titles)) == ["A", "B"]


def test_a_block_ends_the_look_and_other_errors_only_after_some(
    alice: TestClient, music: FakeMusic, settings: Settings
) -> None:
    with db_session(alice) as db:
        user_id = db.scalars(select(User.id).where(User.username == "alice")).one()
        for n in range(5):
            track = create_track(db, settings, vid(n), artist=f"Artist {n}", with_file=False)
            db.add(Like(user_id=user_id, track_id=track.id, created_at=NOW))
        db.commit()
    music.error = YtMusicError("ytmusic_rate_limited", "")
    check(alice)
    assert len(music.calls) == 1
    music.error = YtMusicError("ytmusic_unavailable", "")
    check(alice)
    assert len(music.calls) == 1 + 3
    # Tomorrow again, not in a week.
    check(alice, days=0.1)
    assert len(music.calls) == 1 + 3 + 2
    check(alice, days=1.2)
    assert len(music.calls) == 1 + 3 + 2 + 3


def test_artists_nobody_likes_any_more_are_forgotten(
    alice: TestClient, music: FakeMusic, settings: Settings
) -> None:
    track = add_song(alice, settings)
    like(alice, track.id)
    music.add(1, "New", 1)
    check(alice)
    assert alice.delete(f"/api/likes/{track.id}").status_code in (200, 204)
    assert row(alice) == []
    check(alice)
    with db_session(alice) as db:
        assert db.scalars(select(YtMusicArtist)).all() == []
        assert db.scalars(select(YtMusicArtistRelease)).all() == []


def test_hearts_belong_to_one_user_and_outlive_the_songs(
    alice: TestClient, client_factory: Callable[..., TestClient], music: FakeMusic, settings: Settings
) -> None:
    track = add_song(alice, settings)
    url = f"/api/artists/{track.artist_id}"
    bob = client_factory("bob")
    assert alice.get(url).json()["favorite"] is False
    assert [alice.put(f"{url}/favorite").status_code for _ in range(2)] == [204, 204]
    assert alice.get(url).json()["favorite"] is True
    assert bob.get(url).json()["favorite"] is False

    with db_session(alice) as db:
        catalog.delete_tracks(db, settings, [db.get_one(Track, track.id)])
        db.commit()
    assert alice.get(url).json()["track_count"] == 0
    assert [artist["name"] for artist in alice.get("/api/artists").json()] == [NAME]
    assert bob.get(url).status_code == 404 and bob.get("/api/artists").json() == []
    assert bob.put(f"{url}/favorite").status_code == 404
    assert [alice.delete(f"{url}/favorite").status_code for _ in range(2)] == [204, 204]
    assert alice.get(url).status_code == 404


def test_hearts_follow_an_artist_into_the_merged_one(client: TestClient) -> None:
    with db_session(client) as db:
        user = create_user(db, "alice")
        source, target = (catalog.get_or_create_artist(db, name) for name in ("Daft Pank", NAME))
        db.add(ArtistFavorite(user_id=user.id, artist_id=source.id, created_at=NOW, imported={"a": 2}))
        db.commit()
        catalog.merge_artists(db, source, target)
        db.commit()
        favorite = db.scalars(select(ArtistFavorite)).one()
        assert (favorite.artist_id, favorite.imported) == (target.id, {"a": 2})
        assert db.scalars(select(AlbumFavorite)).all() == [] and len(db.scalars(select(Artist)).all()) == 1


def test_the_look_is_due_once_a_day() -> None:
    assert timedelta(hours=22) < CHECK_EVERY < timedelta(hours=24)
