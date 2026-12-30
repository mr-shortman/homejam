"""Songs on nodes: what goes where, how it comes back, and who sends it to the listeners."""

import asyncio
import hashlib
import json
import os
import threading
import time
from collections.abc import AsyncIterator, Callable, Coroutine
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from homejam import media, paths
from homejam.config import Settings
from homejam.copies import set_music_limit
from homejam.models import LibraryFile, Node, NodeSong, PlayHistory, Track, utcnow
from homejam.node_music import (
    Copy,
    Elsewhere,
    NodeMusic,
    _reach,
    copies_by_place,
    plan,
    signature,
    song_files,
)
from homejam.nodes import Answer, Report
from tests.fakes import FakeDownloader, fake_video
from tests.helpers import create_track, db_session
from tests.media_helpers import make_tone
from tests.test_uploads import make_file, run_worker, upload

GB = 1024**3
STORAGE = {"total_bytes": 10 * GB, "free_bytes": GB, "used_bytes": 0}
FLAC = {"codec": "flac", "bitrate_kbps": 900, "size_bytes": 5000, "lossless": True, "flac": True}


class FakeNodes:
    """The hub with nodes that keep everything in memory."""

    def __init__(self) -> None:
        self.reports: dict[int, Report] = {}
        self.songs: dict[int, dict[tuple[str, str], bytes]] = {}
        self.library: dict[int, dict[tuple[str, str], bytes]] = {}
        self.connections: dict[int, object] = {}
        self.keys: dict[int, str] = {}
        self.dropped: list[tuple[str, bool]] = []
        self.asked: list[str] = []
        self.damages = False
        self.loop = asyncio.new_event_loop()
        self.lock = threading.Lock()

    def add(self, node_id: int, *, url: str | None = None, free: int = GB, **music: Any) -> None:
        self.songs.setdefault(node_id, {})
        self.library.setdefault(node_id, {})
        storage = {"total_bytes": 10 * GB, "free_bytes": free, "used_bytes": 0}
        values = {"takes": "all", "storage": storage, "url": url, **music}
        self.reports[node_id] = Report.model_validate({"version": "1", "up_mbit": 100, "music": values})
        self.connections[node_id] = object()

    def report_of(self, node_id: int) -> Report | None:
        return self.reports.get(node_id)

    def alive(self, node_id: int) -> bool:
        return node_id in self.connections

    def connection_of(self, node_id: int) -> object | None:
        return self.connections.get(node_id)

    def publish(self) -> None:
        pass

    def tell_listeners(self) -> None:
        pass

    def close(self, answer: Answer) -> None:
        answer.close()

    def run(self, work: Coroutine[Any, Any, Any], timeout: float) -> Any:
        # A transfer asks from several threads.
        with self.lock:
            return self.loop.run_until_complete(work)

    async def request(
        self, node_id: int, op: str, *, body: Any = None, backup: bool, **values: Any
    ) -> Answer:
        assert not backup
        self.asked.append(op)
        songs, library = self.songs[node_id], self.library[node_id]
        key = (values.get("name", ""), values.get("kind", ""))
        status, data = 200, b""
        if op == "music_list":
            data = json.dumps([[*key, len(song)] for key, song in songs.items()]).encode()
        elif op == "music_find":
            found = [[*key, len(song)] for key, song in library.items() if key[0] in values["ids"]]
            data = json.dumps(found).encode()
        elif op == "music_put":
            content = b"".join([chunk async for chunk in body])
            assert hashlib.sha256(content).hexdigest() == values["sha256"] and values["path"].count("/") == 2
            songs[key] = content
        elif op == "music_get":
            data = songs.get(key) or library.get(key) or b""
            data = data[:-1] + b"?" if self.damages and data else data
            status = 200 if data else 404
        elif op == "music_drop":
            status = 200 if songs.pop(key, None) is not None else 404
            self.dropped.append((key[0], values["forget"]))
        elif op == "music_key":
            self.keys[node_id] = values["key"]

        async def chunks() -> AsyncIterator[bytes]:
            for start in range(0, len(data), 1000):
                yield data[start : start + 1000]

        return Answer(status, len(data), chunks(), lambda: None)


@pytest.fixture
def nodes(app: FastAPI, settings: Settings, admin_client: TestClient) -> FakeNodes:
    fake = FakeNodes()
    app.state.node_music._hub = fake
    app.state.node_music.answer_of = lambda url, path: signature(
        fake.keys[1 if url.endswith("one.example") else 2], path.removeprefix("/")
    )
    return fake


@pytest.fixture
def music(app: FastAPI, nodes: FakeNodes) -> NodeMusic:
    found: NodeMusic = app.state.node_music
    return found


def add_node(client: TestClient, place: str = "Mum", **values: Any) -> int:
    with db_session(client) as db:
        node = Node(
            name=place or "NAS",
            place=place,
            token_hash=os.urandom(8).hex(),
            created_at=utcnow(),
            last_seen_at=utcnow(),
            **values,
        )
        db.add(node)
        db.commit()
        return node.id


