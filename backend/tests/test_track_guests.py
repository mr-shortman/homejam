"""Songs with several artists: every one of them has the song, and only the source says who they are."""

import asyncio
from pathlib import Path
from typing import Any, cast

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from homejam import catalog, paths
from homejam.models import Artist, Track, TrackGuest, utcnow
from homejam.uploads import read_metadata
from homejam.ytmusic import YtmRadioPage, YtmRadioSong, YtmTrack, YtMusicError
from tests.fakes import FakeDownloader, fake_video
from tests.helpers import create_track, create_user, db_session
from tests.test_spotify_confirm import admin_id, make_import
from tests.test_uploads import make_file, run_worker, start_import, upload

VIDEO = "aa000000001"


def app_of(client: TestClient) -> FastAPI:
    return cast(FastAPI, client.app)


def add(client: TestClient, youtube_id: str, title: str, artist: str, *guests: str, **fields: Any) -> int:
    needs_guests = fields.pop("needs_guests", False)
    uploaded = fields.pop("uploaded", False)
    with db_session(client) as db:
        track = create_track(
            db,
            app_of(client).state.settings,
            youtube_id,
            title,
            **{"artist": artist, "with_file": False, **fields},
        )
        track.needs_guests, track.uploaded = needs_guests, uploaded
        catalog.set_guests(db, track, guests)
        catalog.reindex_tracks(db, [track.id])
        db.commit()
        return track.id


def names(track: dict[str, Any]) -> list[str]:
    return [track["artist"]["name"], *(guest["name"] for guest in track["guests"])]


def track(client: TestClient, track_id: int) -> dict[str, Any]:
    out: dict[str, Any] = client.get(f"/api/tracks/{track_id}").json()
    return out


def artist_ids(client: TestClient) -> dict[str, int]:
    return {artist["name"]: artist["id"] for artist in client.get("/api/artists").json()}


# --- the library ----------------------------------------------------------------------------------------


def test_song_belongs_to_all_its_artists(admin_client: TestClient) -> None:
    add(admin_client, VIDEO, "Together", "Anna", "Bert", "Cleo", album="Record")
    add(admin_client, "aa000000002", "Alone", "Bert")

    artists = {row["name"]: row["track_count"] for row in admin_client.get("/api/artists").json()}
    assert artists == {"Anna": 1, "Bert": 2, "Cleo": 1}

    ids = artist_ids(admin_client)
    bert = admin_client.get(f"/api/artists/{ids['Bert']}").json()
    assert [names(song) for song in bert["tracks"]] == [["Anna", "Bert", "Cleo"], ["Bert"]]
    assert (bert["albums"], [album["title"] for album in bert["appears_on"]]) == ([], ["Record"])
    assert bert["track_count"] == 2
    cleo = admin_client.get(f"/api/tracks?artist_id={ids['Cleo']}").json()["items"]
    assert [song["title"] for song in cleo] == ["Together"]


def test_search_finds_a_song_by_its_guests(admin_client: TestClient) -> None:
    add(admin_client, VIDEO, "Together", "Anna", "Bert Beispiel")
    for query in ("bert", "together beispiel", "Biespiel"):
        found = admin_client.get("/api/search", params={"q": query}).json()
        assert [song["title"] for song in found["tracks"]] == ["Together"], query
    found = admin_client.get("/api/search?q=bert").json()
    assert [(artist["name"], artist["track_count"]) for artist in found["artists"]] == [("Bert Beispiel", 1)]


def test_guests_of_private_songs_stay_a_secret(admin_client: TestClient, client_factory: Any) -> None:
    with db_session(admin_client) as db:
        owner = create_user(db, "owner").id
    add(admin_client, VIDEO, "Secret", "Anna", "Bert", private_to=owner)
    guest_id = 0
    with db_session(admin_client) as db:
        guest_id = db.scalars(select(Artist.id).where(Artist.name == "Bert")).one()
    other = client_factory("other")
    assert other.get("/api/artists").json() == []
    assert other.get(f"/api/artists/{guest_id}").status_code == 404
    assert other.get("/api/search?q=bert").json()["artists"] == []


def test_merging_and_renaming_a_guest(admin_client: TestClient) -> None:
    first = add(admin_client, VIDEO, "One", "Anna", "Bert", "Bertt")
    second = add(admin_client, "aa000000002", "Two", "Bert", "Bertt")
    third = add(admin_client, "aa000000003", "Three", "Bertt", "Anna", "Bert")
    ids = artist_ids(admin_client)

    merged = admin_client.post(f"/api/artists/{ids['Bertt']}/merge", json={"into_id": ids["Bert"]}).json()
    assert merged["track_count"] == 3
    assert names(track(admin_client, first)) == ["Anna", "Bert"]
    assert names(track(admin_client, second)) == ["Bert"]
    assert names(track(admin_client, third)) == ["Bert", "Anna"]

    admin_client.patch(f"/api/artists/{ids['Bert']}", json={"name": "Norbert"})
    found = admin_client.get("/api/tracks?query=norbert").json()["items"]
    assert {song["title"] for song in found} == {"One", "Two", "Three"}


