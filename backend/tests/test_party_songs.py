"""Songs a party plays although the shared library does not have them: borrowed, loaded while others play."""

import asyncio
from datetime import timedelta
from typing import Any, cast

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from homejam.config import Settings
from homejam.downloader import DownloadError
from homejam.models import ImportJob, PlayHistory, Track, utcnow
from homejam.party import PartyHub
from homejam.party_songs import PartySongs
from homejam.ytmusic import YtmTrack
from tests.conftest import ORIGIN
from tests.fakes import FakeDownloader, fake_video
from tests.helpers import create_track, db_session, like_while
from tests.player_helpers import Player
from tests.test_party import Page, advance, code, start
from tests.test_party import alice as alice
from tests.test_party import bob as bob
from tests.test_party import player as player
from tests.test_party import tracks as tracks
from tests.test_ytmusic_api import vid


class FakeMusic:
    songs: tuple[YtmTrack, ...] = ()

    def search_songs(self, query: str) -> tuple[YtmTrack, ...]:
        return self.songs


class Songs:
    """The services outside of the server, and the worker, which only runs when a test says so."""

    def __init__(self, client: TestClient) -> None:
        self.client = client
        self.app = cast(FastAPI, client.app)
        self.fake = FakeDownloader()
        self.app.state.downloader = self.fake
        # The songs of the library have no files here, and the server would load them again for the speakers.
        self.app.state.player.prepare_audio = lambda _audio_id: None
        self.party: PartyHub = self.app.state.player.party
        self.songs: PartySongs = self.party.songs

    def body(self, number: int, **values: Any) -> dict[str, Any]:
        self.fake.videos.setdefault(vid(number), fake_video(vid(number)))
        song = {
            "url": f"https://music.youtube.com/watch?v={vid(number)}",
            "title": f"Tune {number}",
            "artists": ["Band"],
            "duration_s": 200,
        }
        return {**song, **values}

    def add(self, page: Page, number: int, **values: Any) -> dict[str, Any]:
        response = page.http.post("/api/party/songs", json=self.body(number, **values))
        assert response.status_code == 200, response.text
        self.loading = response.json()["loading"]
        return dict(response.json()["party"])

    def work(self) -> None:
        asyncio.run(self.app.state.worker.run_until_idle())

    def track(self, number: int) -> Track | None:
        with db_session(self.client) as db:
            return db.scalar(select(Track).where(Track.youtube_id == vid(number), Track.private_to.is_(None)))

    def jobs(self) -> int:
        with db_session(self.client) as db:
            return len(db.scalars(select(ImportJob)).all())


@pytest.fixture
def songs(client: TestClient) -> Songs:
    return Songs(client)


def titles(page: Page) -> list[str]:
    return [entry["track"]["title"] for entry in page.queue()]


def current(page: Page) -> str | None:
    party = page.party
    return next((e["track"]["title"] for e in page.queue() if e["id"] == party["entry_id"]), None)


def test_a_song_starts_an_empty_party_once_it_is_loaded(songs: Songs, alice: Page, bob: Page) -> None:
    start(alice, bob)
    alice.speaker()
    party = songs.add(alice, 1)
    assert (party["entry_id"], party["is_playing"], songs.loading) == (None, False, True)
    [entry] = bob.queue()
    assert (entry["track"]["status"], entry["track"]["temporary"]) == ("pending", True)
    assert songs.fake.urgent == []

    songs.work()
    party = bob.party
    assert (party["entry_id"], party["is_playing"]) == (entry["id"], True)
    assert songs.fake.urgent == [vid(1)]
    track_id = party["track_id"]
    # Everybody can play it, and it is in no library.
    for page in (alice, bob):
        assert page.http.get(f"/api/tracks/{track_id}/stream").status_code == 200
        assert page.http.get("/api/tracks").json()["items"] == []
        assert page.http.get("/api/import/jobs").json() == []
        assert page.http.get("/api/search?q=Tune").json()["tracks"] == []
    assert songs.jobs() == 0


