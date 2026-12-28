"""Snapcast against a small copy of snapserver on localhost; a script takes the place of ffmpeg."""

import asyncio
import json
import logging
import os
import sys
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any, cast
from urllib.parse import parse_qs, unquote, urlsplit

import pytest

from homejam_bridge.audio import AudioServer
from homejam_bridge.discovery import SNAPCAST_GONE_S, SnapcastWatch
from homejam_bridge.outputs import snapcast
from homejam_bridge.outputs.base import OutputError, Status
from homejam_bridge.outputs.mixer import BYTES_PER_MS, CHUNK_BYTES, CHUNK_MS, Source
from homejam_bridge.outputs.pcm import LEAD_S, PcmStream
from homejam_bridge.outputs.snapcast import SnapcastOutput, Snapserver, scaled
from tests.helpers import FakeClock, media, run, until

# Track 404 is broken, 7 lasts 50 ms and a half sample, 8 lasts 300 ms, all others a minute. Every byte is
# the track number.
FAKE_FFMPEG = """#!{python}
import sys
track = int(sys.argv[sys.argv.index("-i") + 1].rpartition("/")[2].removesuffix(".m4a"))
if track == 404:
    sys.exit(1)
sys.stdout.buffer.write(bytes([track]) * {{7: 50 * 192 + 2, 8: 300 * 192}}.get(track, 60_000 * 192))
"""


@pytest.fixture(autouse=True)
def ffmpeg(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    script = tmp_path / "ffmpeg"
    script.write_text(FAKE_FFMPEG.format(python=sys.executable))
    script.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path), prepend=":")
    monkeypatch.setattr(snapcast, "RETRY_S", 0.02)