def test_editing_guests(admin_client: TestClient) -> None:
    song = add(admin_client, VIDEO, "Song", "Anna", "Bert", needs_guests=True)
    url = f"/api/tracks/{song}"

    out = admin_client.patch(url, json={"guests": [" Cleo ", "Tyler, The Creator", "cleo", "Anna"]}).json()
    assert names(out) == ["Anna", "Cleo", "Tyler, The Creator"]
    assert "Bert" not in artist_ids(admin_client)
    with db_session(admin_client) as db:
        edited = db.get(Track, song)
        assert edited is not None and not edited.needs_guests

    # A guest becomes the artist, the others stay.
    assert names(admin_client.patch(url, json={"artist": "Cleo"}).json()) == ["Cleo", "Tyler, The Creator"]
    assert names(admin_client.patch(url, json={"title": "New"}).json()) == ["Cleo", "Tyler, The Creator"]
    assert names(admin_client.patch(url, json={"guests": []}).json()) == ["Cleo"]
    for wrong in (None, [""], ["!"], ["x"] * 101):
        assert admin_client.patch(url, json={"guests": wrong}).status_code == 422, wrong


def test_deleting_a_song_deletes_its_guests(admin_client: TestClient) -> None:
    song = add(admin_client, VIDEO, "Song", "Anna", "Bert")
    assert admin_client.delete(f"/api/tracks/{song}").status_code == 204
    with db_session(admin_client) as db:
        assert db.scalars(select(Artist)).all() == []
        assert db.scalars(select(TrackGuest)).all() == []
        assert db.execute(text("PRAGMA foreign_key_check")).all() == []


# --- imports --------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected", "asks"),
    [
        ({"track": "Song", "artists": ["Anna", "Bert", "Cleo"]}, ["Anna", "Bert", "Cleo"], False),
        ({"track": "Song", "artists": ["Anna"]}, ["Anna"], False),
        # Only a title: it is not read for guests, the lookup asks YouTube Music.
        ({"title": "Anna ft. Bert - Song"}, ["Anna"], True),
    ],
)
def test_video_import(admin_client: TestClient, raw: dict[str, Any], expected: list[str], asks: bool) -> None:
    downloader = FakeDownloader()
    app_of(admin_client).state.downloader = downloader
    downloader.videos[VIDEO] = fake_video(VIDEO, raw.pop("title", "Song"), **raw)
    answer = admin_client.post("/api/import", json={"url": f"https://youtu.be/{VIDEO}", "mode": "video"})
    assert answer.status_code == 201, answer.text
    song = admin_client.get("/api/tracks").json()["items"][0]
    assert names(song) == expected
    with db_session(admin_client) as db:
        assert db.scalars(select(Track.needs_guests)).one() is asks


def test_spotify_import(admin_client: TestClient) -> None:
    candidate = {"youtube_id": VIDEO, "title": "x", "channel": "Anna - Topic", "duration_s": 200, "score": 90}
    rows = [
        {
            "title": "Song",
            "artists": ["Anna", "Bert"],
            "selected_youtube_id": VIDEO,
            "candidates": [candidate],
        }
    ]
    with db_session(admin_client) as db:
        import_id = make_import(db, admin_id(admin_client), rows).id
    answer = admin_client.post(f"/api/spotify-imports/{import_id}/confirm")
    assert answer.status_code in (200, 201), answer.text
    song = admin_client.get("/api/tracks").json()["items"][0]
    assert (names(song), song["title"]) == (["Anna", "Bert"], "Song")


@pytest.mark.parametrize(
    ("tags", "expected"),
    [
        ({"artist": "Anna;Bert"}, ("Anna", ["Bert"])),
        ({"artist": "Anna feat. Bert", "artists": "Anna; Bert"}, ("Anna", ["Bert"])),
        ({"artist": "Anna & Bert", "artists": "Anna & Bert"}, ("Anna & Bert", [])),
        ({"artist": "Anna & Bert"}, ("Anna & Bert", [])),
    ],
)
def test_tags(tags: dict[str, str], expected: tuple[str, list[str]]) -> None:
    metadata = read_metadata({"title": "Song", **tags}, "x.flac")
    assert (metadata.artist, metadata.guests) == expected


def test_own_file(admin_client: TestClient, tmp_path: Path) -> None:
    file = make_file(tmp_path / "song.flac", title="Song", ARTISTS="Anna;Bert", artist="Anna & Bert")
    waiting = upload(admin_client, file)
    assert (waiting["artist"], waiting["guests"]) == ("Anna", ["Bert"])
    changed = admin_client.patch(f"/api/uploads/{waiting['id']}", json={"guests": ["Bert", "Cleo"]}).json()
    assert changed["guests"] == ["Bert", "Cleo"]
    start_import(admin_client)
    run_worker(admin_client)
    assert names(admin_client.get("/api/tracks").json()["items"][0]) == ["Anna", "Bert", "Cleo"]


