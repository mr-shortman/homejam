"""Suggestions of Spotify: the requests, what counts as the same song, and that trouble stays unnoticed."""

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any, cast

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from homejam.config import Settings
from homejam.radio_rules import RadioEntry, is_same_recording
from homejam.spotify import SpotifyCatalog, SpotifyError, SpotifyTrack, WebPlayerSpotifyClient
from homejam.spotify_suggestions import PAUSE_S, SpotifySuggestions
from homejam.ytmusic import YtmArtistRef, YtmSimilarArtists, YtmTrack, YtMusicClient, YtMusicError
from tests.spotify_fakes import fake_spotify_track

SONG_ID = "5CqkgDH8QZjSqqI3HmYxDD"
RADIO_ID = "37i9dQZF1E8UJ1xRHXd2z2"
ARTIST_ID = "0gxyHStUsqpMadRV0Di1Qt"
CHANNEL = "UC" + "a" * 22


def song(title: str, *artists: str, duration_s: int | None = 200) -> RadioEntry:
    return RadioEntry(youtube_id="", title=title, artists=list(artists or ("Band",)), duration_s=duration_s)


@pytest.mark.parametrize(
    ("a", "b", "same"),
    [
        (song("Take on Me (2015 Remaster)"), song("Take On Me"), True),
        (song('Maniac (From "Flashdance")'), song("Maniac"), True),
        (song("Top 10 (feat. Guest)"), song("Top 10"), True),
        (song("Tune", "Band", "Guest"), song("Tune", "guest"), True),
        (song("Tune", duration_s=200), song("Tune", duration_s=215), True),
        (song("Tune", duration_s=200), song("Tune", duration_s=260), False),
        # A remix, a live recording and a cover are something else, also when they are as long.
        (song("Experience (Techno Remix)"), song("Experience"), False),
        (song("Tune (Live)"), song("Tune"), False),
        (song("Tune", "Band"), song("Tune", "Another Band"), False),
        # Without a length only the whole title is sure.
        (song("Tune (Radio Edit)", duration_s=None), song("Tune"), False),
        (song("Tune", duration_s=None), song("Tune"), True),
    ],
)
def test_the_same_recording(a: RadioEntry, b: RadioEntry, same: bool) -> None:
    assert is_same_recording(a, b) is same
    assert is_same_recording(b, a) is same


# --- the requests of the client --------------------


class Web:
    """An `HttpFetch` with a token and one answer for each kind of request."""

    def __init__(self, **answers: tuple[int, Any]) -> None:
        self.answers = answers
        self.asked: list[str] = []

    def __call__(
        self, method: str, url: str, headers: dict[str, str], body: bytes | None
    ) -> tuple[int, bytes]:
        if "/embed/" in url:
            session = {"accessToken": "tok", "accessTokenExpirationTimestampMs": 4_000_000_000_000}
            data = {"props": {"pageProps": {"state": {"settings": {"session": session}}}}}
            page = f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(data)}</script>'
            return 200, page.encode()
        assert headers["Authorization"] == "Bearer tok"
        kind = json.loads(body)["operationName"] if body is not None else "radio"
        self.asked.append(kind)
        status, answer = self.answers[kind]
        return status, answer if isinstance(answer, bytes) else json.dumps(answer).encode()


def web_client(tmp_path: Path, web: Web) -> WebPlayerSpotifyClient:
    return WebPlayerSpotifyClient(Settings(data_dir=tmp_path, _env_file=None), fetch=web)


def web_track(title: str, artist: str, artist_id: str = ARTIST_ID) -> dict[str, Any]:
    return {
        "__typename": "Track",
        "uri": f"spotify:track:{SONG_ID}",
        "id": SONG_ID,
        "name": title,
        "duration": {"totalMilliseconds": 123_000},
        "artists": {"items": [{"uri": f"spotify:artist:{artist_id}", "profile": {"name": artist}}]},
    }


def found(*tracks: dict[str, Any]) -> dict[str, Any]:
    return {"data": {"searchV2": {"tracksV2": {"items": [{"item": {"data": track}} for track in tracks]}}}}


def test_the_client_reads_a_radio(tmp_path: Path) -> None:
    entry = {"itemV2": {"__typename": "TrackResponseWrapper", "data": web_track("Airwaves", "Pashanim")}}
    playlist = {"__typename": "Playlist", "name": "Airwaves Radio", "content": {"items": [entry]}}
    web = Web(
        searchTracks=(200, found(web_track("Airwaves", "Pashanim"))),
        radio=(200, {"total": 1, "mediaItems": [{"uri": f"spotify:playlist:{RADIO_ID}"}]}),
        fetchPlaylist=(200, {"data": {"playlistV2": playlist}}),
    )
    client = web_client(tmp_path, web)

    (track,) = client.search_tracks("Pashanim - Airwaves")
    assert (track.spotify_id, track.title, track.artists, track.duration_ms) == (
        SONG_ID,
        "Airwaves",
        ("Pashanim",),
        123_000,
    )
    assert [track.title for track in client.song_radio(SONG_ID)] == ["Airwaves"]
    assert web.asked == ["searchTracks", "radio", "fetchPlaylist"]


