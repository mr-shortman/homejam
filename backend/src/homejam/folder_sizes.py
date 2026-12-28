"""How much space the data folders take, for the admin area.

Thousands of files on a USB disk take seconds to look at, so a request never waits for that: it gets the last
measurement, and an old one is renewed in a thread."""

import logging
import os
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from homejam.config import Settings

logger = logging.getLogger(__name__)

# A measurement is renewed when somebody asks for it after this time.
MAX_AGE_S = 5 * 60


@dataclass(frozen=True)
class Sizes:
    audio: int
    covers: int
    backups: int


def folder_bytes(path: Path) -> int:
    """Recursive size of every file under `path` (0 when the directory does not exist)."""
    total = 0
    stack = [path]
    while stack:
        current = stack.pop()
        try:
            entries = list(os.scandir(current))
        except FileNotFoundError:
            continue
        for entry in entries:
            if entry.is_dir(follow_symlinks=False):
                stack.append(Path(entry.path))
            elif entry.is_file(follow_symlinks=False):
                try:
                    total += entry.stat(follow_symlinks=False).st_size
                except FileNotFoundError:  # deleted since the folder was listed
                    continue
    return total


class FolderSizes:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._lock = threading.Lock()
        self._sizes: Sizes | None = None
        self._measured_at: float | None = None
        self._measuring = False

    def read(self) -> tuple[Sizes | None, bool]:
        """The last measurement (None before the first one) and whether a newer one is on its way."""
        with self._lock:
            old = self._measured_at is None or time.monotonic() - self._measured_at >= MAX_AGE_S
            if old and not self._measuring:
                threading.Thread(target=self._measure, name="folder-sizes", daemon=True).start()
                self._measuring = True
            return self._sizes, self._measuring

    def _measure(self) -> None:
        sizes: Sizes | None = None
        try:
            sizes = Sizes(
                audio=folder_bytes(self._settings.audio_dir) + folder_bytes(self._settings.library_dir),
                covers=folder_bytes(self._settings.covers_dir),
                backups=folder_bytes(self._settings.backups_dir),
            )
        except OSError:
            logger.exception("Could not measure the data folders")
        finally:
            with self._lock:
                self._sizes = sizes or self._sizes
                # Also after an error: the next try comes after MAX_AGE_S, not with every request.
                self._measured_at = time.monotonic()
                self._measuring = False
