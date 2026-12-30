"""Brings a backup of a node back. `./setup.sh restore` calls it in the container of a new installation:

    python -m homejam.restore nodes          the nodes that are connected now
    python -m homejam.restore fetch SOURCE   SOURCE is the id of a node, or the folder with the backup itself
    python -m homejam.restore ready          whether there is something for `apply`
    python -m homejam.restore apply          put what was fetched in the place of the present data
    python -m homejam.restore set-aside      check `backups/latest.db`, save the previous library to
                                             `before-….db` in the data folder and empty the external database

`fetch` runs next to the server and changes nothing but the folder `restore`; the key comes from stdin.
`apply` needs the server to be stopped. It only renames and moves: the present data goes to a folder
`before-…`, what is in the database as `library.db`, and after an error the same command goes on where it
stopped."""

import contextlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from homejam import paths
from homejam.config import ConfigError, Settings, get_settings
from homejam.db import make_engine, wait_for_database
from homejam.library_file import check_file, empty_database, has_library, try_file, write_file
from homejam.models import Node, utcnow
from homejam.node_backup import INCOMPLETE_TAG, OLD_LIBRARY, SETTINGS_FILE, clean_key
from homejam.node_repository import repository_url

FOLDER = "restore"
MARK = "state.json"
MEDIA_PARTS = ("audio", "music", "uploads")
WRONG_KEY = 12
NO_REPOSITORY = 10


class RestoreError(Exception):
    """The message is meant for the person who runs the command."""


@dataclass(frozen=True)
class Plan:
    """What `fetch` brings: from every backup that is needed, the newest first, the folders."""

    steps: list[tuple[str, dict[Path, Path]]]
    # The music folders.
    folders: list[Path]
    # Of all files together.
    size: int
    # Whether one of the backups had everything.
    complete: bool


