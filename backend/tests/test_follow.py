"""The songs after one that was tapped in a list, two of them loaded in advance. Based on `test_radio.py`."""

import random
from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from homejam.api import instant
from homejam.config import Settings
from homejam.follow import MAX_FAILURES, MAX_LISTS, MAX_STEPS, RETRY_S, FollowHub
from homejam.models import Track, User
from homejam.radio_rules import RadioEntry
from tests.helpers import db_session
from tests.test_radio import Listener
from tests.test_ytmusic_api import vid


def entry(number: int) -> dict[str, Any]:
    return {
        "youtube_id": vid(number),
        "title": f"Tune {number}",
        "artists": [f"Band {number}"],
        "album": "Record",
        "duration_s": 200,
    }


class Explorer(Listener):
    @property
    def follow(self) -> FollowHub:
        hub: FollowHub = self.app.state.follow
        return hub

    def tap(self, number: int, *then: int) -> int:
        """What the app does: ask for the song, wait for it and play it."""
        song = entry(number)
        url = f"https://music.youtube.com/watch?v={song.pop('youtube_id')}"
        body = {**song, "url": url, "then": [entry(other) for other in then]}
        assert self.http.post("/api/instant", json=body).status_code == 200
        self.load()
        track = self.http.post("/api/instant", json={**body, "again": True}).json()
        assert track["status"] == "ready"
        self.page.play([track["id"]])
        assert self.page.patch(context={"type": "explore", "id": track["id"]}).status_code == 200
        self.follow.tick()
        track_id: int = track["id"]
        return track_id

    def load(self, status: str = "ready", error_code: str | None = None) -> None:
        """The worker is done with everything that was loading."""
        with db_session(self.client) as db:
            for track in db.scalars(select(Track).where(Track.status == "pending")):
                track.status, track.error_code, track.duration_s = status, error_code, 200
            db.commit()
        self.follow.tick()

    def waiting(self) -> list[str]:
        with db_session(self.client) as db:
            return list(db.scalars(select(Track.title).where(Track.status == "pending").order_by(Track.id)))


