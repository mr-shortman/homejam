"""The folder with the backups."""

import contextlib
import errno
import hashlib
import os
import random
import threading
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from homejam_node import store as module
from homejam_node.store import DELETED, Store, StoreError

DAY = 24 * 3600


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
    try:
        writer.write(content[:3])
        writer.write(content[3:])
        writer.finish()
    finally:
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
    assert status(writer.finish) == 400
    writer.discard()
    writer = store.writer("data", name_of(b"whole"), None)
    writer.write(b"other")
    assert status(writer.finish) == 400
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


def test_deleted_files_wait(tmp_path: Path) -> None:
    now = 5000.0
    store = Store(tmp_path, clock=lambda: now)
    store.create()
    empty = store.usage().used_bytes
    name = put(store, b"content")
    # How old the backup is does not matter, the time counts from the deletion.
    os.utime(store.root / "data" / name[:2] / name, (0, 0))
    now += 100 * DAY
    store.delete("data", name)
    assert store.files("data") == [] and status(store.size, "data", name) == 404
    assert (store.root / DELETED / "data" / name).read_bytes() == b"content"
    assert store.usage().deleted_bytes == 7 and store.usage().used_bytes == empty + 7
    now += 29 * DAY
    assert store.expire() == 0
    # The program was off for a year, and the clock of the computer means nothing.
    now = 77.0
    store = Store(tmp_path, clock=lambda: now)
    assert store.expire() == 0
    now += 0.9 * DAY
    assert store.expire() == 0
    now += 0.2 * DAY
    assert store.expire() == 1
    assert store.usage().deleted_bytes == 0


def test_a_lost_age_never_deletes_early(tmp_path: Path) -> None:
    now = 0.0
    store = Store(tmp_path, clock=lambda: now)
    store.create()
    store.expire()
    now = 500 * DAY
    store.delete("data", put(store, b"content"))
    store.expire()
    (tmp_path / ".age").write_text("nonsense")
    store = Store(tmp_path, clock=lambda: now)
    assert store.expire() == 0
    now += 31 * DAY
    assert store.expire() == 1


def test_deleted_files_come_back(store: Store) -> None:
    names = {put(store, b"one"), put(store, b"two")}
    snapshot = put(store, b"three", "snapshots")
    for name in names:
        store.delete("data", name)
    store.delete("snapshots", snapshot)
    assert store.bring_back().files == 3
    assert {name for name, _ in store.files("data")} == names
    assert read(store, "snapshots", snapshot) == b"three"


def test_coming_back_never_replaces_a_good_file(store: Store) -> None:
    name = put(store, b"content")
    store.delete("data", name)
    put(store, b"content")
    waiting, there = store.root / DELETED / "data" / name, store.root / "data" / name[:2] / name
    waiting.write_bytes(b"cOntent")
    assert (store.bring_back().files, store.bring_back().damaged) == (0, 1)
    assert there.read_bytes() == b"content"
    # The other way round the good one wins.
    waiting.write_bytes(b"content")
    there.write_bytes(b"conTent")
    assert store.bring_back().files == 1
    assert there.read_bytes() == b"content"
    assert [path.read_bytes() for path in (store.root / ".damaged").iterdir()] == [b"conTent"]


def test_deleted_twice_counts_once(store: Store) -> None:
    before = store.usage().used_bytes
    for _ in range(20):
        name = put(store, b"content")
        store.delete("data", name)
    assert store.usage().used_bytes == before + 7 and store.usage().deleted_bytes == 7
    # A damaged one does not stay in the way of a good one.
    (store.root / DELETED / "data" / name).write_bytes(b"cOntent")
    store.delete("data", put(store, b"content"))
    assert (store.root / DELETED / "data" / name).read_bytes() == b"content"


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