def test_the_next_song_that_is_ready_plays_before_one_that_loads(
    songs: Songs, player: Player, alice: Page, tracks: list[int]
) -> None:
    alice.play(tracks[:3])
    start(alice)
    songs.add(alice, 1)
    alice.do("add", track_ids=[tracks[4]])
    assert titles(alice) == ["Song 0", "Tune 1", "Song 4", "Song 1", "Song 2"]
    # The speakers already know what follows.
    party = alice.party
    assert party["next_entry_id"] == alice.queue()[2]["id"]

    advance(player, 201)
    assert current(alice) == "Song 4"
    assert titles(alice) == ["Song 0", "Song 4", "Tune 1", "Song 1", "Song 2"]
    songs.work()
    assert alice.party["next_entry_id"] == alice.queue()[2]["id"]
    alice.do("next")
    assert current(alice) == "Tune 1"


def test_a_song_that_loads_is_not_lost_when_the_queue_goes_round(
    songs: Songs, alice: Page, tracks: list[int]
) -> None:
    alice.play(tracks[:2], index=1)
    start(alice)
    alice.do("repeat", mode="all")
    songs.add(alice, 1)
    alice.do("next")
    assert current(alice) == "Song 0"
    assert titles(alice) == ["Song 0", "Tune 1", "Song 1"]


def test_the_party_waits_for_the_last_song(
    songs: Songs, player: Player, alice: Page, tracks: list[int]
) -> None:
    alice.play(tracks[:1])
    start(alice)
    songs.add(alice, 1)
    advance(player, 201)
    assert alice.party["is_playing"] is False
    # Pressing play must not repeat the old song.
    alice.do("play")
    assert alice.party["is_playing"] is False
    songs.work()
    assert (current(alice), alice.party["is_playing"]) == ("Tune 1", True)


def test_play_now_waits_until_the_song_is_there(songs: Songs, alice: Page, tracks: list[int]) -> None:
    alice.play(tracks[:2])
    start(alice)
    alice.do("add", track_ids=[tracks[4]])
    songs.add(alice, 1, now=True)
    assert (current(alice), alice.party["is_playing"]) == ("Song 0", True)
    songs.work()
    assert (current(alice), alice.party["is_playing"]) == ("Tune 1", True)
    assert titles(alice) == ["Song 0", "Tune 1", "Song 4", "Song 1"]
    alice.do("add", track_ids=[tracks[5]], now=True)
    assert current(alice) == "Song 5"


def test_who_skips_meanwhile_takes_play_now_back(songs: Songs, alice: Page, tracks: list[int]) -> None:
    alice.play(tracks[:3])
    start(alice)
    songs.add(alice, 1, now=True)
    alice.do("next")
    songs.work()
    assert current(alice) == "Song 1"
    assert titles(alice)[2] == "Tune 1"


def test_tapping_a_song_in_the_queue_that_loads_plays_it_later(
    songs: Songs, alice: Page, tracks: list[int]
) -> None:
    alice.play(tracks[:2])
    start(alice)
    songs.add(alice, 1)
    alice.do("jump", entry_id=alice.queue()[1]["id"])
    assert current(alice) == "Song 0"
    songs.work()
    assert current(alice) == "Tune 1"


def test_a_song_that_fails_leaves_the_queue_and_says_so(songs: Songs, alice: Page, tracks: list[int]) -> None:
    alice.play(tracks[:2])
    start(alice)
    songs.fake.videos[vid(1)] = DownloadError("video_private", "private")
    songs.add(alice, 1)
    songs.work()
    assert titles(alice) == ["Song 0", "Song 1"]
    failure = alice.party["failure"]
    assert (failure["title"], failure["code"], failure["added_by"]["id"]) == (
        "Tune 1",
        "video_private",
        alice.user_id,
    )
    assert songs.track(1) is None
    assert songs.jobs() == 0


