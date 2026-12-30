"""Who loads the music: the server and its nodes share the work, and nothing depends on a node."""

import asyncio
import gzip
import json
import os
import socket
import subprocess
import threading
import time
from collections.abc import AsyncIterator, Callable, Iterator
from datetime import timedelta
from itertools import pairwise
from pathlib import Path
from typing import Any, cast

import httpx2 as httpx
import pytest
import uvicorn
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from homejam import node_loading, worker
from homejam.config import Settings
from homejam.downloader import (
    NEEDS_SERVER,
    DownloadError,
    DownloadResult,
    ProgressCallback,
    ServerBlocked,
    YtDlpDownloader,
)
from homejam.main import create_app
from homejam.models import Node, Track, utcnow
from homejam.node_loading import NodeClient, NodeDownloader, NodeFailed
from homejam.nodes import Answer, NodeHub, Report
from homejam.sources import FAILING_REST_S, MAX_NODE_SLOTS, NODE_FAILURES, SharedDownloader, Source, Sources
from homejam.ytmusic import OWN_LEAD, REQUEST_BURST, Route, WebYtMusicClient, YtMusicError
from tests.databases import new_database
from tests.fakes import FakeDownloader, fake_video
from tests.helpers import db_session
from tests.media_helpers import make_image, make_tone

VIDEO = "dQw4w9WgXcQ"
URL = "https://soundcloud.com/artist/song"
NODE = Path(__file__).parents[2] / "node"


class FakeHub:
    """Nodes that are all there. `answers` are what the next requests get."""

    def __init__(self) -> None:
        self.gone: set[int] = set()
        self.refusing: set[int] = set()
        self.answers: list[bytes | list[bytes]] = []
        self.requests: list[tuple[int, str, dict[str, Any]]] = []
        self.closed = 0
        self.status = 200
        self.near: set[int] = set()
        self.loop = asyncio.new_event_loop()

    def report_of(self, node_id: int) -> Report:
        return Report(version="1", ytdlp=None if node_id in self.refusing else "2026.11.23")

    def alive(self, node_id: int) -> bool:
        return node_id not in self.gone

    async def request(
        self, node_id: int, op: str, *, body: None = None, backup: bool, **parameters: Any
    ) -> Answer:
        assert body is None and not backup
        self.requests.append((node_id, op, parameters))
        answer = self.answers.pop(0)

        async def chunks() -> AsyncIterator[bytes]:
            for chunk in [answer] if isinstance(answer, bytes) else answer:
                yield chunk

        return Answer(self.status, None, chunks(), lambda: None)

    def run(self, work: Any, timeout: float) -> Any:
        return self.loop.run_until_complete(work)

    def close(self, answer: Answer) -> None:
        self.closed += 1


class Clock:
    now = 1000.0

    def __call__(self) -> float:
        return self.now


class Setup:
    """A server with nodes at the given places. Every source has a downloader without a network."""

    def __init__(self, tmp_path: Path, *places: str) -> None:
        self.settings = Settings(data_dir=tmp_path, download_pause_s=0, search_pause_s=0)
        self.clock = Clock()
        self.hub = FakeHub()
        self.sources = Sources(self.settings, cast(NodeHub, self.hub), clock=self.clock)
        for node_id, place in enumerate(places, start=1):
            self.sources.adopt(node(node_id, place))
        self.all: list[Source] = [self.sources.own, *self.sources._nodes.values()]
        self.fakes = [FakeDownloader() for _ in self.all]
        for source, fake in zip(self.all, self.fakes, strict=True):
            source.downloader = fake
            fake.videos[VIDEO] = fake_video(VIDEO, "Song")
            fake.urls[URL] = fake_video("123", "Song")
        self.shared = SharedDownloader(self.sources, YtDlpDownloader(self.settings), self.clock)
        self.work = tmp_path / "work"
        self.work.mkdir()

    def fail(self, index: int, *codes: str) -> None:
        errors = [NodeFailed("x") if code == "node" else DownloadError(code, "x") for code in codes]
        self.fakes[index].download_errors[VIDEO] = errors

    def download(self, progress: ProgressCallback = lambda _value: None) -> DownloadResult:
        return self.shared.download(VIDEO, self.work, progress)

    def loaded(self) -> list[int]:
        """How many downloads every source was asked for."""
        return [sum(kind == "download" for kind, _ in fake.calls) for fake in self.fakes]

    def busy(self) -> None:
        """The server has many songs before this one."""
        self.sources.own.line.pacer._next_turn = self.clock.now + 60


def node(node_id: int, place: str = "Mum", loads_music: bool = True) -> Node:
    return Node(id=node_id, name="n", place=place, loads_music=loads_music)


def code_of(call: Callable[[], object]) -> str:
    with pytest.raises(DownloadError) as caught:
        call()
    return caught.value.code


# --- songs ----------------------------------------------------------------------------------------------