@pytest.fixture
def bob(
    admin_client: TestClient,
    client_factory: Callable[[str], TestClient],
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> Explorer:
    monkeypatch.setattr(instant, "HOLD_S", 0.0)
    explorer = Explorer(admin_client, client_factory("bob"), settings)
    explorer.follow.clock = explorer.player.clock
    return explorer


def test_the_list_goes_on_two_songs_ahead(bob: Explorer) -> None:
    bob.tap(1, 2, 3, 4, 5)
    assert (bob.queue(), bob.waiting()) == (["Tune 1"], ["Tune 2"])
    bob.load()
    assert (bob.queue(), bob.waiting()) == (["Tune 1", "Tune 2"], ["Tune 3"])
    bob.load()
    # Whoever listens to the first song pays for two more, not for the whole list.
    assert (bob.queue(), bob.waiting()) == (["Tune 1", "Tune 2", "Tune 3"], [])
    bob.next()
    bob.follow.tick()
    assert bob.waiting() == ["Tune 4"]


def test_the_songs_are_borrowed(bob: Explorer) -> None:
    bob.tap(1, 2)
    bob.load()
    assert [track.title for track in bob.temporary()] == ["Tune 1", "Tune 2"]
    # Only the seed of the fixture is in the library.
    assert [track["title"] for track in bob.http.get("/api/tracks").json()["items"]] == ["Seed"]


def test_a_song_of_the_library_follows_at_once(bob: Explorer) -> None:
    bob.song(vid(2), "Mine", "Band")
    bob.tap(1, 2, 3)
    assert (bob.queue(), bob.waiting()) == (["Tune 1", "Mine"], ["Tune 3"])


def test_nothing_is_loaded_for_somebody_who_paused_or_left(bob: Explorer) -> None:
    bob.tap(1, 2, 3, 4, 5, 6)
    bob.load()
    bob.load()
    assert bob.page.patch(is_playing=False).status_code == 200
    bob.next()
    assert bob.page.patch(is_playing=False).status_code == 200
    bob.follow.tick()
    assert bob.waiting() == []

    bob.page.play([bob.seed])
    assert bob.page.patch(context={"type": "tracks", "id": None}).status_code == 200
    bob.follow.tick()
    assert (bob.queue(), bob.waiting()) == (["Seed"], [])


def test_a_song_that_cannot_be_loaded_is_left_out(bob: Explorer) -> None:
    bob.tap(1, 2, 3, 4)
    bob.load("failed", "video_unavailable")
    assert bob.waiting() == ["Tune 3"]
    bob.load()
    assert (bob.queue(), bob.waiting()) == (["Tune 1", "Tune 3"], ["Tune 4"])
    # Nothing is left of the other one.
    assert "Tune 2" not in [track.title for track in bob.temporary()]


def test_it_gives_up_when_nothing_can_be_loaded(bob: Explorer) -> None:
    bob.tap(1, *range(2, 20))
    for _ in range(MAX_FAILURES):
        assert len(bob.waiting()) == 1
        bob.load("failed", "video_unavailable")
    assert bob.waiting() == []


def test_the_music_goes_on_when_it_waited(bob: Explorer) -> None:
    bob.tap(1, 2)
    hurried: list[int] = []
    bob.app.state.worker.hurry = hurried.append
    bob.follow.tick()
    assert hurried == []
    bob.page.report(200_000)
    assert bob.page.patch(is_playing=False, position_ms=0, automatic=True).status_code == 200
    bob.follow.tick()
    # Now somebody waits for it.
    assert len(hurried) == 1
    bob.load()
    session = bob.page.session()
    assert (session["index"], session["is_playing"]) == (1, True)


def test_a_block_is_waited_for(bob: Explorer, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(bob.app.state.worker.brake, "code", lambda: "ytmusic_rate_limited")
    with db_session(bob.client) as db:
        user = db.get(User, bob.id)
        assert user is not None
    first = bob.song(vid(1), "Mine", "Band")
    assert bob.tap(1, 2) == first
    assert bob.waiting() == []
    monkeypatch.setattr(bob.app.state.worker.brake, "code", lambda: None)
    bob.follow.tick()
    assert bob.waiting() == []
    bob.player.advance(RETRY_S + 1, tick=False)
    bob.follow.tick()
    assert bob.waiting() == ["Tune 2"]


def test_the_shuffled_list_follows_in_another_order(bob: Explorer) -> None:
    bob.follow.random = random.Random(4)
    bob.tap(1)
    assert bob.page.patch(shuffle=True).status_code == 200
    bob.follow.remember(bob.id, bob.page.session()["track_id"], [])
    bob.tap(1, *range(2, 40))
    assert bob.waiting() != ["Tune 2"]


def test_only_the_last_lists_are_remembered(bob: Explorer) -> None:
    for number in range(1, MAX_LISTS + 3):
        bob.follow.remember(bob.id, number, [])
    assert list(bob.follow.lists[bob.id]) == list(range(3, MAX_LISTS + 3))
    bob.follow.user_deleted(bob.id)
    assert bob.follow.lists == {}


def test_a_song_the_user_queued_does_not_come_twice(bob: Explorer) -> None:
    queued = bob.song(vid(3), "Queued", "Band")
    bob.tap(1, 2, 3, 4)
    session = bob.player.hub.sessions[bob.id]
    session.queue, session.queued = [*session.queue, queued], [1]
    bob.load()
    assert bob.queue() == ["Tune 1", "Queued", "Tune 2"]
    bob.next()
    bob.follow.tick()
    assert (bob.queue(), bob.waiting()) == (["Tune 1", "Queued", "Tune 2"], ["Tune 4"])


def test_wrong_ids_are_refused(bob: Explorer) -> None:
    song = entry(1)
    url = f"https://music.youtube.com/watch?v={song.pop('youtube_id')}"
    body = {**song, "url": url, "then": [{**entry(2), "youtube_id": "../etc"}]}
    assert bob.http.post("/api/instant", json=body).status_code == 422


def test_a_song_alone_ends_an_earlier_list(bob: Explorer) -> None:
    bob.tap(1, 2, 3, 4, 5)
    bob.load()
    bob.load()
    bob.tap(1)
    assert (bob.queue(), bob.waiting()) == (["Tune 1"], [])


def test_a_cleared_queue_stays_empty(bob: Explorer) -> None:
    bob.tap(1, 2, 3, 4, 5, 6)
    bob.load()
    bob.load()
    first, second, third = bob.player.hub.sessions[bob.id].queue
    # One of them is taken out: the list goes on.
    bob.follow.tick()
    session = bob.player.hub.sessions[bob.id]
    session.queue = [first, third]
    bob.follow.tick()
    assert bob.waiting() == ["Tune 4"]
    # All that is left is taken out, while another one loads.
    session.queue = [first]
    bob.follow.tick()
    bob.load()
    assert (bob.queue(), bob.waiting()) == (["Tune 1"], [])
    assert second not in session.queue


def test_the_songs_of_others_never_come(bob: Explorer) -> None:
    bob.tap(1, 2, 3)
    with db_session(bob.client) as db:
        track = db.scalars(select(Track).where(Track.status == "pending")).one()
        # Deleted meanwhile, and somebody else imported the same song under the same id.
        track.private_to, track.temporary_until, track.status = bob.player.user_id("admin"), None, "ready"
        stranger = track.id
        db.commit()
    bob.follow.tick()
    assert stranger not in bob.player.hub.sessions[bob.id].queue
    assert bob.waiting() == ["Tune 3"]


def test_a_long_list_keeps_its_beginning(bob: Explorer) -> None:
    ids = [bob.song(vid(number), f"Mine {number}", "Band") for number in range(1, 70)]
    bob.tap(1, *range(2, 70))
    for _ in ids[1:]:
        bob.next(automatic=True)
        bob.follow.tick()
    # For "repeat all": a radio would drop what played long ago.
    assert bob.player.hub.sessions[bob.id].queue == ids


def test_only_some_songs_are_looked_at_in_one_go(bob: Explorer, monkeypatch: pytest.MonkeyPatch) -> None:
    mine = bob.song(vid(2), "Mine", "Band")
    looked: list[int] = []
    lend = bob.hub.lend

    def counted(*args: Any, **values: Any) -> Track:
        looked.append(1)
        return lend(*args, **values)

    monkeypatch.setattr(bob.hub, "lend", counted)
    first = bob.tap(1)
    session = bob.player.hub.sessions[bob.id]
    looked.clear()
    session.queue = [first, mine]
    bob.follow.remember(bob.id, first, [RadioEntry(**entry(2)) for _ in range(100)])
    bob.follow.tick()
    assert len(looked) == MAX_STEPS
