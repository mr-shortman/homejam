"""The explore page: what is new for a user, and the mixes of YouTube Music. No network."""

from collections.abc import Callable
from datetime import timedelta
from typing import Any, cast

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from homejam.config import Settings
from homejam.explore import ARTISTS, RETRY_S, SONGS, ExploreHub
from homejam.models import ExplorePage, Like, PlayHistory, RadioFeedback, User, utcnow
from homejam.ytmusic import (
    YtmArtistRef,
    YtmMix,
    YtmMixGroup,
    YtmMixRef,
    YtmMood,
    YtmMoodGroup,
    YtmMoodPage,
    YtmRadioPage,
    YtmRadioSong,
    YtmSimilarArtists,
    YtmTrack,
    YtMusicError,
)
from tests.helpers import create_track, db_session
from tests.player_helpers import FakeClock, Player, drain
from tests.test_ytmusic_api import vid

MIX = "RDCLAK5uy_nRFKmL13urbE"


def channel(name: str) -> str:
    return "UC" + name.replace(" ", "_").ljust(22, "_")


def track(number: int, artist: str | None = None) -> YtmTrack:
    name = artist or f"Band {number}"
    cover = f"https://img.test/{number}.jpg"
    return YtmTrack(vid(number), f"Tune {number}", (name,), "Record", 200, cover, (channel(name),))


class FakeMusic:
    def __init__(self) -> None:
        self.songs = [track(number) for number in range(1, 80)]
        self.similar = [f"Star {number}" for number in range(1, 12)]
        self.others: dict[str, list[YtmTrack]] = {}
        self.error: YtMusicError | None = None
        self.radios: list[str] = []
        self.languages: list[str] = []
        # What the search finds, by the title.
        self.catalog: dict[str, YtmTrack] = {}
        self.searches: list[str] = []

    def search_songs(self, query: str) -> tuple[YtmTrack, ...]:
        self.searches.append(query)
        return tuple(song for title, song in self.catalog.items() if query.endswith(f"- {title}"))

    def _check(self) -> None:
        if self.error is not None:
            raise self.error

    def radio(self, video_id: str) -> YtmRadioPage:
        self._check()
        self.radios.append(video_id)
        own = YtmTrack(video_id, "Own", ("Mine",), "Record", 200, None, (channel(f"of {video_id}"),))
        video = YtmRadioSong(track(999), is_video=True)
        return YtmRadioPage(
            (
                YtmRadioSong(own, False),
                video,
                *(YtmRadioSong(t, False) for t in self.others.get(video_id, self.songs)),
            ),
            None,
        )

    def similar_artists(self, channel_id: str) -> YtmSimilarArtists:
        self._check()
        return YtmSimilarArtists("Mine", tuple(YtmArtistRef(channel(n), n, None) for n in self.similar))

    def artist_songs(self, channel_id: str) -> tuple[YtmTrack, ...]:
        number = 1000 + 10 * self.similar.index(channel_id[2:].rstrip("_").replace("_", " "))
        return tuple(track(number + offset, "Star") for offset in range(7))

    def moods(self, language: str) -> tuple[YtmMoodGroup, ...]:
        self._check()
        self.languages.append(language)
        return (YtmMoodGroup("Genres", (YtmMood("ggMPOg1u", "Rock"),)),)

    def mood(self, mood_id: str, language: str) -> YtmMoodPage:
        return YtmMoodPage("Rock", (YtmMixGroup("Loud", (YtmMixRef(MIX, "Very loud", None),)),))

    def mix(self, mix_id: str, language: str) -> YtmMix:
        return YtmMix("Very loud", "Guitars", None, (track(1), track(2)))


class Explorer:
    def __init__(self, admin: TestClient, http: TestClient, settings: Settings) -> None:
        self.admin, self.http, self.settings = admin, http, settings
        app = cast(FastAPI, admin.app)
        self.music = FakeMusic()
        app.state.ytmusic = self.music
        app.state.events._loop = None
        self.bus = app.state.events
        self.hub: ExploreHub = app.state.explore
        self.clock = FakeClock()
        self.hub.clock = self.clock
        self.id = Player(admin).user_id("bob")

    def song(self, number: int, artist: str, *, heard: bool = True, **values: Any) -> int:
        with db_session(self.admin) as db:
            row = create_track(
                db, self.settings, f"mine{number:07d}", f"Mine {number}", artist, "Album", with_file=False
            )
            row.duration_s = 200
            for name, value in values.items():
                setattr(row, name, value)
            if heard:
                db.add(PlayHistory(user_id=self.id, track_id=row.id, played_at=utcnow(), played_ms=1000))
            db.commit()
            return row.id

    def look(self) -> dict[str, Any]:
        """The first request starts the work, which is done as soon as the test client has its answer."""
        response = self.http.get("/api/explore")
        assert response.status_code == 200, response.text
        return cast(dict[str, Any], response.json())

    def titles(self) -> list[str]:
        return [song["title"] for song in self.look()["songs"]]


