"""Songs next to the backups, and how listeners get them."""

import hashlib
import json
import os
import threading
import time
from http.client import HTTPConnection
from pathlib import Path

import pytest

from homejam_node.config import ConfigError, load_config
from homejam_node.delivery import Delivery, signature
from homejam_node.music import MusicStore, safe_name
from homejam_node.store import Store, StoreError
from tests.test_link import FakeServer, talk

DAY = 24 * 3600


@pytest.fixture
def store(tmp_path: Path) -> Store:
    folder = tmp_path / "backup"
    folder.mkdir()
    return Store(folder)


@pytest.fixture
def library(tmp_path: Path) -> Path:
    folder = tmp_path / "server"
    (folder / "audio" / "yt").mkdir(parents=True)
    (folder / "covers").mkdir()
    (folder / "audio" / "yt" / "yt000000001.m4a").write_bytes(b"theirs")
    (folder / "audio" / "yt" / "yt000000001.original").write_bytes(b"tags")
    (folder / "covers" / "yt000000001_600.jpg").write_bytes(b"cover")
    return folder


def put(music: MusicStore, audio_id: str, content: bytes, path: str = "Artist/Album/01 - Song") -> None:
    kind = "flac" if content.startswith(b"fLaC") else "aac"
    writer = music.writer(audio_id, kind, path, len(content), hashlib.sha256(content).hexdigest())
    try:
        writer.write(content)
        writer.finish()
    finally:
        writer.discard()


def content_of(music: MusicStore, audio_id: str, kind: str = "aac") -> bytes:
    return b"".join(music.read(audio_id, kind)[1])


def test_songs_have_readable_names_and_need_no_index(store: Store) -> None:
    music = MusicStore(store)
    put(music, "abc-_123", b"song")
    put(music, "abc-_123", b"fLaC song")
    put(music, "other", b"x", "../..//etc/passwd")
    folder = store.root / "music"
    assert (folder / "Artist/Album/01 - Song [abc-_123].m4a").read_bytes() == b"song"
    assert sorted(path.relative_to(folder).parts[0] for path in folder.rglob("*.m4a")) == ["Artist", "_"]
    # Another program with the same folder, after somebody moved a file.
    (folder / "Artist/Album/01 - Song [abc-_123].flac").rename(folder / "moved [x] [abc-_123].flac")
    again = MusicStore(store)
    assert sorted(again.listing()) == [("abc-_123", "aac", 4), ("abc-_123", "flac", 9), ("other", "aac", 1)]
    assert content_of(again, "abc-_123", "flac") == b"fLaC song"
    # A new name replaces the old file.
    put(again, "abc-_123", b"new", "Artist/Album/02 - Better")
    assert content_of(again, "abc-_123") == b"new"
    assert [path.name for path in folder.rglob("*abc-_123?.m4a")] == ["02 - Better [abc-_123].m4a"]
    # They are no part of the backups.
    store.count()
    assert store.usage().used_bytes == 0 and again.usage() is not None


def test_only_complete_songs_within_the_limit(store: Store) -> None:
    music = MusicStore(store, max_bytes=10)
    writer = music.writer("a", "aac", "A/B/C", 4, hashlib.sha256(b"song").hexdigest())
    writer.write(b"sonk")
    with pytest.raises(StoreError, match="complete"):
        writer.finish()
    writer.discard()
    assert music.listing() == [] and not list((store.root / "music" / ".unfinished").iterdir())
    put(music, "a", b"12345678")
    with pytest.raises(StoreError) as full:
        put(music, "b", b"123")
    assert full.value.status == 507
    for name, kind in (("../x", "aac"), ("a", "exe")):
        with pytest.raises(StoreError, match="Not a song"):
            music.writer(name, kind, "x", 1, "")
    # Without the disk nothing is written into the empty folder.
    (store.root / ".homejam-node").unlink()
    with pytest.raises(StoreError, match="No folder"):
        put(music, "c", b"1")