class FakeSnapserver:
    def __init__(self) -> None:
        self.groups: dict[str, dict[str, Any]] = {}
        self.streams: dict[str, str] = {"default": "", "radio": ""}
        self.received: dict[str, bytearray] = {}
        # Whether it reads the audio of the streams, and whether it sees the same folder as the bridge.
        self.reads = self.same_folder = True
        self.port = 0
        self.number = 0
        self._server: asyncio.Server | None = None
        self._writers: list[asyncio.StreamWriter] = []
        self._readers: dict[str, asyncio.Task[None]] = {}
        for name in ("Kitchen", "Bath"):
            self.groups[f"g-{name}"] = {"stream": "default", "muted": False, "clients": [self.client(name)]}

    def client(self, name: str, percent: int = 100) -> dict[str, Any]:
        volume = {"percent": percent, "muted": False}
        return {
            "id": name.lower(),
            "connected": True,
            "config": {"name": "", "volume": volume},
            "host": {"name": name},
        }

    async def start(self) -> None:
        self._server = await asyncio.start_server(self._serve, "127.0.0.1", self.port)
        self.port = self._server.sockets[0].getsockname()[1]

    async def stop(self) -> None:
        """Forgets the streams that were added, like a restart of the real one."""
        assert self._server is not None
        self._server.close()
        for writer in self._writers:
            writer.close()
        for name in list(self._readers):
            self._readers.pop(name).cancel()
            del self.streams[name]
        for group in self.groups.values():
            if group["stream"] not in self.streams:
                group["stream"] = "default"

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self._writers.append(writer)
        while line := await reader.readline():
            request = json.loads(line)
            try:
                answer = {"result": self.answer(request["method"], request["params"])}
            except KeyError as error:
                answer = {"error": {"code": -32603, "message": "Internal error", "data": f"unknown {error}"}}
            writer.write(json.dumps({"id": request["id"], "jsonrpc": "2.0"} | answer).encode() + b"\r\n")

    def notify(self) -> None:
        for writer in self._writers:
            writer.write(b'{"jsonrpc":"2.0","method":"Server.OnUpdate","params":{}}\r\n')

    def answer(self, method: str, params: dict[str, Any]) -> Any:
        if method == "Server.GetStatus":
            groups = [
                {
                    "id": key,
                    "name": g.get("name", ""),
                    "muted": g["muted"],
                    "stream_id": g["stream"],
                    "clients": g["clients"],
                }
                for key, g in self.groups.items()
            ]
            streams = [
                {
                    "id": name,
                    "uri": {"host": "", "path": at} if at.startswith("/") else {"host": at, "path": ""},
                }
                for name, at in self.streams.items()
            ]
            return {"server": {"groups": groups, "streams": streams}}
        if method == "Stream.AddStream":
            uri = urlsplit(params["streamUri"])
            query = parse_qs(uri.query)
            name = query["name"][0]
            mode = {"tcp": "client", "pipe": "create"}[uri.scheme]
            assert (query["mode"], query["sampleformat"]) == ([mode], ["48000:16:2"])
            assert name not in self.streams
            path = unquote(uri.path)
            self.streams[name] = uri.netloc or path
            self.received[name] = bytearray()
            if uri.scheme == "tcp":
                reading = self._read(name, uri.hostname, uri.port)
            else:
                if self.same_folder and not os.path.exists(path):
                    os.mkfifo(path)
                reading = self._read_fifo(name, path)
            self._readers[name] = asyncio.create_task(reading)
        elif method == "Stream.RemoveStream":
            del self.streams[params["id"]]
            if params["id"] in self._readers:
                self._readers.pop(params["id"]).cancel()
        elif method == "Group.SetStream":
            assert params["stream_id"] in self.streams
            self.groups[params["id"]]["stream"] = params["stream_id"]
        elif method == "Group.SetClients":
            self.set_clients(params["id"], params["clients"])
        elif method == "Group.SetName":
            self.groups[params["id"]]["name"] = params["name"]
        elif method == "Group.SetMute":
            self.groups[params["id"]]["muted"] = params["mute"]
        elif method == "Client.SetVolume":
            clients = {c["id"]: c for g in self.groups.values() for c in g["clients"]}
            clients[params["id"]]["config"]["volume"] = params["volume"]
        else:
            raise KeyError(method)
        return {}

    def set_clients(self, group_id: str, wanted: list[str]) -> None:
        """Like the real one: who is not in the list gets a group of its own with the same stream."""
        group = self.groups[group_id]
        for client in list(group["clients"]):
            if client["id"] not in wanted:
                group["clients"].remove(client)
                self.number += 1
                key = f"n{self.number}"
                self.groups[key] = {"stream": group["stream"], "muted": False, "clients": [client]}
        for key, other in list(self.groups.items()):
            for client in list(other["clients"]):
                if key != group_id and client["id"] in wanted:
                    other["clients"].remove(client)
                    group["clients"].append(client)
            if not other["clients"]:
                del self.groups[key]

    def rooms(self) -> dict[str, str]:
        """The speakers of every group with its stream."""
        return {" ".join(sorted(c["id"] for c in g["clients"])): g["stream"] for g in self.groups.values()}

    async def _read(self, name: str, host: str | None, port: int | None) -> None:
        if not self.reads:
            return
        reader, writer = await asyncio.open_connection(host, port)
        try:
            while data := await reader.read(65536):
                self.received[name] += data
        finally:
            writer.close()

    async def _read_fifo(self, name: str, path: str) -> None:
        """Like the real one: opens it for a moment again and again until somebody writes."""
        while self.reads:
            fifo = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
            try:
                while True:
                    try:
                        data = os.read(fifo, CHUNK_BYTES)
                    except BlockingIOError:
                        await asyncio.sleep(0.005)
                        continue
                    if not data:
                        break
                    self.received[name] += data
            finally:
                os.close(fifo)
            await asyncio.sleep(0.02)

    def playing(self) -> dict[str, str]:
        return {key.removeprefix("g-"): group["stream"] for key, group in self.groups.items()}

    def join(self) -> None:
        """Kitchen and Bath become one group."""
        self.groups["g-Kitchen"]["clients"] += self.groups.pop("g-Bath")["clients"]
        self.notify()


class Setup:
    """The outputs as the bridge would have them."""

    def __init__(self) -> None:
        self.fake = FakeSnapserver()
        self.outputs: dict[str, SnapcastOutput] = {}
        self.events: list[str] = []
        self.server: Snapserver
        self.watch: SnapcastWatch

    def add(self, output: SnapcastOutput) -> None:
        self.outputs[output.name] = output
        self.events.append(f"add {output.name}")

    async def remove(self, external_id: str) -> None:
        self.events.append(f"remove {external_id}")

    def changed(self) -> None:
        self.events.append("changed")