def test_without_nodes_everything_is_as_before(tmp_path: Path) -> None:
    alone = Setup(tmp_path)
    assert alone.download().info.title == "Song"
    assert (alone.sources.extra_slots(), alone.sources.lines(), alone.sources.catalog_routes()) == (0, 1, [])
    alone.fail(0, "video_private")
    assert code_of(alone.download) == "video_private"
    alone.fail(0, "bot_detected")
    assert code_of(alone.download) == "bot_detected"
    # The pause after a block. Other sources than YouTube do not care.
    assert code_of(alone.download) == "bot_detected"
    assert alone.loaded() == [3]
    alone.shared.download_url(URL, alone.work, lambda _value: None)
    alone.sources.release()
    alone.download()


def test_a_song_goes_to_whoever_has_it_first(tmp_path: Path) -> None:
    setup = Setup(tmp_path, "Mum", "Anna")
    # The server is as fast, but it still has to measure the loudness.
    setup.download()
    assert setup.loaded() == [0, 1, 0]
    setup.all[1].seconds, setup.all[2].seconds = 30, 20
    setup.download()
    assert setup.loaded() == [1, 1, 0]
    setup.busy()
    setup.download()
    assert setup.loaded() == [1, 1, 1]
    # All of its slots are taken.
    setup.all[2].songs = setup.all[2].slots
    setup.download()
    assert setup.loaded() == [1, 2, 1]


def test_twelve_people_do_not_wait_for_one_line(tmp_path: Path) -> None:
    """Every line keeps its own pace, so three lines load three times as much."""
    setup = Setup(tmp_path, "Mum", "Anna")
    asked: list[float] = []
    for source in setup.all:
        pacer = source.line.pacer
        pacer._pause_s, pacer._ahead_s = 7, 0
        pacer._sleep = asked.append
    for _ in range(30):
        with setup.sources.loading([], youtube=True) as chosen:
            assert chosen is not None
            chosen.line.pacer.wait()
            chosen.loaded.append(0)
    shares = [len(source.loaded) for source in setup.all]
    assert sum(shares) == 30 and min(shares) >= 8
    assert max(asked) < 30 * 7 * 1.5 / 3 + 7 * 1.5


def test_nodes_at_the_server_share_its_line(tmp_path: Path) -> None:
    setup = Setup(tmp_path, "", "Mum", "MUM")
    own, here, mum, too = setup.all
    assert own.line is here.line and mum.line is too.line and own.line is not mum.line
    assert setup.sources.lines() == 2 and len(setup.sources.catalog_routes()) == 1
    assert setup.sources.extra_slots() == mum.slots + too.slots
    # A block counts for everybody on the line.
    setup.fail(1, "bot_detected")
    setup.all[2].seconds = setup.all[3].seconds = 100
    setup.download()
    assert setup.loaded() == [0, 1, 1, 0]
    assert setup.sources.lines() == 1
    # An admin says where it stands.
    setup.sources.adopt(node(1, "Anna"))
    assert here.line is not own.line and setup.sources.extra_slots() == 6


def test_extra_slots_have_a_limit(tmp_path: Path) -> None:
    setup = Setup(tmp_path, *(f"place {n}" for n in range(9)))
    assert setup.sources.extra_slots() == MAX_NODE_SLOTS


@pytest.mark.parametrize(
    "problem", ["node", "bot_detected", "video_unavailable", "unknown_error", "too_large"]
)
def test_the_server_does_what_a_node_cannot(tmp_path: Path, problem: str) -> None:
    setup = Setup(tmp_path, "Mum", "Anna")
    setup.fail(1, problem)
    (setup.work / "left").mkdir()
    seen: list[float] = []
    assert setup.download(seen.append).audio_path.is_file()
    assert setup.loaded() == [1, 1, 0] and seen
    assert not (setup.work / "left").exists()
    assert all(source.songs == 0 for source in setup.all)
    state = setup.sources.info(1).state
    assert state == {"node": "resting", "bot_detected": "blocked"}.get(problem, "ready")


def test_the_word_of_the_server_counts(tmp_path: Path) -> None:
    setup = Setup(tmp_path, "Mum", "Anna")
    setup.fail(1, "unknown_error")
    setup.fail(0, "video_private")
    assert code_of(setup.download) == "video_private"
    assert setup.loaded() == [1, 1, 0]


def test_a_blocked_server_goes_on_through_its_nodes(tmp_path: Path) -> None:
    setup = Setup(tmp_path, "Mum")
    setup.all[1].seconds = 100
    setup.fail(0, "youtube_rate_limited")
    for _ in range(3):
        setup.download()
    assert setup.loaded() == [1, 3]
    own = setup.sources.info(None)
    assert own.state == "blocked" and own.until is not None and own.until > utcnow()
    # This is the same for everybody.
    setup.fail(1, "video_private")
    assert code_of(setup.download) == "video_private"
    # Only now YouTube blocks everybody.
    setup.fail(1, "bot_detected")
    assert code_of(setup.download) == "youtube_rate_limited"
    assert setup.sources.extra_slots() == 0