def test_a_block_is_said_at_once(songs: Songs, alice: Page) -> None:
    start(alice)
    songs.app.state.worker.brake.pull("bot_detected")
    assert code(alice.http.post("/api/party/songs", json=songs.body(1))) == (503, "bot_detected")
    assert songs.track(1) is None


def test_a_removed_song_is_not_loaded(songs: Songs, alice: Page, tracks: list[int]) -> None:
    alice.play(tracks[:2])
    start(alice)
    songs.add(alice, 1)
    alice.do("remove", entry_id=alice.queue()[1]["id"])
    songs.work()
    assert songs.fake.calls == []
    assert (songs.track(1), songs.jobs()) == (None, 0)


def test_a_song_of_the_library_is_there_at_once(
    songs: Songs, alice: Page, client: TestClient, settings: Settings
) -> None:
    with db_session(client) as db:
        track_id = create_track(db, settings, vid(1), title="Shared").id
    start(alice)
    alice.speaker()
    party = songs.add(alice, 1)
    assert (party["track_id"], party["is_playing"], songs.loading) == (track_id, True, False)
    assert songs.fake.calls == []


def private_track(songs: Songs, settings: Settings, page: Page, number: int, **values: Any) -> int:
    with db_session(songs.client) as db:
        track = create_track(db, settings, vid(number), title=f"Private {number}")
        track.private_to = page.user_id
        track.added_by = page.user_id
        for name, value in values.items():
            setattr(track, name, value)
        db.commit()
        return track.id


def test_an_own_private_song_gets_a_copy_for_the_party(
    songs: Songs, settings: Settings, alice: Page, bob: Page, tracks: list[int]
) -> None:
    alice.play(tracks[:1])
    start(alice, bob)
    mine = private_track(songs, settings, alice, 1)
    # Somebody else does not get at it.
    assert bob.do("add", track_ids=[mine])["added"] == 0
    assert alice.do("add", track_ids=[mine])["added"] == 1
    copy = bob.queue()[1]["track"]
    assert (copy["title"], copy["status"], copy["private"], copy["temporary"]) == (
        "Private 1",
        "ready",
        False,
        True,
    )
    assert copy["id"] != mine
    assert bob.http.get(f"/api/tracks/{copy['id']}/stream").status_code == 200
    assert bob.http.get(f"/api/tracks/{mine}").status_code == 404
    kept = alice.http.get(f"/api/tracks/{mine}").json()
    assert (kept["private"], kept["temporary"]) == (True, False)
    # The search finds the same song, and it is not loaded again either.
    songs.add(alice, 1)
    assert songs.fake.calls == []
    # Without the copy the files stay for the private song.
    alice.http.delete("/api/party")
    with db_session(songs.client) as db:
        for track in db.scalars(select(Track).where(Track.temporary_until.is_not(None))):
            track.temporary_until = utcnow() - timedelta(minutes=1)
        db.commit()
    assert songs.songs.clean_up() == 1
    assert alice.http.get(f"/api/tracks/{mine}/stream").status_code == 200


def test_a_private_file_stays_out(songs: Songs, settings: Settings, alice: Page, tracks: list[int]) -> None:
    alice.play(tracks[:1])
    start(alice)
    mine = private_track(songs, settings, alice, 1, uploaded=True)
    assert alice.do("add", track_ids=[mine])["added"] == 0


def test_borrowed_songs_of_the_host_come_along_and_private_ones_do_not(
    songs: Songs, settings: Settings, player: Player, alice: Page, tracks: list[int]
) -> None:
    borrowed = private_track(songs, settings, alice, 1, temporary_until=utcnow() + timedelta(hours=1))
    secret = private_track(songs, settings, alice, 2)
    alice.play([borrowed, secret, tracks[0]])
    player.advance(2)
    party = start(alice)
    assert titles(alice) == ["Private 1", "Song 0"]
    assert (party["position_ms"], party["is_playing"]) == (2000, True)
    assert party["track_id"] != borrowed