class Restore:
    """`restic` is an attribute tests replace."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.restic: tuple[str, ...] = ("restic",)
        self.folder = settings.media_root.resolve() / FOLDER

    # --- fetch ----------------------------------------------------------------------------------------------

    def fetch(self, source: str, key: str) -> list[str]:
        """The names of the music folders that were in the backup as well: they are not put anywhere."""
        environment = self._environment(source, key)
        # Older backups have mostly the same folders, which are then asked for only once.
        with tempfile.TemporaryDirectory(dir=environment["TMPDIR"]) as cache:
            environment["RESTIC_CACHE_DIR"] = cache
            plan = self._plan(environment)
            self._check_space(plan.size)
            # A new attempt goes on with the files that are there: restic compares them.
            (self.folder / MARK).unlink(missing_ok=True)
            for number, (snapshot, targets) in enumerate(plan.steps):
                for path, target in targets.items():
                    # Only the newest one replaces files.
                    options = ("--overwrite", "never") if number else ()
                    self._run(environment, snapshot, path, target, *options)
        if not plan.complete:
            print(
                "Warning: files were missing in every backup that is here, so some may be missing now. What "
                f"is here comes from {len(plan.steps)} of them.",
                file=sys.stderr,
            )
        (self.folder / MARK).write_text(json.dumps({"complete": True}))
        return [path.name for path in plan.folders]

    def _plan(self, environment: dict[str, str]) -> Plan:
        """The newest backup. When some files could not be read that night, they come from the nights before,
        back to the last one with all of them. What was deleted since then comes back as a file without a
        song."""
        snapshots = self._snapshots(environment)
        newest = snapshots.pop()
        about = self._about(environment, newest)
        folders: list[Path] = []
        targets = self._targets(newest, about, folders)
        if self.folder / "data" not in targets.values():
            raise RestoreError("The data folder is missing in this backup")
        steps = [(newest["id"], targets)]
        if INCOMPLETE_TAG not in newest.get("tags", ()):
            size = newest.get("summary", {}).get("total_bytes_processed", 0)
            return Plan(steps, folders, size, complete=True)
        files = self._files(environment, newest["id"], targets)
        complete = False
        while snapshots and not complete:
            snapshot = snapshots.pop()
            complete = INCOMPLETE_TAG not in snapshot.get("tags", ())
            # The settings may be what could not be read. Then everything was where it was later.
            with contextlib.suppress(RestoreError):
                about = self._about(environment, snapshot)
            more = [*folders]
            targets = self._targets(snapshot, about, more)
            older = self._files(environment, snapshot["id"], targets)
            if older.keys() - files.keys():
                steps.append((snapshot["id"], targets))
                folders = more
                files = older | files
        return Plan(steps, folders, sum(files.values()), complete)

    def _targets(
        self, snapshot: dict[str, Any], about: dict[str, str], folders: list[Path]
    ) -> dict[Path, Path]:
        """Where the folders of a backup go. `folders` are the music folders so far: a disk may have been
        missing in the newest backup, so an older one can add some."""
        data, media, library = Path(about["data_dir"]), Path(about["media_dir"]), Path(about["library_dir"])
        targets = {}
        for path in map(Path, snapshot["paths"]):
            if path == data:
                target = self.folder / "data"
            elif media != data and path.parent == media and path.name in MEDIA_PARTS:
                target = self.folder / "media" / path.name
            elif path == library:
                target = self.folder / "media" / "music"
            else:
                if path not in folders:
                    folders.append(path)
                target = self.folder / "folders" / f"{folders.index(path) + 1}-{path.name}"
            targets[path] = target
        return targets

    def _files(self, environment: dict[str, str], snapshot: str, targets: dict[Path, Path]) -> dict[str, int]:
        """The size of every file, by the place where it goes."""
        files = {}
        for line in self._call(environment, "ls", "--json", snapshot).splitlines():
            entry = json.loads(line)
            if entry.get("type") != "file":
                continue
            for path, target in targets.items():
                if entry["path"].startswith(f"{path}/"):
                    files[f"{target}{entry['path'][len(str(path)) :]}"] = entry.get("size", 0)
        return files

    def _environment(self, source: str, key: str) -> dict[str, str]:
        if source.isdecimal():
            try:
                repository = repository_url(self.settings, int(source))
            except FileNotFoundError:
                raise RestoreError("The server does not run, or it is another version") from None
        else:
            repository = str(Path(source).resolve())
        temporary = paths.tmp_dir(self.settings)
        temporary.mkdir(parents=True, exist_ok=True)
        return {
            "PATH": os.environ.get("PATH", os.defpath),
            "HOME": str(temporary),
            "TMPDIR": str(temporary),
            "RESTIC_REPOSITORY": repository,
            "RESTIC_PASSWORD": clean_key(key),
            "RESTIC_PROGRESS_FPS": "1",
            "GOGC": "20",
        }

    def _call(self, environment: dict[str, str], *arguments: str) -> str:
        # Without a lock: the folder may be read-only, and nothing is changed.
        result = subprocess.run(
            [*self.restic, *arguments, "--no-lock"],
            env=environment,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
        )
        if result.returncode == WRONG_KEY:
            raise RestoreError("The key does not fit this backup")
        if result.returncode == NO_REPOSITORY:
            raise RestoreError("There is no backup here")
        if result.returncode != 0:
            raise RestoreError(result.stderr.strip()[-2000:] or "restic failed")
        return result.stdout

    def _snapshots(self, environment: dict[str, str]) -> list[dict[str, Any]]:
        """The newest is the last one."""
        found: list[dict[str, Any]] = json.loads(
            self._call(environment, "snapshots", "--json", "--host", "homejam", "--tag", "homejam")
        )
        if not found:
            raise RestoreError("There is no complete backup here")
        return sorted(found, key=lambda snapshot: datetime.fromisoformat(snapshot["time"]))

    def _about(self, environment: dict[str, str], snapshot: dict[str, Any]) -> dict[str, str]:
        """Where everything was on the old server."""
        for path in snapshot["paths"]:
            with contextlib.suppress(RestoreError, ValueError):
                about: dict[str, str] = json.loads(
                    self._call(environment, "dump", snapshot["id"], f"{path}/backups/{SETTINGS_FILE}")
                )
                return about
        raise RestoreError("This is no backup of Homejam")

    def _check_space(self, size: int) -> None:
        self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        present = sum(file.stat().st_size for file in self.folder.rglob("*") if file.is_file())
        free = shutil.disk_usage(self.folder).free
        if size - present > free:
            raise RestoreError(f"The backup has {size // 1000**2} MB, only {free // 1000**2} MB are free")

    def _run(
        self, environment: dict[str, str], snapshot: str, path: Path, target: Path, *options: str
    ) -> None:
        target.mkdir(mode=0o700, parents=True, exist_ok=True)
        command = [*self.restic, "restore", f"{snapshot}:{path}", "--target", str(target), "--json", *options]
        with subprocess.Popen(
            [*command, "--no-lock"],
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        ) as process:
            assert process.stdout is not None and process.stderr is not None
            shown = -1
            for line in process.stdout:
                with contextlib.suppress(ValueError):
                    percent = int(100 * json.loads(line).get("percent_done", 0))
                    if percent > shown:
                        shown = percent
                        print(f"\r{path.name}: {percent} %", end="", file=sys.stderr, flush=True)
            errors = process.stderr.read()
        if process.returncode != 0:
            print(file=sys.stderr)
            raise RestoreError(errors.strip()[-2000:] or "restic failed")
        print(f"\r{path.name}: 100 %", file=sys.stderr)

    # --- apply ----------------------------------------------------------------------------------------------

    def apply(self, now: datetime) -> Path | None:
        """Where the data from before is now; None when there was none."""
        state = self._state()
        data, media = self.settings.data_dir.resolve(), self.settings.media_root.resolve()
        library = self.settings.library_dir.resolve()
        # A folder of its own, for example a mounted one: then it stays, and what is in it is changed.
        own_library = library != media / "music"
        engine = make_engine(self.settings)
        try:
            wait_for_database(engine)
            # An error for a database of somebody else, before anything is changed.
            has_library(engine)
            if "before" not in state:
                latest = self.folder / "data" / "backups" / "latest.db"
                check_database(latest)
                try_file(engine, latest)
                state["before"] = f"before-{now:%Y-%m-%d-%H%M%S}"
                self._save(state)
            before = state["before"]
            self._apply(engine, state, before, own_library)
        finally:
            engine.dispose()
        return data / before if (data / before).exists() else None

    def _apply(self, engine: Engine, state: dict[str, Any], before: str, own_library: bool) -> None:
        data, media = self.settings.data_dir.resolve(), self.settings.media_root.resolve()
        library = self.settings.library_dir.resolve()
        new, parts = self.folder / "data", self.folder / "media"
        if not state.get("saved"):
            if has_library(engine):
                (data / before).mkdir(mode=0o700, exist_ok=True)
                write_file(engine, data / before / "library.db")
            state["saved"] = True
            self._save(state)
        if not state.get("set_aside"):
            places = [(data, _names(data)), (media, [*MEDIA_PARTS, "tmp"])]
            if own_library:
                places.append((library, _artists(library)))
            for root, names in places:
                for name in names:
                    if (root / name).exists():
                        (root / before).mkdir(mode=0o700, exist_ok=True)
                        os.replace(root / name, root / before / name)
            state["set_aside"] = True
            self._save(state)

        for source in (new, parts):
            for name in _names(source):
                if name.startswith("homejam.db"):
                    # Only the checked copy counts. The files of a running database would change it.
                    _delete(source / name)
                elif name == "music" and own_library:
                    library.mkdir(parents=True, exist_ok=True)
                    for entry in _artists(source / name):
                        _move(source / name / entry, library / entry)
                else:
                    _move(source / name, (media if name in MEDIA_PARTS else data) / name)
        # The next start takes it over into the empty database.
        for name in ("homejam.db-wal", "homejam.db-shm"):
            (data / name).unlink(missing_ok=True)
        shutil.copyfile(data / "backups" / "latest.db", data / "homejam.db.new")
        os.replace(data / "homejam.db.new", data / "homejam.db")
        empty_database(engine)
        (self.folder / MARK).unlink()
        for folder in (new, parts):
            shutil.rmtree(folder, ignore_errors=True)
        with contextlib.suppress(OSError):
            # Not when music folders wait in it.
            self.folder.rmdir()

    def check_ready(self) -> None:
        """Before the server is stopped for it."""
        if "before" not in self._state():
            check_database(self.folder / "data" / "backups" / "latest.db")

    def _state(self) -> dict[str, Any]:
        try:
            state: dict[str, Any] = json.loads((self.folder / MARK).read_text())
        except (OSError, ValueError):
            state = {}
        if not state.get("complete"):
            raise RestoreError("Nothing was fetched completely. Start again with fetch")
        return state

    def _save(self, state: dict[str, Any]) -> None:
        new = self.folder / f"{MARK}.new"
        new.write_text(json.dumps(state))
        os.replace(new, self.folder / MARK)


def _artists(folder: Path) -> list[str]:
    """Names reserved in the data folder, such as postgres, can be artists here."""
    if not folder.is_dir():
        return []
    return sorted(
        entry.name
        for entry in folder.iterdir()
        if entry.name != "lost+found" and not entry.match(OLD_LIBRARY)
    )


def _names(folder: Path) -> list[str]:
    """What is replaced as a whole. What this program made itself stays."""
    if not folder.is_dir():
        return []
    return sorted(
        entry.name
        for entry in folder.iterdir()
        # `postgres` is the running database of compose.postgres.yaml.
        if entry.name not in (FOLDER, "lost+found", "postgres") and not entry.name.startswith("before-")
    )


def _delete(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    else:
        path.unlink()


def _move(source: Path, target: Path) -> None:
    """Also to another disk. One that broke off is only a part and is made again."""
    try:
        os.replace(source, target)
        return
    except OSError:
        pass
    part = target.with_name(f"{target.name}.part")
    if source.is_dir():
        shutil.rmtree(part, ignore_errors=True)
        shutil.copytree(source, part, symlinks=True)
        os.replace(part, target)
        shutil.rmtree(source)
    else:
        paths.move(source, target)


def check_database(path: Path) -> None:
    if not path.is_file():
        raise RestoreError("The copy of the database is missing in this backup")
    result = check_file(path)
    if result != "ok":
        raise RestoreError(f"The copy of the database is damaged: {result}")


def set_aside(settings: Settings, now: datetime) -> Path | None:
    """The file with the library that was in the database; None when there was none."""
    engine = make_engine(settings)
    try:
        wait_for_database(engine)
        if not has_library(engine):
            return None
        # A tar archive can contain a broken or newer snapshot. Check that the server can import it
        # before removing the library from the external database, just as for restores from a node.
        latest = settings.backups_dir / "latest.db"
        check_database(latest)
        try_file(engine, latest)
        target = settings.data_dir / f"before-{now:%Y-%m-%d-%H%M%S}.db"
        write_file(engine, target)
        empty_database(engine)
        return target
    finally:
        engine.dispose()


def connected_nodes(settings: Settings) -> Iterator[str]:
    """`id name` of every node seen in the last minutes."""
    engine = make_engine(settings)
    try:
        with Session(engine) as db:
            seen = Node.last_seen_at > utcnow() - timedelta(minutes=5)
            for node_id, name in db.execute(select(Node.id, Node.name).where(seen).order_by(Node.id)):
                yield f"{node_id} {name}"
    finally:
        engine.dispose()


def main() -> None:
    os.umask(0o077)
    settings = get_settings()
    restore = Restore(settings)
    match sys.argv[1:]:
        case ["nodes"]:
            for line in connected_nodes(settings):
                print(line)
        case ["fetch", source]:
            try:
                for name in restore.fetch(source, sys.stdin.readline()):
                    print(name)
            except RestoreError as exc:
                sys.exit(str(exc))
        case ["ready"]:
            try:
                restore.check_ready()
            except RestoreError as exc:
                sys.exit(str(exc))
        case ["apply"]:
            try:
                before = restore.apply(datetime.now())
            except (RestoreError, ConfigError, OSError, SQLAlchemyError) as exc:
                sys.exit(str(exc))
            if before is not None:
                print(before.name)
        case ["set-aside"]:
            try:
                saved = set_aside(settings, datetime.now())
            except (RestoreError, ConfigError, OSError, SQLAlchemyError) as exc:
                sys.exit(str(exc))
            if saved is not None:
                print(saved.name)
        case _:
            sys.exit("Usage: python -m homejam.restore nodes | fetch SOURCE | ready | apply | set-aside")


if __name__ == "__main__":
    main()