def add_song(client: TestClient, settings: Settings, audio_id: str, *, plays: int = 0, **values: Any) -> int:
    with db_session(client) as db:
        track = create_track(db, settings, audio_id, audio_id)
        file = paths.absolute(settings, paths.audio_rel_path(audio_id))
        file.write_bytes(audio_id.encode() * 200)
        for name, value in values.items():
            setattr(track, name, value)
        for _ in range(plays):
            db.add(PlayHistory(user_id=1, track_id=track.id, played_at=utcnow(), played_ms=1000))
        db.commit()
        return track.id


def aac(settings: Settings, audio_id: str) -> Path:
    return paths.absolute(settings, paths.audio_rel_path(audio_id))


# --- what goes where ----------------------------------------------------------------------------------------


def names(result: tuple[list[Copy], list[tuple[str, str]]]) -> tuple[list[str], list[str]]:
    return [copy.audio_id for copy in result[0]], [key[0] for key in result[1]]


def test_the_most_important_songs_come_first() -> None:
    songs = [
        Copy("rest", "aac", 10),
        Copy("played", "aac", 10, plays=3),
        Copy("own", "aac", 10, own=True),
        Copy("own-second", "aac", 10, own=True),
    ]
    others = {
        ("rest", "aac"): Elsewhere(1),
        ("own-second", "aac"): Elsewhere(1),
        ("played", "aac"): Elsewhere(1),
    }

    def choose(
        free: int = 100, delivers: bool = True, takes: str = "all", ours: Any = None, **held: int
    ) -> Any:
        kept = {(name.replace("_", "-"), "aac"): size for name, size in held.items()}
        return names(plan(songs, kept, ours or kept, others, free, delivers=delivers, takes=takes))

    assert choose() == (["own", "played", "own-second", "rest"], [])
    # Nobody can hear it from there, so a third copy is worth nothing.
    assert choose(delivers=False) == (["own", "own-second"], [])
    assert choose(takes="own") == (["own", "own-second"], [])
    assert choose(free=25) == (["own", "played"], [])
    # Only what is less important makes room.
    assert choose(free=0, rest=10) == (["own"], ["rest"])
    assert choose(free=0, rest=10, own_second=10) == (["own", "played"], ["rest", "own-second"])
    assert choose(free=0, own=10) == ([], [])
    # Nor does anything that somebody else has put there.
    assert choose(free=0, ours=[("own", "aac")], rest=10) == ([], [])
    # Nor what the server does not have any more. The next one makes room instead.
    held = {("rest", "aac"): 10, ("own-second", "aac"): 10}
    for only_there, expected in (("rest", (["own"], ["own-second"])), ("own-second", (["own"], ["rest"]))):
        chosen = plan(
            songs,
            held,
            held,
            others,
            0,
            delivers=True,
            takes="all",
            is_spare=(held.keys() - {(only_there, "aac")}).__contains__,
        )
        assert names(chosen) == expected


def test_two_nodes_do_not_take_away_from_each_other(
    admin_client: TestClient, settings: Settings, nodes: FakeNodes, music: NodeMusic
) -> None:
    for name in ("song0000001", "song0000002", "song0000003"):
        add_song(admin_client, settings, name)
    first, second = add_node(admin_client, "Mum"), add_node(admin_client, "Anna")
    nodes.add(first, free=5000)
    nodes.add(second, free=5000)
    for _ in range(3):
        music.step()
    # Each has room for two, and every song has a place.
    held = [set(songs) for songs in nodes.songs.values()]
    assert [len(songs) for songs in held] == [2, 1] and len(held[0] | held[1]) == 3
    assert nodes.dropped == []


def test_copies_follow_the_library(
    admin_client: TestClient, settings: Settings, nodes: FakeNodes, music: NodeMusic
) -> None:
    c = admin_client
    song = add_song(c, settings, "song0000001")
    secret = add_song(c, settings, "secret00001")
    add_song(c, settings, "private0001", private_to=1)
    node = add_node(c)
    nodes.add(node)
    music.step()
    assert set(nodes.songs[node]) == {("song0000001", "aac"), ("secret00001", "aac")}
    assert nodes.songs[node]["song0000001", "aac"] == aac(settings, "song0000001").read_bytes()
    shown = c.get("/api/nodes").json()["nodes"][0]
    assert shown["keeps_music"]
    # What is private now must not stay with somebody else. What was deleted waits there.
    with db_session(c) as db:
        track = db.get(Track, secret)
        assert track is not None
        track.private_to = 1
        db.commit()
    assert c.delete(f"/api/tracks/{song}").status_code == 204
    add_song(c, settings, "other000001")
    music.step()
    assert set(nodes.songs[node]) == {("other000001", "aac")}
    assert sorted(nodes.dropped) == [("secret00001", True), ("song0000001", False)]
    # Somebody deleted a file on the node: it says so after the next connection.
    nodes.songs[node].clear()
    nodes.connections[node] = object()
    music.step()
    assert set(nodes.songs[node]) == {("other000001", "aac")}
    # An admin does not want it any more.
    c.patch(f"/api/nodes/{node}", json={"keeps_music": False})
    add_song(c, settings, "other000002")
    music.step()
    assert len(nodes.songs[node]) == 1