@pytest.fixture
def bob(
    admin_client: TestClient, client_factory: Callable[[str], TestClient], settings: Settings
) -> Explorer:
    return Explorer(admin_client, client_factory("bob"), settings)


def test_new_songs_and_artists_for_today(bob: Explorer) -> None:
    bob.song(1, "Mine")
    first = bob.look()
    assert (first["loading"], first["songs"], first["problem"]) == (True, [], None)
    page = bob.look()
    assert page["loading"] is False
    assert len(page["songs"]) == SONGS
    # Music videos and the song itself are left out.
    assert page["songs"][0]["title"] == "Tune 1"
    assert page["songs"][0]["artist_ids"] == [channel("Band 1")]
    assert {song["existing_track_id"] for song in page["songs"]} == {None}
    assert len(page["artists"]) == ARTISTS
    artist = page["artists"][0]
    assert (artist["name"], artist["similar_to"], len(artist["songs"])) == ("Star 1", "Mine", 5)
    # It stays the same all day, without another request.
    asked = len(bob.music.radios)
    assert bob.look() == page
    assert len(bob.music.radios) == asked


def test_every_song_of_the_user_has_its_turn(bob: Explorer) -> None:
    for number in (1, 2, 3):
        bob.song(number, f"Mine {number}")
    # Two of them name the same hits first, and the third something else.
    bob.music.others["mine0000003"] = [track(number) for number in range(500, 540)]
    bob.look()
    songs = bob.look()["songs"]
    assert "Tune 500" in [song["title"] for song in songs[:3]]
    assert 9 <= sum(int(song["title"].split()[1]) >= 500 for song in songs) <= 16


def test_what_is_in_the_library_is_no_discovery(bob: Explorer) -> None:
    bob.song(1, "Mine")
    bob.song(2, "Band 1", heard=False, title="Tune 1")
    bob.song(3, "Star 1", heard=False)
    bob.look()
    page = bob.look()
    assert "Tune 1" not in [song["title"] for song in page["songs"]]
    assert "Star 1" not in [artist["name"] for artist in page["artists"]]


def test_a_song_that_was_kept_gets_its_tick(bob: Explorer) -> None:
    bob.song(1, "Mine")
    bob.look()
    kept = bob.song(4, "Band 1", heard=False, youtube_id=vid(1))
    assert bob.look()["songs"][0]["existing_track_id"] == kept


def test_every_day_brings_others(bob: Explorer) -> None:
    bob.song(1, "Mine")
    bob.look()
    first = bob.titles()
    tomorrow = utcnow() + timedelta(days=1)
    bob.hub.now = lambda: tomorrow
    assert bob.look()["loading"] is True
    second = bob.titles()
    assert len(second) == SONGS
    assert not set(first) & set(second)


def test_what_was_skipped_in_a_radio_does_not_come(bob: Explorer) -> None:
    bob.song(1, "Mine")
    with db_session(bob.admin) as db:
        db.add(
            RadioFeedback(
                user_id=bob.id, youtube_id=vid(1), result="skipped", played_ms=0, updated_at=utcnow()
            )
        )
        db.commit()
    bob.look()
    assert bob.titles()[0] == "Tune 2"


def test_only_the_own_taste_counts(bob: Explorer) -> None:
    bob.song(1, "Mine")
    other = bob.song(2, "Others", heard=False)
    with db_session(bob.admin) as db:
        db.add(Like(user_id=Player(bob.admin).user_id("admin"), track_id=other, created_at=utcnow()))
        db.commit()
    bob.look()
    assert bob.music.radios == ["mine0000001"]


def test_own_files_are_searched_for_unless_they_are_private(bob: Explorer) -> None:
    bob.song(1, "Mine", uploaded=True, private_to=bob.id)
    page = bob.look()
    assert (page["loading"], page["songs"], page["problem"]) == (False, [], None)
    bob.song(2, "Mine", uploaded=True)
    bob.music.catalog["Mine 2"] = YtmTrack("found000002", "Mine 2", ("Mine",), None, 201, None)
    assert bob.look()["loading"] is True
    assert len(bob.look()["songs"]) == SONGS
    assert set(bob.music.radios) == {"found000002"}
    assert set(bob.music.searches) == {"Mine - Mine 2"}


def test_own_files_that_nobody_knows(bob: Explorer) -> None:
    bob.song(1, "Mine", uploaded=True)
    assert bob.look()["loading"] is True
    page = bob.look()
    assert (page["loading"], page["songs"], page["problem"]) == (False, [], "ytmusic_not_found")


def test_a_cut_song_asks_with_the_whole_one(bob: Explorer) -> None:
    bob.song(1, "Mine", source_id="wholewhole1")
    bob.look()
    assert bob.music.radios == ["wholewhole1"]


def test_trouble_is_named_and_tried_again_later(bob: Explorer) -> None:
    bob.song(1, "Mine")
    bob.music.error = YtMusicError("ytmusic_rate_limited", "blocked")
    assert bob.look()["loading"] is True
    page = bob.look()
    assert (page["loading"], page["problem"]) == (False, "ytmusic_rate_limited")
    bob.music.error = None
    assert bob.look()["loading"] is False
    bob.clock.now += RETRY_S + 1
    assert bob.look()["loading"] is True
    assert len(bob.look()["songs"]) == SONGS