# --- songs from before ----------------------------------------------------------------------------------


class Catalog:
    """The part of `YtMusicClient` that the lookup uses."""

    def __init__(self, **artists: tuple[str, ...]) -> None:
        self.artists = artists
        self.asked: list[str] = []
        self.error: YtMusicError | None = None

    def radio(self, video_id: str) -> YtmRadioPage:
        self.asked.append(video_id)
        if self.error is not None:
            raise self.error
        other = YtmTrack("zz000000001", "Other", ("Anna", "Wrong"), None, 200, None)
        found = [other]
        if video_id in self.artists:
            found.insert(0, YtmTrack(video_id, "Song", self.artists[video_id], None, 200, None))
        return YtmRadioPage(tuple(YtmRadioSong(song, False) for song in found), None)


def look_up(client: TestClient, music: Catalog) -> bool:
    app = app_of(client)
    app.state.ytmusic = music
    app.state.guests.pause = 0
    return asyncio.run(app.state.guests.run_until_idle())


def waiting(client: TestClient) -> int:
    with db_session(client) as db:
        return len(db.scalars(select(Track.id).where(Track.needs_guests)).all())


def test_lookup_asks_youtube_music(admin_client: TestClient) -> None:
    ids = [f"aa00000000{number}" for number in range(1, 6)]
    together = add(admin_client, ids[0], "Song", "Anna", needs_guests=True)
    alone = add(admin_client, ids[1], "Song (feat. Bert)", "Anna", needs_guests=True)
    corrected = add(admin_client, ids[2], "Song", "Somebody", needs_guests=True)
    unknown = add(admin_client, ids[3], "Song", "Anna", needs_guests=True)
    add(admin_client, ids[4], "Song", "Anna")
    music = Catalog(aa000000001=("Anna", "Bert", "Cleo"), aa000000002=("Anna",), aa000000003=("Anna", "Bert"))

    assert look_up(admin_client, music)

    assert sorted(music.asked) == ids[:4]
    assert names(track(admin_client, together)) == ["Anna", "Bert", "Cleo"]
    assert [names(track(admin_client, id)) for id in (alone, corrected, unknown)] == [
        ["Anna"],
        ["Somebody"],
        ["Anna"],
    ]
    assert waiting(admin_client) == 0
    assert [song["title"] for song in admin_client.get("/api/tracks?query=cleo").json()["items"]] == ["Song"]


def test_lookup_goes_on_after_a_pause_of_youtube_music(admin_client: TestClient) -> None:
    song = add(admin_client, VIDEO, "Song", "Anna", needs_guests=True)
    music = Catalog(aa000000001=("Anna", "Bert"))
    music.error = YtMusicError("ytmusic_rate_limited", "paused")
    assert not look_up(admin_client, music)
    assert waiting(admin_client) == 1
    music.error = None
    assert look_up(admin_client, music)
    assert names(track(admin_client, song)) == ["Anna", "Bert"]


def test_lookup_knows_spotify_and_files(admin_client: TestClient, tmp_path: Path) -> None:
    settings = app_of(admin_client).state.settings
    spotify = add(admin_client, VIDEO, "Song", "Anna", needs_guests=True)
    with db_session(admin_client) as db:
        rows = [{"title": "Song", "artists": ["Anna", "Bert"], "selected_youtube_id": VIDEO}]
        make_import(db, admin_id(admin_client), rows)
    file_id = "ab" * 32
    own = add(admin_client, file_id, "File", "Anna", needs_guests=True, uploaded=True)
    lost = add(admin_client, "cd" * 32, "Lost", "Anna", needs_guests=True, uploaded=True)
    original = paths.absolute(settings, paths.original_rel_path(file_id))
    original.parent.mkdir(parents=True, exist_ok=True)
    make_file(tmp_path / "x.flac", title="File", artist="Anna;Cleo").rename(original)

    music = Catalog()
    assert look_up(admin_client, music)

    # The names of own files are nobody's business.
    assert music.asked == []
    assert names(track(admin_client, spotify)) == ["Anna", "Bert"]
    assert names(track(admin_client, own)) == ["Anna", "Cleo"]
    assert names(track(admin_client, lost)) == ["Anna"]


def test_worker_keeps_what_the_list_knew(admin_client: TestClient) -> None:
    """A video of a radio: YouTube Music named the artists, the page of the video does not."""
    app = app_of(admin_client)
    song = add(admin_client, VIDEO, "Song", "Anna", "Bert")
    with db_session(admin_client) as db:
        row = db.get(Track, song)
        assert row is not None
        row.needs_metadata, row.added_at = True, utcnow()
        for info, expected in (
            (fake_video(VIDEO, "Anna - Song"), ["Bert"]),
            (fake_video(VIDEO, "Song", artists=["Anna", "Cleo"]), ["Cleo"]),
        ):
            result = type("Result", (), {"info": info})()
            app.state.worker._apply_full_metadata(db, row, result)
            assert [guest.name for guest in row.guests] == expected
            assert not row.needs_guests
