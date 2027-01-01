"""Loads the next songs while the model still listens to the one before: over the line of a home that takes
longer than listening."""

import os
import shutil
import tempfile
import threading
from collections.abc import Iterable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from homejam_analyzer.server import Server

# While one comes over the line, the server can already make the file of the next one.
AT_ONCE = 2
FOLDER = "homejam-analyzer-"


@contextmanager
def working_folder() -> Iterator[Path]:
    """Songs are only here until the analyzer has listened to them."""
    with tempfile.TemporaryDirectory(prefix=f"{FOLDER}{os.getpid()}-") as folder:
        yield Path(folder)


def delete_leftovers() -> None:
    """What an analyzer that was killed could not delete itself."""
    for folder in Path(tempfile.gettempdir()).glob(f"{FOLDER}*"):
        pid = folder.name.removeprefix(FOLDER).partition("-")[0]
        # In a container every start has the same number.
        if pid.isdecimal() and (int(pid) == os.getpid() or not Path(f"/proc/{pid}").exists()):
            shutil.rmtree(folder, ignore_errors=True)


@dataclass
class _Song:
    folder: "tempfile.TemporaryDirectory[str]"
    file: "Future[Path]"
    dropped: threading.Event


class Ahead:
    """Only the loop calls this; the threads just load."""

    def __init__(self, server: Server) -> None:
        self._server = server
        self._songs: dict[str, _Song] = {}
        self._pool = ThreadPoolExecutor(AT_ONCE, "load")

    def want(self, audio_ids: Iterable[str]) -> None:
        """Exactly these songs, in this order. What is here already stays."""
        wanted = list(audio_ids)
        for audio_id in [audio_id for audio_id in self._songs if audio_id not in wanted]:
            self._drop(self._songs.pop(audio_id))
        for audio_id in wanted:
            if audio_id not in self._songs:
                folder = tempfile.TemporaryDirectory(prefix=f"{FOLDER}{os.getpid()}-")
                dropped = threading.Event()
                file = self._pool.submit(self._load, audio_id, Path(folder.name) / "song.m4a", dropped)
                self._songs[audio_id] = _Song(folder, file, dropped)

    @contextmanager
    def song(self, audio_id: str) -> Iterator[Path]:
        """Waits for the file. What went wrong while it was loading is raised here."""
        song = self._songs.pop(audio_id)
        try:
            yield song.file.result()
        finally:
            self._drop(song)

    def clear(self) -> None:
        self.want([])

    def close(self) -> None:
        self.clear()
        self._pool.shutdown()

    def _load(self, audio_id: str, file: Path, dropped: threading.Event) -> Path:
        self._server.load(audio_id, file, dropped)
        return file

    def _drop(self, song: _Song) -> None:
        song.dropped.set()
        # The folder can only go when nobody writes into it any more. A loading song ends with its next piece.
        song.file.add_done_callback(lambda _: song.folder.cleanup())
        song.file.cancel()