def test_the_app_hears_when_the_page_is_there(bob: Explorer) -> None:
    bob.song(1, "Mine")
    events = bob.bus.subscribe(bob.id, False)
    bob.look()
    assert [event.data["topic"] for event in drain(events) if event.type == "changed"] == [
        # The page, and then its lists.
        "radio",
        "radio",
    ]


def test_the_page_is_ready_for_those_who_look_at_it(bob: Explorer) -> None:
    bob.song(1, "Mine")
    bob.hub.prepare()
    assert bob.music.radios == []
    bob.look()
    start = utcnow()
    for days, count in ((1, 2), (2, 3), (30, 3)):
        later = start + timedelta(days=days)
        bob.hub.now = lambda later=later: later  # type: ignore[misc]
        bob.hub.prepare()
        # Nobody opened it since the first day, so the last time nothing is prepared.
        assert len(bob.music.radios) == count
    with db_session(bob.admin) as db:
        row = db.get(ExplorePage, bob.id)
        assert row is not None and row.opened_at.date() == start.date()


def test_the_card_of_the_home_page_has_pictures(bob: Explorer) -> None:
    bob.song(1, "Mine")
    assert bob.http.get("/api/home").json()["explore_covers"] == []
    # The home page itself does not ask YouTube.
    assert bob.music.radios == []
    bob.look()
    covers = bob.http.get("/api/home").json()["explore_covers"]
    assert covers == [f"https://img.test/{number}.jpg" for number in range(1, 5)]


def test_moods_and_mixes(bob: Explorer) -> None:
    moods = bob.http.get("/api/explore/moods?language=de").json()
    assert moods == [{"title": "Genres", "moods": [{"id": "ggMPOg1u", "title": "Rock"}]}]
    assert bob.music.languages == ["de"]
    mood = bob.http.get("/api/explore/moods/ggMPOg1u").json()
    assert mood["groups"][0]["mixes"] == [{"id": MIX, "title": "Very loud", "thumbnail_url": None}]
    have = bob.song(1, "Band 1", heard=False, youtube_id=vid(1))
    mix = bob.http.get(f"/api/explore/mixes/{MIX}").json()
    assert (mix["title"], mix["description"]) == ("Very loud", "Guitars")
    assert [song["existing_track_id"] for song in mix["songs"]] == [have, None]


@pytest.mark.parametrize("path", ["moods/a%20b", "mixes/PLprivate", "mixes/RDCLAK..%2F"])
def test_other_ids_are_unknown(bob: Explorer, path: str) -> None:
    response = bob.http.get(f"/api/explore/{path}")
    assert (response.status_code, response.json()["error"]["code"]) == (404, "ytmusic_not_found")
    assert bob.http.get("/api/explore/moods?language=fr").status_code == 422


def test_an_unanswered_request_is_an_error(bob: Explorer) -> None:
    bob.music.error = YtMusicError("ytmusic_unavailable", "down")
    response = bob.http.get("/api/explore/moods")
    assert (response.status_code, response.json()["error"]["code"]) == (502, "ytmusic_unavailable")


def test_a_small_taste_never_runs_dry(bob: Explorer) -> None:
    bob.song(1, "Mine")
    start = utcnow()
    pages: list[list[str]] = []
    for days in range(6):
        later = start + timedelta(days=days)
        bob.hub.now = lambda later=later: later  # type: ignore[misc]
        bob.look()
        page = bob.look()
        assert page["problem"] is None
        assert (len(page["songs"]), len(page["artists"])) == (SONGS, ARTISTS)
        pages.append([song["title"] for song in page["songs"]])
    # The catalog has 79 songs: what was there longest ago comes again first.
    assert not set(pages[1]) & set(pages[0])
    assert all(not set(pages[day]) & set(pages[day - 1]) for day in range(3, 6))


def test_the_page_of_a_deleted_user_goes_to_nobody_else(
    bob: Explorer, client_factory: Callable[[str], TestClient]
) -> None:
    bob.song(1, "Mine")
    radio = bob.music.radio

    def replaced(video_id: str) -> YtmRadioPage:
        """Bob is deleted while YouTube answers, and the next user gets the same id."""
        with db_session(bob.admin) as db:
            user = db.get(User, bob.id)
            assert user is not None
            user.username, user.created_at = "carol", utcnow() + timedelta(seconds=1)
            db.commit()
        return radio(video_id)

    bob.music.radio = replaced  # type: ignore[method-assign]
    bob.hub.make(bob.id)
    with db_session(bob.admin) as db:
        assert db.get(ExplorePage, bob.id) is None


def test_the_apps_learn_that_the_server_can_do_it(bob: Explorer) -> None:
    assert bob.http.get("/api/auth/me").json()["can_explore"] is True