@pytest.mark.parametrize(
    "problem,node_code",
    [
        ("too_large", "too_large"),
        ("video_unavailable", "video_unavailable"),
        ("geo_blocked", "geo_blocked"),
        ("age_restricted", "age_restricted"),
        ("unknown_error", "unknown_error"),
        ("node", None),
    ],
)
def test_a_song_waits_for_the_blocked_server(tmp_path: Path, problem: str, node_code: str | None) -> None:
    """What a node says about it may only be true for the node."""
    setup = Setup(tmp_path, "Mum")
    setup.sources.own.line.brake.pull("bot_detected")
    setup.fail(1, problem)
    with pytest.raises(ServerBlocked) as caught:
        setup.download()
    waits = caught.value
    assert (waits.code, waits.detail, waits.node_code) == ("bot_detected", NEEDS_SERVER, node_code)
    # The server was not asked, so this is no attempt.
    assert not waits.asked and waits.until == setup.sources.info(None).until
    # Once the block is over the server loads it.
    setup.sources.release()
    setup.fail(1, problem)
    setup.download()
    assert setup.loaded()[0] == 1


def test_only_what_the_server_tried_is_an_attempt(tmp_path: Path) -> None:
    setup = Setup(tmp_path, "Mum")
    setup.fail(0, "bot_detected")
    setup.fail(1, "too_large")
    with pytest.raises(ServerBlocked) as caught:
        setup.download()
    assert caught.value.asked and caught.value.until is not None
    # Every line is blocked, and nobody said anything about the song.
    setup.fail(1, "bot_detected")
    with pytest.raises(ServerBlocked) as caught:
        setup.download()
    assert (caught.value.asked, caught.value.detail == NEEDS_SERVER) == (False, False)


