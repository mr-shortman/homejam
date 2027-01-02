"""The mixes of the day and the list of the week. No network."""

from collections.abc import Callable
from datetime import datetime, timedelta
from itertools import pairwise
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient

from homejam import heard
from homejam.config import Settings
from homejam.db import begin_write
from homejam.explore import LISTS_RETRY_S, renew
from homejam.explore_lists import groups_of, mix_of, week_of
from homejam.models import ExploreList, ImportJob, PlaylistTrack, Track, utcnow
from homejam.radio_rules import RadioEntry, artist_key
from homejam.ytmusic import YtmTrack, YtMusicError
from tests.helpers import create_track, db_session
from tests.player_helpers import Browser, Player
from tests.test_explore import Explorer, track
from tests.test_ytmusic_api import vid

MONDAY = datetime(2026, 11, 2, 9)


def entry(number: int, artist: str, *, known: bool = False) -> RadioEntry:
    return RadioEntry(youtube_id=vid(number), title=f"Tune {number}", artists=[artist], known=known)


# --- rules ------------------------------------------------------------------------------------------------


def test_songs_with_the_same_neighbors_become_one_mix() -> None:
    rock = [{"a": 1.0, "b": 0.8, "hits": 1.0}, {"b": 1.0, "c": 0.5, "a": 0.3, "hits": 1.0}]
    jazz = [{"x": 1.0, "y": 0.8, "hits": 1.0}, {"y": 1.0, "x": 0.5, "hits": 1.0}]
    assert groups_of([rock[0], jazz[0], rock[1], jazz[1]]) == [[0, 2], [1, 3]]


def test_strangers_stay_apart_and_no_group_has_everything() -> None:
    assert groups_of([]) == []
    assert groups_of([{"a": 1.0}]) == [[0]]
    strangers = [{str(number): 1.0} for number in range(16)]
    assert len(groups_of(strangers)) == 16
    alike = groups_of([{"same": 1.0} for _ in range(16)])
    assert sorted(place for group in alike for place in group) == list(range(16))
    assert max(map(len, alike)) <= 8


def test_a_mix_is_two_thirds_familiar() -> None:
    familiar = [entry(n, f"Old {n % 20}", known=True) for n in range(60)]
    new = [entry(100 + n, f"New {n}") for n in range(60)]
    mix = mix_of(familiar, new, [])
    assert len(mix) == 45
    assert sum(not song.known for song in mix) == 15
    # Everywhere in the list, not at its end.
    assert all(1 <= sum(not song.known for song in mix[start : start + 9]) <= 5 for start in range(0, 45, 9))
    assert all(artist_key(a) != artist_key(b) for a, b in pairwise(mix))


def test_a_mix_for_a_small_library_has_more_new_songs() -> None:
    mix = mix_of([entry(1, "Old", known=True)], [entry(100 + n, f"New {n}") for n in range(60)], [])
    assert len(mix) == 31
    assert mix_of([], [], []) == []


def test_the_week_begins_with_strangers_and_has_one_song_of_each() -> None:
    songs = [entry(n, f"Band {n // 2}") for n in range(100)]
    week = week_of(songs, [], lambda name: int(name.split()[1]) < 10)
    assert len(week) == 30
    assert len({artist_key(song) for song in week}) == 30
    assert {int(song.artists[0].split()[1]) for song in week} == set(range(10, 40))


# --- the page ---------------------------------------------------------------------------------------------


class Lister(Explorer):
    def __init__(self, admin: TestClient, http: TestClient, settings: Settings) -> None:
        super().__init__(admin, http, settings)
        self.at(MONDAY)

    def at(self, moment: datetime) -> None:
        self.hub.now = lambda: moment

    def lists(self) -> list[dict[str, Any]]:
        self.look()
        page = self.look()
        assert page["lists_loading"] is False
        return cast(list[dict[str, Any]], page["lists"])

    def open(self, list_id: int) -> dict[str, Any]:
        response = self.http.get(f"/api/explore/lists/{list_id}")
        assert response.status_code == 200, response.text
        return cast(dict[str, Any], response.json())

    def heard(self, *songs: tuple[str, str, int]) -> None:
        with db_session(self.admin) as db:
            begin_write(db)
            month = heard.month_of(MONDAY)
            heard.remember(db, self.id, [heard.Heard(t, a, {month: count}) for a, t, count in songs])
            db.commit()


