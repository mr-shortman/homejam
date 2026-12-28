"""The sizes of the data folders are measured in the background."""

import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from homejam import folder_sizes
from homejam.config import Settings
from homejam.folder_sizes import FolderSizes, Sizes, folder_bytes


def finished(sizes: FolderSizes) -> Sizes | None:
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        value, measuring = sizes.read()
        if not measuring:
            return value
        time.sleep(0.005)
    raise AssertionError("the measurement did not finish")


def write(path: Path, size: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)


def test_counts_files_in_subfolders(tmp_path: Path) -> None:
    write(tmp_path / "a", 3)
    write(tmp_path / "sub" / "deep" / "b", 4)
    assert folder_bytes(tmp_path) == 7
    assert folder_bytes(tmp_path / "missing") == 0


def test_nobody_waits_and_one_measurement_runs_at_a_time(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    release = threading.Event()
    measured: list[Path] = []

    def slow(path: Path) -> int:
        release.wait(5)
        measured.append(path)
        return 7

    monkeypatch.setattr(folder_sizes, "folder_bytes", slow)
    sizes = FolderSizes(settings)
    assert sizes.read() == (None, True)
    assert sizes.read() == (None, True)
    release.set()
    assert finished(sizes) == Sizes(audio=14, covers=7, backups=7)
    assert len(measured) == 4


def test_an_old_measurement_is_shown_until_the_new_one_is_done(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    write(settings.audio_dir / "a", 3)
    sizes = FolderSizes(settings)
    first = finished(sizes)
    assert first is not None and first.audio == 3
    write(settings.audio_dir / "b", 4)
    assert sizes.read() == (first, False)

    monkeypatch.setattr(folder_sizes, "MAX_AGE_S", 0)
    assert sizes.read() == (first, True)
    monkeypatch.setattr(folder_sizes, "MAX_AGE_S", 300)
    second = finished(sizes)
    assert second is not None and second.audio == 7


def test_an_error_keeps_the_old_sizes_and_is_not_repeated(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[Path] = []

    def broken(path: Path) -> int:
        calls.append(path)
        raise OSError("disk is gone")

    monkeypatch.setattr(folder_sizes, "folder_bytes", broken)
    sizes = FolderSizes(settings)
    assert finished(sizes) is None
    assert sizes.read() == (None, False)
    assert len(calls) == 1


def test_stats_show_the_sizes(admin_client: TestClient, settings: Settings) -> None:
    write(settings.audio_dir / "a", 2)
    write(settings.library_dir / "Artist" / "Album" / "01 - Song.flac", 1)
    deadline = time.monotonic() + 5
    storage = admin_client.get("/api/admin/stats").json()["storage"]
    while storage["measuring"] and time.monotonic() < deadline:
        time.sleep(0.005)
        storage = admin_client.get("/api/admin/stats").json()["storage"]
    assert storage["measuring"] is False
    assert (storage["audio_bytes"], storage["covers_bytes"], storage["backups_bytes"]) == (3, 0, 0)
