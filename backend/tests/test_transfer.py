"""Merging the library of another server: two real apps, the second one reached through its test client."""

import errno
import hashlib
import json
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from homejam import catalog, paths
from homejam.config import Settings
from homejam.errors import AppError
from homejam.heard import Heard, heard_songs
from homejam.main import create_app
from homejam.models import (
    Album,
    AlbumFavorite,
    ApiToken,
    ArtistFavorite,
    Base,
    Fingerprint,
    HeardSong,
    Like,
    Node,
    NodeSong,
    PlayHistory,
    Playlist,
    PlaylistTrack,
    SpotifyTrackMatch,
    Track,
    TrackDescription,
    User,
    get_server_state,
    utcnow,
)
from homejam.sound import MODELS
from homejam.transfer_receiver import CODE_LIFETIME
from homejam.transfer_sender import (
    _MAX_REFUSALS,
    RefusedError,
    TransferSender,
    answer_of,
    make_snapshot,
    read_code,
)
from tests.databases import new_database
from tests.helpers import create_track, create_user
from tests.test_node_music import FakeNodes
from tests.test_uploads import make_file

LONG_AGO = datetime(2025, 3, 4, 5, 6, 7, 890)
FLAC = {
    "codec": "flac",
    "bitrate_kbps": 900,
    "sample_rate": 44100,
    "bit_depth": 16,
    "channels": 2,
    "size_bytes": 1000,
    "lossless": True,
    "flac": True,
}
OPUS = {**FLAC, "codec": "opus", "bitrate_kbps": 128, "lossless": False, "flac": False}


class Server:
    def __init__(self, folder: Path, name: str, media: Path | None = None) -> None:
        self.url = f"http://localhost:{name}"
        self.settings = Settings(
            data_dir=folder,
            database_url=new_database(),
            media_dir=media,
            public_url=self.url,
            session_secret=f"secret of {name}",
            run_background_tasks=False,
        )
        self.app: FastAPI = create_app(self.settings)
        # Nothing here may ask the real YouTube.
        self.app.state.copies.downloader = None
        self.client = TestClient(self.app, base_url=self.url, headers={"Origin": self.url})

    def db(self) -> Session:
        session: Session = self.app.state.sessionmaker()
        return session

    def login(self, name: str) -> None:
        with self.db() as db:
            create_user(db, name, role="admin")
        answer = self.client.post("/api/auth/login", json={"username": name, "password": "password123"})
        assert answer.status_code == 200

    @property
    def transfer(self) -> dict[str, Any]:
        answer: dict[str, Any] = self.client.get("/api/admin/transfer").json()
        return answer

    @property
    def sender(self) -> TransferSender:
        sender: TransferSender = self.app.state.transfer_sender
        return sender

    def file(self, path: str) -> Path:
        return paths.absolute(self.settings, path)


class Pipe:
    """The connection of the sender, into the test client of the other server."""

    def __init__(self, client: TestClient, token: str) -> None:
        self.client = client
        self.headers = {"Authorization": f"Bearer {token}"}
        self.sent: list[str] = []

    def request(
        self,
        method: str,
        path: str,
        params: dict[str, str] | None = None,
        *,
        data: Any = None,
        file: Path | None = None,
        piece: bytes | None = None,
    ) -> Any:
        body = file.read_bytes() if file is not None else json.dumps(data).encode() if data else piece
        is_json = file is None and piece is None
        headers = {**self.headers, "Content-Type": "application/json"} if is_json else self.headers
        answer = self.client.request(method, path, params=params, content=body, headers=headers)
        if params and "path" in params:
            self.sent.append(params["path"])
        return answer_of(answer.status_code, answer.content)

    def close(self) -> None: ...


@pytest.fixture
def old(tmp_path: Path) -> Iterator[Server]:
    server = Server(tmp_path / "old", "1111")
    with server.client:
        server.login("pablo")
        yield server


@pytest.fixture
def new(tmp_path: Path, old: Server) -> Iterator[Server]:
    server = Server(tmp_path / "new", "2222")
    with server.client:
        server.login("pablo")
        # Without cookies: only the code counts.
        stranger = TestClient(server.app, base_url=server.url)
        old.sender.connect = lambda url, token: Pipe(stranger, token)
        yield server


def connect(old: Server, new: Server) -> dict[str, Any]:
    """Until the admin of the new server has to decide; returns the preview."""
    code = new.client.post("/api/admin/transfer/incoming").json()["code"]
    assert old.client.post("/api/admin/transfer/outgoing", json={"code": code}).status_code == 201
    step(old)
    incoming = new.transfer["incoming"]
    assert incoming["status"] == "review"
    preview: dict[str, Any] = incoming["preview"]
    return preview


def step(old: Server) -> None:
    state = old.sender.state
    assert state is not None
    if state.status != "done":
        old.sender.step(state)


def finish(old: Server, new: Server) -> dict[str, Any]:
    answer = new.client.post("/api/admin/transfer/incoming/start")
    assert answer.status_code == 200, answer.text
    for _ in range(4):
        step(old)
    incoming = new.transfer["incoming"]
    assert incoming["status"] == "done", incoming
    assert old.transfer["outgoing"]["status"] == "done"
    result: dict[str, Any] = incoming["result"]
    return result


def choose(new: Server, **changes: Any) -> dict[str, Any]:
    choices = {**new.transfer["incoming"]["choices"], **changes}
    answer = new.client.put("/api/admin/transfer/incoming/choices", json=choices)
    assert answer.status_code == 200, answer.text
    preview: dict[str, Any] = answer.json()["incoming"]["preview"]
    return preview


def add(server: Server, youtube_id: str, title: str, duration: int = 200, **fields: Any) -> int:
    known = {"artist", "album", "status", "added_by", "with_file", "added_at", "private_to"}
    with server.db() as db:
        track = create_track(
            db, server.settings, youtube_id, title, **{k: v for k, v in fields.items() if k in known}
        )
        track.duration_s = duration
        for name, value in fields.items():
            if name not in known:
                setattr(track, name, value)
        db.commit()
        return track.id


def insert(server: Server, *rows: Base) -> None:
    with server.db() as db:
        db.add_all(rows)
        db.commit()


def playlist(server: Server, name: str, tracks: list[int], owner: int = 1, **fields: Any) -> int:
    now = utcnow()
    with server.db() as db:
        row = Playlist(owner_id=owner, name=name, **{"created_at": now, "updated_at": now, **fields})
        db.add(row)
        db.flush()
        db.add_all(
            PlaylistTrack(playlist_id=row.id, track_id=id, position=index, added_by=owner, added_at=now)
            for index, id in enumerate(tracks)
        )
        db.commit()
        return row.id