def test_deleted_songs_wait(tmp_path: Path) -> None:
    now = [0.0]
    (tmp_path / "backup").mkdir()
    store = Store(tmp_path / "backup", clock=lambda: now[0])
    music = MusicStore(store, clock=lambda: now[0])
    put(music, "a", b"song")
    put(music, "private", b"song", "Artist/Secret/01 - Song")
    music.delete("a", "aac", forget=False)
    music.delete("private", "aac", forget=True)
    with pytest.raises(StoreError):
        music.find("a", "aac")
    folder = store.root / "music"
    assert [path.name for path in folder.rglob("*.m4a")] == ["01 - Song [a].m4a"]
    assert not (folder / "Artist").exists()
    now[0] += 29 * DAY
    assert music.expire() == 0
    now[0] += 2 * DAY
    assert music.expire() == 1 and not list(folder.rglob("*.m4a"))


def test_songs_stay_known_while_the_disk_is_away(store: Store, library: Path) -> None:
    now = [0.0]
    music = MusicStore(store, library=library, clock=lambda: now[0])
    put(music, "a", b"song")
    away = store.root.with_name("away")
    store.root.rename(away)
    store.root.mkdir()
    # Long enough that it would look at the folder again.
    now[0] += 7 * 3600
    with pytest.raises(StoreError) as error:
        music.listing()
    assert error.value.status == 503
    with pytest.raises(StoreError, match="cannot be used"):
        music.delete("a", "aac", forget=True)
    with pytest.raises(StoreError, match="Not found"):
        music.read("a", "aac")
    # The folder of the other server is somewhere else.
    assert content_of(music, "yt000000001") == b"theirs"
    store.root.rmdir()
    away.rename(store.root)
    assert music.listing() == [("a", "aac", 4)] and content_of(music, "a") == b"song"
    # A program that began without the disk does not remember an empty folder either.
    again = MusicStore(store, clock=lambda: now[0])
    store.root.rename(away)
    assert again.problem() is not None
    with pytest.raises(StoreError):
        again.listing()
    away.rename(store.root)
    assert again.listing() == [("a", "aac", 4)]


def test_folder_of_another_server(library: Path, store: Store) -> None:
    music = MusicStore(None, library=library)
    # It may have private songs, so only what the server knows is told.
    assert music.listing() == [] and music.usage() is None
    assert music.known(["yt000000001", "nothing"]) == [("yt000000001", "aac", 6)]
    assert content_of(music, "yt000000001") == b"theirs" and content_of(music, "yt000000001", "cover")
    with pytest.raises(StoreError):
        music.delete("yt000000001", "aac", forget=False)
    with pytest.raises(StoreError, match="No folder"):
        put(music, "x", b"1")
    both = MusicStore(store, library=library)
    put(both, "x", b"1")
    assert both.listing() == [("x", "aac", 1)]


@pytest.mark.parametrize(
    ("text", "expected"), [("AC/DC", "AC_DC"), ("..", "_"), ("con", "_con"), (".x", "_.x"), ("a. ", "a")]
)
def test_safe_name(text: str, expected: str) -> None:
    assert safe_name(text) == expected


def test_requests_of_the_server(tmp_path: Path, store: Store, library: Path) -> None:
    sha = hashlib.sha256(b"content").hexdigest()
    song = {"name": "abc", "kind": "aac"}
    server = FakeServer(
        {"id": "1", "op": "music_put", **song, "path": "A/B/C", "size": 7, "sha256": sha},
        {"id": "2", "op": "music_find", "ids": ["yt000000001"]},
        {"id": "3", "op": "music_get", "name": "yt000000001", "kind": "aac", "offset": 2, "length": 3},
        {"id": "4", "op": "music_find", "ids": "all"},
        {"id": "5", "op": "music_something"},
        {"id": "6", "op": "music_key", "key": "k"},
    )
    music = MusicStore(store, library=library)
    delivery = Delivery(music)
    talk(tmp_path, server, store, music=music, delivery=delivery)
    assert {key: answer[0] for key, answer in server.answers.items()} == {
        "1": 200, "2": 200, "3": 200, "4": 400, "5": 501, "6": 200,
    }  # fmt: skip
    assert json.loads(server.answers["2"][2]) == [["yt000000001", "aac", 6]]
    assert server.answers["3"][2] == b"eir" and delivery.key == "k"
    assert content_of(music, "abc") == b"content"
    assert server.reports[0]["music"]["storage"]["used_bytes"] >= 0
    # Whoever runs the node does not want it.
    refusing = FakeServer({"id": "1", "op": "music_list"})
    talk(tmp_path, refusing, store)
    assert refusing.answers["1"][0] == 403 and "music" not in refusing.reports[0]