def snapcast_test(test: Callable[[Setup], Awaitable[None]], fifo_folder: Path | None = None) -> None:
    async def wrapped() -> None:
        setup = Setup()
        await setup.fake.start()
        folder = str(fifo_folder) if fifo_folder is not None else None
        setup.server = Snapserver("127.0.0.1", setup.fake.port, fifo_folder=folder)
        setup.watch = SnapcastWatch(cast(Any, setup), setup.server)
        setup.server.start()
        await until(lambda: setup.server.connected)
        await setup.watch.once()
        try:
            await test(setup)
        finally:
            for output in setup.outputs.values():
                await output.close()
            await setup.server.close()
            await setup.fake.stop()

    run(wrapped)


async def plays(output: SnapcastOutput) -> None:
    for _ in range(500):
        if (await output.poll()).status is Status.PLAYING:
            return
        await asyncio.sleep(0.01)
    raise AssertionError("the output does not play")


def test_two_speakers_play_different_music_at_once(audio: AudioServer) -> None:
    async def test(setup: Setup) -> None:
        fake, kitchen, bath = setup.fake, setup.outputs["Kitchen"], setup.outputs["Bath"]
        fake.groups["g-Bath"]["stream"] = "radio"
        assert (kitchen.external_id, kitchen.kind) == ("snapcast:kitchen", "snapcast")
        await asyncio.gather(
            kitchen.load(media(audio, track_id=1), 0), bath.load(media(audio, track_id=2), 0)
        )
        await asyncio.gather(plays(kitchen), plays(bath))
        assert fake.playing() == {"Kitchen": "Homejam Kitchen", "Bath": "Homejam Bath"}
        await until(lambda: all(len(data) > CHUNK_BYTES for data in fake.received.values()))
        assert set(fake.received["Homejam Kitchen"]) == {1}
        assert set(fake.received["Homejam Bath"]) == {2}
        await bath.stop()
        assert fake.playing() == {"Kitchen": "Homejam Kitchen", "Bath": "radio"}
        assert (await kitchen.poll()).status is Status.PLAYING
        await kitchen.stop()
        assert fake.playing() == {"Kitchen": "default", "Bath": "radio"}
        assert list(fake.streams) == ["default", "radio"]

    snapcast_test(test)


def test_speakers_with_the_same_name_get_different_streams(audio: AudioServer) -> None:
    async def test(setup: Setup) -> None:
        for client in setup.fake.groups["g-Bath"]["clients"] + setup.fake.groups["g-Kitchen"]["clients"]:
            client["config"]["name"] = "Küche & Bad"
        await setup.watch.once()
        for output in setup.outputs.values():
            await output.load(media(audio), 0)
        assert sorted(setup.fake.playing().values()) == [
            "Homejam Küche & Bad",
            "Homejam Küche & Bad 2",
        ]

    snapcast_test(test)


def test_audio_is_sent_at_the_speed_of_the_music(audio: AudioServer) -> None:
    async def test(setup: Setup) -> None:
        kitchen = setup.outputs["Kitchen"]
        clock = asyncio.get_running_loop().time
        started = clock()
        await kitchen.load(media(audio, track_id=1), 20_000)
        await plays(kitchen)
        await asyncio.sleep(0.3)
        await kitchen.pause()
        elapsed_ms = (clock() - started) * 1000
        sent = setup.fake.received["Homejam Kitchen"]
        snapshot = await kitchen.poll()
        assert snapshot.status is Status.PAUSED
        # Everything that was sent is still heard.
        sent_ms = snapshot.position_ms - 20_000
        assert 300 <= sent_ms <= elapsed_ms + LEAD_S * 1000 + CHUNK_MS
        await until(lambda: len(sent) == sent_ms * BYTES_PER_MS)
        await asyncio.sleep(0.05)
        assert len(sent) == sent_ms * BYTES_PER_MS
        await kitchen.seek(40_000)
        assert (await kitchen.poll()).position_ms == 40_000
        await kitchen.play()
        await plays(kitchen)
        assert (await kitchen.poll()).position_ms == 40_000

    snapcast_test(test)


def test_the_position_is_what_can_be_heard(audio: AudioServer) -> None:
    async def test(setup: Setup) -> None:
        setup.server.buffer_ms = 200
        kitchen = setup.outputs["Kitchen"]
        await kitchen.load(media(audio, track_id=1), 20_000)
        await plays(kitchen)
        assert (await kitchen.poll()).position_ms == 20_000
        received = setup.fake.received["Homejam Kitchen"]
        await until(lambda: len(received) >= 500 * BYTES_PER_MS)
        heard_ms = (await kitchen.poll()).position_ms - 20_000
        assert heard_ms == pytest.approx(500 - 200 - LEAD_S * 1000, abs=3 * CHUNK_MS)

    snapcast_test(test)