def titles(server: Server, playlist_id: int) -> list[str]:
    with server.db() as db:
        rows = db.scalars(
            select(PlaylistTrack)
            .where(PlaylistTrack.playlist_id == playlist_id)
            .order_by(PlaylistTrack.position)
        )
        return [row.track.title for row in rows]


def track_of(server: Server, youtube_id: str) -> Track | None:
    with server.db() as db:
        return db.scalar(select(Track).where(Track.youtube_id == youtube_id, Track.private_to.is_(None)))


# --- the whole way --------------------------------------------------------------------------------------


def test_library_moves_into_one_that_is_in_use(old: Server, new: Server) -> None:
    both_old = add(old, "both0000000", "Both", album="Album")
    only_old = add(
        old, "onlyold0000", "Only old", album="Album", artist="Band", added_at=LONG_AGO, added_by=1
    )
    cover = b"\xff\xd8 cover"
    list_old = playlist(old, "Mix", [only_old, both_old], cover_path="covers/playlist_1.jpg")
    old.file("covers/playlist_1.jpg").write_bytes(cover)
    playlist(old, "Old only", [only_old], description="Hello", visibility="shared", created_at=LONG_AGO)
    played = utcnow() - timedelta(days=3)
    insert(
        old,
        Like(user_id=1, track_id=only_old, created_at=LONG_AGO),
        Like(user_id=1, track_id=both_old, created_at=LONG_AGO),
        PlayHistory(
            user_id=1,
            track_id=only_old,
            played_at=played,
            played_ms=100_000,
            context_type="playlist",
            context_id=list_old,
        ),
        AlbumFavorite(user_id=1, album_id=2, created_at=LONG_AGO),
        HeardSong(user_id=1, key="b\ngone", title="Gone", artist="B", months={"2024-05": 2}),
        ArtistFavorite(user_id=1, artist_id=1, created_at=LONG_AGO, imported={"MPREb_1": 9}),
        TrackDescription(track_id=only_old, text="Loud"),
        Fingerprint(audio_id="onlyold0000", model=MODELS[0].key, vector=b"1234", created_at=LONG_AGO),
        SpotifyTrackMatch(spotify_track_id="s1", youtube_id="onlyold0000", updated_at=LONG_AGO),
        ApiToken(user_id=1, name="Phone", token_hash="x", created_at=LONG_AGO),
    )
    # Other ids than on the other server.
    only_new = add(new, "onlynew0000", "Only new")
    both_new = add(new, "both0000000", "Both, renamed", album="Album")
    list_new = playlist(new, "mix", [only_new, both_new])
    insert(new, Like(user_id=1, track_id=both_new, created_at=utcnow()))

    preview = connect(old, new)
    assert preview["songs"] == {
        "new": 1,
        "new_private": 0,
        "same": 1,
        "kept": 0,
        "replaced": 0,
        "without_audio": 0,
        "left_out": 0,
    }
    assert preview["playlists"] == {"new": 1, "merged": 1, "left_out": 0}
    # Audio and two covers of the new song, and the cover of the playlist.
    assert preview["copy_files"] == 4
    assert preview["accounts"][0]["choice"] == 1
    assert track_of(new, "onlyold0000") is None

    result = finish(old, new)
    assert (result["songs"], result["playlists"], result["playlist_songs"]) == (1, 1, 1)
    assert (result["likes"], result["plays"], result["accounts"]) == (1, 1, [])
    assert titles(new, list_new) == ["Only new", "Both, renamed", "Only old"]
    assert (new.settings.backups_dir / "before-transfer.db").is_file()
    assert not (new.settings.data_dir / "transfer").exists()

    track = track_of(new, "onlyold0000")
    assert track is not None and track.added_at == LONG_AGO and track.added_by == 1
    assert new.client.get(f"/api/tracks/{track.id}/stream").status_code == 200
    assert new.client.get(f"/api/covers/{track.cover_id}").status_code == 200
    found = new.client.get("/api/search", params={"q": "only old"}).json()
    assert [item["id"] for item in found["tracks"]] == [track.id]
    with new.db() as db:
        lists = {row.name: row for row in db.scalars(select(Playlist))}
        assert set(lists) == {"mix", "Old only"}
        assert lists["Old only"].visibility == "shared" and lists["Old only"].description == "Hello"
        assert lists["mix"].cover_path is not None
        assert new.file(lists["mix"].cover_path).read_bytes() == cover
        play = db.scalars(select(PlayHistory)).one()
        assert (play.track_id, play.played_at) == (track.id, played)
        assert (play.context_type, play.context_id) == ("playlist", list_new)
        favorite = db.scalars(select(AlbumFavorite)).one()
        album = db.get(Album, favorite.album_id)
        assert album is not None and album.artist.name == "Band"
        liked = db.scalars(select(ArtistFavorite)).one()
        assert (liked.created_at, liked.imported) == (LONG_AGO, {"MPREb_1": 9})
        assert db.scalars(select(TrackDescription)).one().track_id == track.id
        assert db.scalars(select(Fingerprint)).one().vector == b"1234"
        assert db.scalars(select(SpotifyTrackMatch)).one().youtube_id == "onlyold0000"
        assert db.scalars(select(ApiToken)).all() == []
        assert heard_songs(db, 1) == [Heard("Gone", "B", {"2024-05": 2})]

    # Nothing changed on the old server.
    with old.db() as db:
        assert len(db.scalars(select(Track)).all()) == 2
        assert len(db.scalars(select(ApiToken)).all()) == 1


def test_second_transfer_only_brings_what_is_new(old: Server, new: Server) -> None:
    first = add(old, "first000000", "First")
    mine = playlist(old, "Mix", [first])
    insert(
        old,
        Like(user_id=1, track_id=first, created_at=utcnow()),
        PlayHistory(user_id=1, track_id=first, played_at=utcnow(), played_ms=60_000),
    )
    connect(old, new)
    finish(old, new)
    with new.db() as db:
        copy = db.scalars(select(Playlist)).one()
        copy.name = "Renamed here"
        db.commit()
    second = add(old, "second00000", "Second")
    insert(old, PlaylistTrack(playlist_id=mine, track_id=second, position=1, added_at=utcnow()))

    preview = connect(old, new)
    assert (preview["songs"]["new"], preview["songs"]["same"]) == (1, 1)
    result = finish(old, new)
    assert (result["songs"], result["playlists"], result["playlist_songs"]) == (1, 0, 1)
    assert (result["likes"], result["plays"]) == (0, 0)
    assert titles(new, copy.id) == ["First", "Second"]