def test_a_node_with_the_collection_of_another_server(
    admin_client: TestClient, settings: Settings, nodes: FakeNodes, music: NodeMusic
) -> None:
    c = admin_client
    song = add_song(c, settings, "song0000001")
    node = add_node(c)
    nodes.add(node)
    nodes.songs[node] = {("theirs00001", "aac"): b"theirs", ("song0000001", "aac"): b"the same song"}
    music.step()
    with db_session(c) as db:
        # What both have is a copy, and is not sent again.
        assert copies_by_place(db)["song0000001", "aac"] == 1
    assert "music_put" not in nodes.asked
    assert c.delete(f"/api/tracks/{song}").status_code == 204
    add_song(c, settings, "other000001")
    music.step()
    assert nodes.dropped == [] and len(nodes.songs[node]) == 3


def test_nothing_is_loaded_while_the_disk_is_gone(
    app: FastAPI, admin_client: TestClient, settings: Settings, nodes: FakeNodes
) -> None:
    song = add_song(admin_client, settings, "dQw4w9WgXcQ")
    app.state.downloader.videos["dQw4w9WgXcQ"] = fake_video("dQw4w9WgXcQ")
    aac(settings, "dQw4w9WgXcQ").unlink()
    (settings.audio_dir / ".homejam").unlink()
    assert admin_client.get(f"/api/tracks/{song}/stream").status_code == 404
    assert app.state.downloader.calls == []


def offloaded_upload(
    app: FastAPI, client: TestClient, settings: Settings, nodes: FakeNodes, name: str = "Own.flac"
) -> dict[str, Any]:
    """A file of a user that only two nodes have."""
    upload(client, make_file(settings.data_dir.parent / name, seconds=3, title="Own"))
    client.post("/api/uploads/import", json={"private": False})
    run_worker(client)
    for place in ("Mum", "Anna"):
        nodes.add(add_node(client, place))
    app.state.node_music.step()
    own: dict[str, Any] = client.get("/api/tracks").json()["items"][0]
    with db_session(client) as db:
        set_music_limit(db, 0.0000001)
        db.commit()
    for file in files_of(settings, own["youtube_id"]):
        os.utime(file, (1000, 1000))
    app.state.copies.tidy()
    assert files_of(settings, own["youtube_id"]) == []
    return own


def files_of(settings: Settings, audio_id: str) -> list[Path]:
    return [file for file in settings.media_root.rglob(f"*{audio_id}*") if file.suffix != ".jpg"]


def test_the_last_copy_comes_back_before_a_song_becomes_private(
    app: FastAPI, admin_client: TestClient, settings: Settings, nodes: FakeNodes, music: NodeMusic
) -> None:
    c = admin_client
    own = offloaded_upload(app, c, settings, nodes)
    url, audio_id = f"/api/tracks/{own['id']}", own["youtube_id"]
    lossless = nodes.songs[1][audio_id, "flac"]
    connections = dict(nodes.connections)
    nodes.connections.clear()
    refused = c.put(f"{url}/visibility", json={"private": True})
    assert (refused.status_code, refused.json()["error"]["code"]) == (503, "track_on_nodes")
    assert not c.get(url).json()["private"]
    nodes.connections.update(connections)
    assert c.put(f"{url}/visibility", json={"private": True}).json()["private"]
    music.step()
    assert nodes.songs == {1: {}, 2: {}} and {forget for _, forget in nodes.dropped} == {True}
    assert c.get(f"{url}/stream.flac").content == lossless and c.get(f"{url}/stream").status_code == 200


def test_a_private_song_waits_on_the_node_until_the_server_has_it(
    app: FastAPI, admin_client: TestClient, settings: Settings, nodes: FakeNodes, music: NodeMusic
) -> None:
    """It became private in another way, or its file was lost right then."""
    c = admin_client
    own = offloaded_upload(app, c, settings, nodes)
    with db_session(c) as db:
        db.get_one(Track, own["id"]).private_to = 1
        db.commit()
    nodes.damages = True
    music.step()
    assert nodes.dropped == [] and len(nodes.songs[1]) == len(nodes.songs[2]) == 1
    with db_session(c) as db:
        db.get_one(Node, 2).place = "Mum"
        db.commit()
        assert music.only_copies(db, db.get_one(Node, 1)) == 1
    nodes.damages = False
    music.step()
    assert nodes.songs == {1: {}, 2: {}}
    assert c.get(f"/api/tracks/{own['id']}/stream.flac").status_code == 200