def test_the_end_of_a_track_and_broken_tracks(audio: AudioServer, monkeypatch: pytest.MonkeyPatch) -> None:
    async def test(setup: Setup) -> None:
        fake, kitchen = setup.fake, setup.outputs["Kitchen"]
        await kitchen.load(media(audio, track_id=7), 0)
        await until(lambda: kitchen._stream is not None and kitchen._stream.status is Status.ENDED)
        await until(lambda: len(fake.received["Homejam Kitchen"]) == 3 * CHUNK_BYTES)
        assert (await kitchen.poll()).status is Status.ENDED
        # The next track uses the same stream.
        await kitchen.load(media(audio, track_id=404), 0)
        await until(lambda: kitchen._stream is not None and kitchen._stream.status is Status.ERROR)
        assert fake.playing()["Kitchen"] == "Homejam Kitchen"
        monkeypatch.setattr(snapcast, "IDLE_RELEASE_S", 0.02)
        assert (await kitchen.poll()).status is Status.ERROR
        await until(lambda: fake.playing()["Kitchen"] == "default")
        await until(lambda: len(fake.streams) == 2)

    snapcast_test(test)


def test_the_next_track_follows_by_itself(audio: AudioServer) -> None:
    async def test(setup: Setup) -> None:
        setup.server.buffer_ms = 100
        fake, kitchen = setup.fake, setup.outputs["Kitchen"]
        first, second = media(audio, track_id=8), media(audio, track_id=2, duration_ms=60_000)
        await kitchen.load(first, 0)
        await plays(kitchen)
        await kitchen.prepare(media(audio, track_id=3), 0)
        await kitchen.prepare(second, 0)
        received = fake.received["Homejam Kitchen"]
        await until(lambda: 2 in received)
        # It is not heard yet.
        assert (await kitchen.poll()).secret == first.secret
        await until(lambda: received.count(2) > 200 * BYTES_PER_MS)
        snapshot = await kitchen.poll()
        assert (snapshot.status, snapshot.secret, snapshot.duration_ms) == ("playing", second.secret, 60_000)
        assert received.count(8) == 300 * BYTES_PER_MS
        assert set(received) == {2, 8}
        # "Play" goes on with the second one.
        await kitchen.pause()
        paused = await kitchen.poll()
        await kitchen.play()
        await plays(kitchen)
        snapshot = await kitchen.poll()
        assert (snapshot.secret, snapshot.position_ms) == (second.secret, paused.position_ms)

    snapcast_test(test)


def test_another_stream_takes_the_speaker_over(audio: AudioServer) -> None:
    async def test(setup: Setup) -> None:
        kitchen = setup.outputs["Kitchen"]
        await kitchen.load(media(audio), 0)
        await plays(kitchen)
        setup.fake.groups["g-Kitchen"]["stream"] = "radio"
        setup.fake.notify()
        await until(setup.server.changed.is_set)
        await setup.watch.once()
        assert (await kitchen.poll()).status is Status.TAKEN_OVER
        assert setup.fake.playing()["Kitchen"] == "radio"
        assert (await kitchen.poll()).status is None
        assert "Homejam Kitchen" not in setup.fake.streams

    snapcast_test(test)


def test_an_old_server_plays_in_the_whole_group(audio: AudioServer) -> None:
    async def test(setup: Setup) -> None:
        fake, kitchen, bath = setup.fake, setup.outputs["Kitchen"], setup.outputs["Bath"]
        fake.join()
        await setup.watch.once()
        await kitchen.load(media(audio, track_id=1), 0)
        await plays(kitchen)
        await bath.load(media(audio, track_id=2), 0)
        assert (await kitchen.poll()).status is Status.TAKEN_OVER
        assert fake.playing() == {"Kitchen": "Homejam Bath"}
        await bath.stop()
        # Not the stream of the other speaker, but what played before both.
        assert fake.playing() == {"Kitchen": "default"}

    snapcast_test(test)