# --- the same song with another source ------------------------------------------------------------------


def make_flac(server: Server, youtube_id: str) -> None:
    server.file(paths.original_rel_path(youtube_id)).write_bytes(b"original")
    server.file(paths.flac_rel_path(youtube_id)).write_bytes(b"flac")


def test_lossless_audio_replaces_a_lossy_one(old: Server, new: Server) -> None:
    song = add(old, "flacflac000", "Song (Remastered 2011)", 201, source_audio=FLAC, uploaded=True)
    make_flac(old, "flacflac000")
    worse = add(old, "lossy000000", "Other", source_audio=OPUS)
    mine = playlist(old, "Mix", [song, worse])
    here = add(new, "youtube0000", "Song", 200, source_audio=OPUS)
    better = add(new, "better00000", "Other", source_audio=FLAC)
    insert(new, SpotifyTrackMatch(spotify_track_id="s", youtube_id="youtube0000", updated_at=utcnow()))

    preview = connect(old, new)
    assert (preview["songs"]["replaced"], preview["songs"]["kept"], preview["songs"]["new"]) == (1, 1, 0)
    assert preview["examples"][0] == {
        "title": "Song (Remastered 2011)",
        "artist": "Artist",
        "replaced": True,
        "there": "FLAC",
        "here": "OPUS 128",
    }
    result = finish(old, new)
    assert (result["songs"], result["replaced"]) == (0, 1)
    with new.db() as db:
        track = db.get(Track, here)
        assert track is not None
        # Another audio, but still the same song with its name and cover.
        assert (track.youtube_id, track.title, track.cover_id) == ("flacflac000", "Song", "youtube0000")
        assert track.source_audio == FLAC and track.uploaded
        kept = db.get(Track, better)
        assert kept is not None and kept.youtube_id == "better00000"
        copy = db.scalars(select(Playlist)).one()
        assert db.scalars(select(SpotifyTrackMatch)).one().youtube_id == "flacflac000"
    assert titles(new, copy.id) == ["Song", "Other"]
    assert new.client.get(f"/api/tracks/{here}/stream.flac").content == b"flac"
    assert not new.file(paths.audio_rel_path("youtube0000")).exists()
    assert new.file(paths.cover_rel_path("youtube0000", 600)).exists()
    assert mine


@pytest.mark.parametrize(("choice", "count"), [("here", 1), ("both", 2)])
def test_the_admin_can_keep_the_own_audio_or_have_both(
    old: Server, new: Server, choice: str, count: int
) -> None:
    add(old, "flacflac000", "Song", source_audio=FLAC)
    here = add(new, "youtube0000", "Song", source_audio=OPUS)
    connect(old, new)
    choose(new, same_song=choice)
    finish(old, new)
    with new.db() as db:
        assert len(db.scalars(select(Track)).all()) == count
        track = db.get(Track, here)
        assert track is not None and track.youtube_id == "youtube0000"


def test_a_song_on_two_albums_stays_two_songs(old: Server, new: Server) -> None:
    add(old, "besthits000", "Song", 200, album="Best of")
    add(old, "album000000", "Song", 203, album="Album")
    here = add(new, "youtube0000", "Song", 200, album="Album")
    connect(old, new)
    finish(old, new)
    with new.db() as db:
        found = {track.youtube_id: track.id for track in db.scalars(select(Track))}
    # The one from the same album is the one that is here, although its length fits less.
    assert found == {"youtube0000": here, "besthits000": here + 1}


def test_failed_downloads_and_missing_originals_are_completed(old: Server, new: Server) -> None:
    add(old, "failed00000", "Failed here")
    add(old, "original000", "Without original here", source_audio=FLAC)
    make_flac(old, "original000")
    failed = add(new, "failed00000", "Failed here", status="failed", with_file=False, error_code="x")
    without = add(new, "original000", "Without original here")
    connect(old, new)
    finish(old, new)
    with new.db() as db:
        track = db.get(Track, failed)
        assert track is not None and track.status == "ready" and track.error_code is None
        assert track.cover_id == "failed00000"
    assert new.client.get(f"/api/tracks/{failed}/stream").status_code == 200
    assert new.client.get(f"/api/tracks/{without}/stream.flac").content == b"flac"


def test_songs_without_an_aac_copy_come_too(old: Server, new: Server) -> None:
    """The old server plays them from a music folder, the new one gets the original."""
    add(old, "folder00001", "From a folder", source_audio=FLAC)
    add(old, "folder00002", "Lost", source_audio=FLAC)
    for youtube_id in ("folder00001", "folder00002"):
        old.file(paths.audio_rel_path(youtube_id)).unlink()
    make_file(old.file("audio/fo").parent / "song.flac", seconds=2).rename(
        old.file(paths.original_rel_path("folder00001"))
    )
    connect(old, new)
    step(old)
    choose(new)
    assert finish(old, new)["without_audio"] == 1
    track = track_of(new, "folder00001")
    assert track is not None and track.status == "ready" and track.file_size is None
    assert track_of(new, "folder00002") is None
    for stream in ("stream.flac", "stream"):
        assert new.client.get(f"/api/tracks/{track.id}/{stream}").status_code == 200