def test_a_blocked_node_beside_the_server_does_not_keep_it_from_loading(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """They share a line, and the node has the songs sooner. But YouTube only blocks the node."""
    setup = Setup(tmp_path, "")
    passed = timedelta()
    monkeypatch.setattr(worker, "utcnow", lambda: utcnow() + passed)
    results: list[str] = []
    for _ in range(12):
        setup.fail(1, "bot_detected")
        try:
            setup.download()
            results.append("loaded")
        except ServerBlocked as blocked:
            assert not blocked.asked and blocked.until is not None
            results.append("blocked")
            passed = blocked.until - utcnow() + timedelta(seconds=1)
    # After every block the server is first. In the end the node is left alone, and nothing waits any more.
    assert results == ["blocked", "loaded"] * NODE_FAILURES + ["loaded"] * 6
    assert setup.loaded() == [NODE_FAILURES + 6, NODE_FAILURES]
    assert setup.sources.info(1).state == "failing"
    # Later it has another chance. When it works it was the line.
    setup.clock.now += FAILING_REST_S + 1
    setup.all[1].seconds = 0
    setup.fail(1)
    setup.download()
    assert setup.all[1].failures == 0


def test_after_a_block_of_the_line_the_node_beside_the_server_helps_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    setup = Setup(tmp_path, "")
    setup.fail(1, "bot_detected")
    assert code_of(setup.download) == "bot_detected"
    monkeypatch.setattr(worker, "utcnow", lambda: utcnow() + timedelta(minutes=16))
    # The server is blocked as well: that is an attempt, and the next block lasts longer.
    setup.fail(0, "bot_detected")
    with pytest.raises(ServerBlocked) as caught:
        setup.download()
    assert caught.value.asked and setup.loaded() == [1, 1]
    monkeypatch.setattr(worker, "utcnow", lambda: utcnow() + timedelta(minutes=47))
    for _ in range(3):
        setup.download()
    assert setup.loaded() == [2, 3]


def test_an_old_ytdlp_is_noticed_while_the_server_is_blocked(tmp_path: Path) -> None:
    setup = Setup(tmp_path, "Mum")
    setup.sources.own.line.brake.pull("bot_detected")
    # Three songs that are really gone say nothing about the node.
    for _ in range(NODE_FAILURES):
        setup.fail(1, "video_unavailable")
        assert code_of(setup.download) == "bot_detected"
    assert setup.sources.info(1).state == "ready"
    for _ in range(NODE_FAILURES):
        setup.fail(1, "unknown_error")
        assert code_of(setup.download) == "bot_detected"
    assert setup.sources.info(1).state == "failing" and setup.sources.extra_slots() == 0


def test_a_node_with_an_old_ytdlp_is_left_alone(tmp_path: Path) -> None:
    setup = Setup(tmp_path, "Mum")
    setup.sources.own.line.pacer.delay = lambda **_: 60  # type: ignore[method-assign]
    for n in range(NODE_FAILURES):
        assert setup.sources.info(1).state == "ready"
        setup.fail(1, "unknown_error")
        # Requests to the catalogs still work, that says nothing about yt-dlp.
        setup.sources.worked(setup.all[1])
        setup.download()
        assert setup.loaded() == [n + 1, n + 1]
    assert setup.sources.info(1).state == "failing"
    setup.download()
    assert setup.loaded() == [NODE_FAILURES + 1, NODE_FAILURES]
    assert len(setup.sources.catalog_routes()) == 1
    # After some hours it gets another chance, and one failure is enough then.
    setup.clock.now += 6 * 3600
    setup.fail(1, "unknown_error")
    setup.download()
    assert setup.sources.info(1).state == "failing"
    setup.clock.now += 6 * 3600
    setup.download()
    assert setup.all[1].failures == 0


def test_a_node_in_trouble_rests_longer_each_time(tmp_path: Path) -> None:
    setup = Setup(tmp_path, "Mum")
    source = setup.all[1]
    rests = []
    for _ in range(7):
        setup.sources.trouble(source, OSError("x"))
        setup.sources.trouble(source, OSError("asked at the same time"))
        rests.append(source.rests_until - setup.clock.now)
        setup.clock.now = source.rests_until
    assert rests == [60, 120, 240, 480, 960, 1800, 1800]
    setup.download()
    assert source.troubles == 0


def test_who_takes_part(tmp_path: Path) -> None:
    setup = Setup(tmp_path, "Mum")
    assert (setup.sources.info(1).state, setup.sources.info(9).state) == ("ready", "refused")
    setup.hub.gone.add(1)
    assert setup.sources.extra_slots() == 0
    setup.hub.gone.clear()
    setup.hub.refusing.add(1)
    assert setup.sources.info(1).state == "refused" and setup.sources.extra_slots() == 0
    setup.hub.refusing.clear()
    setup.sources.adopt(node(1, "Mum", loads_music=False))
    assert setup.sources.info(1).state == "off" and setup.sources.extra_slots() == 0
    setup.sources.adopt(node(1, "Mum"))
    assert setup.sources.extra_slots() == 2
    setup.sources.forget(1)
    assert setup.sources.info(1).state == "refused" and setup.sources.extra_slots() == 0


def test_somebody_who_cancels_is_no_failure(tmp_path: Path) -> None:
    class Cancelled(Exception):
        pass

    setup = Setup(tmp_path, "Mum")
    for reason in (Cancelled(), DownloadError("bot_detected", "the worker says so")):

        def progress(_value: float, reason: Exception = reason) -> None:
            raise reason

        with pytest.raises(type(reason)):
            setup.download(progress)
    assert setup.loaded() == [0, 2]
    assert setup.sources.info(1).state == "ready"


def test_what_was_loaded_today(tmp_path: Path) -> None:
    setup = Setup(tmp_path, "Mum")
    setup.download()
    setup.clock.now += 20 * 3600
    setup.download()
    assert (setup.sources.info(1).songs_today, setup.sources.info(None).songs_today) == (2, 0)
    setup.clock.now += 5 * 3600
    assert setup.sources.info(1).songs_today == 1


# --- questions --------------------------------------------------------------------------------------------


def test_the_server_answers_unless_it_is_busy(tmp_path: Path) -> None:
    setup = Setup(tmp_path, "Mum")
    own, mum = setup.fakes
    setup.shared.video_info(VIDEO)
    assert (len(own.calls), len(mum.calls)) == (1, 0)
    with setup.sources.looking([]):
        setup.shared.video_info(VIDEO)
        with setup.sources.looking([]):
            setup.shared.search_soundcloud("a")
    assert (len(own.calls), len(mum.calls)) == (2, 1)
    assert [source.lookups for source in setup.all] == [0, 0]
    # What the server says about a video is true.
    own.videos[VIDEO] = DownloadError("video_private", "x")
    assert code_of(lambda: setup.shared.video_info(VIDEO)) == "video_private"
    # But a block is not about the video, and a blocked line is asked last.
    own.videos[VIDEO] = DownloadError("bot_detected", "x")
    assert setup.shared.video_info(VIDEO).title == "Song"
    setup.sources.own.line.brake.pull("bot_detected")
    asked = len(own.calls)
    setup.shared.search_videos("a")
    assert len(own.calls) == asked
    mum.videos[VIDEO] = NodeFailed("x")
    assert code_of(lambda: setup.shared.video_info(VIDEO)) == "bot_detected"
    assert setup.sources.info(1).state == "resting"


# --- YouTube Music ----------------------------------------------------------------------------------------


class FakeCatalog:
    def __init__(self) -> None:
        self.answer: tuple[int, bytes] | Exception = (200, json.dumps({"contents": {}}).encode())
        self.calls: list[dict[str, Any]] = []

    def __call__(
        self, method: str, url: str, headers: dict[str, str], body: bytes | None
    ) -> tuple[int, bytes]:
        assert body is not None
        self.calls.append(json.loads(body))
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


@pytest.fixture
def catalogs(tmp_path: Path) -> tuple[WebYtMusicClient, FakeCatalog, FakeCatalog, Clock]:
    """A client with the line of the server and one of a node."""
    setup = Setup(tmp_path, "Mum")
    own, mum = FakeCatalog(), FakeCatalog()
    setup.all[1].fetch = mum
    music = WebYtMusicClient(
        fetch=own, more_routes=setup.sources.catalog_routes, clock=setup.clock, sleep=lambda _seconds: None
    )
    return music, own, mum, setup.clock


Catalogs = tuple[WebYtMusicClient, FakeCatalog, FakeCatalog, Clock]


def test_many_searches_are_shared(catalogs: Catalogs) -> None:
    music, own, mum, _clock = catalogs
    for n in range(int(OWN_LEAD)):
        music.search_songs(f"song {n}")
    assert (len(own.calls), len(mum.calls)) == (OWN_LEAD, 0)
    for n in range(40):
        music.search_songs(f"more {n}")
    assert abs(len(mum.calls) - 20) <= 1


def test_a_full_line_does_not_make_anybody_wait(tmp_path: Path) -> None:
    setup = Setup(tmp_path, "Mum")
    own, mum = FakeCatalog(), FakeCatalog()
    setup.all[1].fetch = mum
    slept: list[float] = []

    def sleep(seconds: float) -> None:
        slept.append(seconds)
        setup.clock.now += seconds

    music = WebYtMusicClient(
        fetch=own, more_routes=setup.sources.catalog_routes, clock=setup.clock, sleep=sleep
    )
    for n in range(2 * REQUEST_BURST):
        music.search_songs(f"song {n}")
    assert not slept


def test_searches_go_on_when_one_line_is_blocked(catalogs: Catalogs) -> None:
    music, own, mum, clock = catalogs
    own.answer = (429, b"")
    music.search_songs("a")
    music.search_songs("b")
    assert (len(own.calls), len(mum.calls)) == (1, 2)
    mum.answer = (429, b"")
    for _ in range(2):
        with pytest.raises(YtMusicError) as caught:
            music.search_songs("c")
        assert caught.value.code == "ytmusic_rate_limited"
    assert (len(own.calls), len(mum.calls)) == (1, 3)
    clock.now += 301
    own.answer = (200, b'{"contents": {}}')
    music.search_songs("d")
    assert len(own.calls) == 2


def test_a_search_does_not_need_the_node(catalogs: Catalogs) -> None:
    music, own, mum, _clock = catalogs
    for n in range(int(OWN_LEAD) + 1):
        music.search_songs(f"song {n}")
    mum.answer = ConnectionError("gone")
    asked = len(own.calls)
    music.search_songs("a")
    music.search_songs("b")
    # The node rests now.
    assert (len(own.calls), len(mum.calls)) == (asked + 2, 1)


def test_the_next_page_comes_over_the_same_line(tmp_path: Path) -> None:
    calls: list[str] = []

    def line(name: str) -> Callable[..., tuple[int, bytes]]:
        def fetch(_method: str, _url: str, headers: dict[str, str], _body: Any) -> tuple[int, bytes]:
            calls.append(f"{name} {headers.get('X-Goog-Visitor-Id', '-')}")
            following = [{"nextRadioContinuationData": {"continuation": "next"}}]
            songs = {"contents": [], "continuations": following}
            answer = {
                "contents": {"playlistPanelRenderer": songs},
                "responseContext": {"visitorData": f"visitor of {name}"},
            }
            return 200, json.dumps(answer).encode()

        return fetch

    setup = Setup(tmp_path, "Mum")
    route = Route("mum", setup.all[1].line.catalog, line("mum"))
    music = WebYtMusicClient(fetch=line("own"), more_routes=lambda: [route], clock=setup.clock)
    position = music.radio(VIDEO).next
    assert position is not None
    for _ in range(30):
        music.radio(VIDEO)
    calls.clear()
    for _ in range(5):
        music.radio_page(position)
    assert calls == ["own visitor of own"] * 5


# --- Spotify ----------------------------------------------------------------------------------------------


def test_spotify_changes_the_line_only_for_a_reason(tmp_path: Path) -> None:
    setup = Setup(tmp_path, "Mum")
    calls: list[str] = []
    status = {"own": 200, "mum": 200}

    def line(name: str) -> Callable[..., tuple[int, bytes]]:
        def fetch(*_request: object) -> tuple[int, bytes]:
            calls.append(name)
            if status[name] == 0:
                raise ConnectionError("gone")
            return status[name], name.encode()

        return fetch

    setup.sources.own.fetch, setup.all[1].fetch = line("own"), line("mum")

    def ask() -> int:
        return setup.sources.fetch_spotify("GET", "https://open.spotify.com/", {}, None)[0]

    for _ in range(100):
        ask()
    changes = sum(before != after for before, after in pairwise(calls))
    assert 0 < changes < 6 and calls.count("mum") > 30
    # Too much: the other one takes over at once.
    status["own"] = status["mum"] = 429
    assert ask() == 429
    calls.clear()
    status["mum"] = 200
    assert ask() == 429 and calls == ["own"]
    setup.clock.now += 601
    status["own"] = 429
    assert ask() == 200
    # A node that is gone costs nothing but time.
    setup.clock.now += 601
    status.update(own=200, mum=0)
    assert ask() == 200 and ask() == 200
    setup.sources.own.fetch = line("mum")
    with pytest.raises(OSError):
        ask()


# --- what a node sends ------------------------------------------------------------------------------------


def line(value: dict[str, Any]) -> bytes:
    return json.dumps(value).encode() + b"\n"


SONG = {"id": VIDEO, "title": "Song", "acodec": "mp4a.40.2"}
FILES = [{"type": "m4a", "size": 6}, {"type": "webp", "size": 3}]


def remote(setup: Setup, *answers: bytes | list[bytes]) -> NodeDownloader:
    setup.hub.answers = list(answers)
    client = NodeClient(cast(NodeHub, setup.hub), 1)
    return NodeDownloader(setup.settings, client, setup.all[1].line.pacer)


def test_a_song_of_a_node(tmp_path: Path) -> None:
    setup = Setup(tmp_path, "Mum")
    head = line({"info": SONG, "loudness": -9.5, "files": FILES})
    # In pieces as the line makes them.
    pieces = [line({"progress": [0, 0]}) + line({"progress": [1, 4]})[:5], line({"progress": [1, 4]})[5:]]
    seen: list[float] = []
    downloader = remote(setup, [*pieces, head + b"son", b"g!!pi", b"c"])
    result = downloader.download(VIDEO, setup.work, seen.append)
    assert result.audio_path.read_bytes() == b"song!!"
    assert result.thumbnail_path is not None and result.thumbnail_path.read_bytes() == b"pic"
    assert (result.loudness, result.info.title) == (-9.5, "Song")
    assert seen == [0.0, 0.0, 0.25]
    asked = setup.hub.requests[0][2]
    assert asked["url"].endswith(VIDEO) and asked["download"] and asked["fast"] and asked["flat"] is None
    assert setup.hub.closed == 1


def test_a_node_tries_the_other_clients_as_well(tmp_path: Path) -> None:
    setup = Setup(tmp_path, "Mum")
    error = line({"error": "ERROR: This video is DRM protected", "too_large": False})
    downloader = remote(setup, error, error)
    assert code_of(lambda: downloader.download(VIDEO, setup.work, lambda _value: None)) == "drm_protected"
    assert [request[2]["fast"] for request in setup.hub.requests] == [True, False]
    error = line({"error": "Sign in to confirm you’re not a bot"})  # noqa: RUF001
    assert code_of(lambda: remote(setup, error).video_info(VIDEO)) == "bot_detected"
    large = line({"error": "too large", "too_large": True})
    assert code_of(lambda: remote(setup, large).video_info(VIDEO)) == "too_large"


def test_a_search_through_a_node(tmp_path: Path) -> None:
    setup = Setup(tmp_path, "Mum")
    song = {"id": "1", "title": "A", "webpage_url": URL}
    closed = {"transcodings": [{"format": {"protocol": "ctr-encrypted-hls"}}]}
    entries = [song, {**song, "id": "2", "media": closed}, "nonsense"]
    found = remote(setup, line({"info": {"entries": entries}})).search_soundcloud("a")
    assert [track.youtube_id for track in found] == ["1"]
    asked = setup.hub.requests[0][2]
    assert (asked["url"], asked["flat"], asked["download"]) == ("scsearch100:a", 100, False)


@pytest.mark.parametrize(
    "answer",
    [
        b"",
        b"no json\n",
        b"[]\n",
        b"[" * 100_000 + b"\n",
        line({"refused": "x"}),
        line({"progress": "x"}),
        line({"progress": [1, float("inf")]}),
        line({"info": {**SONG, "id": "../../etc/passwd"}, "files": FILES}),
        line({"info": SONG}),
        line({"info": SONG, "files": []}),
        line({"info": SONG, "files": [{"type": "../x", "size": 1}]}),
        line({"info": SONG, "files": [{"type": "m4a", "size": 10**12}]}),
        line({"info": SONG, "files": [{"type": "m4a", "size": -1}]}),
        line({"info": SONG, "files": [{"type": "m4a", "size": 1}] * 2}) + b"ab",
        line({"info": SONG, "files": FILES}) + b"short",
    ],
)
def test_nonsense_of_a_node_is_no_song(tmp_path: Path, answer: bytes) -> None:
    setup = Setup(tmp_path, "Mum")
    downloader = remote(setup, answer)
    with pytest.raises(NodeFailed):
        downloader.download(VIDEO, setup.work, lambda _value: None)
    assert setup.hub.closed == 1


def test_a_node_that_hangs_is_not_waited_for(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """It says every second that it is still at it."""
    setup = Setup(tmp_path, "Mum")
    clock = Clock()
    monkeypatch.setattr(node_loading, "time", type("Time", (), {"monotonic": clock}))

    class Hanging(list[bytes]):
        def __init__(self, first: bytes = b"", again: bytes = line({"progress": [0, 0]})) -> None:
            super().__init__([first])
            self.again = again

        def __iter__(self) -> Iterator[bytes]:
            yield self[0]
            while True:
                clock.now += 1
                yield self.again

    began = clock.now
    with pytest.raises(NodeFailed):
        remote(setup, Hanging()).video_info(VIDEO)
    assert clock.now - began == pytest.approx(node_loading.QUESTION_S, abs=2)
    began = clock.now
    # The next one may work, so the node does not have to rest.
    with pytest.raises(DownloadError) as caught:
        remote(setup, Hanging()).download(VIDEO, setup.work, lambda _value: None)
    assert caught.value.code == "network_error" and not isinstance(caught.value, NodeFailed)
    assert clock.now - began == pytest.approx(node_loading.SONG_S, abs=2)
    client = NodeClient(cast(NodeHub, setup.hub), 1)
    setup.hub.answers = [Hanging(line({"status": 200, "encoding": ""}), b"x")]
    with pytest.raises(ConnectionError, match="too long"):
        client.fetch("GET", "https://music.youtube.com/", {}, None)
    assert setup.hub.closed == 3


@pytest.mark.parametrize("loudness", ["x", True, float("nan"), 1000, -1000, None])
def test_a_strange_loudness_is_measured_again(tmp_path: Path, loudness: Any) -> None:
    setup = Setup(tmp_path, "Mum")
    answer = line({"info": SONG, "loudness": loudness, "files": FILES}) + b"song!!pic"
    assert remote(setup, answer).download(VIDEO, setup.work, lambda _value: None).loudness is None


def test_a_catalog_through_a_node(tmp_path: Path) -> None:
    setup = Setup(tmp_path, "Mum")
    client = NodeClient(cast(NodeHub, setup.hub), 1)

    def ask(answer: bytes, body: bytes = b"{}") -> tuple[int, bytes]:
        setup.hub.answers = [answer]
        return client.fetch("POST", "https://music.youtube.com/", {"A": "b"}, body)

    packed = gzip.compress(b"page")
    assert ask(line({"status": 200, "encoding": "gzip"}) + packed) == (200, b"page")
    assert ask(line({"status": 429, "encoding": ""}) + b"page") == (429, b"page")
    assert setup.hub.requests[0][2]["content"] == "{}"
    bomb = gzip.compress(b"0" * 20 * 1024**2)
    for wrong in (
        line({"status": 200, "encoding": "gzip"}) + b"x",
        line({"status": 200, "encoding": "gzip"}) + packed[:-3],
        line({"status": 200, "encoding": "gzip"}) + bomb,
        line({"status": 200, "encoding": "br"}) + b"x",
        line({"status": "200"}),
        line({"error": "gone"}),
    ):
        with pytest.raises(ConnectionError):
            ask(wrong)
    asked = len(setup.hub.requests)
    # The node would end the connection.
    with pytest.raises(OSError):
        ask(b"", b"x" * 100_000)
    assert len(setup.hub.requests) == asked
    setup.hub.status = 403
    with pytest.raises(ConnectionError):
        ask(b"")


# --- the admin area ---------------------------------------------------------------------------------------


def test_what_admins_see_and_choose(admin_client: TestClient, app: FastAPI) -> None:
    node_id = admin_client.post("/api/nodes", json={"name": "Attic", "place": "Mum"}).json()["id"]
    shown = admin_client.get("/api/nodes").json()
    assert shown["load"] == {"state": "ready", "until": None, "songs_today": 0, "songs_now": 0}
    assert shown["nodes"][0]["loads_music"] and shown["nodes"][0]["load"]["state"] == "refused"
    changed = admin_client.patch(f"/api/nodes/{node_id}", json={"loads_music": False}).json()
    assert not changed["nodes"][0]["loads_music"] and changed["nodes"][0]["load"]["state"] == "off"
    sources: Sources = app.state.sources
    changed = admin_client.patch(f"/api/nodes/{node_id}", json={"loads_music": True}).json()
    source = sources._nodes[node_id]
    app.state.nodes._reports[node_id] = Report(version="1", ytdlp="1")
    source.line.brake.pull("bot_detected")
    load = admin_client.get("/api/nodes").json()["nodes"][0]["load"]
    assert load["state"] == "blocked" and load["until"].endswith("Z")
    source.fails_until = time.monotonic() + 100
    with db_session(admin_client) as db:
        known = db.get(Node, node_id)
        assert known is not None
        known.last_seen_at = utcnow()
        db.commit()
    assert admin_client.get("/api/nodes").json()["nodes"][0]["problems"] == ["loads_nothing"]
    admin_client.delete(f"/api/nodes/{node_id}")
    assert sources._nodes == {}


# --- everything together ----------------------------------------------------------------------------------

# The real program of the node, only without yt-dlp and the catalogs.
PROGRAM = """
import gzip
import sys
from pathlib import Path
import httpx
from homejam_node import __main__, loading
song, picture = map(Path, sys.argv[1:3])
del sys.argv[1:]
def load(order, folder, progress):
    progress(1, 2)
    files = []
    for source in (song, picture):
        files.append(folder / ("dQw4w9WgXcQ" + source.suffix))
        files[-1].write_bytes(source.read_bytes())
    info = {"id": "dQw4w9WgXcQ", "title": "Song", "channel": "Artist - Topic", "duration": 3}
    return loading.Loaded(info, tuple(files), -20.25)
async def web(request):
    assert request.url.host == "music.youtube.com" and b"WEB_REMIX" in await request.aread()
    async def page():
        yield gzip.compress(b'{"contents": {}}')
    return httpx.Response(200, content=page(), headers={"content-encoding": "gzip"})
real = loading.Loader
__main__.Loader = lambda cookies: real(cookies, httpx.MockTransport(web), load)
__main__.main()
"""


@pytest.fixture
def running(tmp_path: Path) -> Iterator[tuple[FastAPI, httpx.Client]]:
    """A real server on a port, and the token of a node as `NODE_TOKEN` in the client."""
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    app = create_app(
        Settings(
            data_dir=tmp_path / "data",
            database_url=new_database(),
            public_url=url,
            session_secret="x" * 40,
        )
    )
    server = uvicorn.Server(
        uvicorn.Config(app, port=port, log_config=None, ws="none", timeout_graceful_shutdown=1)
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    wait_for(lambda: server.started)
    with httpx.Client(base_url=url, headers={"Origin": url}, timeout=30) as http:
        yield app, http
    server.should_exit = True
    thread.join(20)


def wait_for(condition: Callable[[], object], seconds: float = 20) -> None:
    end = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < end, "It takes too long"
        time.sleep(0.05)


@pytest.mark.skipif(not (NODE / ".venv").is_dir(), reason="the node is not installed")
def test_a_song_through_the_real_node(running: tuple[FastAPI, httpx.Client], tmp_path: Path) -> None:
    app, http = running
    account = {"username": "admin", "password": "adminpass1", "code": app.state.setup_code.value}
    assert http.post("/api/auth/setup", json=account).status_code == 201
    created = http.post("/api/nodes", json={"name": "Attic", "place": "Mum"}).json()
    song, picture = tmp_path / "song.m4a", tmp_path / "picture.jpg"
    make_tone(song, 3)
    make_image(picture, 640, 480)
    own = FakeDownloader()
    app.state.sources.own.downloader = own
    app.state.sources.own.line.brake.pull("bot_detected")
    process = subprocess.Popen(
        [NODE / ".venv" / "bin" / "python", "-c", PROGRAM, song, picture],
        env={
            "PATH": os.environ["PATH"],
            "SERVER_URL": str(http.base_url).rstrip("/"),
            "NODE_TOKEN": created["token"],
            "LOAD_MUSIC": "true",
        },
    )
    try:
        wait_for(lambda: app.state.sources.extra_slots() == 2)
        answer = http.post("/api/import", json={"url": f"https://youtu.be/{VIDEO}", "mode": "video"})
        assert answer.status_code in (200, 201, 202), answer.text

        def track() -> Track | None:
            with app.state.sessionmaker() as db:
                found: Track | None = db.scalar(select(Track))
                return found

        wait_for(lambda: (known := track()) is not None and known.status in ("ready", "failed"))
        known = track()
        assert known is not None and (known.status, known.title) == ("ready", "Song")
        # As the node said, so the server did not measure it again.
        assert known.loudness_lufs == -20.25 and known.cover_id == VIDEO
        shown = http.get("/api/nodes").json()
        assert shown["load"]["state"] == "blocked" and shown["nodes"][0]["load"]["songs_today"] == 1
        assert own.calls == []
        # A search as well.
        music: WebYtMusicClient = app.state.ytmusic
        music._own.throttle.blocked()
        assert music.search_songs("a") == ()
        # Songs do not count as a backup.
        assert not app.state.nodes.moved
    finally:
        process.terminate()
        process.wait(10)