def test_volume(audio: AudioServer) -> None:
    async def test(setup: Setup) -> None:
        fake, kitchen = setup.fake, setup.outputs["Kitchen"]
        fake.join()
        clients = fake.groups["g-Kitchen"]["clients"]
        clients[1]["config"]["volume"]["percent"] = 50
        await setup.watch.once()
        # One speaker is about itself, unless it plays for others as well.
        assert (await kitchen.poll()).volume == 1
        await kitchen.load(media(audio), 0)
        assert (await kitchen.poll()).volume == 0.75

        def volumes() -> list[tuple[int, bool]]:
            return [(c["config"]["volume"]["percent"], c["config"]["volume"]["muted"]) for c in clients]

        await kitchen.set_volume(0.3)
        assert volumes() == [(40, False), (20, False)]
        assert (await kitchen.poll()).volume == pytest.approx(0.3)
        # A single muted speaker of a group stays muted, a muted group does not.
        clients[1]["config"]["volume"]["muted"] = True
        fake.groups["g-Kitchen"]["muted"] = True
        await setup.watch.once()
        assert (await kitchen.poll()).volume == 0
        await kitchen.set_volume(0.6)
        assert volumes() == [(60, False), (20, True)]
        assert (await kitchen.poll()).volume == 0.6

    snapcast_test(test)


def test_exactly_the_chosen_speakers_play(audio: AudioServer) -> None:
    async def test(setup: Setup) -> None:
        fake, kitchen, bath = setup.fake, setup.outputs["Kitchen"], setup.outputs["Bath"]
        assert kitchen.describe()["groups"] is True
        fake.groups["g-Attic"] = {"stream": "radio", "muted": False, "clients": [fake.client("Attic")]}
        fake.join()
        fake.groups["g-Kitchen"] |= {"name": "Downstairs", "stream": "radio"}
        await setup.watch.once()
        attic = setup.outputs["Attic"]
        # Only one speaker of a group. The other one stays with what played.
        kitchen.members = ["snapcast:kitchen"]
        await kitchen.load(media(audio, track_id=1), 0)
        assert fake.rooms() == {"kitchen": "Homejam Kitchen", "bath": "radio", "attic": "radio"}
        # Somebody else on the other one.
        bath.members = ["snapcast:bath"]
        await bath.load(media(audio, track_id=2), 0)
        assert fake.rooms() == {"kitchen": "Homejam Kitchen", "bath": "Homejam Bath", "attic": "radio"}
        # The second one comes along, and another one from elsewhere.
        await kitchen.set_members(["snapcast:kitchen", "snapcast:attic", "snapcast:gone"])
        assert fake.rooms() == {"attic kitchen": "Homejam Kitchen", "bath": "Homejam Bath"}
        assert (await kitchen.poll()).status in (Status.LOADING, Status.PLAYING)
        assert (await attic.poll()).status is None
        await kitchen.set_members(["snapcast:kitchen"])
        assert fake.rooms() == {"kitchen": "Homejam Kitchen", "bath": "Homejam Bath", "attic": "radio"}
        await kitchen.stop()
        assert fake.rooms() == {"kitchen": "radio", "bath": "Homejam Bath", "attic": "radio"}
        await bath.stop()
        # The group is back, with its name.
        assert fake.rooms() == {"bath kitchen": "radio", "attic": "radio"}
        (group,) = [group for group in fake.groups.values() if len(group["clients"]) == 2]
        assert group["name"] == "Downstairs"

    snapcast_test(test)


def test_a_speaker_is_taken_out_of_a_group_that_plays(audio: AudioServer) -> None:
    async def test(setup: Setup) -> None:
        fake, kitchen, bath = setup.fake, setup.outputs["Kitchen"], setup.outputs["Bath"]
        kitchen.members = ["snapcast:kitchen", "snapcast:bath"]
        await kitchen.load(media(audio, track_id=1), 0)
        await plays(kitchen)
        assert fake.rooms() == {"bath kitchen": "Homejam Kitchen"}
        bath.members = ["snapcast:bath"]
        await bath.load(media(audio, track_id=2), 0)
        assert fake.rooms() == {"kitchen": "Homejam Kitchen", "bath": "Homejam Bath"}
        assert (await kitchen.poll()).status is Status.PLAYING
        # The speaker whose stream it is goes to somebody else, and the rest gets a stream of its own.
        await bath.stop()
        await kitchen.set_members(["snapcast:kitchen", "snapcast:bath"])
        kitchen.members = ["snapcast:kitchen"]
        await kitchen.load(media(audio, track_id=3), 0)
        assert fake.rooms() == {"kitchen": "Homejam Kitchen", "bath": "default"}
        await bath.load(media(audio, track_id=1), 0)
        assert fake.rooms() == {"kitchen": "Homejam Kitchen", "bath": "Homejam Bath"}
        await kitchen.stop()
        await bath.stop()
        assert fake.rooms() == {"kitchen": "default", "bath": "default"}

    snapcast_test(test)