def test_songs_that_only_nodes_have_come_too(old: Server, new: Server, tmp_path: Path) -> None:
    nodes = FakeNodes()
    old.app.state.node_music._hub = nodes
    lossless, aac = make_file(tmp_path / "a.flac").read_bytes(), make_file(tmp_path / "a.m4a").read_bytes()
    songs = {
        "moved000001": (FLAC, {"flac": lossless, "aac": aac}),
        "moved000002": ({**OPUS, "codec": "aac"}, {"aac": aac}),
        # Its original is still here (`Copies.make_room`).
        "moved000003": (OPUS, {"aac": aac}),
        "there000001": (FLAC, {"flac": lossless}),
        "gone0000001": (OPUS, {"aac": aac}),
    }
    with old.db() as db:
        db.add(Node(name="Mum", place="Mum", token_hash="x", created_at=utcnow(), last_seen_at=utcnow()))
        db.commit()
    nodes.add(1)
    for audio_id, (audio, files) in songs.items():
        add(old, audio_id, audio_id, uploaded=True, source_audio=audio)
        old.file(paths.audio_rel_path(audio_id)).unlink()
        for kind, data in files.items():
            nodes.songs[1][audio_id, kind] = data
            insert(old, NodeSong(node_id=1, audio_id=audio_id, kind=kind, size=len(data)))
    for audio_id in ("moved000003", "there000001"):
        old.file(paths.original_rel_path(audio_id)).write_bytes(lossless)
    nodes.songs[1].pop(("gone0000001", "aac"))
    assert connect(old, new)["songs"]["without_audio"] == 0

    connection = nodes.connections.pop(1)
    assert new.client.post("/api/admin/transfer/incoming/start").status_code == 200
    for _ in range(_MAX_REFUSALS + 1):
        with pytest.raises(RefusedError, match="transfer_nodes_away") as error:
            step(old)
        assert error.value.is_temporary
    # Everything else is there already.
    assert [file.path for file in new.app.state.transfer_receiver.wanted()] == [
        paths.original_rel_path("moved000001"),
        *(paths.audio_rel_path(name) for name in ("moved000002", "moved000003", "gone0000001")),
    ]
    nodes.connections[1] = connection
    for _ in range(_MAX_REFUSALS - 1):
        with pytest.raises(RefusedError, match="transfer_nodes_away"):
            step(old)
    result = finish_copying(old, new)
    # One that a node cannot bring stays behind in the end.
    assert (result["songs"], result["without_audio"]) == (4, 1)
    for audio_id in ("moved000001", "there000001"):
        track = track_of(new, audio_id)
        assert track is not None and track.source_audio is not None and track.source_audio["flac"]
        assert new.client.get(f"/api/tracks/{track.id}/stream.flac").status_code == 200
    for audio_id in ("moved000001", "moved000002", "moved000003"):
        track = track_of(new, audio_id)
        assert track is not None and new.client.get(f"/api/tracks/{track.id}/stream").status_code == 200
    # The old server keeps nothing of it.
    assert {file.name for file in old.settings.audio_dir.glob("*/*.*")} == {
        "moved000003.original",
        "there000001.original",
    }
    assert list(paths.tmp_dir(old.settings).iterdir()) == []


def test_a_song_that_moves_to_the_nodes_during_the_transfer(old: Server, new: Server, tmp_path: Path) -> None:
    nodes = FakeNodes()
    old.app.state.node_music._hub = nodes
    data = make_file(tmp_path / "a.m4a").read_bytes()
    add(old, "own00000001", "Own", uploaded=True, source_audio={**OPUS, "codec": "aac"}, with_file=False)
    original = old.file(paths.original_rel_path("own00000001"))
    original.parent.mkdir(parents=True, exist_ok=True)
    original.write_bytes(data)
    connect(old, new)
    with old.db() as db:
        db.add(Node(name="Mum", place="Mum", token_hash="x", created_at=utcnow(), last_seen_at=utcnow()))
        db.commit()
    nodes.add(1)
    nodes.songs[1]["own00000001", "aac"] = data
    insert(old, NodeSong(node_id=1, audio_id="own00000001", kind="aac", size=len(data)))
    original.unlink()
    assert finish(old, new)["without_audio"] == 0
    track = track_of(new, "own00000001")
    assert track is not None and new.client.get(f"/api/tracks/{track.id}/stream").status_code == 200


def test_private_aac_upload_with_only_its_original(old: Server, new: Server, tmp_path: Path) -> None:
    audio_id = "private0001"
    add(
        old,
        audio_id,
        "Private upload",
        private_to=1,
        uploaded=True,
        source_audio={**OPUS, "codec": "aac"},
        with_file=False,
    )
    original = old.file(paths.original_rel_path(audio_id))
    original.parent.mkdir(parents=True, exist_ok=True)
    make_file(tmp_path / "song.m4a", comment="private tag").rename(original)
    connect(old, new)
    assert finish(old, new)["without_audio"] == 0
    with new.db() as db:
        track = db.scalars(select(Track)).one()
        assert track.private_to == 1
        response = new.client.get(f"/api/tracks/{track.id}/stream")
    assert response.status_code == 200 and b"private tag" not in response.content
    assert new.file(paths.original_rel_path(audio_id)).read_bytes() == original.read_bytes()


def test_cut_songs_come_with_the_whole_audio(old: Server, new: Server) -> None:
    whole = old.file(paths.audio_rel_path("whole000000"))
    add(old, "cut00000000", "Cut", source_id="whole000000", cut_start_ms=1000, cut_end_ms=3000)
    whole.parent.mkdir(parents=True, exist_ok=True)
    whole.write_bytes(b"whole")
    connect(old, new)
    finish(old, new)
    track = track_of(new, "cut00000000")
    assert track is not None and (track.source_id, track.cut_start_ms) == ("whole000000", 1000)
    assert new.file(paths.audio_rel_path("whole000000")).read_bytes() == b"whole"


# --- accounts and private songs -------------------------------------------------------------------------


def test_accounts_become_the_same_a_new_one_or_stay_behind(old: Server, new: Server) -> None:
    with old.db() as db:
        anna, ben, cleo = (create_user(db, name).id for name in ("anna", "ben", "cleo"))
        db.get_one(User, anna).crossfade_s = 7
        db.commit()
    with new.db() as db:
        other_anna = create_user(db, "Anna").id
    songs = {
        name: add(old, f"{name}private", f"Secret {name}", private_to=owner, added_by=owner)
        for name, owner in {"anna": anna, "ben0": ben, "cleo": cleo}.items()
    }
    shared = add(old, "shared00000", "Shared", added_by=cleo)
    for owner, name in ((anna, "anna"), (ben, "ben0"), (cleo, "cleo")):
        playlist(old, f"List {name}", [songs[name], shared], owner=owner)

    preview = connect(old, new)
    chosen = {account["username"]: account["choice"] for account in preview["accounts"]}
    assert chosen == {"pablo": 1, "anna": other_anna, "ben": "new", "cleo": "new"}
    assert "Secret" not in json.dumps(preview)
    preview = choose(new, users={1: 1, anna: "new", ben: other_anna, cleo: "skip"})
    names = {account["username"]: account["new_name"] for account in preview["accounts"]}
    assert names == {"pablo": None, "anna": "anna-2", "ben": None, "cleo": None}
    assert (preview["songs"]["new_private"], preview["songs"]["left_out"]) == (2, 1)
    assert preview["playlists"]["left_out"] == 1

    result = finish(old, new)
    assert result["accounts"] == ["anna-2"]
    with new.db() as db:
        added = db.scalars(select(User).where(User.username == "anna-2")).one()
        assert (added.role, added.crossfade_s) == ("user", 7)
        private = {track.title: track.private_to for track in db.scalars(select(Track))}
        assert private == {"Secret anna": added.id, "Secret ben0": other_anna, "Shared": None}
        assert db.scalars(select(Track).where(Track.title == "Shared")).one().added_by is None
        lists = {row.name: row.owner_id for row in db.scalars(select(Playlist))}
        assert lists == {"List anna": added.id, "List ben0": other_anna}
    # With the password from the other server.
    stranger = TestClient(new.app, base_url=new.url, headers={"Origin": new.url})
    login = stranger.post("/api/auth/login", json={"username": "anna-2", "password": "password123"})
    assert login.status_code == 200

    # The next time it knows the answers.
    preview = connect(old, new)
    chosen = {account["username"]: account["choice"] for account in preview["accounts"]}
    assert chosen == {"pablo": 1, "anna": added.id, "ben": other_anna, "cleo": "skip"}