def test_private_songs_leave_every_folder_of_a_node(
    admin_client: TestClient, settings: Settings, nodes: FakeNodes, music: NodeMusic
) -> None:
    """Also when the server does not remember that it put them there, and when the node gets no songs now."""
    c = admin_client
    song = add_song(c, settings, "song0000001", added_by=1)
    add_song(c, settings, "shared00001")
    node = add_node(c, keeps_music=False)
    nodes.add(node)
    nodes.songs[node] = {
        (name, "aac"): name.encode() * 200 for name in ("song0000001", "shared00001", "unknown0001")
    }
    music.step()
    assert nodes.dropped == []
    assert c.put(f"/api/tracks/{song}/visibility", json={"private": True}).is_success
    music.step()
    assert nodes.dropped == [("song0000001", True)]
    assert set(nodes.songs[node]) == {("shared00001", "aac"), ("unknown0001", "aac")}


def test_a_full_node_keeps_what_only_nodes_have(
    app: FastAPI, admin_client: TestClient, settings: Settings, nodes: FakeNodes, music: NodeMusic
) -> None:
    c = admin_client
    add_song(c, settings, "moved000001", file_size=2200)
    add_song(c, settings, "here0000001")
    node = add_node(c)
    nodes.add(node, url="https://one.example")
    music.step()
    aac(settings, "moved000001").unlink()
    nodes.add(node, url="https://one.example", free=0)
    storage = nodes.reports[node].music
    assert storage is not None and storage.storage is not None
    storage.storage.used_bytes = 2 * 2200
    add_song(c, settings, "played00001", plays=3)
    add_song(c, settings, "played00002", plays=2)
    music.step()
    assert set(nodes.songs[node]) == {("moved000001", "aac"), ("played00001", "aac")}
    assert nodes.dropped == [("here0000001", True)]


