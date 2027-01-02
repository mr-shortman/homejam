"""Import and export through the API."""

import asyncio
import io
import json
import time
import zipfile
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, cast

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from homejam import media, paths
from homejam.config import Settings
from homejam.errors import AppError
from homejam.exchange import hub, importing
from homejam.exchange.exporting import ExportChoice, Exporter, collect
from homejam.heard import Heard, heard_songs
from homejam.models import (
    AlbumFavorite,
    Artist,
    ArtistFavorite,
    ExplorePage,
    PlayHistory,
    Playlist,
    PlaylistTrack,
    RadioFeedback,
    SpotifyImport,
    Track,
    User,
    utcnow,
)
from homejam.spotify_import import confirm_spotify_import
from tests.fakes import FakeDownloader, fake_video
from tests.helpers import create_track, db_session
from tests.media_helpers import make_image, make_tone
from tests.test_uploads import make_file

VIDEO = "dQw4w9WgXcQ"
OTHER_VIDEO = "9bZkp7q19f0"
THIRD_VIDEO = "kJQP7kiw5Fk"
DATE = datetime(2024, 5, 6, 7, 8, 9)

Clients = Callable[..., TestClient]


def app_for(client: TestClient) -> FastAPI:
    return cast(FastAPI, client.app)


def downloader(client: TestClient) -> FakeDownloader:
    return cast(FakeDownloader, app_for(client).state.downloader)


def me(client: TestClient) -> int:
    return int(client.get("/api/auth/me").json()["id"])


def wait(client: TestClient, status: str) -> dict[str, Any]:
    for _ in range(600):
        out = client.get("/api/exchange/import").json()
        if out["status"] not in ("reading", "adding"):
            assert out["status"] == status, out
            return cast(dict[str, Any], out)
        time.sleep(0.05)
    raise AssertionError("The import does not end")


def send(client: TestClient, data: bytes, name: str, status: str = "ready") -> dict[str, Any]:
    begun = client.post("/api/exchange/import", json={"name": name, "size": len(data)})
    assert begun.status_code == 201, begun.text
    out = begun.json()
    while out["received"] < len(data):
        piece = data[out["received"] : out["received"] + out["part_bytes"]]
        path = f"/api/exchange/import/{out['id']}/part"
        answer = client.put(path, params={"offset": out["received"]}, content=piece)
        assert answer.status_code == 200, answer.text
        out = answer.json()
    return wait(client, status)


def add(client: TestClient, out: dict[str, Any], **choice: Any) -> dict[str, Any]:
    answer = client.post(f"/api/exchange/import/{out['id']}/add", json=choice)
    assert answer.status_code == 200, answer.text
    return cast(dict[str, Any], wait(client, "done")["result"])


def everything(out: dict[str, Any]) -> dict[str, Any]:
    parts = ("likes", "plays", "albums", "artists", "settings", "radio", "others")
    return {"lists": [item["index"] for item in out["preview"]["lists"]], **dict.fromkeys(parts, True)}


def export(client: TestClient, **choice: Any) -> tuple[str, bytes]:
    made = client.post("/api/exchange/export", json=choice)
    assert made.status_code == 201, made.text
    answer = client.get(made.json()["url"])
    assert answer.status_code == 200, answer.text
    return made.json()["file_name"], answer.content


def run_worker(client: TestClient) -> None:
    asyncio.run(app_for(client).state.worker.run_until_idle())


def run_matcher(client: TestClient) -> None:
    asyncio.run(app_for(client).state.matcher.run_until_idle())


def titles(client: TestClient, playlist_id: int) -> list[str]:
    detail = client.get(f"/api/playlists/{playlist_id}").json()
    return [entry["track"]["title"] for entry in detail["entries"]]


def new_playlist(client: TestClient, name: str, *track_ids: int, **fields: Any) -> int:
    playlist = client.post("/api/playlists", json={"name": name, **fields}).json()
    added = client.post(f"/api/playlists/{playlist['id']}/tracks", json={"track_ids": list(track_ids)})
    assert added.status_code == 200, added.text
    return int(playlist["id"])


# --- files of other apps ------------------------------------------------------------------------------------


def test_known_songs_are_added_at_once_and_the_others_after_the_review(
    client: TestClient, client_factory: Clients, settings: Settings
) -> None:
    anna = client_factory("anna")
    with db_session(client) as db:
        for number, title in enumerate(("One", "Three")):
            track = create_track(db, settings, f"known{number:06}", title, "A", with_file=False)
            track.duration_s = 200
        db.commit()
    content = "Track Name,Artist Name(s),Duration (ms),Added At\n" + "".join(
        f"{title},A,{length},2024-05-0{day}T00:00:00Z\n"
        for day, (title, length) in enumerate(
            (("Zero", 200_000), ("One", 203_000), ("Two", 200_000), ("Three", 100_000), ("Four", 1000)), 1
        )
    )
    out = send(anna, content.encode(), "Party.csv")
    assert out["format"] == "csv"
    assert out["preview"]["lists"] == [
        # "Three" is another version: its length differs.
        {"index": 0, "name": "Party", "songs": 5, "target": None, "ways": {"search": 4, "known": 1}}
    ]
    result = add(anna, out, lists=[0], private=False)
    assert (result["playlists"], result["review"], result["songs"], result["lost"]) == (1, 4, 0, 0)
    assert titles(anna, result["playlist_id"]) == ["One"]

    fake = downloader(client)
    for title, video in (
        ("Zero", VIDEO),
        ("Two", OTHER_VIDEO),
        ("Three", "known000001"),
        ("Four", THIRD_VIDEO),
    ):
        fake.searches[f"A - {title}"] = [
            fake_video(video, title=title, channel="A - Topic", duration_s=200, artist="A", track=title)
        ]
    run_matcher(client)
    review = anna.get(f"/api/spotify-imports/{result['review_id']}").json()
    assert (review["status"], review["source"], review["name"]) == ("review", "file", "Party.csv")
    assert [row["title"] for row in review["tracks"]] == ["Zero", "Two", "Three", "Four"]
    # The user leaves one out.
    last = review["tracks"][3]["id"]
    anna.patch(f"/api/spotify-imports/{review['id']}/tracks/{last}", json={"selected_youtube_id": None})
    job = anna.post(f"/api/spotify-imports/{review['id']}/confirm", json={"private": False})
    assert job.status_code == 201, job.text
    assert job.json()["playlist_id"] == result["playlist_id"]
    detail = anna.get(f"/api/playlists/{result['playlist_id']}").json()
    assert [entry["track"]["title"] for entry in detail["entries"]] == ["Zero", "One", "Two", "Three"]
    assert [entry["added_at"][:10] for entry in detail["entries"]] == [
        "2024-05-01",
        "2024-05-02",
        "2024-05-03",
        "2024-05-04",
    ]
    # No second playlist.
    assert len(anna.get("/api/playlists").json()) == 1