def test_the_sending_admin_is_the_receiving_one(tmp_path: Path, old: Server, new: Server) -> None:
    with new.db() as db:
        db.get_one(User, 1).username = "somebody"
        db.commit()
    preview = connect(old, new)
    assert preview["accounts"][0]["choice"] == 1


def test_a_private_song_never_changes_a_shared_one(old: Server, new: Server) -> None:
    add(old, "flacflac000", "Song", source_audio=FLAC, private_to=1)
    add(old, "same0000000", "Same", private_to=1)
    here = add(new, "youtube0000", "Song", source_audio=OPUS)
    same = add(new, "same0000000", "Same")
    connect(old, new)
    finish(old, new)
    with new.db() as db:
        found = {track.id: (track.youtube_id, track.private_to) for track in db.scalars(select(Track))}
    # The better one is kept next to it, only for its user. The same audio is not needed twice.
    assert found == {
        here: ("youtube0000", None),
        same: ("same0000000", None),
        same + 1: ("flacflac000", 1),
    }


def test_two_accounts_with_the_same_private_song_become_one(old: Server, new: Server) -> None:
    with old.db() as db:
        anna = create_user(db, "anna").id
    mine = add(old, "same0000000", "Same", private_to=1)
    hers = add(old, "same0000000", "Same", private_to=anna)
    playlist(old, "Hers", [hers], owner=anna)
    insert(old, Like(user_id=1, track_id=mine, created_at=utcnow()))
    connect(old, new)
    choose(new, users={1: 1, anna: 1})
    finish(old, new)
    with new.db() as db:
        track = db.scalars(select(Track)).one()
        assert track.private_to == 1
        assert titles(new, db.scalars(select(Playlist)).one().id) == ["Same"]


def test_private_playlists_do_not_end_up_in_shared_ones(old: Server, new: Server) -> None:
    song = add(old, "secret00000", "Secret")
    playlist(old, "Mix", [song])
    shared = playlist(new, "Mix", [], visibility="shared")
    connect(old, new)
    finish(old, new)
    assert titles(new, shared) == []
    with new.db() as db:
        assert [row.visibility for row in db.scalars(select(Playlist))] == ["shared", "private"]


def test_borrowed_and_failed_songs_stay_behind(old: Server, new: Server) -> None:
    add(old, "borrowed000", "Borrowed", private_to=1, temporary_until=utcnow())
    add(old, "failed00000", "Failed", status="failed", with_file=False)
    lost = add(old, "lost0000000", "Lost")
    old.file(paths.audio_rel_path("lost0000000")).unlink()
    preview = connect(old, new)
    assert (preview["songs"]["new"], preview["songs"]["without_audio"]) == (0, 2)
    finish(old, new)
    with new.db() as db:
        assert db.scalars(select(Track)).all() == []
    assert lost


# --- interruptions --------------------------------------------------------------------------------------


def test_files_deleted_since_the_snapshot(old: Server, new: Server) -> None:
    add(old, "gone0000000", "Gone")
    add(old, "stays000000", "Stays")
    connect(old, new)
    old.file(paths.audio_rel_path("gone0000000")).unlink()
    result = finish(old, new)
    assert (result["songs"], result["without_audio"]) == (1, 1)
    assert track_of(new, "gone0000000") is None


def test_the_library_changes_while_the_files_are_copied(old: Server, new: Server) -> None:
    add(old, "both0000000", "Both")
    add(old, "more0000000", "More")
    here = add(new, "both0000000", "Both")
    connect(old, new)
    assert new.client.post("/api/admin/transfer/incoming/start").status_code == 200
    # Deleted here after the comparison: now it has to be copied as well.
    assert new.client.delete(f"/api/tracks/{here}").status_code == 204
    for _ in range(4):
        step(old)
    assert new.transfer["incoming"]["status"] == "done"
    assert track_of(new, "both0000000") is not None
    assert new.file(paths.audio_rel_path("both0000000")).is_file()


def test_goes_on_after_a_restart_of_the_new_server(old: Server, new: Server) -> None:
    for number in range(3):
        add(old, f"song{number}000000", f"Song {number}")
    connect(old, new)
    new.client.post("/api/admin/transfer/incoming/start")
    state = old.sender.state
    assert state is not None
    pipe = Pipe(TestClient(new.app, base_url=new.url), state.token)
    path = paths.audio_rel_path("song0000000")
    old.sender._send_file(pipe, path, threading.Event())

    app = create_app(new.settings)
    restarted = TestClient(app, base_url=new.url)
    with restarted:
        pipe = Pipe(restarted, state.token)
        old.sender.connect = lambda url, token: pipe
        progress = pipe.request("GET", "/api/transfer")
        assert (progress["status"], progress["done_files"], progress["total_files"]) == ("copying", 1, 9)
        for _ in range(3):
            step(old)
        assert len(pipe.sent) == 8 and path not in pipe.sent
        assert old.transfer["outgoing"]["status"] == "done"


