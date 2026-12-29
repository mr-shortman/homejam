"""What the server may ask for, and how the answers look. Nothing here touches the network."""

import asyncio
import gzip
import json
import shutil
import subprocess
import threading
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Any, ClassVar

import httpx
import pytest

from homejam_node.loading import (
    MAX_SONG_BYTES,
    Loaded,
    Loader,
    NotAllowed,
    Order,
    TooLarge,
    load_with_ytdlp,
    measure_loudness,
    options,
    parse_order,
)

VIDEO = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"


async def streamed(content: bytes) -> AsyncIterator[bytes]:
    yield content


def ask(loader: Loader, **request: Any) -> bytes:
    async def main() -> bytes:
        return b"".join([part async for part in loader.answer(request)])

    return asyncio.run(main())


@pytest.mark.parametrize(
    "url",
    [
        VIDEO,
        "https://www.youtube.com/playlist?list=PLabcdefghijkl",
        "https://soundcloud.com/some-artist/a_song",
        "ytsearch20:daft punk: one more time?",
        "scsearch100:björk",
    ],
)
def test_addresses_of_songs(url: str) -> None:
    assert parse_order({"url": url, "download": True, "fast": True}) == Order(url, True, True, None)


@pytest.mark.parametrize(
    "url",
    [
        None,
        "http://192.168.0.1/",
        "file:///etc/passwd",
        "https://www.youtube.com/watch?v=short",
        VIDEO + "&x=http://192.168.0.1",
        "https://www.youtube.com.evil.example/watch?v=dQw4w9WgXcQ",
        "https://soundcloud.com/a/b/../../c",
        "ytsearch5:a\nb",
        "gvsearch5:a",
    ],
)
def test_other_addresses_are_refused(url: str | None) -> None:
    with pytest.raises(NotAllowed):
        parse_order({"url": url})
    assert "refused" in json.loads(ask(Loader(load=lambda *_: Loaded()), op="extract", url=url))


@pytest.mark.parametrize("flat", [0, -1, 10**6, "5", True])
def test_lists_have_a_length(flat: Any) -> None:
    with pytest.raises(NotAllowed):
        parse_order({"url": VIDEO, "flat": flat})


def test_a_song_comes_with_its_picture() -> None:
    folders = []

    def load(order: Order, folder: Path, progress: Callable[[int, int], None]) -> Loaded:
        folders.append(folder)
        progress(5, 10)
        song, picture = folder / "x.m4a", folder / "x.webp"
        song.write_bytes(b"song" * 50_000)
        picture.write_bytes(b"picture")
        return Loaded({"id": "x"}, (song, picture), -9.5)

    head, _, rest = ask(Loader(load=load), op="extract", url=VIDEO, download=True).partition(b"\n")
    assert json.loads(head) == {
        "info": {"id": "x"},
        "loudness": -9.5,
        "files": [{"type": "m4a", "size": 200_000}, {"type": "webp", "size": 7}],
    }
    assert rest == b"song" * 50_000 + b"picture"
    assert not folders[0].exists()


def test_the_progress_and_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("homejam_node.loading.PROGRESS_S", 0.01)

    def load(order: Order, folder: Path, progress: Callable[[int, int], None]) -> Loaded:
        progress(5, 10)
        threading.Event().wait(0.1)
        return Loaded(error="Private video")

    lines = [json.loads(line) for line in ask(Loader(load=load), op="extract", url=VIDEO).splitlines()]
    assert {"progress": [5, 10]} in lines
    assert lines[-1] == {"error": "Private video", "too_large": False}


