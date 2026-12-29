"""Spotify as another source of a radio; the fixtures are those of `test_radio.py`."""

from collections.abc import Callable
from typing import cast

import pytest
from fastapi.testclient import TestClient

from homejam.config import Settings
from homejam.models import SpotifyTrackMatch, utcnow
from homejam.radio import MAX_FROM_SPOTIFY
from homejam.radio_rules import RadioEntry
from homejam.spotify_suggestions import SpotifySuggestions
from homejam.ytmusic import YtmTrack, YtMusicError
from tests.helpers import db_session
from tests.test_radio import SEED_ID, Listener, vid


class FakeSuggestions:
    """Finds the first song and suggests what `songs` has; the video of `Hit n` is `vid(n)`."""

    def __init__(self) -> None:
        self.songs = [stranger(number) for number in range(500, 540)]
        self.knows_songs = True
        self.asked: list[str] = []
        self.radios: list[str] = []
        self.searched: list[str] = []

    def find(self, song: RadioEntry) -> str | None:
        self.asked.append(song.title)
        return f"id of {song.title}" if self.knows_songs else None

    def radio(self, spotify_id: str) -> list[RadioEntry]:
        self.radios.append(spotify_id)
        return self.songs

    def videos(self, entries: list[RadioEntry]) -> dict[str, YtmTrack]:
        self.searched += [entry.title for entry in entries]
        return {
            entry.youtube_id: YtmTrack(
                vid(int(entry.title.split()[1])), entry.title, tuple(entry.artists), "Hits", 200, None
            )
            for entry in entries
        }


def stranger(number: int, title: str | None = None, artist: str | None = None) -> RadioEntry:
    return RadioEntry(
        youtube_id=f"spotify:{number}",
        title=title or f"Hit {number}",
        artists=[artist or f"Star {number}"],
        duration_s=200,
    )


@pytest.fixture
def bob(
    admin_client: TestClient, client_factory: Callable[[str], TestClient], settings: Settings
) -> Listener:
    return Listener(admin_client, client_factory("bob"), settings)


@pytest.fixture
def spotify(bob: Listener) -> FakeSuggestions:
    fake = FakeSuggestions()
    bob.hub._spotify = cast(SpotifySuggestions, fake)
    return fake


def titles(bob: Listener) -> list[str]:
    return [entry.title for entry in bob.radio.state.entries]


def test_both_suggest_songs(bob: Listener, spotify: FakeSuggestions) -> None:
    # `Tune 9` is far down at YouTube, but both know it.
    spotify.songs[3] = stranger(9, "Tune 9", "Band 9")
    bob.start()
    bob.hub.tick()
    assert spotify.asked == ["Seed"]
    assert titles(bob)[0] == "Tune 9"
    assert sum(title.startswith("Hit") for title in titles(bob)) == MAX_FROM_SPOTIFY == len(spotify.searched)
    assert len(titles(bob)) == 25
    entry = next(entry for entry in bob.radio.state.entries if entry.title == "Hit 500")
    assert (entry.youtube_id, entry.sources) == (vid(500), ["spotify:id of Seed"])
    assert bob.radio.state.entries[0].sources == [SEED_ID, "spotify:id of Seed"]


def test_a_radio_goes_on_without_spotify(bob: Listener, spotify: FakeSuggestions) -> None:
    spotify.knows_songs = False
    bob.start()
    bob.hub.tick()
    assert titles(bob)[:3] == ["Tune 1", "Tune 2", "Tune 3"]
    assert bob.view["notice"] is None
    assert spotify.searched == []


def test_the_id_of_an_import_needs_no_search(bob: Listener, spotify: FakeSuggestions) -> None:
    with db_session(bob.client) as db:
        db.add(SpotifyTrackMatch(spotify_track_id="imported", youtube_id=SEED_ID, updated_at=utcnow()))
        db.commit()
    bob.start()
    bob.hub.tick()
    assert (spotify.asked, spotify.radios) == ([], ["imported"])


def test_a_song_only_spotify_knows(bob: Listener, spotify: FakeSuggestions) -> None:
    """YouTube Music has nothing for some songs, which is no reason for silence."""
    bob.music.error = YtMusicError("ytmusic_unavailable", "no radio")
    bob.start()
    bob.hub.tick()
    assert titles(bob) == [f"Hit {number}" for number in range(500, 500 + MAX_FROM_SPOTIFY)]
    assert bob.view["notice"] is None


def test_skipping_moves_what_spotify_suggested_back(bob: Listener, spotify: FakeSuggestions) -> None:
    def hits() -> int:
        waiting = [entry.title for entry in bob.radio.state.entries if not entry.queued]
        return sum(title.startswith("Hit") for title in waiting[:6])

    bob.start()
    bob.hub.tick()
    bob.loaded()
    before = hits()
    for _ in range(titles(bob).index("Hit 500") + 2):
        bob.next()
    assert bob.feedback()[vid(500)][0] == "skipped"
    assert hits() < before


def test_the_last_song_heard_is_asked_for_as_well(bob: Listener, spotify: FakeSuggestions) -> None:
    bob.start()
    bob.hub.tick()
    bob.loaded()
    bob.next(automatic=True)
    bob.hear()
    heard = bob.radio.state.entries[0].title
    assert bob.http.post(f"/api/radios/{bob.seed}/extend").status_code == 200
    bob.hub.tick()
    assert spotify.asked[-1] == heard


def test_the_name_of_an_own_file_is_not_sent(bob: Listener, spotify: FakeSuggestions) -> None:
    video = "ownfile0001"
    bob.song(video, "My demo", "Bob", uploaded=True)
    bob.song("imported001", "Known", "Somebody", source_id="wholevideo1")
    bob.start()
    with db_session(bob.client) as db:
        state = bob.radio.state
        assert bob.hub._song_of(db, bob.id, state, video) is None
        known = bob.hub._song_of(db, bob.id, state, "wholevideo1")
        assert known is not None and known.title == "Known"