@pytest.fixture
def bob(admin_client: TestClient, client_factory: Callable[[str], TestClient], settings: Settings) -> Lister:
    return Lister(admin_client, client_factory("bob"), settings)


def two_tastes(bob: Lister) -> None:
    """Rock and jazz, about which YouTube Music names other artists."""
    for number in range(1, 5):
        bob.song(number, f"Rock {number}")
        bob.song(10 + number, f"Jazz {number}")
        bob.music.others[f"mine{number:07d}"] = [track(200 + n, f"Rock {n}") for n in range(1, 60)]
        bob.music.others[f"mine{10 + number:07d}"] = [track(400 + n, f"Jazz {n}") for n in range(1, 60)]


def test_mixes_of_what_belongs_together_and_a_week(bob: Lister) -> None:
    two_tastes(bob)
    first, second, week = bob.lists()
    assert [(item["kind"], item["number"], item["day"]) for item in (first, second, week)] == [
        ("day", 1, "2026-11-02"),
        ("day", 2, "2026-11-02"),
        ("week", 0, "2026-11-02"),
    ]
    kinds = [{name.split()[0] for name in item["artists"]} for item in (first, second)]
    assert sorted(map(sorted, kinds)) == [["Jazz"], ["Rock"]]
    assert len(first["covers"]) == 4
    songs = [bob.open(item["id"])["songs"] for item in (first, second, week)]
    assert [len(part) for part in songs] == [item["song_count"] for item in (first, second, week)]
    for part, kind in zip(songs, kinds, strict=False):
        assert {song["artists"][0].split()[0] for song in part} == kind
        # The songs of the user are among them, ready to play.
        assert sum(song["track"] is not None for song in part) == 4
    # The week has only new ones, and nothing is in two lists or on the page of the day.
    assert all(song["track"] is None for song in songs[2])
    titles = [song["title"] for part in songs for song in part] + bob.titles()
    repeated = {title for title in titles if titles.count(title) > 1}
    assert not repeated & {song["title"] for song in songs[2]}


def test_there_are_no_more_than_four_mixes(bob: Lister) -> None:
    for number in range(1, 8):
        bob.song(number, f"Genre {number}")
        songs = [track(1000 * number + n, f"Genre {number} Band {n}") for n in range(1, 60)]
        bob.music.others[f"mine{number:07d}"] = songs
    assert [item["number"] for item in bob.lists() if item["kind"] == "day"] == [1, 2, 3, 4]


def test_the_week_stays_and_the_mixes_change(bob: Lister) -> None:
    two_tastes(bob)
    before = bob.lists()
    bob.at(MONDAY + timedelta(days=1))
    after = bob.lists()
    assert after[-1] == before[-1]
    assert not {item["id"] for item in after[:-1]} & {item["id"] for item in before[:-1]}
    # Who still looks at one of yesterday does not lose it.
    assert bob.open(before[0]["id"])["day"] == "2026-11-02"
    bob.at(MONDAY + timedelta(days=7))
    weeks = [item["day"] for item in bob.lists() if item["kind"] == "week"]
    assert weeks == ["2026-11-09", "2026-11-02"]
    assert bob.http.get(f"/api/explore/lists/{before[0]['id']}").status_code == 404
    bob.at(MONDAY + timedelta(days=14))
    assert [item["day"] for item in bob.lists() if item["kind"] == "week"] == ["2026-11-16", "2026-11-09"]


def test_the_lists_do_not_ask_again_for_what_the_page_knows(bob: Lister) -> None:
    two_tastes(bob)
    bob.lists()
    assert sorted(bob.music.radios) == sorted(set(bob.music.radios))
    asked = len(bob.music.radios)
    bob.look()
    assert len(bob.music.radios) == asked


def test_the_page_does_not_need_its_lists(bob: Lister) -> None:
    two_tastes(bob)
    radio = bob.music.radio

    def broken(video_id: str) -> Any:
        if len(bob.music.radios) >= 6:
            raise YtMusicError("ytmusic_rate_limited", "blocked")
        return radio(video_id)

    bob.music.radio = broken  # type: ignore[method-assign]
    bob.look()
    page = bob.look()
    assert (len(page["songs"]) > 0, page["problem"], page["lists"]) == (True, None, [])
    assert page["lists_loading"] is False
    bob.music.radio = radio  # type: ignore[method-assign]
    bob.clock.now += LISTS_RETRY_S + 1
    assert bob.look()["lists_loading"] is True
    assert len(bob.look()["lists"]) == 3