def test_a_group_of_speakers_from_several_ones_is_taken_apart(audio: AudioServer) -> None:
    async def test(setup: Setup) -> None:
        fake, bath = setup.fake, setup.outputs["Bath"]
        fake.groups["g-Attic"] = {"stream": "radio", "muted": False, "clients": [fake.client("Attic")]}
        fake.join()
        await setup.watch.once()
        kitchen = setup.outputs["Kitchen"]
        kitchen.members = ["snapcast:kitchen"]
        await kitchen.load(media(audio), 0)
        bath.members = ["snapcast:attic", "snapcast:bath"]
        await bath.load(media(audio), 0)
        assert fake.rooms() == {"kitchen": "Homejam Kitchen", "attic bath": "Homejam Bath"}
        await kitchen.stop()
        await bath.stop()
        assert fake.rooms() == {"bath kitchen": "default", "attic": "radio"}

    snapcast_test(test)


def test_groups_somebody_changed_meanwhile_stay(audio: AudioServer) -> None:
    async def test(setup: Setup) -> None:
        fake, kitchen = setup.fake, setup.outputs["Kitchen"]
        fake.groups["g-Attic"] = {"stream": "default", "muted": False, "clients": [fake.client("Attic")]}
        fake.join()
        await setup.watch.once()
        kitchen.members = ["snapcast:kitchen"]
        await kitchen.load(media(audio), 0)
        # In Snapweb: the bath joins the attic.
        fake.set_clients("g-Attic", ["attic", "bath"])
        await kitchen.stop()
        assert fake.rooms() == {"kitchen": "default", "attic bath": "default"}

    snapcast_test(test)


def test_scaled() -> None:
    assert scaled([100, 50], 0) == [0, 0]
    assert scaled([0, 0], 40) == [40, 40]
    assert scaled([100, 100], 100) == [100, 100]
    assert scaled([80, 40], 80) == [90, 70]


def test_the_music_continues_after_a_restart_of_snapserver(audio: AudioServer) -> None:
    async def test(setup: Setup) -> None:
        fake, kitchen = setup.fake, setup.outputs["Kitchen"]
        await kitchen.load(media(audio), 0)
        await plays(kitchen)
        await fake.stop()
        await until(lambda: not setup.server.connected)
        await setup.watch.once()
        with pytest.raises(OutputError):
            await kitchen.poll()
        with pytest.raises(OutputError):
            await setup.outputs["Bath"].load(media(audio), 0)
        await fake.start()
        await until(lambda: setup.server.connected)
        await setup.watch.once()
        assert fake.playing()["Kitchen"] == "default"
        await plays(kitchen)
        assert fake.playing()["Kitchen"] == "Homejam Kitchen"
        await until(lambda: len(fake.received["Homejam Kitchen"]) > 0)
        assert not [event for event in setup.events if event.startswith("remove")]

    snapcast_test(test)


def test_audio_goes_through_a_fifo(audio: AudioServer, tmp_path: Path) -> None:
    folder = tmp_path / "the fifos"
    folder.mkdir()

    async def test(setup: Setup) -> None:
        fake, kitchen, bath = setup.fake, setup.outputs["Kitchen"], setup.outputs["Bath"]
        await asyncio.gather(
            kitchen.load(media(audio, track_id=1), 0), bath.load(media(audio, track_id=2), 0)
        )
        await asyncio.gather(plays(kitchen), plays(bath))
        assert fake.streams["Homejam Kitchen"] == f"{folder}/homejam-kitchen"
        await until(lambda: all(len(data) > CHUNK_BYTES for data in fake.received.values()))
        assert set(fake.received["Homejam Kitchen"]) == {1}
        assert set(fake.received["Homejam Bath"]) == {2}
        # A pause is heard as soon as over the network.
        await kitchen.pause()
        sent = (await kitchen.poll()).position_ms * BYTES_PER_MS
        await until(lambda: len(fake.received["Homejam Kitchen"]) == sent)
        await kitchen.load(media(audio, track_id=3), 0)
        await plays(kitchen)
        await until(lambda: fake.received["Homejam Kitchen"].count(3) > CHUNK_BYTES)
        await kitchen.stop()
        assert fake.playing() == {"Kitchen": "default", "Bath": "Homejam Bath"}
        # The file is still there and is used again.
        await kitchen.load(media(audio, track_id=4), 0)
        await plays(kitchen)
        assert set(fake.received["Homejam Kitchen"]) == {4}

    snapcast_test(test, folder)