def test_plays_and_likes_wait_for_the_review_too(
    client: TestClient, client_factory: Clients, settings: Settings
) -> None:
    anna = client_factory("anna")
    line = {"artist": "A", "album": "X", "track": "One", "uri": "spotify:track:4uLU6hMCjMI75M1A2tKUQC"}
    files = {
        "YourLibrary.json": {"tracks": [line], "albums": [], "artists": [{"name": "A"}]},
        "StreamingHistory_music_0.json": [
            {"endTime": "2024-05-06 07:08", "artistName": artist, "trackName": "One", "msPlayed": 100_000}
            for artist in ("A", "Unknown")
        ],
    }
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w") as file:
        for name, content in files.items():
            file.writestr(f"Spotify Account Data/{name}", json.dumps(content))
    out = send(anna, packed.getvalue(), "my_spotify_data.zip")
    assert (out["format"], out["preview"]["likes"], out["preview"]["plays"]) == ("spotify", 1, 2)
    result = add(anna, out, likes=True, plays=True)
    assert (result["likes"], result["plays"], result["review"]) == (0, 0, 1)
    # Of a song that is nowhere else in the file.
    assert result["plays_left_out"] == 1

    downloader(client).searches["A - One"] = [
        fake_video(VIDEO, title="One", channel="A - Topic", duration_s=200, artist="A", track="One")
    ]
    run_matcher(client)
    assert anna.post(f"/api/spotify-imports/{result['review_id']}/confirm", json={}).status_code == 201
    assert [track["title"] for track in anna.get("/api/likes").json()] == ["One"]
    # Now the song is known: the same file brings what was left out, and nothing twice.
    again = add(anna, send(anna, packed.getvalue(), "my_spotify_data.zip"), likes=True, plays=True)
    assert (again["likes"], again["review"], again["plays_left_out"]) == (0, 0, 1)
    assert len(anna.get("/api/history").json()) == 1


def test_songs_with_a_link_are_loaded_without_a_review(client: TestClient, client_factory: Clients) -> None:
    anna = client_factory("anna")
    downloader(client).videos[VIDEO] = fake_video(
        VIDEO, title="One", channel="A - Topic", artist="A", track="One", album="X"
    )
    content = f"Video ID,Playlist Video Creation Timestamp\n{VIDEO},2024-05-06T07:08:09+00:00\n"
    out = send(anna, content.encode(), "Mix videos.csv")
    assert (out["format"], out["preview"]["lists"][0]["ways"]) == ("takeout", {"load": 1})
    result = add(anna, out, lists=[0], private=True)
    assert (result["songs"], result["review"]) == (1, 0)
    # Nobody knows the title before the source was asked.
    assert titles(anna, result["playlist_id"]) == [VIDEO]
    run_worker(client)
    assert titles(anna, result["playlist_id"]) == ["One"]
    with db_session(client) as db:
        track = db.scalars(select(Track)).one()
        assert (track.status, track.private_to, track.needs_metadata) == ("ready", me(anna), False)


def test_private_songs_of_others_are_not_found(
    client: TestClient, client_factory: Clients, settings: Settings
) -> None:
    anna, ben = client_factory("anna"), client_factory("ben")
    with db_session(client) as db:
        create_track(db, settings, VIDEO, "One", "A", with_file=False, private_to=me(ben))
    out = send(anna, b"#EXTM3U\n#EXTINF:3,A - One\nx.mp3\n", "a.m3u")
    assert out["preview"]["lists"][0]["ways"] == {"search": 1}
    assert send(ben, b"#EXTM3U\n#EXTINF:3,A - One\nx.mp3\n", "a.m3u")["preview"]["lists"][0]["ways"] == {
        "known": 1
    }


def test_playlists_with_the_same_name(
    client: TestClient, client_factory: Clients, settings: Settings
) -> None:
    anna = client_factory("anna")
    with db_session(client) as db:
        ids = [
            create_track(db, settings, f"song{number:07}", f"Song {number}", "A", with_file=False).id
            for number in range(3)
        ]
    playlist = new_playlist(anna, "Party", ids[2])
    content = b"#EXTM3U\n#EXTINF:-1,A - Song 0\nx\n#EXTINF:-1,A - Song 2\ny\n#EXTINF:-1,A - Song 1\nz\n"
    out = send(anna, content, "party.m3u8")
    assert out["preview"]["lists"][0]["target"] == "Party"
    result = add(anna, out, lists=[0])
    assert (result["playlists"], result["extended"], result["playlist_id"]) == (0, 1, playlist)
    assert titles(anna, playlist) == ["Song 2", "Song 0", "Song 1"]
    result = add(anna, send(anna, content, "party.m3u8"), lists=[0], same_name="new")
    assert (result["playlists"], result["extended"]) == (1, 0)
    assert titles(anna, result["playlist_id"]) == ["Song 0", "Song 2", "Song 1"]


# --- the format of Homejam ----------------------------------------------------------------------------------


def fill(client: TestClient, anna: TestClient, settings: Settings, tmp_path: Path) -> int:
    """A library with one song of each kind."""
    with db_session(client) as db:
        video = create_track(db, settings, VIDEO, "Video", "A", "Album", added_by=me(anna))
        video.track_number, video.year, video.duration_s = 3, 1999, 3
        cut = create_track(db, settings, "cutcutcutcu", "Part", "B", added_by=me(anna), private_to=me(anna))
        make_tone(paths.absolute(settings, paths.audio_rel_path(cut.youtube_id)), seconds=4)
        cut.source_id, cut.cut_start_ms, cut.cut_end_ms = OTHER_VIDEO, 1000, 4000
        heard = create_track(db, settings, THIRD_VIDEO, "Heard", "C")
        db.commit()
        ids = [video.id, cut.id]
        db.add(PlayHistory(user_id=me(anna), track_id=heard.id, played_at=DATE, played_ms=40_000))
        db.add(RadioFeedback(user_id=me(anna), youtube_id=VIDEO, result="kept", played_ms=1, updated_at=DATE))
        db.commit()
        album_id = video.album_id
    file = make_file(tmp_path / "own.flac", title="Own", artist="D", comment="secret")
    data = file.read_bytes()
    assert anna.post("/api/uploads", params={"file_name": "own.flac"}, content=data).status_code == 201
    anna.post("/api/uploads/import", json={})
    run_worker(client)
    with db_session(client) as db:
        ids.append(db.scalars(select(Track.id).where(Track.title == "Own")).one())
    playlist = new_playlist(anna, "Mix", *reversed(ids), description="Hi")
    assert anna.put(f"/api/likes/{ids[1]}").status_code == 204
    assert anna.put(f"/api/albums/{album_id}/favorite").status_code in (200, 204)
    anna.patch("/api/me", json={"crossfade_s": 7, "color": "coral"})
    with db_session(client) as db:
        played = PlayHistory(user_id=me(anna), track_id=ids[0], played_at=DATE, played_ms=3000)
        played.context_type, played.context_id = "playlist", playlist
        db.add(played)
        db.add(
            ArtistFavorite(user_id=me(anna), artist_id=db.get_one(Track, ids[0]).artist_id, created_at=DATE)
        )
        db.commit()
    return playlist


ALL = {"likes": True, "plays": True, "favorites": True, "settings": True, "songs": "own"}