def test_listeners_need_a_signature(store: Store) -> None:
    music = MusicStore(store)
    content = os.urandom(700_000)
    put(music, "abc", content)
    delivery = Delivery(music, clock=lambda: 1000)
    port = delivery.start(0, "127.0.0.1")
    connection = HTTPConnection("127.0.0.1", port, timeout=10)

    def get(path: str, method: str = "GET", **headers: str) -> tuple[int, dict[str, str], bytes]:
        connection.request(method, path, headers=headers)
        answer = connection.getresponse()
        return answer.status, {name.lower(): value for name, value in answer.getheaders()}, answer.read()

    def link(until: int = 2000, name: str = "abc.m4a", key: str = "key") -> str:
        return f"/m/{until}.{signature(key, f'{until}/{name}')}/{name}"

    try:
        assert get(link())[0] == 404  # The server has not sent the key yet.
        delivery.key = "key"
        status, headers, body = get(link())
        assert (status, body, headers["content-type"]) == (200, content, "audio/mp4")
        assert headers["access-control-allow-origin"] == "*"
        assert get(link(), "HEAD")[1]["content-length"] == str(len(content))
        for wanted, part in (
            ("bytes=5-9", content[5:10]),
            ("bytes=699990-", content[-10:]),
            ("bytes=-3", content[-3:]),
        ):
            status, partial, body = get(link(), Range=wanted)
            assert (status, body) == (206, part) and partial["content-range"].endswith("/700000")
        assert get(link(), Range="bytes=700000-")[0] == 416
        assert get(link(), Range="bytes=0-1", **{"If-Range": '"old"'})[0] == 200
        assert get(link(key="other"))[0] == 403
        assert get(link().replace("abc.m4a", "abd.m4a"))[0] == 403
        assert get(link(until=999))[0] == 410
        assert get(link(name="nothing.flac"))[0] == 404
        assert get("/../../etc/passwd")[0] == 404
        assert get("/check/" + "a" * 32)[2].decode() == signature("key", "check/" + "a" * 32)
        assert get(link(), "OPTIONS")[0] == 204
        delivery.places = threading.BoundedSemaphore(1)
        with delivery.places:
            assert get(link())[0] == 503
        started = time.monotonic()
        assert get(link())[0] == 200 and time.monotonic() - started < 5
    finally:
        connection.close()
        delivery.stop()


def test_settings(tmp_path: Path) -> None:
    env = {"SERVER_URL": "https://s", "NODE_TOKEN": "t", "BACKUP_FOLDER": str(tmp_path)}
    assert load_config(env).keep_music is None
    config = load_config(
        env | {"KEEP_MUSIC": "own", "MUSIC_MAX_GB": "2", "NODE_PUBLIC_URL": "https://b.example/"}
    )
    assert (config.keep_music, config.public_url) == ("own", "https://b.example")
    assert (
        config.music_max_bytes == 2 * 1024**3 and load_config(env | {"KEEP_MUSIC": "yes"}).keep_music == "all"
    )
    for wrong in ({"KEEP_MUSIC": "some"}, {"NODE_PUBLIC_URL": "http://b"}, {"LIBRARY_FOLDER": "x"}):
        with pytest.raises(ConfigError):
            load_config(env | wrong)
    with pytest.raises(ConfigError, match="next to the backups"):
        load_config({"SERVER_URL": "https://s", "NODE_TOKEN": "t", "KEEP_MUSIC": "all"})
