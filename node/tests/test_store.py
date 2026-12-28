"""The folder with the backups."""

import hashlib
import os
import time
from pathlib import Path

import pytest

from homejam_node import store as module
from homejam_node.store import DELETED, Store, StoreError, measure_disk


@pytest.fixture
def store(tmp_path: Path) -> Store:
    store = Store(tmp_path)
    store.create()
    return store


def name_of(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def put(store: Store, content: bytes, kind: str = "data") -> str:
    name = "config" if kind == "config" else name_of(content)
    writer = store.writer(kind, name, len(content))
    writer.write(content[:3])
    writer.write(content[3:])
    writer.finish(len(content))
    writer.discard()
    return name


def read(store: Store, kind: str, name: str, offset: int = 0, length: int | None = None) -> bytes:
    size, chunks = store.read(kind, name, offset, length)
    content = b"".join(chunks)
    assert size == len(content)
    return content


def status(call: object, *arguments: object) -> int:
    with pytest.raises(StoreError) as error:
        call(*arguments)  # type: ignore[operator]
    return error.value.status


def test_files_lie_where_restic_expects_them(store: Store) -> None:
    name = put(store, b"content")
    assert (store.root / "data" / name[:2] / name).read_bytes() == b"content"
    put(store, b"settings", "config")
    assert (store.root / "config").read_bytes() == b"settings"
    key = put(store, b"key", "keys")
    assert (store.root / "keys" / key).is_file()
    assert store.files("data") == [(name, 7)] and store.files("locks") == []
    assert store.size("data", name) == 7


def test_parts_of_a_file(store: Store) -> None:
    name = put(store, b"0123456789")
    assert read(store, "data", name) == b"0123456789"
    assert read(store, "data", name, 3) == b"3456789"
    assert read(store, "data", name, 3, 4) == b"3456"
    assert read(store, "data", name, 8, 99) == b"89"
    assert status(store.read, "data", name, 11) == 416


def test_only_complete_files_arrive(store: Store) -> None:
    writer = store.writer("data", name_of(b"whole"), 5)
    writer.write(b"who")
    assert status(writer.finish, 5) == 400
    writer.discard()
    writer = store.writer("data", name_of(b"whole"), None)
    writer.write(b"other")
    assert status(writer.finish, None) == 400
    writer.discard()
    assert store.files("data") == []
    assert list((store.root / ".unfinished").iterdir()) == []


@pytest.mark.parametrize(
    "kind,name",
    [
        ("data", "../../../etc/passwd"),
        ("data", "a" * 63),
        ("data", "A" * 64),
        ("data", "a" * 64 + "\n"),
        ("../data", "a" * 64),
        (".deleted", "a" * 64),
        ("config", "a" * 64),
        ("", ""),
    ],
)
def test_nothing_outside_is_touched(store: Store, kind: str, name: str) -> None:
    for call in (store.size, store.delete, store.read):
        assert status(call, kind, name) in (400, 403)
    assert status(store.writer, kind, name, 1) == 400


def test_deleted_files_wait(store: Store) -> None:
    name = put(store, b"content")
    store.count()
    store.delete("data", name)
    assert store.files("data") == [] and status(store.size, "data", name) == 404
    assert (store.root / DELETED / "data" / name).read_bytes() == b"content"
    usage = store.usage()
    assert usage.deleted_bytes == 7 and usage.used_bytes == 7
    assert store.expire() == 0
    # The time counts from the deletion and not from the backup.
    old = time.time() - 31 * 24 * 3600
    os.utime(store.root / DELETED / "data" / name, (old, old))
    assert store.expire() == 1
    assert store.usage().used_bytes == 0 and store.usage().deleted_bytes == 0


def test_an_old_file_waits_as_long_as_a_new_one(store: Store) -> None:
    name = put(store, b"content")
    old = time.time() - 400 * 24 * 3600
    os.utime(store.root / "data" / name[:2] / name, (old, old))
    store.delete("data", name)
    assert store.expire() == 0


def test_deleted_files_come_back(store: Store) -> None:
    names = {put(store, b"one"), put(store, b"two")}
    snapshot = put(store, b"three", "snapshots")
    for name in names:
        store.delete("data", name)
    store.delete("snapshots", snapshot)
    assert store.bring_back() == 3
    assert {name for name, _ in store.files("data")} == names
    assert read(store, "snapshots", snapshot) == b"three"


def test_locks_are_gone_at_once_and_the_repository_stays(store: Store) -> None:
    lock = put(store, b"lock", "locks")
    store.delete("locks", lock)
    assert not (store.root / DELETED).exists()
    put(store, b"settings", "config")
    assert status(store.delete, "config", "config") == 403
    assert status(store.writer, "config", "config", 1) == 403


def test_the_same_file_again_changes_nothing(store: Store) -> None:
    name = put(store, b"content")
    store.count()
    before = store.usage().used_bytes
    # restic sends it again when it did not hear the answer.
    assert put(store, b"content") == name
    assert store.usage().used_bytes == before


def test_the_limit(tmp_path: Path) -> None:
    store = Store(tmp_path, max_bytes=100)
    store.create()
    name = put(store, b"x" * 60)
    assert store.usage().free_bytes == 40 and store.usage().total_bytes == 100
    assert status(store.writer, "data", "a" * 64, 41) == 507
    # What waits for its deletion still takes space.
    store.delete("data", name)
    assert status(store.writer, "data", "a" * 64, 41) == 507


def test_a_full_disk(store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(module, "RESERVE_BYTES", 2**60)
    assert store.usage().free_bytes == 0
    assert status(store.writer, "data", "a" * 64, 1) == 507


def test_a_disk_that_is_taken_away(tmp_path: Path) -> None:
    root = tmp_path / "disk"
    store = Store(root)
    assert store.problem() == "not_found"
    root.mkdir()
    assert store.problem() is None
    store.create()
    root.rename(tmp_path / "away")
    root.mkdir()
    # An empty folder in its place is not the disk.
    assert store.problem() == "not_mounted"
    assert status(store.create) == 503
    assert status(store.writer, "data", "a" * 64, 1) == 503
    root.rmdir()
    (tmp_path / "away").rename(root)
    assert store.problem() is None


def test_the_speed_of_the_disk(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(module, "SPEED_BYTES", 100_000)
    ticks = iter([0.0, 0.01, 0.11])
    assert measure_disk(tmp_path, lambda: next(ticks)) == pytest.approx((10, 1))
    assert measure_disk(tmp_path)[1] > 0
