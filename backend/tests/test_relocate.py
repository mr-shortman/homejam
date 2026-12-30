"""Moving a library to other folders, `./setup.sh move`."""

import os
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

import pytest

from homejam.config import ConfigError, Settings, check_data_dir, check_media_dir
from homejam.relocate import MARK, Move, RelocateError, main

SONG = "audio/ab/abc.m4a"
NAMED = "music/Artist/Album/01 - Song.flac"
COVER = "covers/abc_600.jpg"
# Small files that nobody would miss at once.
HIDDEN = ("backup.key", ".homejam-library")


def write(file: Path, content: str) -> Path:
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(content)
    return file


def files(folder: Path) -> set[str]:
    return {file.relative_to(folder).as_posix() for file in folder.rglob("*") if file.is_file()}


def titles(folder: Path) -> list[str]:
    with closing(sqlite3.connect(folder / "homejam.db")) as db:
        return [title for (title,) in db.execute("SELECT title FROM tracks")]


@pytest.fixture
def old(tmp_path: Path) -> Path:
    folder = tmp_path / "old"
    for path in (
        SONG,
        NAMED,
        COVER,
        "backups/latest.db",
        "cookies.txt",
        *HIDDEN,
        "tmp/unfinished",
        "uploads/own",
    ):
        write(folder / path, path)
    (folder / "backup.key").chmod(0o600)
    (folder / "music").chmod(0o755)
    with closing(sqlite3.connect(folder / "homejam.db")) as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("CREATE TABLE tracks (title TEXT, status TEXT)")
        db.execute("INSERT INTO tracks VALUES ('One', 'ready')")
        db.commit()
    return folder


@pytest.fixture
def ssd(tmp_path: Path) -> Path:
    (tmp_path / "ssd").mkdir()
    return tmp_path / "ssd"


@pytest.fixture
def hdd(tmp_path: Path) -> Path:
    write(tmp_path / "hdd" / "photos" / "1.jpg", "mine")
    return tmp_path / "hdd"


def test_to_two_disks(old: Path, ssd: Path, hdd: Path) -> None:
    move = Move(old, old, ssd, hdd)
    data, media = move.size()
    assert data > (old / "homejam.db").stat().st_size and media == len(SONG + NAMED + "uploads/own")
    move.copy()
    assert (ssd / MARK).exists() and not (ssd / "homejam.db").exists()
    # The server still runs: it renames, deletes, adds, and writes to the database.
    write(old / "music/Artist/Album/01 - Other.flac", NAMED)
    (old / NAMED).unlink()
    (old / COVER).unlink()
    write(old / "covers/new_600.jpg", "new")
    # An earlier try was killed.
    write(hdd / "audio/ab/.abc.m4a.part", "half")
    with closing(sqlite3.connect(old / "homejam.db")) as db:
        db.execute("PRAGMA wal_autocheckpoint=0")
        db.execute("INSERT INTO tracks VALUES ('Two', 'ready')")
        db.commit()
        # Only in the WAL file as long as this connection is open.
        move.finish()
    # The server did not start there and left something. The next try replaces all of it.
    write(ssd / "homejam.db-wal", "stale")
    move.finish()
    move.accept()

    assert titles(ssd) == ["One", "Two"]
    assert files(ssd) == {"homejam.db", "covers/new_600.jpg", "backups/latest.db", "cookies.txt", *HIDDEN}
    assert (ssd / "backup.key").stat().st_mode & 0o777 == 0o600
    assert files(hdd) == {SONG, "music/Artist/Album/01 - Other.flac", "uploads/own", "photos/1.jpg"}
    assert (hdd / "music").stat().st_mode & 0o777 == 0o755
    assert (hdd / SONG).stat().st_mtime_ns == (old / SONG).stat().st_mtime_ns
    assert (old / SONG).is_file() and titles(old) == ["One", "Two"]
    move.clean()
    assert files(old) == set()
    # And back into one folder.
    back = Move(ssd, hdd, old, old)
    back.finish()
    back.accept()
    back.clean()
    assert files(old) >= {"homejam.db", SONG, "covers/new_600.jpg"}
    assert files(ssd) == set() and files(hdd) == {"photos/1.jpg"}