def test_nobody_sees_the_lists_of_others(bob: Lister, client_factory: Callable[[str], TestClient]) -> None:
    two_tastes(bob)
    item = bob.lists()[0]
    carol = client_factory("carol")
    for response in (
        carol.get(f"/api/explore/lists/{item['id']}"),
        carol.post(f"/api/explore/lists/{item['id']}/playlist", json={"name": "Mine"}),
    ):
        assert (response.status_code, response.json()["error"]["code"]) == (404, "explore_list_not_found")


def test_a_deleted_song_leaves_the_list(bob: Lister) -> None:
    two_tastes(bob)
    item = bob.lists()[0]
    song = next(song for song in bob.open(item["id"])["songs"] if song["track"] is not None)
    with db_session(bob.admin) as db:
        db.delete(db.get(Track, song["track"]["id"]))
        db.commit()
    assert song["title"] not in [one["title"] for one in bob.open(item["id"])["songs"]]


def test_a_private_song_of_somebody_else_is_in_no_list(bob: Lister) -> None:
    two_tastes(bob)
    admin = Player(bob.admin).user_id("admin")
    bob.song(5, "Rock 5", heard=False, title="Secret", private_to=admin)
    titles = [song["title"] for item in bob.lists() for song in bob.open(item["id"])["songs"]]
    assert "Secret" not in titles


def test_a_list_becomes_a_playlist(bob: Lister) -> None:
    two_tastes(bob)
    item = bob.lists()[0]
    songs = bob.open(item["id"])["songs"]
    response = bob.http.post(f"/api/explore/lists/{item['id']}/playlist", json={"name": "Keep this"})
    assert response.status_code == 201, response.text
    playlist = response.json()
    assert (playlist["name"], playlist["visibility"]) == ("Keep this", "private")
    with db_session(bob.admin) as db:
        rows = db.query(PlaylistTrack).filter_by(playlist_id=playlist["id"]).order_by(PlaylistTrack.position)
        tracks = [db.get_one(Track, row.track_id) for row in rows]
        assert [one.title for one in tracks] == [song["title"] for song in songs]
        # Only what was not there is loaded.
        assert {one.status for one in tracks} == {"ready", "pending"}
        job = db.query(ImportJob).one()
        assert (job.title, job.playlist_id) == ("Keep this", playlist["id"])
    # The same list still plays, now from the library where it can.
    assert [song["title"] for song in bob.open(item["id"])["songs"]] == [song["title"] for song in songs]


# --- songs from other apps --------------------------------------------------------------------------------


def test_what_was_heard_elsewhere_is_enough(bob: Lister) -> None:
    bob.heard(("Far Away", "Old Love", 40))
    bob.music.catalog["Old Love"] = YtmTrack("faraway0001", "Old Love", ("Far Away",), None, 200, None)
    assert bob.look()["loading"] is True
    assert len(bob.look()["songs"]) == 30
    assert set(bob.music.radios) == {"faraway0001"}
    searches = len(bob.music.searches)
    # It is found once and for all.
    with db_session(bob.admin) as db:
        assert [song.youtube_id for song in heard.heard_songs(db, bob.id)] == ["faraway0001"]
    bob.at(MONDAY + timedelta(days=1))
    bob.look()
    assert len(bob.music.searches) == searches


def test_what_was_heard_elsewhere_is_not_new_but_may_be_in_a_mix(bob: Lister) -> None:
    two_tastes(bob)
    bob.heard(("Rock 30", "Tune 230 - Remastered 2011", 50), ("Star 1", "Hit", 50))
    lists = bob.lists()
    page = bob.look()
    assert "Tune 230" not in [song["title"] for song in page["songs"]]
    assert "Star 1" not in [artist["name"] for artist in page["artists"]]
    week = bob.open(lists[-1]["id"])["songs"]
    assert "Tune 230" not in [song["title"] for song in week]
    mixes = [song["title"] for item in lists[:-1] for song in bob.open(item["id"])["songs"]]
    assert "Tune 230" in mixes