def test_waits_when_the_other_server_limits_requests(
    old: Server, new: Server, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("homejam.transfer_sender.BUSY_WAIT_S", 0)
    add(old, "song0000000", "Song")
    connect(old, new)
    connection = old.sender.connect
    refused: list[str] = []

    class Limited(Pipe):
        def request(self, method: str, path: str, params: Any = None, **body: Any) -> Any:
            if params and "path" in params and params["path"] not in refused:
                refused.append(params["path"])
                return answer_of(429, b"Too Many Requests")
            return super().request(method, path, params, **body)

    def limited(url: str, token: str) -> Limited:
        pipe = connection(url, token)
        assert isinstance(pipe, Pipe)
        return Limited(pipe.client, token)

    old.sender.connect = limited
    finish(old, new)
    assert len(refused) == 3


def test_cancelling_leaves_the_library_as_it_was(old: Server, new: Server) -> None:
    add(old, "song0000000", "Song")
    connect(old, new)
    new.client.post("/api/admin/transfer/incoming/start")
    assert new.client.post("/api/admin/transfer/incoming").json()["error"]["code"] == "transfer_active"
    assert new.client.delete("/api/admin/transfer/incoming").status_code == 204
    assert new.transfer == {"incoming": None, "outgoing": None}
    assert not (new.settings.data_dir / "transfer").exists()
    # The code is worth nothing any more.
    state = old.sender.state
    assert state is not None
    old.sender._run(state, threading.Event())
    assert old.transfer["outgoing"]["error_code"] == "invalid_transfer_token"
    with old.db() as db:
        assert state.token == "" and "bt_" not in (get_server_state(db, "transfer_outgoing") or "")


def test_a_failed_merge_changes_nothing_and_can_be_repeated(
    old: Server, new: Server, monkeypatch: pytest.MonkeyPatch
) -> None:
    song = add(old, "song0000000", "Song")
    playlist(old, "Mix", [song])
    connect(old, new)

    def broken(self: Any) -> None:
        raise RuntimeError("broken")

    with monkeypatch.context() as patch:
        patch.setattr("homejam.transfer._Merge._add_knowledge", broken)
        new.client.post("/api/admin/transfer/incoming/start")
        step(old)
    incoming = new.transfer["incoming"]
    assert (incoming["status"], incoming["error_code"]) == ("failed", "unknown_error")
    with new.db() as db:
        assert db.scalars(select(Track)).all() == [] and db.scalars(select(Playlist)).all() == []
    finish(old, new)
    assert track_of(new, "song0000000") is not None


def test_not_enough_space(old: Server, new: Server, monkeypatch: pytest.MonkeyPatch) -> None:
    add(old, "song0000000", "Song")
    connect(old, new)
    monkeypatch.setattr("homejam.paths.has_space", lambda settings, incoming=0, covers=0: incoming == 0)
    answer = new.client.post("/api/admin/transfer/incoming/start")
    assert (answer.status_code, answer.json()["error"]["code"]) == (507, "storage_full")
    assert new.transfer["incoming"]["status"] == "review"


# --- what the other server may do -----------------------------------------------------------------------


def test_the_snapshot_has_no_secrets(old: Server, tmp_path: Path) -> None:
    insert(old, ApiToken(user_id=1, name="Phone", token_hash="secret-hash", created_at=utcnow()))
    file = tmp_path / "snapshot.db"
    make_snapshot(old.app.state.engine, old.settings, 1, file)
    content = file.read_bytes()
    assert b"secret-hash" not in content
    with closing(sqlite3.connect(file)) as db:
        assert db.execute("SELECT count(*) FROM sessions").fetchone() == (0,)
        assert db.execute("SELECT count(*) FROM users").fetchone() == (1,)


def test_only_files_the_new_server_asked_for_are_taken(old: Server, new: Server) -> None:
    add(old, "song0000000", "Song")
    code = new.client.post("/api/admin/transfer/incoming").json()["code"]
    pipe = Pipe(TestClient(new.app, base_url=new.url), code.split("#")[1])
    evil = old.settings.data_dir / "evil"
    evil.write_bytes(b"evil")
    for path in ("../evil", "homejam.db", "cookies.txt", paths.audio_rel_path("song0000000")):
        pipe.request("PUT", "/api/transfer/files", {"path": path, "sha256": "0" * 64}, file=evil)
    assert not (new.settings.data_dir / "transfer").exists()
    assert not (new.settings.data_dir / "cookies.txt").exists()


def test_the_old_server_only_sends_media(old: Server, new: Server) -> None:
    code = new.client.post("/api/admin/transfer/incoming").json()["code"]
    old.client.post("/api/admin/transfer/outgoing", json={"code": code})
    for path in ("homejam.db", "cookies.txt", "audio/../homejam.db", "/etc/passwd"):
        with pytest.raises(Exception, match="transfer_invalid"):
            old.sender._send_file(Pipe(new.client, "x"), path, threading.Event())


@pytest.mark.parametrize(
    ("statement", "status", "error"),
    [
        ("UPDATE alembic_version SET version_num = '9999'", 409, "transfer_too_new"),
        ("CREATE TRIGGER t AFTER INSERT ON users BEGIN DELETE FROM tracks; END", 400, "transfer_invalid"),
        ("UPDATE tracks SET youtube_id = '../../evil'", 400, "transfer_invalid"),
        ("DROP TABLE transfer_files", 400, "transfer_invalid"),
    ],
)
def test_strange_libraries_are_refused(
    old: Server, new: Server, tmp_path: Path, statement: str, status: int, error: str
) -> None:
    add(old, "song0000000", "Song")
    file = tmp_path / "snapshot.db"
    make_snapshot(old.app.state.engine, old.settings, 1, file)
    with closing(sqlite3.connect(file)) as db:
        db.execute(statement)
        db.commit()
    code = new.client.post("/api/admin/transfer/incoming").json()["code"]
    token = code.split("#")[1]
    digest = hashlib.sha256(file.read_bytes()).hexdigest()
    answer = new.client.put(
        "/api/transfer/library",
        params={"sha256": digest},
        content=file.read_bytes(),
        headers={"Authorization": f"Bearer {token}"},
    )
    assert (answer.status_code, answer.json()["error"]["code"]) == (status, error)
    assert new.transfer["incoming"]["status"] == "waiting"


def test_the_code_needs_an_admin_and_expires(old: Server, new: Server) -> None:
    code = new.client.post("/api/admin/transfer/incoming").json()["code"]
    pipe = Pipe(TestClient(new.app, base_url=new.url), code.split("#")[1])
    assert pipe.request("GET", "/api/transfer")["status"] == "waiting"
    with pytest.raises(Exception, match="invalid_transfer_token"):
        Pipe(new.client, "bt_" + "x" * 43).request("GET", "/api/transfer")
    state = new.app.state.transfer_receiver.state
    state.created_at -= CODE_LIFETIME * 2
    with pytest.raises(Exception, match="invalid_transfer_token"):
        pipe.request("GET", "/api/transfer")
    assert new.transfer["incoming"]["expired"]
    state.created_at = utcnow()
    with new.db() as db:
        db.get_one(User, 1).role = "user"
        db.commit()
    with pytest.raises(Exception, match="invalid_transfer_token"):
        pipe.request("GET", "/api/transfer")
    assert new.client.get("/api/admin/transfer").status_code == 403


TOKEN = "bt_" + "a" * 43


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        (f" https://Music.example.com/#{TOKEN}\n", ("https://music.example.com", TOKEN)),
        (f"https://music.example.com:8443#{TOKEN}", ("https://music.example.com:8443", TOKEN)),
        (f"http://localhost:8000/#{TOKEN}", ("http://localhost:8000", TOKEN)),
        (f"http://music.example.com/#{TOKEN}", None),
        (f"https://music.example.com/path/#{TOKEN}", None),
        (f"https://user@music.example.com/#{TOKEN}", None),
        ("https://music.example.com/#bt_short", None),
        (TOKEN, None),
    ],
)
def test_read_code(code: str, expected: tuple[str, str] | None) -> None:
    if expected is not None:
        assert read_code(code) == expected
    else:
        with pytest.raises(Exception, match="no code"):
            read_code(code)