def test_whole_archive_with_audio_on_another_server(
    client: TestClient, client_factory: Clients, settings: Settings, tmp_path: Path
) -> None:
    anna = client_factory("anna")
    playlist = fill(client, anna, settings, tmp_path)
    name, data = export(anna, format="homejam", playlists=[playlist], audio="best", **ALL)
    assert name.endswith(".homejam")
    packed = zipfile.ZipFile(io.BytesIO(data))
    assert packed.testzip() is None
    names = packed.namelist()
    assert "audio/D/Own.flac" in names and "audio/A/Album/03 - Video.m4a" in names
    # Tags of an own file may be private.
    assert b"secret" not in packed.read("audio/D/Own.flac")

    # The other server is this one after everything is gone.
    with db_session(client) as db:
        db.delete(db.get_one(Playlist, playlist))
        for model in (PlayHistory, AlbumFavorite, ArtistFavorite, RadioFeedback):
            for row in db.scalars(select(model)):
                db.delete(row)
        for track in db.scalars(select(Track)):
            db.delete(track)
        db.commit()
    for folder in ("audio", "covers", "music"):
        for file in (settings.data_dir / folder).rglob("*"):
            if file.is_file():
                file.unlink()
    ben = client_factory("ben")
    out = send(ben, data, "x.homejam")
    assert out["preview"]["lists"][0]["ways"] == {"audio": 3}
    assert out["preview"]["plays_known"] == 0
    result = add(ben, out, **everything(out))
    assert (result["songs"], result["playlists"], result["likes"], result["review"]) == (3, 1, 1, 0)
    assert (result["plays"], result["plays_left_out"], result["settings"]) == (1, 1, True)
    assert (result["albums"], result["artists"]) == (1, 1)
    downloads = len(downloader(client).calls)
    run_worker(client)
    assert len(downloader(client).calls) == downloads
    detail = ben.get(f"/api/playlists/{result['playlist_id']}").json()
    assert (detail["name"], detail["description"]) == ("Mix", "Hi")
    tracks = {entry["track"]["title"]: entry["track"] for entry in detail["entries"]}
    assert list(tracks) == ["Own", "Part", "Video"]
    assert {track["status"] for track in tracks.values()} == {"ready"}
    assert (tracks["Video"]["album"]["title"], tracks["Video"]["year"]) == ("Album", 1999)
    assert tracks["Own"]["source_audio"]["flac"] is True
    with db_session(client) as db:
        assert db.scalars(select(Track.cover_id).where(Track.title == "Video")).one() is not None
        play = db.scalars(select(PlayHistory)).one()
        assert (play.played_at, play.context_id) == (DATE, result["playlist_id"])
        assert db.scalar(select(func.count()).select_from(RadioFeedback)) == 1
    stream = ben.get(f"/api/tracks/{tracks['Video']['id']}/stream")
    assert stream.status_code == 200 and len(stream.content) > 1000
    assert ben.get("/api/auth/me").json()["crossfade_s"] == 7

    # The same file again finds everything.
    out = send(ben, data, "x.homejam")
    assert out["preview"]["lists"][0] | {"index": 0} == {
        "index": 0,
        "name": "Mix",
        "songs": 3,
        "target": "Mix",
        "ways": {"known": 3},
    }
    result = add(ben, out, **everything(out))
    assert (result["songs"], result["playlists"], result["extended"], result["likes"], result["plays"]) == (
        0,
        0,
        0,
        0,
        0,
    )


def test_archive_without_audio_loads_songs_and_searches_own_files(
    client: TestClient, client_factory: Clients, settings: Settings, tmp_path: Path
) -> None:
    anna = client_factory("anna")
    playlist = fill(client, anna, settings, tmp_path)
    _, data = export(anna, format="homejam", playlists=[playlist], **ALL)
    assert not any(name.startswith("audio/") for name in zipfile.ZipFile(io.BytesIO(data)).namelist())
    with db_session(client) as db:
        for track in db.scalars(select(Track).where(Track.title != "Heard")):
            db.delete(track)
        db.commit()
    fake = downloader(client)
    fake.videos[VIDEO] = fake_video(VIDEO, title="Something else")
    fake.videos[OTHER_VIDEO] = fake_video(OTHER_VIDEO, title="Long video")
    out = send(anna, data, "x.homejam")
    assert out["preview"]["lists"][0]["ways"] == {"load": 2, "search": 1}
    result = add(anna, out, lists=[0], private=False)
    assert (result["songs"], result["review"], result["extended"]) == (2, 1, 1)
    run_worker(client)
    with db_session(client) as db:
        tracks = {track.title: track for track in db.scalars(select(Track))}
        assert set(tracks) == {"Video", "Part", "Heard"}
        part = tracks["Part"]
        assert (part.status, part.source_id, part.cut_start_ms) == ("ready", OTHER_VIDEO, 1000)
        assert part.private_to is None


def test_failed_download_gets_the_audio_of_the_file(
    client: TestClient, client_factory: Clients, settings: Settings, tmp_path: Path
) -> None:
    anna = client_factory("anna")
    playlist = fill(client, anna, settings, tmp_path)
    _, data = export(anna, format="homejam", playlists=[playlist], audio="aac")
    with db_session(client) as db:
        track = db.scalars(select(Track).where(Track.title == "Video")).one()
        track.status, track.file_path, track_id = "failed", None, track.id
        db.commit()
    result = add(anna, send(anna, data, "x.homejam"), lists=[0], private=False)
    assert result["songs"] == 1
    run_worker(client)
    with db_session(client) as db:
        track = db.get_one(Track, track_id)
        assert (track.status, track.uploaded, track.title) == ("ready", True, "Video")


def test_damaged_audio_in_an_archive_goes_another_way(client: TestClient, client_factory: Clients) -> None:
    anna = client_factory("anna")
    songs = [
        {"id": 1, "title": "One", "artists": ["A"], "source": {"type": "file"}, "audio": "audio/1.m4a"},
        {
            "id": 2,
            "title": "Two",
            "artists": ["A"],
            "source": {"type": "youtube", "id": VIDEO},
            "audio": "audio/2.m4a",
        },
    ]
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w") as file:
        file.writestr("homejam.json", json.dumps({"format": "homejam", "version": 1}))
        file.writestr("songs.jsonl", "\n".join(map(json.dumps, songs)))
        file.writestr("audio/1.m4a", "no audio")
        file.writestr("audio/2.m4a", "no audio")
    out = send(anna, packed.getvalue(), "x.homejam")
    assert (out["preview"]["others"], out["preview"]["others_ways"]) == (2, {"audio": 2})
    result = add(anna, out, others=True)
    assert (result["songs"], result["review"], result["playlists"]) == (1, 1, 0)