def test_the_own_taste_can_be_forgotten(bob: Lister, client_factory: Callable[[str], TestClient]) -> None:
    two_tastes(bob)
    bob.heard(("Far Away", "Old Love", 40), ("Far Away", "New Love", 2))
    before = bob.lists()
    assert bob.http.get("/api/explore/heard").json() == {"songs": 2, "plays": 42}
    carol = client_factory("carol")
    assert carol.get("/api/explore/heard").json() == {"songs": 0, "plays": 0}
    assert carol.delete("/api/explore/heard").status_code == 204
    assert bob.http.get("/api/explore/heard").json()["songs"] == 2
    with db_session(bob.admin) as db:
        # `renew` goes by the real date.
        for row in db.query(ExploreList):
            row.day = utcnow().date()
        db.commit()
    assert bob.http.delete("/api/explore/heard").status_code == 204
    assert bob.http.get("/api/explore/heard").json() == {"songs": 0, "plays": 0}
    # What was made from it goes as well, and the page is made again.
    assert bob.http.get(f"/api/explore/lists/{before[0]['id']}").status_code == 404
    assert bob.look()["loading"] is True


@pytest.mark.parametrize("during_lists", [False, True])
def test_a_history_that_arrives_while_the_page_is_made(bob: Lister, during_lists: bool) -> None:
    two_tastes(bob)
    bob.at(utcnow())
    if not during_lists:
        # The page of another day.
        bob.look()
        bob.at(utcnow() + timedelta(days=1))
    radio = bob.music.radio
    calls = 0

    def slow(video_id: str) -> Any:
        nonlocal calls
        calls += 1
        if calls == (7 if during_lists else 1):
            with db_session(bob.admin) as db:
                renew(db, bob.id)
                db.commit()
        return radio(video_id)

    bob.music.radio = slow  # type: ignore[method-assign]
    bob.look()
    page = bob.look()
    # What was made from the old taste is not kept.
    assert (page["loading"], page["lists"]) == (True, [])
    assert bob.lists() != []


def test_the_larger_number_of_a_month_counts(bob: Lister) -> None:
    def remember(*songs: heard.Heard) -> int:
        with db_session(bob.admin) as db:
            begin_write(db)
            added = heard.remember(db, bob.id, songs)
            db.commit()
            return added

    assert remember(heard.Heard("Song", "Band", {"2024-05": 3, "2024-06": 1})) == 1
    # Another file that overlaps, and the same song under another name.
    assert remember(heard.Heard("Song - Remastered 2011", "BAND", {"2024-05": 2, "2024-07": 4}, "Album")) == 0
    with db_session(bob.admin) as db:
        (song,) = heard.heard_songs(db, bob.id)
    assert song == heard.Heard("Song", "Band", {"2024-05": 3, "2024-06": 1, "2024-07": 4}, "Album")
    assert heard.checked_months({"2024-05": 2, "2024-13": 1, "x": 1, "2024-06": -1, "2024-07": True}) == {
        "2024-05": 2
    }


# --- playing ----------------------------------------------------------------------------------------------


def test_library_songs_follow_without_being_loaded(bob: Lister) -> None:
    ids = [bob.song(number, f"Rock {number}") for number in range(1, 4)]
    with db_session(bob.admin) as db:
        other = create_track(db, bob.settings, "secret00001", "Secret", "Band", "Album", with_file=False)
        other.private_to = Player(bob.admin).user_id("admin")
        db.commit()
        secret = other.id
    follow = cast(Any, bob.admin.app).state.follow
    songs = [
        {"track_id": id_, "youtube_id": None, "title": "T", "artists": ["A"]}
        for id_ in (secret, ids[1], ids[2])
    ]
    response = bob.http.post("/api/instant/then", json={"track_id": ids[0], "then": songs})
    assert response.status_code == 204, response.text
    phone = Browser(Player(bob.admin), bob.http, "bob", "phone")
    phone.play([ids[0]])
    assert phone.patch(context={"type": "explore", "id": ids[0]}).status_code == 200
    follow.tick()
    # Without the song that bob cannot see.
    assert bob.http.get("/api/player/queue").json()["queue"] == ids
    for body in (
        {"track_id": secret, "then": []},
        {"track_id": ids[0], "then": [{"title": "T", "artists": ["A"]}]},
    ):
        assert bob.http.post("/api/instant/then", json=body).status_code in (404, 422)