def test_a_fifo_survives_a_restart_of_snapserver(audio: AudioServer, tmp_path: Path) -> None:
    async def test(setup: Setup) -> None:
        fake, kitchen = setup.fake, setup.outputs["Kitchen"]
        await kitchen.load(media(audio), 0)
        await plays(kitchen)
        await fake.stop()
        await until(lambda: not setup.server.connected)
        # The folder may be a new one afterwards.
        (tmp_path / "homejam-kitchen").unlink()
        await fake.start()
        await until(lambda: setup.server.connected)
        await setup.watch.once()
        await plays(kitchen)
        await until(lambda: len(fake.received["Homejam Kitchen"]) > 0)

    snapcast_test(test, tmp_path)


def test_a_fifo_in_another_folder_is_an_error(audio: AudioServer, tmp_path: Path) -> None:
    async def test(setup: Setup) -> None:
        setup.fake.same_folder = setup.fake.reads = False
        with pytest.raises(OutputError, match="both need the same folder"):
            await setup.outputs["Kitchen"].load(media(audio), 0)
        # Not a FIFO: it would fill the disk.
        (tmp_path / "homejam-bath").touch()
        with pytest.raises(OutputError, match="is not a FIFO"):
            await setup.outputs["Bath"].load(media(audio), 0)

    snapcast_test(test, tmp_path)


@pytest.mark.parametrize(("fifo", "advice"), [(False, "network_mode: host"), (True, "SNAPSERVER_FIFO")])
def test_audio_that_nobody_fetches_is_explained(
    audio: AudioServer,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    fifo: bool,
    advice: str,
) -> None:
    async def test(setup: Setup) -> None:
        setup.fake.reads = False
        monkeypatch.setattr(snapcast, "IGNORED_S", 0.05)
        kitchen = setup.outputs["Kitchen"]
        await kitchen.load(media(audio), 0)
        for _ in range(500):
            assert (await kitchen.poll()).status is Status.LOADING
            if caplog.messages:
                break
            await asyncio.sleep(0.01)
        # Once is enough.
        await kitchen.poll()
        [message] = caplog.messages
        assert message.startswith("Kitchen: snapserver does not fetch the audio")
        assert advice in message

    caplog.set_level(logging.WARNING)
    snapcast_test(test, tmp_path if fifo else None)


def test_leftovers_of_a_killed_bridge_are_removed() -> None:
    async def test(setup: Setup) -> None:
        fake = setup.fake
        fake.streams |= {
            "Homejam Old": "127.0.0.1:9",
            "Homejam Fifo": "/srv/fifos/homejam-bath",
            "Homejam Other": "192.168.1.9:9",
        }
        fake.groups["g-Bath"]["stream"] = "Homejam Old"
        await setup.server.remove_leftovers()
        assert list(fake.streams) == ["default", "radio", "Homejam Other"]
        assert fake.playing()["Bath"] == "default"

    snapcast_test(test)


def test_a_speaker_is_gone_after_a_while() -> None:
    async def test(setup: Setup) -> None:
        clock = FakeClock()
        setup.watch.clock = clock
        [client] = setup.fake.groups["g-Bath"]["clients"]
        await setup.watch.once()
        client["connected"] = False
        clock.now += SNAPCAST_GONE_S - 1
        await setup.watch.once()
        assert setup.events == ["add Kitchen", "add Bath"]
        clock.now += 1
        await setup.watch.once()
        assert setup.events[2:] == ["remove snapcast:bath"]
        client["connected"] = True
        await setup.watch.once()
        assert setup.events[3:] == ["add Bath"]

    snapcast_test(test)


def test_errors_of_snapserver_are_output_errors() -> None:
    async def test(setup: Setup) -> None:
        with pytest.raises(OutputError, match="unknown 'Nothing'"):
            await setup.server.call("Nothing")

    snapcast_test(test)


def test_a_missing_ffmpeg_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", "/nonexistent")

    async def test() -> None:
        changes: list[None] = []
        stream = PcmStream(lambda: changes.append(None), 1000)
        await stream.load(Source("x", "http://x/5.m4a"), 0)
        await until(lambda: bool(changes))
        assert stream.status is Status.ERROR
        await stream.close()

    run(test)