def test_nobody_keeps_the_songs_of_a_party(
    songs: Songs, player: Player, alice: Page, bob: Page, tracks: list[int]
) -> None:
    start(alice, bob)
    alice.speaker()
    songs.add(alice, 1)
    songs.add(alice, 2)
    songs.add(alice, 3)
    songs.work()
    advance(player, 40)
    ids = alice.track_ids()
    # A like keeps a song, for everybody.
    assert bob.http.put(f"/api/likes/{ids[1]}").status_code == 204
    kept = alice.http.get(f"/api/tracks/{ids[1]}").json()
    assert (kept["temporary"], kept["private"]) == (False, False)

    songs.songs.now = lambda: utcnow() + timedelta(hours=49)
    # As long as the party has them they stay.
    assert songs.songs.clean_up() == 0
    alice.http.delete("/api/party")
    assert songs.songs.clean_up() == 2
    with db_session(songs.client) as db:
        assert db.scalars(select(PlayHistory).where(PlayHistory.track_id == ids[0])).all() == []
    assert (songs.track(1), songs.track(3)) == (None, None)
    assert songs.track(2) is not None


def test_a_like_just_before_the_clean_up_keeps_the_song(songs: Songs, alice: Page) -> None:
    start(alice)
    alice.speaker()
    songs.add(alice, 1)
    songs.work()
    alice.http.delete("/api/party")
    songs.songs.now = lambda: utcnow() + timedelta(hours=49)
    track = songs.track(1)
    assert track is not None
    assert like_while(songs.client, 1, track.id, songs.songs.clean_up) == 0
    assert songs.track(1) is not None


def test_an_import_takes_over_the_song_of_a_party(songs: Songs, alice: Page, bob: Page) -> None:
    start(alice, bob)
    alice.speaker()
    songs.add(alice, 1)
    songs.work()
    track_id = alice.track_ids()[0]
    url = songs.body(1)["url"]
    # A private import does not make it public.
    private = bob.http.post("/api/import", json={"url": url, "mode": "video", "private": True})
    assert private.status_code == 201, private.text
    shared = alice.http.get(f"/api/tracks/{track_id}").json()
    assert shared["temporary"] is True
    assert alice.http.post("/api/import", json={"url": url, "mode": "video"}).status_code == 201
    shared = alice.http.get(f"/api/tracks/{track_id}").json()
    assert (shared["temporary"], shared["private"], shared["status"]) == (False, False, "ready")


def test_a_restart_does_not_forget_what_loads(songs: Songs, alice: Page) -> None:
    start(alice)
    alice.speaker()
    songs.add(alice, 1)
    party_id = alice.party["id"]
    songs.party.parties.clear()
    with db_session(songs.client) as db:
        songs.party.load(db)
    assert len(songs.party.parties[party_id].loading) == 1
    songs.work()
    assert current(alice) == "Tune 1"


# --- loading in advance ----------------------------------------------------------------------------------


def test_the_best_result_is_loaded_in_advance_only_when_nobody_would_wait_for_music(
    songs: Songs, alice: Page, tracks: list[int]
) -> None:
    start(alice)
    alice.speaker()
    assert alice.http.post("/api/party/songs/prepare", json=songs.body(1)).status_code == 204
    songs.work()
    assert alice.queue() == []
    assert songs.track(1) is not None
    party = songs.add(alice, 1)
    assert party["is_playing"] is True
    assert songs.fake.calls == [("download", vid(1))]
    # Music plays: a song that is added has time to load.
    alice.http.post("/api/party/songs/prepare", json=songs.body(2))
    assert songs.track(2) is None


def test_loading_in_advance_has_a_limit(songs: Songs, alice: Page) -> None:
    start(alice)
    songs.app.state.party_prepare_limiter.limit = 1
    for number in (1, 2):
        assert alice.http.post("/api/party/songs/prepare", json=songs.body(number)).status_code == 204
    assert songs.track(1) is not None
    assert songs.track(2) is None