def test_only_the_database_moves(old: Path, ssd: Path) -> None:
    before = (old / SONG).stat()
    move = Move(old, old, ssd, old)
    assert move.size()[1] == 0
    move.finish()
    move.accept()
    move.clean()
    assert titles(ssd) == ["One"] and files(ssd) == {
        "homejam.db",
        COVER,
        "backups/latest.db",
        "cookies.txt",
        *HIDDEN,
    }
    assert files(old) == {SONG, NAMED, "uploads/own", "tmp/unfinished"}
    assert (old / SONG).stat().st_ino == before.st_ino


def test_never_into_something_else(old: Path, ssd: Path, hdd: Path) -> None:
    write(hdd / "music" / "mine.mp3", "mine")
    move = Move(old, old, ssd, hdd)
    with pytest.raises(RelocateError, match="There is a music"):
        move.copy()
    assert files(hdd) == {"music/mine.mp3", "photos/1.jpg"}
    (hdd / "music" / "mine.mp3").unlink()
    with pytest.raises(RelocateError, match="nothing was deleted"):
        move.clean()
    assert (old / SONG).is_file()
    write(ssd / "homejam.db", "another library")
    with pytest.raises(RelocateError, match=r"homejam\.db"):
        move.finish()
    assert (ssd / "homejam.db").read_text() == "another library"


def test_a_damaged_database_stays_where_it_is(old: Path, ssd: Path, hdd: Path) -> None:
    for file in old.glob("homejam.db*"):
        file.unlink()
    write(old / "homejam.db", "no database at all")
    with pytest.raises(SystemExit):
        main(["finish", *map(str, (old, old, ssd, hdd))])
    assert "homejam.db" not in files(ssd)


def test_continues_after_an_error(
    old: Path, ssd: Path, hdd: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    arguments = [str(folder) for folder in (old, old, ssd, hdd)]

    def full(*_: object) -> None:
        raise OSError(28, "No space left on device")

    with monkeypatch.context() as patch, pytest.raises(SystemExit, match="No space left"):
        patch.setattr("homejam.relocate.shutil.copystat", full)
        main(["copy", *arguments])
    main(["copy", *arguments])
    (hdd / SONG).chmod(0o400)
    copied = (hdd / SONG).stat().st_ino
    main(["finish", *arguments])
    assert (hdd / SONG).stat().st_ino == copied
    capsys.readouterr()
    main(["size", *arguments])
    assert capsys.readouterr().out.split()[1] == "0"


def test_postgresql_is_copied_when_it_is_stopped(old: Path, ssd: Path, hdd: Path) -> None:
    (old / "homejam.db").unlink()
    write(old / "postgres" / "18" / "PG_VERSION", "18")
    (old / "postgres" / "18" / "pg_empty").mkdir()
    write(old / "postgres" / "18" / "postmaster.pid", "1")
    move = Move(old, old, ssd, hdd)
    write(ssd / "postgres.new" / "mine", "of somebody else")
    with pytest.raises(RelocateError, match=r"postgres\.new"):
        move.copy()
    (ssd / "postgres.new" / "mine").unlink()
    (ssd / "postgres.new").rmdir()
    move.copy()
    with pytest.raises(RelocateError, match="still running"):
        move.finish()
    (old / "postgres" / "18" / "postmaster.pid").unlink()
    move.finish()
    write(old / "postgres" / "18" / "PG_VERSION", "19")
    move.finish()
    assert (ssd / "postgres" / "18" / "PG_VERSION").read_text() == "19"
    assert (ssd / "postgres" / "18" / "pg_empty").is_dir() and not (ssd / "postgres.new").exists()
    move.accept()
    move.clean()
    assert not (old / "postgres").exists()


def test_the_music_disk_is_not_mounted(old: Path, ssd: Path, hdd: Path) -> None:
    settings = Settings(data_dir=ssd, media_dir=hdd)
    check_data_dir(settings)
    # A new library has no songs yet.
    check_media_dir(settings, has_songs=False)
    Move(old, old, ssd, hdd).finish()
    check_data_dir(settings)
    check_media_dir(settings, has_songs=True)
    (hdd / "audio").rename(hdd / "away")
    with pytest.raises(ConfigError, match="Is the disk mounted"):
        check_media_dir(settings, has_songs=True)
    if sys.platform == "linux" and os.getuid() != 0:
        (hdd / "away").rename(hdd / "audio")
        hdd.chmod(0o500)
        with pytest.raises(ConfigError, match="sudo chown"):
            check_data_dir(settings)
        hdd.chmod(0o700)