def test_wrong_codes_are_told_at_once(old: Server, new: Server) -> None:
    def send(code: str) -> str:
        answer = old.client.post("/api/admin/transfer/outgoing", json={"code": code})
        error: str = answer.json()["error"]["code"]
        return error

    assert send("nonsense") == "invalid_transfer_code"
    assert send(f"{old.url}/#{TOKEN}") == "transfer_to_itself"
    assert send(f"{new.url}/#{TOKEN}") == "invalid_transfer_token"

    def unreachable(url: str, token: str) -> Pipe:
        raise OSError

    old.sender.connect = unreachable
    assert old.transfer["outgoing"] is None


@pytest.mark.parametrize("status", [200, 302, 404])
def test_something_else_at_the_address(status: int) -> None:
    if status == 200:
        assert answer_of(status, b"<html>") is None
        return
    with pytest.raises(Exception, match="transfer_not_supported"):
        answer_of(status, b"<html>")


@pytest.mark.parametrize(("status", "error"), [(413, "transfer_proxy"), (403, "transfer_proxy"), (502, None)])
def test_a_proxy_in_front_of_the_other_server(status: int, error: str | None) -> None:
    with pytest.raises(RefusedError if error else OSError) as caught:
        answer_of(status, b"<html>")
    assert not isinstance(caught.value, RefusedError) or caught.value.code == error


# --- disks and connections that fail --------------------------------------------------------------------


def run(old: Server) -> dict[str, Any]:
    """The loop of the sender, until it would wait for the first time."""

    class Once(threading.Event):
        def wait(self, timeout: float | None = None) -> bool:
            self.set()
            return True

    state = old.sender.state
    assert state is not None
    old.sender._run(state, Once())
    outgoing: dict[str, Any] = old.transfer["outgoing"]
    return outgoing


def begin(old: Server, new: Server) -> None:
    code = new.client.post("/api/admin/transfer/incoming").json()["code"]
    assert old.client.post("/api/admin/transfer/outgoing", json={"code": code}).status_code == 201


@pytest.mark.parametrize(
    ("code", "error", "shown"),
    [
        (sqlite3.SQLITE_IOERR, "storage_failed", "storage_failed"),
        (sqlite3.SQLITE_CANTOPEN, "storage_failed", "storage_failed"),
        (sqlite3.SQLITE_FULL, "storage_full", "transfer_receiver_full"),
    ],
)
def test_a_broken_disk_is_not_a_broken_library(
    old: Server, new: Server, monkeypatch: pytest.MonkeyPatch, code: int, error: str, shown: str
) -> None:
    add(old, "song0000000", "Song")
    begin(old, new)

    def broken(engine: Any, file: Path) -> None:
        exc = sqlite3.OperationalError("disk I/O error")
        exc.sqlite_errorcode = code | (3 << 8)
        raise OperationalError("CREATE TABLE", None, exc)

    with monkeypatch.context() as patch:
        patch.setattr("homejam.transfer.renew_file", broken)
        outgoing = run(old)
    # Both sides know why, and the sender goes on.
    assert (outgoing["status"], outgoing["error_code"], outgoing["offline"]) == ("preparing", shown, False)
    incoming = new.transfer["incoming"]
    assert (incoming["status"], incoming["error_code"]) == ("waiting", error)
    step(old)
    incoming = new.transfer["incoming"]
    assert (incoming["status"], incoming["error_code"]) == ("review", None)
    finish(old, new)


def test_the_database_stays_next_to_the_own_one(tmp_path: Path, old: Server) -> None:
    """The audio may lie on a network drive, where SQLite does not work."""
    add(old, "song0000000", "Song")
    split = Server(tmp_path / "fast", "3333", tmp_path / "large")
    with split.client:
        split.login("pablo")
        old.sender.connect = lambda url, token: Pipe(TestClient(split.app, base_url=split.url), token)
        connect(old, split)
        assert [file.name for file in (tmp_path / "large").rglob("*.db")] == []
        assert (tmp_path / "fast/transfer-library/incoming/library.db").is_file()
        finish(old, split)
        assert not (tmp_path / "fast/transfer-library/incoming").exists()
        assert not (tmp_path / "large/transfer").exists()


def test_a_refused_library_can_be_sent_again_with_the_same_code(
    old: Server, new: Server, monkeypatch: pytest.MonkeyPatch
) -> None:
    add(old, "song0000000", "Song")
    begin(old, new)
    assert old.client.post("/api/admin/transfer/outgoing/retry").status_code == 409

    def newer(engine: Any, file: Path) -> None:
        raise AppError(409, "transfer_too_new", "Newer")

    with monkeypatch.context() as patch:
        patch.setattr("homejam.transfer_receiver.prepare_snapshot", newer)
        outgoing = run(old)
    assert (outgoing["status"], outgoing["error_code"]) == ("failed", "transfer_too_new")
    assert outgoing["can_retry"] and "token" not in outgoing
    assert new.transfer["incoming"]["error_code"] == "transfer_too_new"
    answer = old.client.post("/api/admin/transfer/outgoing/retry")
    assert answer.json()["outgoing"]["status"] == "connecting"
    step(old)
    finish(old, new)
    state = old.sender.state
    assert state is not None and state.token == ""