def test_playlists_made_at_the_same_moment_stay_apart(
    client: TestClient, client_factory: Clients, settings: Settings
) -> None:
    anna = client_factory("anna")
    with db_session(client) as db:
        for number in range(4):
            create_track(db, settings, f"song{number:07}", f"Song {number}", "A", with_file=False)
    header = "Track name,Artist name,Playlist name\n"
    lines = "Song 0,A,One\nSong 1,A,One\nSong 2,A,Two\nSong 3,A,Two\n"
    assert add(anna, send(anna, (header + lines).encode(), "x.csv"), lists=[0, 1])["playlists"] == 2
    ids = {item["name"]: item["id"] for item in anna.get("/api/playlists").json()}
    _, data = export(anna, format="homejam", playlists=list(ids.values()))
    # Also from another app, or a server whose playlists came with one import.
    with db_session(client) as db:
        for playlist in db.scalars(select(Playlist)):
            playlist.created_at = DATE
        db.commit()
    _, same_moment = export(anna, format="homejam", playlists=list(ids.values()))
    anna.patch(f"/api/playlists/{ids['One']}", json={"name": "Renamed"})
    for content in (data, same_moment):
        result = add(anna, send(anna, content, "x.homejam"), lists=[0, 1])
        assert result["extended"] == 0
        assert titles(anna, ids["One"]) == ["Song 0", "Song 1"]
        assert titles(anna, ids["Two"]) == ["Song 2", "Song 3"]


# --- exports for others -------------------------------------------------------------------------------------


def test_one_playlist_is_one_file_and_several_are_an_archive(
    client: TestClient, client_factory: Clients, settings: Settings
) -> None:
    anna, ben = client_factory("anna"), client_factory("ben")
    with db_session(client) as db:
        shared = create_track(db, settings, VIDEO, "One", "A", with_file=False).id
        hidden = create_track(db, settings, OTHER_VIDEO, "Two", "A", with_file=False, private_to=me(ben)).id
        create_track(db, settings, THIRD_VIDEO, "Three", "A", with_file=False)
    playlist = new_playlist(ben, "Mix: 1", shared, hidden, visibility="shared")
    name, data = export(anna, format="m3u", playlists=[playlist])
    # Private songs of somebody else are not in it.
    assert (name, data.decode()) == (
        "Mix_ 1.m3u8",
        "#EXTM3U\n#PLAYLIST:Mix: 1\n#EXTINF:-1,A - One\nA/One.m4a\n",
    )
    name, data = export(ben, format="csv", playlists=[playlist], songs="all")
    assert name.endswith(".zip")
    assert sorted(zipfile.ZipFile(io.BytesIO(data)).namelist()) == ["Library.csv", "Mix_ 1.csv"]


def test_library_for_rekordbox_with_tagged_files(
    client: TestClient, client_factory: Clients, settings: Settings, tmp_path: Path
) -> None:
    anna = client_factory("anna")
    playlist = fill(client, anna, settings, tmp_path)
    choice = {"playlists": [playlist], "likes": True, "likes_name": "Lieblingssongs", "folder": "D:\\DJ"}
    name, data = export(anna, format="rekordbox", audio="best", **choice)
    packed = zipfile.ZipFile(io.BytesIO(data))
    assert name.endswith(".zip")
    assert sorted(packed.namelist()) == [
        "Music/A/Album/03 - Video.m4a",
        "Music/B/Part.m4a",
        "Music/D/Own.flac",
        "rekordbox.xml",
    ]
    library = packed.read("rekordbox.xml").decode()
    assert 'Location="file://localhost/D:/DJ/Music/A/Album/03%20-%20Video.m4a"' in library
    assert 'Name="Lieblingssongs"' in library
    packed.extract("Music/A/Album/03 - Video.m4a", tmp_path)
    info = media.probe_upload(tmp_path / "Music/A/Album/03 - Video.m4a")
    assert (info.tags["title"], info.tags["album"], info.tags["track"]) == ("Video", "Album", "3")
    assert not list(paths.tmp_dir(settings).glob("export-*"))


@pytest.mark.parametrize("kind", ["listenbrainz", "lastfm", "scrobbler"])
def test_plays_for_others(
    client: TestClient, client_factory: Clients, settings: Settings, tmp_path: Path, kind: str
) -> None:
    anna = client_factory("anna")
    assert anna.post("/api/exchange/export", json={"format": kind}).status_code == 422
    fill(client, anna, settings, tmp_path)
    name, data = export(anna, format=kind)
    out = send(anna, data, name)
    # Everything is known, and nothing is counted twice.
    assert (out["preview"]["plays"], out["preview"]["plays_known"]) == (2, 2)
    assert add(anna, out, plays=True)["plays"] == 0


# --- limits -------------------------------------------------------------------------------------------------


def test_only_the_owner_gets_an_export(
    client: TestClient, client_factory: Clients, settings: Settings
) -> None:
    anna, ben = client_factory("anna"), client_factory("ben")
    with db_session(client) as db:
        track = create_track(db, settings, VIDEO, "One", "A", with_file=False).id
    private = new_playlist(anna, "Mine", track)
    assert ben.post("/api/exchange/export", json={"format": "csv", "playlists": [private]}).status_code == 404
    url = anna.post("/api/exchange/export", json={"format": "csv", "playlists": [private]}).json()["url"]
    assert ben.get(url).status_code == 404
    # A browser may ask twice.
    assert anna.get(url).status_code == anna.get(url).status_code == 200


def test_pieces_can_be_repeated(client: TestClient, client_factory: Clients) -> None:
    anna, ben = client_factory("anna"), client_factory("ben")
    data = b"#EXTM3U\n#EXTINF:3,A - One\nx.mp3\n"
    key = anna.post("/api/exchange/import", json={"name": "a.m3u", "size": len(data)}).json()["id"]
    path = f"/api/exchange/import/{key}/part"
    assert ben.put(path, params={"offset": 0}, content=data).status_code == 404
    assert anna.put(path, params={"offset": 0}, content=data[:10]).json()["received"] == 10
    # The answer got lost, and a piece from nowhere.
    assert anna.put(path, params={"offset": 0}, content=data[:10]).json()["received"] == 10
    assert anna.put(path, params={"offset": 20}, content=data[20:]).json()["received"] == 10
    assert anna.put(path, params={"offset": 10}, content=data).status_code == 413
    for _ in range(2):
        # Also the last one, after which the server reads the file.
        last = anna.put(path, params={"offset": 10}, content=data[10:])
        assert last.json()["received"] == len(data)
    assert wait(anna, "ready")["preview"]["lists"][0]["name"] == "a"
    assert ben.get("/api/exchange/import").json() is None
    assert anna.delete("/api/exchange/import").status_code == 204
    assert anna.get("/api/exchange/import").json() is None


def test_a_file_nobody_knows(client: TestClient, client_factory: Clients, settings: Settings) -> None:
    anna = client_factory("anna")
    out = send(anna, b"hello", "a.txt", "failed")
    assert out["error_code"] == "exchange_unknown_format"
    assert not list(paths.tmp_dir(settings).glob("exchange-*"))
    # The next one replaces it.
    assert send(anna, b"#EXTM3U\n#EXTINF:3,A - One\nx.mp3\n", "a.m3u")["status"] == "ready"