def test_the_client_finds_similar_artists_of_the_right_name(tmp_path: Path) -> None:
    related = {"items": [{"profile": {"name": "Selim61"}}, {"profile": None}, {"profile": {"name": "reezy"}}]}
    web = Web(
        searchTracks=(
            200,
            found(web_track("Airwaves", "Pashanim Fanclub", "x" * 22), web_track("A", "PASHANIM")),
        ),
        queryArtistOverview=(200, {"data": {"artistUnion": {"relatedContent": {"relatedArtists": related}}}}),
    )
    assert web_client(tmp_path, web).similar_artists("Pashanim") == ("Selim61", "reezy")
    assert web_client(tmp_path, web).similar_artists("Nobody") == ()


@pytest.mark.parametrize(
    "answer",
    [
        (412, {}),
        (500, b"oops"),
        (200, b"<html>"),
        (200, {}),
        (200, []),
        (200, {"data": None, "mediaItems": 1}),
    ],
)
def test_whatever_spotify_answers_is_one_kind_of_error(tmp_path: Path, answer: tuple[int, Any]) -> None:
    client = web_client(tmp_path, Web(searchTracks=answer, radio=answer))
    for ask in (client.search_tracks, client.song_radio, client.similar_artists):
        with pytest.raises(SpotifyError) as caught:
            ask(SONG_ID)
        assert caught.value.code == "spotify_unavailable"


def test_a_song_without_a_radio(tmp_path: Path) -> None:
    assert web_client(tmp_path, Web(radio=(404, {}))).song_radio(SONG_ID) == ()
    assert web_client(tmp_path, Web(radio=(200, {"mediaItems": []}))).song_radio(SONG_ID) == ()


# --- the suggestions --------------------


class FakeCatalog:
    def __init__(self) -> None:
        self.tracks: tuple[SpotifyTrack, ...] = ()
        self.similar: tuple[str, ...] = ()
        self.error: SpotifyError | None = None
        self.asked: list[str] = []

    def _answer[T](self, name: str, answer: T) -> T:
        self.asked.append(name)
        if self.error is not None:
            raise self.error
        return answer

    def search_tracks(self, query: str) -> tuple[SpotifyTrack, ...]:
        return self._answer(query, self.tracks)

    def song_radio(self, track_id: str) -> tuple[SpotifyTrack, ...]:
        return self._answer(track_id, self.tracks)

    def similar_artists(self, name: str) -> tuple[str, ...]:
        return self._answer(name, self.similar)


class FakeMusic:
    def __init__(self, songs: Sequence[YtmTrack] = ()) -> None:
        self.songs = tuple(songs)
        self.error: YtMusicError | None = None
        self.asked: list[str] = []

    def search_songs(self, query: str) -> tuple[YtmTrack, ...]:
        self.asked.append(query)
        if self.error is not None:
            raise self.error
        return self.songs

    def search_artists(self, query: str) -> tuple[YtmArtistRef, ...]:
        self.asked.append(query)
        if self.error is not None:
            raise self.error
        return (YtmArtistRef(f"UC{query.lower():a<22}", query, None),)


class Suggested:
    def __init__(self, *, query_hash: str = "hash") -> None:
        self.spotify = FakeCatalog()
        self.music = FakeMusic()
        self.now = 0.0
        self.all = SpotifySuggestions(
            Settings(spotify_search_query_hash=query_hash, _env_file=None),
            lambda: cast(SpotifyCatalog, self.spotify),
            lambda: cast(YtMusicClient, self.music),
            clock=lambda: self.now,
        )


def test_only_the_same_recording_is_found() -> None:
    it = Suggested()
    it.spotify.tracks = (
        fake_spotify_track("Experience", ["Ludovico"], spotify_id="piano"),
        fake_spotify_track("Experience - Techno Remix", ["Ludovico"], spotify_id="remix"),
    )
    assert it.all.find(song("Experience (Techno Remix)", "Ludovico")) == "remix"
    assert it.all.find(song("Experience (Sad Edit)", "Somebody")) is None
    # Known now, also that there is none.
    it.all.find(song("Experience (Sad Edit)", "Somebody"))
    assert len(it.spotify.asked) == 2