def test_files_on_their_way_count(tmp_path: Path) -> None:
    store = Store(tmp_path, max_bytes=100)
    store.create()
    first = store.writer("data", "a" * 64, 60)
    assert status(store.writer, "data", "b" * 64, 41) == 507
    second = store.writer("data", "b" * 64, None)
    second.write(b"x" * 40)
    # Nobody said how long it is, so every piece needs its space.
    assert status(second.write, b"x") == 507
    # And nobody gets more than announced.
    first.write(b"x" * 60)
    assert status(first.write, b"x") == 400
    for writer in (first, second):
        writer.discard()
        writer.discard()
    assert store.usage().free_bytes == 100 and list((tmp_path / ".unfinished").iterdir()) == []


def test_two_repositories_at_once(store: Store) -> None:
    first, second = store.writer("config", "config", 1), store.writer("config", "config", 1)
    first.write(b"A")
    second.write(b"B")
    second.finish()
    assert status(first.finish) == 403
    first.discard()
    assert (store.root / "config").read_bytes() == b"B"


def test_everything_at_once(store: Store) -> None:
    """Uploads, deletions and the clean-up on several threads: nothing is lost and every byte is counted."""
    contents = [bytes([number]) * 5000 for number in range(12)]
    errors: list[BaseException] = []

    def work(seed: int) -> None:
        chance = random.Random(seed)
        actions: list[Callable[[bytes], object]] = [
            lambda content: put(store, content),
            lambda content: store.delete("data", name_of(content)),
            lambda _content: store.expire(),
            lambda _content: store.usage(),
        ]
        try:
            for _ in range(150):
                content = chance.choice(contents)
                with contextlib.suppress(StoreError):
                    chance.choice(actions)(content)
        except BaseException as error:
            errors.append(error)

    for content in contents:
        put(store, content)
    threads = [threading.Thread(target=work, args=(seed,)) for seed in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []
    usage = store.usage()
    store.count()
    # What is free changes with everything else that writes to this disk.
    assert replace(store.usage(), free_bytes=0) == replace(usage, free_bytes=0)
    store.bring_back()
    assert {name for name, _ in store.files("data")} == {name_of(content) for content in contents}
    assert all(read(store, "data", name_of(content)) == content for content in contents)


def test_links_lead_nowhere(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret").write_text("secret")
    root = tmp_path / "disk"
    root.mkdir()
    store = Store(root)
    store.create()
    (root / "keys").rmdir()
    (root / "keys").symlink_to(outside)
    (root / "config").symlink_to(outside / "secret")
    (root / ".speed").symlink_to(outside / "secret")
    assert status(store.size, "config", "config") == 403
    assert status(store.read, "config", "config") == 403
    assert status(store.files, "keys") == 403
    assert status(store.writer, "keys", "a" * 64, 1) == 403
    assert status(store.measure) == 403
    assert [path.name for path in outside.iterdir()] == ["secret"]
    assert (outside / "secret").read_text() == "secret"


@pytest.mark.parametrize("where", ["open", "fsync", "replace"])
def test_a_disk_that_fills_up_meanwhile(store: Store, monkeypatch: pytest.MonkeyPatch, where: str) -> None:
    good = put(store, b"content")
    usage = store.usage()

    def full(*_arguments: object, **_values: object) -> None:
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(
        *{"open": (Path, "open"), "fsync": (os, "fsync"), "replace": (Path, "replace")}[where], full
    )
    assert status(put, store, b"another") == 507
    monkeypatch.undo()
    store.expire()
    store.count()
    assert store.usage().free_bytes // 2**24 == usage.free_bytes // 2**24
    assert [name for name, _ in store.files("data")] == [good]
    put(store, b"another")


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


def test_the_speed_of_the_disk(store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(module, "SPEED_BYTES", 100_000)
    ticks = iter([0.0, 0.01, 0.11])
    before = store.usage().used_bytes
    assert store.measure(lambda: next(ticks)) == pytest.approx((10, 1))
    assert store.usage().used_bytes == before + 100_000
    measured = store.measure()
    assert measured is not None and measured[1] > 0
    assert store.usage().used_bytes == before + 100_000


def test_no_space_to_measure(tmp_path: Path) -> None:
    store = Store(tmp_path, max_bytes=1000)
    store.create()
    assert store.measure() is None
    assert not (tmp_path / ".speed").exists()