def test_it_stops_when_nobody_waits_any_more(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("homejam_node.loading.PROGRESS_S", 0.01)
    stopped = threading.Event()

    def load(order: Order, folder: Path, progress: Callable[[int, int], None]) -> Loaded:
        try:
            while True:
                progress(1, 2)
        finally:
            stopped.set()

    async def main() -> None:
        parts = Loader(load=load).answer({"op": "extract", "url": VIDEO})
        await anext(parts)
        await parts.aclose()

    asyncio.run(main())
    assert stopped.is_set()


def test_youtube_sees_the_same_guest_again(tmp_path: Path) -> None:
    kept = tmp_path / ".cookies.txt"
    seen = []

    def load(order: Order, folder: Path, progress: Callable[[int, int], None]) -> Loaded:
        jar = folder / "cookies.txt"
        seen.append(jar.read_text() if jar.exists() else None)
        jar.write_text(f"guest {len(seen)}")
        return Loaded({"id": "x"}) if len(seen) != 2 else Loaded(error="Sign in to confirm")

    for _ in range(3):
        ask(Loader(kept, load=load), op="extract", url=VIDEO)
    # What came with an error does not replace anything.
    assert seen == [None, "guest 1", "guest 1"] and kept.read_text() == "guest 3"
    assert [path.name for path in tmp_path.iterdir()] == [".cookies.txt"]
    # Without a place to write it works all the same.
    ask(Loader(tmp_path / "gone" / "x", load=load), op="extract", url=VIDEO)


# --- catalogs -----------------------------------------------------------------------------------------------


def test_a_catalog_answers_packed() -> None:
    packed = gzip.compress(b'{"contents": 1}')

    def web(request: httpx.Request) -> httpx.Response:
        assert request.headers["x-goog-visitor-id"] == "v" and request.content == b"{}"
        assert "cookie" not in request.headers
        headers = {"content-encoding": "gzip", "set-cookie": "a=b; Domain=music.youtube.com"}
        return httpx.Response(429, content=streamed(packed), headers=headers)

    loader = Loader(transport=httpx.MockTransport(web))
    for _ in range(2):
        answer = ask(
            loader,
            op="fetch",
            method="POST",
            url="https://music.youtube.com/youtubei/v1/search?prettyPrint=false",
            headers={"X-Goog-Visitor-Id": "v"},
            content="{}",
        )
        head, _, body = answer.partition(b"\n")
        assert json.loads(head) == {"status": 429, "encoding": "gzip"} and body == packed


@pytest.mark.parametrize(
    "change",
    [
        {"url": "http://music.youtube.com/"},
        {"url": "https://192.168.0.1/"},
        {"url": "https://music.youtube.com:8443/"},
        {"url": "https://music.youtube.com@evil.example/"},
        {"url": "https://evil.example/music.youtube.com"},
        {"url": "https://["},
        {"url": None},
        {"method": "DELETE"},
        {"headers": {"Cookie": "a"}},
        {"headers": {"Host": "a"}},
        {"headers": None},
        {"content": {}},
    ],
)
def test_no_way_into_other_networks(change: dict[str, Any]) -> None:
    def web(_request: httpx.Request) -> httpx.Response:
        raise AssertionError("asked")

    request = {"op": "fetch", "method": "GET", "url": "https://open.spotify.com/", "headers": {}, **change}
    assert "refused" in json.loads(ask(Loader(transport=httpx.MockTransport(web)), **request))


def test_a_catalog_that_leads_elsewhere_or_does_not_answer() -> None:
    def moved(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, content=streamed(b""), headers={"location": "http://192.168.0.1/"})

    request = {"op": "fetch", "method": "GET", "url": "https://open.spotify.com/", "headers": {}}
    assert json.loads(ask(Loader(transport=httpx.MockTransport(moved)), **request))["status"] == 302

    def gone(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("gone")

    assert json.loads(ask(Loader(transport=httpx.MockTransport(gone)), **request)) == {"error": "gone"}


# --- yt-dlp -------------------------------------------------------------------------------------------------


class FakeYoutubeDL:
    info: ClassVar[dict[str, Any]] = {}
    files: ClassVar[dict[str, bytes]] = {}
    error: ClassVar[Exception | None] = None

    def __init__(self, options: dict[str, Any], auto_init: bool) -> None:
        self.options = options

    def __enter__(self) -> "FakeYoutubeDL":
        return self

    def __exit__(self, *_args: object) -> None:
        pass

    def add_info_extractor(self, extractor: Any) -> None:
        self.extractor = extractor

    def extract_info(self, url: str, download: bool) -> dict[str, Any]:
        if self.error is not None:
            raise self.error
        for name, content in self.files.items() if download else ():
            Path(self.options["outtmpl"]).with_name(name).write_bytes(content)
        return self.info

    @staticmethod
    def sanitize_info(info: dict[str, Any]) -> dict[str, Any]:
        return info


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> type[FakeYoutubeDL]:
    import yt_dlp

    class Fake(FakeYoutubeDL):
        pass

    monkeypatch.setattr(yt_dlp, "YoutubeDL", Fake)
    return Fake


def nothing(_done: int, _total: int) -> None:
    pass


def test_only_what_the_server_uses_is_sent(tmp_path: Path, fake: type[FakeYoutubeDL]) -> None:
    fake.info = {"id": "x", "title": "Song", "url": "https://secret", "formats": [1], "acodec": "opus"}
    fake.files = {"x.webm": b"song", "x.jpg": b"picture", "cookies.txt": b"", "x.part": b""}
    loaded = load_with_ytdlp(Order(VIDEO, True, True, None), tmp_path, nothing)
    assert loaded.info == {"id": "x", "title": "Song", "acodec": "opus"}
    assert [file.name for file in loaded.files] == ["x.webm", "x.jpg"] and loaded.loudness is None
    fake.info = {"id": "l", "entries": [{"id": "a", "url": "u", "thumbnails": []}, None]}
    loaded = load_with_ytdlp(Order("scsearch100:a", False, False, 100), tmp_path, nothing)
    assert loaded.info == {"id": "l", "entries": [{"id": "a", "thumbnails": []}]} and not loaded.files


def test_what_goes_wrong(tmp_path: Path, fake: type[FakeYoutubeDL]) -> None:
    import yt_dlp

    order = Order(VIDEO, True, False, None)
    fake.info = {"id": "x", "filesize": MAX_SONG_BYTES + 1}
    assert load_with_ytdlp(order, tmp_path, nothing).too_large
    fake.info = {"id": "x"}
    assert not load_with_ytdlp(order, tmp_path, nothing).too_large
    fake.error = yt_dlp.utils.DownloadError("ERROR: Private video")
    assert load_with_ytdlp(order, tmp_path, nothing).error == "ERROR: Private video"
    fake.error = TooLarge()
    assert load_with_ytdlp(order, tmp_path, nothing).too_large


def test_the_options(tmp_path: Path) -> None:
    seen = []
    song = options(Order(VIDEO, True, True, None), tmp_path, lambda *values: seen.append(values))
    assert song["cookiefile"] == str(tmp_path / "cookies.txt")
    assert song["extractor_args"]["youtube"]["player_client"] == ["visionos"]
    song["progress_hooks"][0]({"downloaded_bytes": 5, "total_bytes_estimate": 10.5})
    assert seen == [(5, 10)]
    with pytest.raises(TooLarge):
        song["progress_hooks"][0]({"downloaded_bytes": MAX_SONG_BYTES + 1})
    listed = options(Order("ytsearch5:a", False, False, 5), tmp_path, nothing)
    assert listed["playlistend"] == 5 and "outtmpl" not in listed and "extractor_args" not in listed


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is not installed")
def test_the_loudness(tmp_path: Path) -> None:
    song = tmp_path / "a.m4a"
    command = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=duration=3", "-c:a", "aac", str(song)]
    subprocess.run(command, check=True)
    loudness = measure_loudness(song)
    assert loudness is not None and -30 < loudness < -10
    song.write_bytes(b"nothing")
    assert measure_loudness(song) is None