def test_videos_are_searched_once_and_only_when_they_match() -> None:
    it = Suggested()
    it.spotify.tracks = (
        fake_spotify_track("Undone - The Sweater Song - 2024 Remaster", ["Weezer"], spotify_id="1"),
        fake_spotify_track("Missing", ["Weezer"], spotify_id="2"),
    )
    entries = it.all.radio(SONG_ID)
    assert [entry.title for entry in entries] == ["Undone (The Sweater Song) (2024 Remaster)", "Missing"]
    undone = YtmTrack("video000001", "Undone (The Sweater Song)", ("Weezer",), "Weezer", 201, None)
    it.music.songs = (undone,)
    assert it.all.videos(entries) == {"spotify:1": undone}
    assert it.all.videos(entries) == {"spotify:1": undone}
    assert len(it.music.asked) == 2


def test_an_error_of_youtube_is_no_missing_song() -> None:
    it = Suggested()
    it.spotify.tracks = (fake_spotify_track("Tune", ["Band"], spotify_id="1"),)
    entries = it.all.radio(SONG_ID)
    it.music.error = YtMusicError("ytmusic_rate_limited", "paused")
    assert it.all.videos(entries) == {}
    it.music.error = None
    it.music.songs = (YtmTrack("video000001", "Tune", ("Band",), None, 200, None),)
    assert list(it.all.videos(entries)) == ["spotify:1"]


def test_trouble_with_spotify_is_a_longer_and_longer_pause() -> None:
    it = Suggested()
    it.spotify.error = SpotifyError("spotify_unavailable", "gone")
    assert it.all.radio(SONG_ID) == []
    assert it.all.find(song("Tune")) is None
    assert len(it.spotify.asked) == 1
    it.now = PAUSE_S
    assert it.all.radio(SONG_ID) == []
    it.now = 2 * PAUSE_S
    assert it.all.radio(SONG_ID) == []
    assert len(it.spotify.asked) == 2
    it.now = 3 * PAUSE_S
    it.spotify.error = None
    it.spotify.tracks = (fake_spotify_track("Tune", spotify_id="1"),)
    assert len(it.all.radio(SONG_ID)) == 1


def test_without_a_hash_nothing_is_asked() -> None:
    it = Suggested(query_hash="")
    assert (it.all.find(song("Tune")), it.all.radio(SONG_ID)) == (None, [])
    ours = (YtmArtistRef(CHANNEL, "Justice", None),)
    assert it.all.artists(YtmSimilarArtists("Daft Punk", ours)) == list(ours)
    assert it.spotify.asked == []


def test_similar_artists_of_both() -> None:
    it = Suggested()
    ours = tuple(YtmArtistRef(f"UC{name:b<22}", name, None) for name in ("Justice", "Air", "Moby"))
    it.spotify.similar = ("Cassius", "Air")
    names = [artist.name for artist in it.all.artists(YtmSimilarArtists("Daft Punk", ours))]
    assert names == ["Air", "Justice", "Cassius", "Moby"]
    assert it.music.asked == ["Cassius"]


def test_another_artist_with_the_same_name_is_not_similar() -> None:
    it = Suggested()
    ours = (YtmArtistRef(CHANNEL, "Justice", None),)
    it.spotify.similar = ("Somebody", "Else")
    assert it.all.artists(YtmSimilarArtists("Daft Punk", ours)) == list(ours)
    assert it.music.asked == []


# --- the endpoint --------------------


@pytest.mark.parametrize("works", [True, False])
def test_the_page_of_an_artist_has_similar_ones_without_spotify_too(
    admin_client: TestClient, works: bool
) -> None:
    it = Suggested()
    it.spotify.similar = ("Justice", "Cassius")
    if not works:
        it.spotify.error = SpotifyError("spotify_unavailable", "gone")

    class Music(FakeMusic):
        def similar_artists(self, channel_id: str) -> YtmSimilarArtists:
            if self.error is not None:
                raise self.error
            return YtmSimilarArtists("Daft Punk", (YtmArtistRef("UC" + "j" * 22, "Justice", None),))

    it.music = Music()
    app = cast(FastAPI, admin_client.app)
    app.state.spotify_suggestions, app.state.ytmusic = it.all, it.music
    response = admin_client.get(f"/api/ytmusic/artists/{CHANNEL}/similar")
    assert response.status_code == 200
    assert [artist["name"] for artist in response.json()] == ["Justice", "Cassius"][: 2 if works else 1]
    it.music.error = YtMusicError("ytmusic_unavailable", "gone")
    assert admin_client.get(f"/api/ytmusic/artists/{CHANNEL}/similar").status_code == 502
    assert TestClient(app).get(f"/api/ytmusic/artists/{CHANNEL}/similar").status_code == 401