def test_old_files_are_forgotten(
    client: TestClient, client_factory: Clients, monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    anna = client_factory("anna")
    send(anna, b"#EXTM3U\n#EXTINF:3,A - One\nx.mp3\n", "a.m3u")
    monkeypatch.setattr(hub, "_FORGET_S", -1)
    app_for(client).state.exchange.clean_up()
    assert anna.get("/api/exchange/import").json() is None
    assert not list(paths.tmp_dir(settings).glob("exchange-*"))


def test_settings_that_do_not_exist_are_ignored(client: TestClient, client_factory: Clients) -> None:
    anna = client_factory("anna")
    values = {"crossfade_s": 99, "color": "pink", "role": "admin", "show_radios": False, "locale": "de"}
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w") as file:
        file.writestr("homejam.json", json.dumps({"format": "homejam", "version": 1}))
        file.writestr("settings.json", json.dumps(values))
    assert add(anna, send(anna, packed.getvalue(), "x.homejam"), settings=True)["settings"] is True
    with db_session(client) as db:
        user = db.get_one(User, me(anna))
        assert (user.crossfade_s, user.color, user.role) == (0, "cover", "user")
        assert (user.show_radios, user.locale) == (False, "de")


def test_hearts_of_artists_count_from_now_on(client: TestClient, client_factory: Clients) -> None:
    """An old one would load every release since then."""
    anna = client_factory("anna")
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w") as file:
        file.writestr("homejam.json", json.dumps({"format": "homejam", "version": 1}))
        artists = [{"name": "A", "added_at": "2015-01-01T00:00:00Z"}]
        file.writestr("favorites.json", json.dumps({"artists": artists}))
    assert add(anna, send(anna, packed.getvalue(), "x.homejam"), artists=True)["artists"] == 1
    with db_session(client) as db:
        favorite = db.scalars(select(ArtistFavorite)).one()
        assert favorite.created_at > utcnow() - timedelta(minutes=5)
        assert db.get_one(Artist, favorite.artist_id).name == "A"


def test_order_of_a_list_after_the_user_changed_it(
    client: TestClient, client_factory: Clients, settings: Settings
) -> None:
    anna = client_factory("anna")
    with db_session(client) as db:
        for title in "BD":
            create_track(db, settings, f"known{title}00000", title, "X", with_file=False)
    lines = "".join(f"#EXTINF:-1,X - {title}\n{title}\n" for title in "ABCDE")
    result = add(anna, send(anna, f"#EXTM3U\n{lines}".encode(), "a.m3u"), lists=[0], private=False)
    playlist = result["playlist_id"]
    with db_session(client) as db:
        entries = list(db.scalars(select(PlaylistTrack).order_by(PlaylistTrack.position)))
        ids = [entry.track_id for entry in entries]
    order = anna.patch(f"/api/playlists/{playlist}/tracks/order", json={"track_ids": ids[::-1]})
    assert order.status_code == 204
    for number, title in enumerate("ACE"):
        downloader(client).searches[f"X - {title}"] = [
            fake_video(f"video{number:06}", title=title, channel="X - Topic", artist="X", track=title)
        ]
    run_matcher(client)
    assert anna.post(f"/api/spotify-imports/{result['review_id']}/confirm", json={}).status_code == 201
    assert "".join(titles(anna, playlist)) == "DEABC"
    with db_session(client) as db:
        assert db.scalars(select(SpotifyImport.status)).one() == "imported"


# --- what files of strangers and several people at once must not do -----------------------------------------


def archive_of(songs: list[dict[str, Any]], **files: Any) -> bytes:
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w") as file:
        file.writestr("homejam.json", json.dumps({"format": "homejam", "version": 1}))
        file.writestr("songs.jsonl", "\n".join(map(json.dumps, songs)))
        for name, content in files.items():
            file.writestr(f"{name}.json", json.dumps(content))
    return packed.getvalue()


def video_song(number: int, video: str, title: str, **fields: Any) -> dict[str, Any]:
    source = {"type": "youtube", "id": video}
    return {"id": number, "title": title, "artists": ["A"], "source": source, **fields}


def csv_of(*titles: str) -> bytes:
    return ("Track Name,Artist Name(s)\n" + "".join(f"{title},A\n" for title in titles)).encode()


def search_finds(client: TestClient, title: str, video: str) -> None:
    found = fake_video(video, title=title, channel="A - Topic", duration_s=200, artist="A", track=title)
    downloader(client).searches[f"A - {title}"] = [found]


def test_names_of_uploaded_files_stay_here(
    client: TestClient, client_factory: Clients, tmp_path: Path
) -> None:
    anna, ben = client_factory("anna"), client_factory("ben")
    data = make_file(tmp_path / "own.flac", title="Own", artist="D").read_bytes()
    anna.post("/api/uploads", params={"file_name": "for my secret love.flac"}, content=data)
    anna.post("/api/uploads/import", json={"private": False})
    run_worker(client)
    _, exported = export(ben, format="homejam", songs="all")
    packed = zipfile.ZipFile(io.BytesIO(exported))
    songs = packed.read("songs.jsonl")
    assert b"Own" in songs and b"secret" not in songs


def test_audio_of_a_file_never_becomes_the_song_of_somebody_else(
    client: TestClient, client_factory: Clients, settings: Settings, tmp_path: Path
) -> None:
    anna, ben = client_factory("anna"), client_factory("ben")
    with db_session(client) as db:
        track = create_track(db, settings, VIDEO, "Theirs", "A", with_file=False, added_by=me(anna))
        track.status, track_id = "failed", track.id
        db.commit()
    packed = io.BytesIO(archive_of([video_song(1, VIDEO, "Mine", audio="audio/1.flac")]))
    with zipfile.ZipFile(packed, "a") as file:
        file.write(make_file(tmp_path / "x.flac", title="x", artist="y"), "audio/1.flac")
    result = add(ben, send(ben, packed.getvalue(), "x.homejam"), others=True, private=False)
    assert result["songs"] == 1
    run_worker(client)
    with db_session(client) as db:
        assert db.get_one(Track, track_id).status == "failed"
        mine = db.scalars(select(Track).where(Track.title == "Mine")).one()
        assert (mine.status, mine.uploaded, mine.youtube_id != VIDEO) == ("ready", True, True)


def test_a_playlist_that_was_there_survives_a_cancelled_import(
    client: TestClient, client_factory: Clients
) -> None:
    anna = client_factory("anna")
    playlist = new_playlist(anna, "Party")
    result = add(anna, send(anna, csv_of("One"), "Party.csv"), lists=[0], private=False)
    assert result["playlist_id"] == playlist
    search_finds(client, "One", VIDEO)
    run_matcher(client)
    job = anna.post(f"/api/spotify-imports/{result['review_id']}/confirm", json={"private": False}).json()
    assert titles(anna, playlist) == ["One"]
    assert anna.post(f"/api/import/jobs/{job['id']}/cancel").status_code == 200
    assert titles(anna, playlist) == []


@pytest.mark.parametrize("name", ["upload:", "radio:"])
def test_the_name_of_a_file_is_only_a_name(client: TestClient, client_factory: Clients, name: str) -> None:
    anna = client_factory("anna")
    for video in (VIDEO, OTHER_VIDEO):
        downloader(client).videos[video] = fake_video(video, title="Loaded")
    result = add(anna, send(anna, archive_of([video_song(1, VIDEO, "One")]), name), others=True)
    assert result["songs"] == 1
    assert [job["title"] for job in anna.get("/api/import/jobs").json()] == [name]
    run_worker(client)
    result = add(anna, send(anna, csv_of("Two"), name), lists=[0])
    search_finds(client, "Two", OTHER_VIDEO)
    run_matcher(client)
    confirmed = anna.post(f"/api/spotify-imports/{result['review_id']}/confirm", json={})
    assert confirmed.status_code == 201
    run_worker(client)
    with db_session(client) as db:
        assert set(db.scalars(select(Track.status))) == {"ready"}


def test_a_song_that_becomes_private_during_the_import(
    client: TestClient, client_factory: Clients, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    anna, ben = client_factory("anna"), client_factory("ben")
    with db_session(client) as db:
        track_id = create_track(db, settings, VIDEO, "One", "A", with_file=False).id
    real = importing.Importer._list_parts

    def hide(*args: Any) -> Any:
        with db_session(client) as db:
            db.get_one(Track, track_id).private_to = me(anna)
            db.commit()
        return real(*args)

    out = send(ben, csv_of("One"), "Party.csv")
    monkeypatch.setattr(importing.Importer, "_list_parts", hide)
    result = add(ben, out, lists=[0])
    assert (result["review"], result["lost"]) == (0, 0)
    assert titles(ben, result["playlist_id"]) == []


def test_a_song_that_becomes_private_during_an_export(
    client: TestClient, client_factory: Clients, settings: Settings
) -> None:
    anna, ben = client_factory("anna"), client_factory("ben")
    with db_session(client) as db:
        for video, title in ((VIDEO, "One"), (OTHER_VIDEO, "Two")):
            create_track(db, settings, video, title, "A", added_by=me(anna))
        user = db.get_one(User, me(ben))
        choice = ExportChoice(format="homejam", songs="all", audio="aac")
        found = collect(db, user, choice)
        db.scalars(select(Track).where(Track.youtube_id == VIDEO)).one().private_to = me(anna)
        db.commit()
    state = app_for(client).state
    data = b"".join(Exporter(settings, state.sessionmaker, state.copies).write(found))
    packed = zipfile.ZipFile(io.BytesIO(data))
    assert [name for name in packed.namelist() if name.startswith("audio/")] == ["audio/A/Two.m4a"]
    songs = packed.read("songs.jsonl").decode()
    assert "Two" in songs and "One" not in songs and VIDEO not in songs


def test_the_preview_says_which_playlist_gets_the_songs(client: TestClient, client_factory: Clients) -> None:
    anna = client_factory("anna")
    playlist = new_playlist(anna, "My list")
    with db_session(client) as db:
        db.get_one(Playlist, playlist).created_at = DATE
        db.commit()
    lists = [{"name": "Elsewhere", "created_at": f"{DATE.isoformat()}Z", "songs": [{"song": 1}]}]
    data = archive_of([{"id": 1, "title": "One", "artists": ["A"]}], playlists=lists)
    out = send(anna, data, "x.homejam")
    assert out["preview"]["lists"][0]["target"] == "My list"
    assert add(anna, out, lists=[0])["playlist_id"] == playlist


def test_names_of_playlists_are_compared_as_people_do(client: TestClient, client_factory: Clients) -> None:
    anna = client_factory("anna")
    first = add(anna, send(anna, csv_of("One"), "Über.csv"), lists=[0])
    for name in ("über.csv", "U\u0308BER.csv"):
        out = send(anna, csv_of("One"), name)
        assert out["preview"]["lists"][0]["target"] == "Über"
        assert add(anna, out, lists=[0])["playlist_id"] == first["playlist_id"]


def test_the_same_file_again_joins_the_open_review(client: TestClient, client_factory: Clients) -> None:
    anna = client_factory("anna")
    header = "Track Name,Artist Name(s),Playlist Name\n"
    both = f"{header}One,A,Left\nTwo,A,Left\nTwo,A,Right\nThree,A,Right\n".encode()
    first = add(anna, send(anna, both, "x.csv"), lists=[0])
    for name in ("x.csv", "x (1).csv"):
        again = add(anna, send(anna, both, name), lists=[0])
        assert (again["review_id"], again["review"]) == (first["review_id"], 2)
    for title, video in (("One", VIDEO), ("Two", OTHER_VIDEO), ("Three", THIRD_VIDEO)):
        search_finds(client, title, video)
    run_matcher(client)
    # Another file with the same name is something else.
    other = add(anna, send(anna, f"{header}Four,A,Four\n".encode(), "x.csv"), lists=[0])
    assert other["review_id"] != first["review_id"]
    assert anna.delete(f"/api/spotify-imports/{other['review_id']}").status_code == 204
    # The second list brings one song more, and what was searched stays.
    more = add(anna, send(anna, both, "x.csv"), lists=[1])
    assert more["review_id"] == first["review_id"]
    review = anna.get(f"/api/spotify-imports/{first['review_id']}").json()
    assert (review["status"], review["total"], review["searched"]) == ("searching", 3, 2)
    run_matcher(client)
    assert len(anna.get("/api/spotify-imports").json()) == 1
    confirmed = anna.post(f"/api/spotify-imports/{first['review_id']}/confirm", json={})
    assert confirmed.status_code == 201, confirmed.text
    assert titles(anna, first["playlist_id"]) == ["One", "Two"]
    assert titles(anna, more["playlist_id"]) == ["Two", "Three"]


def test_a_song_that_came_another_way_leaves_the_review(
    client: TestClient, client_factory: Clients, settings: Settings
) -> None:
    anna = client_factory("anna")
    songs = [{"id": number, "title": title, "artists": ["A"]} for number, title in enumerate(("One", "Two"))]
    entries = [{"song": 0}, {"song": 1}]
    data = io.BytesIO(
        archive_of(songs, playlists=[{"id": "7", "name": "Mix", "songs": entries}], likes=entries)
    )
    with zipfile.ZipFile(data, "a") as file:
        plays = [
            {"song": number, "played_at": f"{DATE.isoformat()}Z", "played_ms": 5000, "playlist": "7"}
            for number in range(2)
        ]
        file.writestr("plays.jsonl", "\n".join(map(json.dumps, plays)))
    first = add(anna, send(anna, data.getvalue(), "x.homejam"), likes=True, plays=True)
    with db_session(client) as db:
        create_track(db, settings, VIDEO, "One", "A", with_file=False)
    second = add(anna, send(anna, data.getvalue(), "x.homejam"), lists=[0], plays=True)
    assert (second["review_id"], second["review"]) == (first["review_id"], 1)
    assert (second["likes"], second["plays"]) == (1, 1)
    # It was liked in the first import, which waited for it.
    assert [track["title"] for track in anna.get("/api/likes").json()] == ["One"]
    search_finds(client, "Two", OTHER_VIDEO)
    run_matcher(client)
    review = anna.get(f"/api/spotify-imports/{first['review_id']}").json()
    assert ([row["title"] for row in review["tracks"]], review["status"]) == (["Two"], "review")
    assert anna.post(f"/api/spotify-imports/{first['review_id']}/confirm", json={}).status_code == 201
    assert titles(anna, second["playlist_id"]) == ["One", "Two"]
    assert len(anna.get("/api/likes").json()) == 2
    with db_session(client) as db:
        assert list(db.scalars(select(PlayHistory.context_id))) == [second["playlist_id"]] * 2


def test_a_review_ends_when_every_song_is_there(
    client: TestClient, client_factory: Clients, settings: Settings
) -> None:
    anna = client_factory("anna")
    first = add(anna, send(anna, csv_of("One"), "x.csv"), lists=[0])
    with db_session(client) as db:
        create_track(db, settings, VIDEO, "One", "A", with_file=False)
    second = add(anna, send(anna, csv_of("One"), "x.csv"), lists=[0])
    assert (first["review"], second["review"], second["review_id"]) == (1, 0, None)
    assert anna.get("/api/spotify-imports").json() == []
    assert titles(anna, first["playlist_id"]) == ["One"]


def test_the_playlist_of_the_preview_gets_the_songs(client: TestClient, client_factory: Clients) -> None:
    anna = client_factory("anna")
    playlist = new_playlist(anna, "Party")
    out = send(anna, csv_of("One"), "Party.csv")
    anna.patch(f"/api/playlists/{playlist}", json={"name": "Old"})
    new_playlist(anna, "Party")
    assert "target_id" not in out["preview"]["lists"][0]
    assert add(anna, out, lists=[0])["playlist_id"] == playlist


def test_playlists_can_share_a_cover(client: TestClient, client_factory: Clients, tmp_path: Path) -> None:
    anna = client_factory("anna")
    make_image(tmp_path / "x.jpg", 700, 700)
    lists = [{"name": name, "cover": "covers/x.jpg", "songs": [{"song": 1}]} for name in ("L", "R")]
    data = io.BytesIO(archive_of([{"id": 1, "title": "One", "artists": ["A"]}], playlists=lists))
    with zipfile.ZipFile(data, "a") as file:
        file.write(tmp_path / "x.jpg", "covers/x.jpg")
    add(anna, send(anna, data.getvalue(), "x.homejam"), lists=[0, 1])
    with db_session(client) as db:
        assert all(db.scalars(select(Playlist.cover_path)))


def test_two_tabs_confirm_a_review_once(client: TestClient, client_factory: Clients) -> None:
    anna = client_factory("anna")
    result = add(anna, send(anna, csv_of("One"), "x.csv"), lists=[0])
    search_finds(client, "One", VIDEO)
    run_matcher(client)
    with db_session(client) as first, db_session(client) as second:
        user = me(anna)
        reviews = [db.get_one(SpotifyImport, result["review_id"]) for db in (first, second)]
        assert {review.status for review in reviews} == {"review"}
        confirm_spotify_import(first, first.get_one(User, user), reviews[0], False)
        with pytest.raises(AppError) as error:
            confirm_spotify_import(second, second.get_one(User, user), reviews[1], False)
        assert error.value.code == "spotify_import_done"


def test_reviewed_songs_keep_their_dates_and_where_they_were_heard(
    client: TestClient, client_factory: Clients
) -> None:
    anna = client_factory("anna")
    songs = [{"id": 1, "title": "One", "artists": ["A"], "added_at": "2020-01-02T03:04:05Z"}]
    data = io.BytesIO(archive_of(songs, playlists=[{"id": "7", "name": "Mix", "songs": [{"song": 1}]}]))
    with zipfile.ZipFile(data, "a") as file:
        play = {"song": 1, "played_at": f"{DATE.isoformat()}Z", "played_ms": 5000, "playlist": "7"}
        file.writestr("plays.jsonl", json.dumps(play))
    result = add(anna, send(anna, data.getvalue(), "x.homejam"), lists=[0], plays=True)
    search_finds(client, "One", VIDEO)
    run_matcher(client)
    assert anna.post(f"/api/spotify-imports/{result['review_id']}/confirm", json={}).status_code == 201
    with db_session(client) as db:
        heard = db.scalars(select(PlayHistory)).one()
        assert (heard.played_at, heard.context_type, heard.context_id) == (
            DATE,
            "playlist",
            result["playlist_id"],
        )
        assert db.scalars(select(Track.added_at)).one() == datetime(2020, 1, 2, 3, 4, 5)


def test_cuts_of_soundcloud_are_known_by_their_times(
    client: TestClient, client_factory: Clients, settings: Settings
) -> None:
    anna = client_factory("anna")
    url = "https://soundcloud.com/a/mix"
    with db_session(client) as db:
        for number, end in enumerate((60_000, 90_000)):
            track = create_track(db, settings, f"cut{number}", f"Part {number}", "A", with_file=False)
            track.soundcloud_url, track.source_id = url, "sc-1"
            track.cut_start_ms, track.cut_end_ms = 1000, end
        db.commit()
    songs = [
        {"id": number, "title": f"P{number}", "artists": ["B"], "source": source}
        for number, end in enumerate((90_000, 60_000, 70_000))
        if (source := {"type": "soundcloud", "url": url, "cut_ms": [1000, end]})
    ]
    lists = [{"name": "Mix", "songs": [{"song": number} for number in range(3)]}]
    out = send(anna, archive_of(songs, playlists=lists), "x.homejam")
    assert out["preview"]["lists"][0]["ways"] == {"known": 2, "load": 1}
    # Also when it is called like the part that is here.
    songs[2] |= {"title": "Part 0", "artists": ["A"]}
    out = send(anna, archive_of(songs, playlists=lists), "x.homejam")
    assert out["preview"]["lists"][0]["ways"] == {"known": 2, "load": 1}


def test_a_song_that_came_another_way_goes_to_its_place(
    client: TestClient, client_factory: Clients, settings: Settings
) -> None:
    anna = client_factory("anna")
    with db_session(client) as db:
        create_track(db, settings, OTHER_VIDEO, "Two", "A", with_file=False)
    songs = [{"id": number, "title": title, "artists": ["A"]} for number, title in enumerate(("One", "Two"))]
    lists = [{"id": "7", "name": "Mix", "songs": [{"song": 0}, {"song": 1}]}]
    data = io.BytesIO(archive_of(songs, playlists=lists, likes=[{"song": 1}]))
    with zipfile.ZipFile(data, "a") as file:
        play = {"song": 0, "played_at": f"{DATE.isoformat()}Z", "played_ms": 5000, "playlist": "7"}
        file.writestr("plays.jsonl", json.dumps(play))
    first = add(anna, send(anna, data.getvalue(), "x.homejam"), lists=[0], plays=True)
    assert titles(anna, first["playlist_id"]) == ["Two"]
    with db_session(client) as db:
        create_track(db, settings, VIDEO, "One", "A", with_file=False)
    out = send(anna, data.getvalue(), "x.homejam")
    again = add(anna, out, lists=[0], plays=True)
    assert (again["extended"], again["review"]) == (1, 0)
    assert titles(anna, first["playlist_id"]) == ["One", "Two"]
    with db_session(client) as db:
        assert db.scalars(select(PlayHistory.context_id)).one() == first["playlist_id"]


def test_recordings_with_the_same_name_have_their_own_reviews(
    client: TestClient, client_factory: Clients
) -> None:
    anna = client_factory("anna")
    reviews = set()
    for isrc in ("USRC17607839", "GBDUW0000053"):
        songs = [{"id": 1, "title": "One", "artists": ["A"], "isrc": isrc}]
        result = add(anna, send(anna, archive_of(songs), "x.homejam"), others=True)
        reviews.add(result["review_id"])
    assert len(reviews) == 2


@pytest.mark.parametrize("format_", ["lastfm", "scrobbler", "listenbrainz"])
def test_a_song_that_becomes_private_while_the_history_is_sent(
    client: TestClient, client_factory: Clients, settings: Settings, format_: Any
) -> None:
    anna, ben = client_factory("anna"), client_factory("ben")
    with db_session(client) as db:
        for video, title in ((VIDEO, "Secret"), (OTHER_VIDEO, "Known")):
            track = create_track(db, settings, video, title, "A", with_file=False)
            db.add(PlayHistory(user_id=me(ben), track_id=track.id, played_at=DATE, played_ms=1))
        db.commit()
        found = collect(db, db.get_one(User, me(ben)), ExportChoice(format=format_))
    state = app_for(client).state
    blocks = Exporter(settings, state.sessionmaker, state.copies).write(found)
    # ListenBrainz has no line before the songs.
    data = next(blocks) if format_ != "listenbrainz" else b""
    with db_session(client) as db:
        db.scalars(select(Track).where(Track.youtube_id == VIDEO)).one().private_to = me(anna)
        db.commit()
    data += b"".join(blocks)
    if format_ == "listenbrainz":
        packed = zipfile.ZipFile(io.BytesIO(data))
        data = b"".join(packed.read(name) for name in packed.namelist())
    assert b"Known" in data and b"Secret" not in data


def test_a_cover_that_a_private_song_has_too(
    client: TestClient, client_factory: Clients, settings: Settings
) -> None:
    anna, ben = client_factory("anna"), client_factory("ben")
    make_image(paths.absolute(settings, paths.cover_rel_path("shared", 600)), 600, 600)
    with db_session(client) as db:
        for video, title in ((VIDEO, "One"), (OTHER_VIDEO, "Two")):
            create_track(db, settings, video, title, "A", with_file=False).cover_id = "shared"
        db.commit()
        found = collect(db, db.get_one(User, me(ben)), ExportChoice(format="homejam", songs="all"))
        db.scalars(select(Track).where(Track.youtube_id == VIDEO)).one().private_to = me(anna)
        db.commit()
    state = app_for(client).state
    data = b"".join(Exporter(settings, state.sessionmaker, state.copies).write(found))
    assert "covers/shared.jpg" in zipfile.ZipFile(io.BytesIO(data)).namelist()


# --- songs that are not in the library --------------------------------------------------------------------


def spotify_history(*plays: tuple[str, str, str]) -> bytes:
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as file:
        rows = [
            {
                "ts": ts,
                "ms_played": 100_000,
                "master_metadata_track_name": title,
                "master_metadata_album_artist_name": artist,
                "master_metadata_album_album_name": "Album",
            }
            for artist, title, ts in plays
        ]
        file.writestr(
            "Spotify Extended Streaming History/Streaming_History_Audio_2024_1.json", json.dumps(rows)
        )
        # The other archive has the same play, without the seconds.
        short = [
            {
                "endTime": ts[:16].replace("T", " "),
                "artistName": artist,
                "trackName": title,
                "msPlayed": 99_000,
            }
            for artist, title, ts in plays[:1]
        ]
        file.writestr("Spotify Account Data/StreamingHistory_music_0.json", json.dumps(short))
    return data.getvalue()


def remembered(client: TestClient, user: TestClient) -> list[Heard]:
    with db_session(client) as db:
        return heard_songs(db, me(user))


def test_a_history_is_remembered_whatever_the_library_has(
    client: TestClient, client_factory: Clients, settings: Settings
) -> None:
    anna, bert = client_factory("anna"), client_factory("bert")
    with db_session(client) as db:
        create_track(db, settings, VIDEO, "Here", "A", with_file=False)
        db.commit()
    file = spotify_history(
        ("B", "Gone", "2024-05-06T07:08:09Z"),
        ("B", "Gone", "2024-05-07T07:08:09Z"),
        ("B", "Gone", "2024-06-07T07:08:09Z"),
        ("A", "Here", "2024-06-07T08:08:09Z"),
    )
    out = send(anna, file, "my_spotify_data.zip")
    result = add(anna, out, plays=True)
    assert (result["plays"], result["songs_heard"]) == (1, 2)
    songs = [
        Heard("Gone", "B", {"2024-05": 2, "2024-06": 1}, "Album"),
        Heard("Here", "A", {"2024-06": 1}, "Album"),
    ]
    assert remembered(client, anna) == songs
    # Again, without counting anything twice.
    add(anna, send(anna, file, "again.zip"), plays=True)
    assert remembered(client, anna) == songs
    # Only who wants it, and only for the own account.
    add(bert, send(bert, file, "x.zip"))
    assert remembered(client, bert) == []
    # An export has it. Another account counts it once, although the plays of the library are in it, too.
    _, data = export(anna, format="homejam", plays=True)
    out = send(bert, data, "x.homejam")
    assert out["preview"]["plays"] == 1
    add(bert, out, plays=True)
    songs[1].youtube_id = VIDEO
    assert sorted(remembered(client, bert), key=lambda song: song.title) == songs


def test_an_export_may_only_have_what_was_heard_elsewhere(
    client: TestClient, client_factory: Clients
) -> None:
    anna, bert = client_factory("anna"), client_factory("bert")
    add(
        anna,
        send(anna, spotify_history(("B", "Gone", "2024-05-06T07:08:09Z")), "my_spotify_data.zip"),
        plays=True,
    )
    _, data = export(anna, format="homejam", plays=True)
    out = send(bert, data, "x.homejam")
    assert (out["preview"]["plays"], out["preview"]["plays_known"]) == (1, 0)
    add(bert, out, plays=True)
    assert remembered(client, bert) == remembered(client, anna) != []


def test_a_history_makes_the_explore_page_anew(client: TestClient, client_factory: Clients) -> None:
    anna = client_factory("anna")
    today = utcnow()
    with db_session(client) as db:
        page = ExplorePage(user_id=me(anna), made_at=today, opened_at=today, lists_made_at=today, shown=[])
        page.data = {"songs": [], "artists": []}
        db.add(page)
        db.commit()
    assert anna.get("/api/explore").json()["loading"] is False
    file = spotify_history(("B", "Gone", "2024-05-06T07:08:09Z"))
    add(anna, send(anna, file, "my_spotify_data.zip"), plays=True)
    with db_session(client) as db:
        page = db.get_one(ExplorePage, me(anna))
        assert (page.made_at.date() < today.date(), page.lists_made_at) == (True, None)