# --- guests ----------------------------------------------------------------------------------------------


@pytest.fixture
def guest(songs: Songs, alice: Page, tracks: list[int]) -> TestClient:
    songs.app.state.ytmusic = FakeMusic()
    alice.play(tracks[:2])
    party = start(alice, public=True)
    http = TestClient(songs.app, headers=ORIGIN)
    joined = http.post("/api/party-guest/join", json={"link": party["link"], "name": "Kim"})
    assert joined.status_code == 200, joined.text
    return http


def found(songs: Songs, *results: tuple[int, int | None]) -> None:
    songs.app.state.ytmusic.songs = tuple(
        YtmTrack(vid(number), f"Tune {number}", ("Band",), "Record", duration, None)
        for number, duration in results
    )
    for number, _duration in results:
        songs.fake.videos.setdefault(vid(number), fake_video(vid(number)))


def test_a_guest_adds_a_song_from_outside(songs: Songs, guest: TestClient, alice: Page) -> None:
    found(songs, (1, 200), (2, 36000), (3, None))
    results = guest.get("/api/party-guest/search/online?q=tune").json()
    # Nothing that takes the whole evening.
    assert [song["youtube_id"] for song in results] == [vid(1)]
    answer = guest.post("/api/party-guest/songs", json={"youtube_id": vid(1)})
    assert answer.status_code == 200, answer.text
    [entry, _rest] = answer.json()["upcoming"]
    assert (entry["track"]["title"], entry["loading"], entry["mine"]) == ("Tune 1", True, True)
    songs.work()
    [entry, _rest] = guest.get("/api/party-guest").json()["upcoming"]
    assert entry["loading"] is False
    assert titles(alice) == ["Song 0", "Tune 1", "Song 1"]


def test_a_guest_only_adds_what_the_server_found(songs: Songs, guest: TestClient) -> None:
    answer = guest.post("/api/party-guest/songs", json={"youtube_id": vid(1)})
    assert code(answer) == (404, "track_not_found")


def test_the_host_can_limit_guests_to_the_library(songs: Songs, guest: TestClient, alice: Page) -> None:
    found(songs, (1, 200))
    assert guest.get("/api/party-guest").json()["online"] is True
    assert guest.get("/api/party-guest/search/online?q=tune").status_code == 200
    changed = alice.http.put("/api/party/privacy", json={"public": True, "guests_online": False})
    assert changed.json()["party"]["guests_online"] is False
    assert guest.get("/api/party-guest").json()["online"] is False
    refused = guest.get("/api/party-guest/search/online?q=tune")
    assert code(refused) == (403, "party_library_only")
    refused = guest.post("/api/party-guest/songs", json={"youtube_id": vid(1)})
    assert code(refused) == (403, "party_library_only")


def test_a_guest_hears_of_the_own_song_that_failed(songs: Songs, guest: TestClient) -> None:
    found(songs, (1, 200))
    songs.fake.videos[vid(1)] = DownloadError("geo_blocked", "blocked")
    guest.get("/api/party-guest/search/online?q=tune")
    guest.post("/api/party-guest/songs", json={"youtube_id": vid(1)})
    songs.work()
    view = guest.get("/api/party-guest").json()
    assert (view["failure"]["title"], view["songs_left"]) == ("Tune 1", 5)


def test_downloads_of_guests_have_a_limit(songs: Songs, guest: TestClient) -> None:
    found(songs, (1, 200), (2, 200))
    guest.get("/api/party-guest/search/online?q=tune")
    songs.app.state.party_song_limiter.limit = 1
    assert guest.post("/api/party-guest/songs", json={"youtube_id": vid(1)}).status_code == 200
    refused = guest.post("/api/party-guest/songs", json={"youtube_id": vid(2)})
    assert code(refused) == (429, "rate_limited")