def test_songs_are_not_forgotten_while_the_disk_of_a_node_is_away(
    admin_client: TestClient,
    settings: Settings,
    nodes: FakeNodes,
    music: NodeMusic,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    c = admin_client
    song = add_song(c, settings, "song0000001")
    node = add_node(c)
    nodes.add(node)
    music.step()
    aac(settings, "song0000001").unlink()
    songs = nodes.songs[node]

    def count() -> int:
        with db_session(c) as db:
            return db.query(NodeSong).count()

    # A new connection, and nothing in the empty folder below the mount.
    nodes.songs[node] = {}
    nodes.add(node, storage=None, problem="not_mounted")
    music.step()
    assert count() == 1 and c.get(f"/api/tracks/{song}/stream").status_code == 404
    assert c.delete(f"/api/nodes/{node}").json()["error"]["code"] == "node_has_only_copies"
    # After days it counts as little as a node that is away.
    now = time.monotonic()
    monkeypatch.setattr(music, "_clock", lambda: now + 8 * 24 * 3600)
    music.step()
    assert count() == 0
    # The same connection, but the disk is back.
    nodes.songs[node] = songs
    music_report = Report.model_validate({"version": "1", "music": {"takes": "all", "storage": STORAGE}})
    nodes.reports[node] = music_report
    music.step()
    assert count() == 1 and c.get(f"/api/tracks/{song}/stream").status_code == 200


def test_a_lossless_song_that_only_nodes_have_can_be_cut(
    app: FastAPI, admin_client: TestClient, settings: Settings, nodes: FakeNodes
) -> None:
    c = admin_client
    upload(c, make_file(settings.data_dir.parent / "Own.flac", seconds=3, title="Own"))
    c.post("/api/uploads/import", json={"private": False})
    run_worker(c)
    own = c.get("/api/tracks").json()["items"][0]
    url = f"/api/tracks/{own['id']}"
    # Somebody needed the AAC file, so the nodes have both.
    assert c.get(f"{url}/stream").status_code == 200
    nodes.add(add_node(c))
    app.state.node_music.step()
    assert set(nodes.songs[1]) == {(own["youtube_id"], "aac"), (own["youtube_id"], "flac")}
    for file in files_of(settings, own["youtube_id"]):
        file.unlink()
    for file in settings.library_dir.rglob("*.flac"):
        file.unlink()
    cut = c.put(f"{url}/cut", json={"start_ms": 1000})
    assert cut.status_code == 200, cut.text
    assert cut.json()["duration_s"] == 2
    assert c.get(f"{url}/stream.flac").content.startswith(b"fLaC")


def test_a_new_server_does_not_empty_the_nodes(
    admin_client: TestClient, settings: Settings, nodes: FakeNodes, music: NodeMusic
) -> None:
    node = add_node(admin_client)
    nodes.add(node)
    nodes.songs[node]["song0000001", "aac"] = b"song"
    music.step()
    assert nodes.dropped == [] and nodes.songs[node]


# --- back to the server -------------------------------------------------------------------------------------


def test_a_lost_song_comes_back(
    admin_client: TestClient, settings: Settings, nodes: FakeNodes, music: NodeMusic
) -> None:
    c = admin_client
    song = add_song(c, settings, "song0000001")
    node = add_node(c)
    nodes.add(node)
    music.step()
    file = aac(settings, "song0000001")
    content = file.read_bytes()
    file.unlink()
    assert c.get(f"/api/tracks/{song}/stream").content == content and file.is_file()
    # Damaged on the way or on the disk of the node: rather nothing.
    file.unlink()
    nodes.damages = True
    assert c.get(f"/api/tracks/{song}/stream").status_code == 404
    assert not file.exists() and not list(file.parent.glob("*.part"))


def test_without_a_node_it_is_loaded_again(
    app: FastAPI, admin_client: TestClient, settings: Settings, nodes: FakeNodes
) -> None:
    song = add_song(admin_client, settings, "dQw4w9WgXcQ")
    own = add_song(admin_client, settings, "ownownown01", uploaded=True)
    downloader: FakeDownloader = app.state.downloader
    downloader.videos["dQw4w9WgXcQ"] = fake_video("dQw4w9WgXcQ")
    for audio_id in ("dQw4w9WgXcQ", "ownownown01"):
        aac(settings, audio_id).unlink()
    assert admin_client.get(f"/api/tracks/{song}/stream").status_code == 200
    assert media.probe_audio(aac(settings, "dQw4w9WgXcQ")).codec == "aac"
    assert admin_client.get(f"/api/tracks/{own}/stream").status_code == 404
    assert downloader.calls == [("download", "dQw4w9WgXcQ")]


def test_music_moves_to_the_nodes_when_the_server_is_full(
    app: FastAPI, admin_client: TestClient, settings: Settings, nodes: FakeNodes, music: NodeMusic
) -> None:
    c = admin_client
    make_file(settings.data_dir.parent / "Own.flac", seconds=3, title="Own")
    upload(c, settings.data_dir.parent / "Own.flac")
    c.post("/api/uploads/import", json={"private": False})
    run_worker(c)
    own = c.get("/api/tracks").json()["items"][0]
    for name in ("song0000001", "song0000002"):
        add_song(c, settings, name)
    first = add_node(c, "Mum")
    nodes.add(first)
    music.step()
    for file in settings.audio_dir.glob("*/*.*"):
        os.utime(file, (1000, 1000))
    os.utime(aac(settings, "song0000002"))
    copies = app.state.copies
    with db_session(c) as db:
        set_music_limit(db, 0.000001)
        db.commit()
    copies.tidy()
    # The own file has only one other place, and the last song is playing.
    assert not aac(settings, "song0000001").exists() and aac(settings, "song0000002").exists()
    original = paths.absolute(settings, paths.original_rel_path(own["youtube_id"]))
    assert original.exists()
    second = add_node(c, "Anna")
    nodes.add(second)
    music.step()
    # Sending it to a node read it, which counts as a use on most file systems.
    os.utime(original, (1000, 1000))
    copies.tidy()
    left = [
        file.suffix for file in settings.media_root.rglob(f"*{own['youtube_id']}*") if file.suffix != ".jpg"
    ]
    assert left == []
    # Everything can still be played, the AAC file is made of the lossless one.
    assert ("aac" in {kind for songs in nodes.songs.values() for _, kind in songs}) is True
    for songs in (nodes.songs[first], nodes.songs[second]):
        songs.pop((own["youtube_id"], "aac"), None)
    with db_session(c) as db:
        for node_id in (first, second):
            row = db.get(NodeSong, (node_id, own["youtube_id"], "aac"))
            if row is not None:
                db.delete(row)
        db.commit()
    lossless = c.get(f"/api/tracks/{own['id']}/stream.flac")
    assert lossless.status_code == 200 and lossless.content.startswith(b"fLaC")
    aac(settings, own["youtube_id"]).unlink(missing_ok=True)
    assert c.get(f"/api/tracks/{own['id']}/stream").status_code == 200


def own_song(client: TestClient, settings: Settings, name: str) -> tuple[dict[str, Any], str]:
    upload(client, make_file(settings.data_dir.parent / name, seconds=3, title="Own"))
    client.post("/api/uploads/import", json={"private": False})
    run_worker(client)
    song = client.get("/api/tracks").json()["items"][0]
    return song, song["youtube_id"]


def move_all(app: FastAPI, settings: Settings) -> None:
    for file in settings.media_root.rglob("*.*"):
        if file.is_file():
            os.utime(file, (1000, 1000))
    with app.state.sessionmaker() as db:
        set_music_limit(db, 0.000001)
        db.commit()
    app.state.copies.tidy()


def test_copies_in_advance_do_not_bring_back_what_was_moved(
    app: FastAPI, admin_client: TestClient, settings: Settings, nodes: FakeNodes, music: NodeMusic
) -> None:
    c = admin_client
    song, audio_id = own_song(c, settings, "Own.flac")
    for place in ("Mum", "Anna"):
        nodes.add(add_node(c, place))
    music.step()
    move_all(app, settings)
    assert list(settings.audio_dir.glob("*/*.*")) == []
    with app.state.sessionmaker() as db:
        app.state.copies.set_ahead(db, True)
    nodes.asked.clear()
    app.state.copies.tidy()
    assert "music_get" not in nodes.asked and list(settings.audio_dir.glob("*/*.*")) == []
    # What somebody plays is here again, and then it gets its copy as well.
    assert c.get(f"/api/tracks/{song['id']}/stream.flac").status_code == 200
    app.state.copies.tidy()
    assert aac(settings, audio_id).is_file()


def test_the_original_of_an_mp3_stays(
    app: FastAPI, admin_client: TestClient, settings: Settings, nodes: FakeNodes, music: NodeMusic
) -> None:
    c = admin_client
    song, audio_id = own_song(c, settings, "Own.mp3")
    original = paths.absolute(settings, paths.original_rel_path(audio_id))
    before = original.read_bytes()
    first = add_node(c, "Mum")
    for node_id in (first, add_node(c, "Anna")):
        nodes.add(node_id)
    music.step()
    sent = nodes.songs[first][audio_id, "aac"]
    move_all(app, settings)
    assert original.read_bytes() == before and not aac(settings, audio_id).exists()
    # The same bytes as from a node, and not another copy made of the original.
    assert c.get(f"/api/tracks/{song['id']}/stream").content == sent
    # Without a node there is still the original.
    aac(settings, audio_id).unlink()
    nodes.connections.clear()
    assert c.get(f"/api/tracks/{song['id']}/stream").status_code == 200
    assert media.probe_audio(aac(settings, audio_id)).codec == "aac"


def test_music_folders_stay_as_they_are(
    app: FastAPI,
    admin_client: TestClient,
    settings: Settings,
    nodes: FakeNodes,
    music: NodeMusic,
    tmp_path: Path,
) -> None:
    c = admin_client
    folder = tmp_path / "collection"
    folder.mkdir()
    settings.music_folders = f"{folder}=/data/music"
    file = make_file(folder / "Rare.flac", seconds=2, title="Rare")
    os.utime(file, (1000, 1000))
    c.post("/api/admin/music-folders", json={"name": "/data/music", "private_to": None})
    app.state.folders.scan()
    run_worker(c)
    song = c.get("/api/tracks").json()["items"][0]
    before = file.read_bytes()
    for place in ("Mum", "Anna"):
        nodes.add(add_node(c, place))
    music.step()
    # It is in two other places, nobody plays it, and there is hardly any room.
    with db_session(c) as db:
        assert copies_by_place(db)[song["youtube_id"], "flac"] == 2
        set_music_limit(db, 0.0000001)
        db.commit()
    app.state.copies.tidy()
    assert file.read_bytes() == before and file.stat().st_mtime == 1000
    assert c.get(f"/api/tracks/{song['id']}/stream.flac").status_code == 200


def test_a_node_is_emptied_before_it_goes(
    admin_client: TestClient, settings: Settings, nodes: FakeNodes, music: NodeMusic
) -> None:
    c = admin_client
    add_song(c, settings, "song0000001")
    add_song(c, settings, "song0000002")
    node = add_node(c)
    nodes.add(node)
    music.step()
    aac(settings, "song0000001").unlink()
    refused = c.delete(f"/api/nodes/{node}")
    assert (refused.status_code, refused.json()["error"]["code"]) == (409, "node_has_only_copies")
    assert refused.json()["error"]["songs"] == 1
    c.patch(f"/api/nodes/{node}", json={"leaving": True})
    with db_session(c) as db:
        assert copies_by_place(db) == {}
    music.step()
    assert aac(settings, "song0000001").is_file()
    assert c.delete(f"/api/nodes/{node}").status_code == 204


def test_whoever_is_away_for_long_has_no_copies(
    admin_client: TestClient, settings: Settings, nodes: FakeNodes, music: NodeMusic
) -> None:
    add_song(admin_client, settings, "song0000001")
    node = add_node(admin_client)
    nodes.add(node)
    music.step()
    with db_session(admin_client) as db:
        assert copies_by_place(db) == {("song0000001", "aac"): 1}
        db.get_one(Node, node).last_seen_at = utcnow() - timedelta(days=8)
        db.commit()
        assert copies_by_place(db) == {}


def test_the_folder_of_another_server(
    admin_client: TestClient,
    settings: Settings,
    nodes: FakeNodes,
    music: NodeMusic,
    tmp_path: Path,
) -> None:
    c = admin_client
    add_song(c, settings, "song0000001")
    node = add_node(c)
    nodes.add(node, takes=None, storage=None, library=True)
    tone = make_tone(tmp_path / "tone.m4a", 3).read_bytes()
    nodes.library[node] = {
        ("song0000001", "aac"): b"x" * 50,
        ("theirsecret", "aac"): b"x",
        ("dQw4w9WgXcQ", "aac"): tone,
        ("dQw4w9WgXcQ", "cover"): b"jpg",
    }
    music.step()
    music.step()
    assert nodes.asked.count("music_find") == 1
    with db_session(c) as db:
        assert [row.audio_id for row in db.query(NodeSong)] == ["song0000001"]
    # A song that is new here and was loaded there.
    found = music.already_there("dQw4w9WgXcQ", tmp_path)
    assert found is not None and found.audio_path.read_bytes() == tone and found.thumbnail_path is not None
    assert music.already_there("nothing0000", tmp_path) is None


# --- to the listeners ---------------------------------------------------------------------------------------


@pytest.fixture
def away(monkeypatch: pytest.MonkeyPatch) -> Callable[[bool], None]:
    def change(at_home: bool) -> None:
        monkeypatch.setattr("homejam.api.tracks.is_at_home", lambda _request: at_home)

    change(False)
    return change


def test_listeners_get_songs_from_a_node(
    app: FastAPI,
    admin_client: TestClient,
    settings: Settings,
    nodes: FakeNodes,
    music: NodeMusic,
    away: Callable[[bool], None],
) -> None:
    c = admin_client
    c.follow_redirects = False
    song = add_song(c, settings, "song0000001", source_audio=FLAC)
    private = add_song(c, settings, "private0001", private_to=1)
    node = add_node(c)
    nodes.add(node, url="https://one.example")
    music.step()
    assert c.get("/api/auth/me").json()["direct_songs"]
    url = f"/api/tracks/{song}/stream"
    answer = c.get(url, params={"direct": True})
    assert answer.status_code == 307 and answer.headers["cache-control"] == "private, no-store"
    target = answer.headers["location"]
    head, name = target.removeprefix("https://one.example/m/").split("/")
    until, sign = head.split(".")
    assert name == "song0000001.m4a" and sign == signature(nodes.keys[node], f"{until}/{name}")
    assert 6 * 3600 <= int(until) - time.time() <= 12 * 3600
    assert c.get(f"/api/tracks/{song}/direct").json() == {"url": target}
    assert c.get(f"/api/tracks/{private}/direct").json() == {"url": None}
    assert c.get(f"/api/tracks/{song}/direct", params={"lossless": True}).json() == {"url": None}
    # The same address again, so that a browser may keep what it has.
    assert c.get(url, params={"direct": True}).headers["location"] == target
    page = c.get("/login").headers["content-security-policy"]
    assert (
        "media-src 'self' https://one.example blob:" in page
        and "connect-src 'self' https://one.example" in page
    )
    shown = c.get("/api/nodes").json()["nodes"][0]
    assert shown["delivers"]

    # Older apps, whoever is at home, and private songs come from here.
    assert c.get(url).status_code == 200
    assert c.get(f"/api/tracks/{private}/stream", params={"direct": True}).status_code == 200
    away(True)
    assert c.get(url, params={"direct": True}).status_code == 200
    away(False)
    # A full line of the node.
    music._budget(node).limit = 1000
    app.state.node_music._budget(node)._listeners.clear()
    assert c.get(url, params={"direct": True}).status_code == 200
    assert c.get(url, params={"direct": True, "offline": True}).status_code == 307
    music._budget(node).limit = None
    del nodes.connections[node]
    assert c.get(url, params={"direct": True}).status_code == 200


def test_a_device_prefers_a_node_or_the_server(
    app: FastAPI,
    admin_client: TestClient,
    client_factory: Callable[[str, str], TestClient],
    settings: Settings,
    nodes: FakeNodes,
    music: NodeMusic,
    away: Callable[[bool], None],
) -> None:
    c, bob = admin_client, client_factory("bob", "user")
    c.follow_redirects = False
    song = add_song(c, settings, "song0000001")
    private = add_song(c, settings, "private0001", private_to=1)
    one, two = add_node(c, "Mum"), add_node(c, "Ben")
    nodes.add(one, url="https://one.example")
    nodes.add(two, url="https://two.example")
    music.step()

    def source(prefer: object = None, track: int = song, **params: Any) -> str:
        """The same for players that follow the way and for the one that asks for it."""
        if prefer is not None:
            params["prefer"] = prefer

        def nobody_listens() -> None:
            for budget in (app.state.uplink, music._budget(one), music._budget(two)):
                budget._listeners.clear()

        nobody_listens()
        answer = c.get(f"/api/tracks/{track}/stream", params={"direct": True, **params})
        assert answer.status_code in (200, 307)
        target = answer.headers["location"] if answer.status_code == 307 else None
        nobody_listens()
        if not params.get("offline"):
            assert c.get(f"/api/tracks/{track}/direct", params=params).json() == {"url": target}
        return "server" if target is None else target.removeprefix("https://").split(".")[0]

    # Everybody may choose, but learns only the names.
    assert bob.get("/api/nodes/listening").json() == [
        {"id": two, "name": "Ben", "ready": True},
        {"id": one, "name": "Mum", "ready": True},
    ]
    assert source(one) == "one" and source(two) == "two" and source("server") == "server"
    assert source(two, offline=True) == "two" and source("server", offline=True) == "server"
    assert source(two, track=private) == "server"
    # A node that was removed is no wish at all.
    assert source(99) in ("one", "two")
    assert c.get(f"/api/tracks/{song}/stream", params={"direct": True, "prefer": "x"}).status_code == 422

    # At home only who asks for a node gets it.
    away(True)
    assert source() == "server" and source(99) == "server" and source(two) == "two"
    away(False)

    # What is full lets the next one step in, and in the end it is always the server.
    app.state.uplink.limit = 1000
    assert source("server") in ("one", "two")
    music._budget(two).limit = 1000
    assert source("server") == "one" and source(two) == "one"
    del nodes.connections[one]
    assert source("server") == "server" and source(two) == "server"
    shown = bob.get("/api/nodes/listening").json()
    assert [(node["name"], node["ready"]) for node in shown] == [("Ben", True), ("Mum", False)]
    c.patch(f"/api/nodes/{two}", json={"delivers": False})
    assert [node["id"] for node in bob.get("/api/nodes/listening").json()] == [one]


def test_only_nodes_that_can_be_reached(
    admin_client: TestClient, settings: Settings, nodes: FakeNodes, music: NodeMusic
) -> None:
    c = admin_client
    add_song(c, settings, "song0000001")
    node, near = add_node(c), add_node(c, "")
    nodes.add(node, url="https://one.example")
    nodes.add(near, url="https://two.example")
    answers: dict[str, str | None] = {"now": None}
    music.answer_of = lambda _url, _path: answers["now"]
    reach = {}
    for answer in (None, "only_ipv6", "something"):
        answers["now"] = answer
        music._state(node).checked_at = float("-inf")
        music.step()
        reach[answer] = music._state(node).reach
    assert reach == {None: "no_answer", "only_ipv6": "only_ipv6", "something": "wrong_answer"}
    assert music._state(near).reach == "at_home" and music.hosts() == []
    assert not c.get("/api/auth/me").json()["direct_songs"]
    c.patch(f"/api/nodes/{node}", json={"delivers": False})
    music.step()
    assert music._state(node).reach == "off"
    assert _reach("a", "a") == "ok"


def test_reports_name_only_plain_addresses() -> None:
    for url in ("http://a.example", "https://a.example/x", "https://a b", "https://a.example; script-src *"):
        with pytest.raises(ValueError, match="url"):
            Report.model_validate({"version": "1", "music": {"url": url}})


# --- backups ------------------------------------------------------------------------------------------------


def test_songs_that_nodes_keep_can_stay_out_of_the_backup(
    app: FastAPI,
    admin_client: TestClient,
    settings: Settings,
    nodes: FakeNodes,
    music: NodeMusic,
    tmp_path: Path,
) -> None:
    add_song(admin_client, settings, "song0000001")
    node = add_node(admin_client)
    nodes.add(node)
    music.step()
    add_song(admin_client, settings, "new00000001")
    add_song(admin_client, settings, "private0001", private_to=1)
    backups, target = app.state.node_backups, tmp_path / "list"
    assert not backups._write_kept_by_nodes(node, target)
    admin_client.patch(f"/api/nodes/{node}", json={"songs_in_backup": False})
    assert backups._write_kept_by_nodes(node, target)
    lines = target.read_text().splitlines()
    assert str(aac(settings, "song0000001").resolve()) in lines
    assert not any("new0" in line or "private" in line for line in lines)
    with db_session(admin_client) as db:
        assert len(song_files(db, settings)) == len(lines)


def test_originals_in_another_format_stay_in_the_backup(
    admin_client: TestClient, settings: Settings, nodes: FakeNodes, music: NodeMusic
) -> None:
    c = admin_client
    folder = settings.data_dir.parent
    for number, name in enumerate(("Tape.mp3", "Tube.m4a", "Disc.flac")):
        upload(c, make_file(folder / name, seconds=2 + number, title=Path(name).stem))
    c.post("/api/uploads/import", json={"private": False})
    run_worker(c)
    ids = {track["title"]: track["youtube_id"] for track in c.get("/api/tracks").json()["items"]}
    assert len(ids) == 3
    nodes.add(add_node(c))
    music.step()

    def original(title: str) -> Path:
        return paths.absolute(settings, paths.original_rel_path(ids[title]))

    with db_session(c) as db:
        files = song_files(db, settings)
        assert original("Tape") not in files and aac(settings, ids["Tape"]) in files
        assert original("Tube") in files and original("Disc") in files
        # The same with a readable name.
        db.add_all(LibraryFile(source_id=ids[title], path=f"{title}.x") for title in ("Tape", "Disc"))
        db.flush()
        files = song_files(db, settings)
        assert settings.library_dir / "Tape.x" not in files and settings.library_dir / "Disc.x" in files