def test_the_own_disk_is_not_the_other_server(
    old: Server, new: Server, monkeypatch: pytest.MonkeyPatch
) -> None:
    add(old, "song0000000", "Song")
    begin(old, new)

    def full(*args: Any) -> None:
        raise OSError(errno.ENOSPC, "No space")

    with monkeypatch.context() as patch:
        patch.setattr("homejam.transfer_sender.make_snapshot", full)
        outgoing = run(old)
    assert (outgoing["offline"], outgoing["error_code"]) == (False, "transfer_sender_storage")
    step(old)
    new.client.post("/api/admin/transfer/incoming/start")
    # The disk with the music is gone: not every song was deleted.
    away = old.settings.audio_dir.rename(old.settings.data_dir / "away")
    outgoing = run(old)
    assert (outgoing["status"], outgoing["error_code"]) == ("copying", "transfer_sender_storage")
    assert new.app.state.transfer_receiver.state.missing == []
    away.rename(old.settings.audio_dir)
    assert finish_copying(old, new)["without_audio"] == 0


def finish_copying(old: Server, new: Server) -> dict[str, Any]:
    for _ in range(4):
        step(old)
    incoming = new.transfer["incoming"]
    assert incoming["status"] == "done", incoming
    result: dict[str, Any] = incoming["result"]
    return result


def test_an_unreadable_file_does_not_stop_the_others(
    old: Server, new: Server, monkeypatch: pytest.MonkeyPatch
) -> None:
    add(old, "bad00000000", "Bad")
    add(old, "good0000000", "Good")
    connect(old, new)

    def read(file: Path) -> str:
        if file.name == "bad00000000.m4a":
            raise OSError(errno.EIO, "Input/output error")
        return hashlib.sha256(file.read_bytes()).hexdigest()

    monkeypatch.setattr("homejam.transfer_sender._sha256", read)
    result = finish(old, new)
    assert (result["songs"], result["without_audio"]) == (1, 1)


@pytest.fixture
def small_parts(monkeypatch: pytest.MonkeyPatch) -> int:
    monkeypatch.setattr("homejam.transfer_sender._MIN_PART", 1)
    monkeypatch.setattr("homejam.transfer_receiver.PART_BYTES", 40_000)
    return 40_000


def test_large_files_come_in_parts_and_go_on_after_an_interruption(
    old: Server, new: Server, small_parts: int
) -> None:
    add(old, "large000000", "Large")
    large = paths.audio_rel_path("large000000")
    content = bytes(range(256)) * 700
    old.file(large).write_bytes(content)
    connection = old.sender.connect
    puts: list[tuple[str | None, int]] = []
    lost = 0

    class Flaky(Pipe):
        def request(self, method: str, path: str, params: Any = None, **body: Any) -> Any:
            nonlocal lost
            answer = super().request(method, path, params, **body)
            if method == "PUT" and path.endswith("/parts"):
                assert len(body["piece"]) <= small_parts
                puts.append((params.get("path"), int(params["offset"])))
                # The piece arrived, the answer did not.
                if len(puts) % 2 == 0:
                    lost += 1
                    raise OSError("connection lost")
            return answer

    def flaky(url: str, token: str) -> Flaky:
        pipe = connection(url, token)
        assert isinstance(pipe, Pipe)
        return Flaky(pipe.client, token)

    old.sender.connect = flaky
    begin(old, new)
    for _ in range(30):
        if new.transfer["incoming"]["status"] == "review":
            break
        assert run(old)["status"] != "failed"
    assert new.client.post("/api/admin/transfer/incoming/start").status_code == 200
    for _ in range(30):
        if run(old)["status"] == "done":
            break
    assert new.transfer["incoming"]["status"] == "done"
    assert new.file(large).read_bytes() == content
    assert lost > 2
    # No piece was sent twice, neither of the library nor of the song.
    assert len(puts) == len(set(puts))
    assert [offset for name, offset in puts if name == large] == list(range(0, len(content), small_parts))


def test_parts_that_do_not_fit_are_thrown_away(old: Server, new: Server, small_parts: int) -> None:
    add(old, "large000000", "Large")
    path = paths.audio_rel_path("large000000")
    content = b"x" * 100_000
    old.file(path).write_bytes(content)
    connect(old, new)
    new.client.post("/api/admin/transfer/incoming/start")
    state = old.sender.state
    assert state is not None
    pipe = Pipe(TestClient(new.app, base_url=new.url), state.token)
    params = {"path": path, "size": "100000", "sha256": hashlib.sha256(content).hexdigest()}

    def put(offset: int, piece: bytes) -> int:
        answer = pipe.request("PUT", "/api/transfer/parts", {**params, "offset": str(offset)}, piece=piece)
        received: int = answer["received"]
        return received

    # A gap, and an answer that got lost: the right place to go on.
    assert put(40_000, b"x" * 40_000) == 0
    assert put(0, b"x" * 40_000) == 40_000
    assert put(0, b"x" * 40_000) == 40_000
    assert pipe.request("GET", "/api/transfer/parts", params) == {"received": 40_000}
    assert put(40_000, b"y" * 40_000) == 80_000
    with pytest.raises(RefusedError, match="upload_incomplete"):
        put(80_000, b"x" * 20_000)
    assert pipe.request("GET", "/api/transfer/parts", params) == {"received": 0}
    # Nobody asked for it.
    params["path"] = "../evil"
    assert put(0, b"evil") == 100_000
    finish_copying(old, new)
    assert new.file(path).read_bytes() == content


def test_servers_that_only_know_whole_files(old: Server, new: Server, small_parts: int) -> None:
    add(old, "large000000", "Large")
    old.file(paths.audio_rel_path("large000000")).write_bytes(b"x" * 100_000)
    connection = old.sender.connect
    targets: set[str] = set()

    class Older(Pipe):
        def request(self, method: str, path: str, params: Any = None, **body: Any) -> Any:
            targets.add(path)
            answer = super().request(method, path, params, **body)
            if path == "/api/transfer":
                del answer["part_bytes"]
            return answer

    def older(url: str, token: str) -> Older:
        pipe = connection(url, token)
        assert isinstance(pipe, Pipe)
        return Older(pipe.client, token)

    old.sender.connect = older
    connect(old, new)
    finish(old, new)
    assert "/api/transfer/parts" not in targets


def test_songs_keep_all_their_artists(old: Server, new: Server) -> None:
    song = add(old, "aa000000001", "Together", artist="Anna")
    with old.db() as db:
        track = db.get(Track, song)
        assert track is not None
        catalog.set_guests(db, track, ["Bert", "Cleo"])
        db.commit()
    connect(old, new)
    finish(old, new)
    with new.db() as db:
        track = db.scalars(select(Track)).one()
        assert (track.artist_names, track.needs_guests) == ("Anna, Bert, Cleo", False)
        assert catalog.search_track_ids(db, 1, "cleo", 5) == [track.id]
