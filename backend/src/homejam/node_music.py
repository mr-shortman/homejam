"""Songs on the nodes: copies that can be played, so that the work of one line and one disk is shared.

The server stays the only one who knows who may hear what. A node keeps the files (`music.py` in `node/`),
brings back what the server lost, and sends songs directly to the listeners when it can be reached from
outside: the server signs an address for one song that works for some hours.

Every node takes as much as fits. What nobody could load again comes first, then what is played most. Copies
count by place and not by node, because two nodes in one home burn down together. Private songs never leave
the server this way; they are only in the encrypted backups."""

import asyncio
import contextlib
import hashlib
import hmac
import ipaddress
import json
import logging
import re
import secrets
import socket
import ssl
import threading
import time
from collections import Counter, defaultdict
from collections.abc import AsyncIterator, Callable, Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import timedelta
from http.client import HTTPException, HTTPSConnection
from pathlib import Path
from typing import Any, Literal, cast
from urllib.parse import urlsplit

from sqlalchemy import BigInteger, ColumnElement, func, select
from sqlalchemy import cast as cast_to
from sqlalchemy.orm import Session, joinedload, sessionmaker

from homejam import media, originals, paths
from homejam.config import Settings
from homejam.db import begin_write
from homejam.downloader import DownloadResult, VideoInfo
from homejam.file_view import FileView
from homejam.models import Album, FolderFile, LibraryFile, Node, NodeSong, PlayHistory, Track, utcnow
from homejam.node_loading import Body, NodeFailed, TooSlow
from homejam.nodes import NodeError, NodeHub, Report
from homejam.uplink import AAC_KBPS, Budget, Uplink, kbps

logger = logging.getLogger(__name__)

Kind = Literal["aac", "flac"]
Key = tuple[str, str]
SUFFIXES = {"aac": ".m4a", "flac": ".flac"}
INTERVAL_S = 60.0
# One node after the other, so that a long first copy does not keep the others waiting.
TURN_S = 60.0
SYNC_S = 12 * 3600.0
CHECK_S = 600.0
# After a node refused a song.
REST_S = 900.0
ASK_S = 30.0
QUICK_S = 5.0
SONG_S = 3600.0
FETCH_S = 300.0
# In one request, which is one line of the event stream.
MAX_IDS = 2000
MAX_LIST_BYTES = 32 * 1024**2
MAX_SONG_BYTES = 250 * 1024**2
CHUNK = 256 * 1024
# A link stays the same for this long, so that a browser may keep what it has, and works at least that long.
LINK_S = 6 * 3600
# What was heard in this time is worth a place on a node with a fast line.
RECENT = timedelta(days=180)
# Whoever is away for longer has no copies any more, as far as the others are concerned.
AWAY = timedelta(days=7)
_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")
# Held while a file goes because there is another copy of it, here or on a node: both sides look at the other
# one before, and must not do it at the same time.
DELETING = threading.Lock()

# What a listener wants first on a device: the server, or the node with this id. None: as it fits best.
Preferred = Literal["server"] | int | None

Reach = Literal["off", "unknown", "ok", "no_answer", "wrong_answer", "only_ipv6", "at_home"]


# --- what goes where ----------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Copy:
    """One file that nodes may have."""

    audio_id: str
    kind: str
    size: int
    # A file of a user: nobody can load it again.
    own: bool = False
    plays: int = 0

    @property
    def key(self) -> Key:
        return self.audio_id, self.kind


@dataclass(frozen=True)
class Elsewhere:
    """Who else has a file."""

    places: int = 0
    # Another node sends it to listeners.
    delivered: bool = False


# From the most important to what only gets a place because there is one.
_NEVER = 9


def rank(copy: Copy, others: Elsewhere, *, delivers: bool) -> int:
    if copy.own and others.places == 0:
        return 0
    if delivers and copy.plays and not others.delivered:
        return 1
    if others.places == 0:
        return 2
    if copy.own and others.places == 1:
        return 3
    return 4 if delivers else _NEVER


def plan(
    songs: Sequence[Copy],
    held: Mapping[Key, int],
    ours: Collection[Key],
    others: Mapping[Key, Elsewhere],
    free: int,
    *,
    delivers: bool,
    takes: str,
    is_spare: Callable[[Key], bool] = lambda _: True,
) -> tuple[list[Copy], list[Key]]:
    """What a node should get, the most important first, and what has to go for that. A copy only makes room
    for a more important one: otherwise files would wander with every play. Only what is `ours` can go, and
    only while the server has the song itself (`is_spare`)."""
    nobody = Elsewhere()
    ranked = sorted(
        (
            rank(song, others.get(song.key, nobody), delivers=delivers),
            -song.plays,
            song.audio_id,
            song.kind,
            song,
        )
        for song in songs
        if takes == "all" or song.own or song.key in held
    )
    missing = [entry for entry in ranked if entry[4].key not in held and entry[0] < _NEVER]
    # The least important at the end, where it is taken from.
    droppable = [entry for entry in ranked if entry[4].key in held and entry[4].key in ours]
    puts: list[Copy] = []
    drops: list[Key] = []
    for level, _, _, _, song in missing:
        needed = []
        room = free
        while droppable and room < song.size and droppable[-1][0] > level:
            victim = droppable.pop()
            if is_spare(victim[4].key):
                needed.append(victim)
                room += held[victim[4].key]
        if room < song.size:
            # A smaller one may still fit.
            droppable += reversed(needed)
            continue
        drops += [victim[4].key for victim in needed]
        free = room - song.size
        puts.append(song)
    return puts, drops


# --- the nodes ----------------------------------------------------------------------------------------------


@dataclass
class _State:
    """What only this run of the server knows about a node."""

    connection: object | None = None
    synced_at: float = float("-inf")
    # Since when it says that its folder for songs is not there.
    disk_gone_at: float | None = None
    # Ids that its folder of another server was asked for.
    asked: set[str] | None = None
    reach: Reach = "unknown"
    checked_at: float = float("-inf")
    rests_until: float = float("-inf")
    waiting: int = 0
    waiting_bytes: int = 0


@dataclass(frozen=True)
class MusicInfo:
    songs: int
    bytes: int
    waiting: int
    waiting_bytes: int
    reach: Reach
    listeners: int


class NodeMusic:
    """Everything here runs in threads, only `run` and the bodies of the requests on the event loop."""

    def __init__(
        self,
        settings: Settings,
        sessions: sessionmaker[Session],
        hub: NodeHub,
        uplink: Uplink,
        *,
        clock: Callable[[], float] = time.monotonic,
        now: Callable[[], float] = time.time,
    ) -> None:
        self.settings = settings
        self._sessions = sessions
        self._hub = hub
        self.uplink = uplink
        self._clock = clock
        self._now = now
        self._lock = threading.Lock()
        self._states: dict[int, _State] = {}
        self._budgets: dict[int, Budget] = {}
        self._stop = threading.Event()
        self._wakeup = asyncio.Event()
        self._loop: asyncio.AbstractEventLoop | None = None
        # Replaced in tests.
        self.answer_of: Callable[[str, str], str | None] = https_answer

    async def run(self) -> None:
        self._loop = asyncio.get_running_loop()
        try:
            while True:
                self._wakeup.clear()
                more = False
                try:
                    more = await asyncio.to_thread(self.step)
                except Exception:
                    logger.exception("Looking after the songs on the nodes failed")
                if not more:
                    with contextlib.suppress(TimeoutError):
                        await asyncio.wait_for(self._wakeup.wait(), INTERVAL_S)
        finally:
            self._stop.set()

    def wake(self) -> None:
        """Thread-safe."""
        if self._loop is not None and not self._loop.is_closed():
            self._loop.call_soon_threadsafe(self._wakeup.set)

    def _state(self, node_id: int) -> _State:
        with self._lock:
            return self._states.setdefault(node_id, _State())

    def _budget(self, node_id: int) -> Budget:
        with self._lock:
            return self._budgets.setdefault(node_id, Budget(clock=self._clock))

    def _report(self, node_id: int) -> Report | None:
        """Only of a node that is there and has something to do with songs."""
        report = self._hub.report_of(node_id)
        return (
            report if self._hub.alive(node_id) and report is not None and report.music is not None else None
        )

    def forget(self, node_id: int) -> None:
        with self._lock:
            self._states.pop(node_id, None)
            self._budgets.pop(node_id, None)

    # --- the round over all nodes ---------------------------------------------------------------------------

    def step(self) -> bool:
        """Whether there is more to do at once."""
        with self._sessions() as db:
            nodes = list(db.scalars(select(Node).order_by(Node.id)))
        more = False
        for node in nodes:
            report = self._report(node.id)
            if self._stop.is_set() or report is None or report.music is None:
                continue
            state = self._state(node.id)
            try:
                connection = self._hub.connection_of(node.id)
                if state.connection is not connection:
                    state.synced_at = state.checked_at = float("-inf")
                    state.connection = connection
                has_disk = _has_disk(report)
                if not has_disk and state.disk_gone_at is None:
                    state.disk_gone_at = self._clock()
                elif has_disk and state.disk_gone_at is not None:
                    state.disk_gone_at, state.synced_at = None, float("-inf")
                # Its songs are most likely still on the disk. After some days they do not count any more, as
                # those of a node that is away, until the disk is back.
                waits = (
                    state.disk_gone_at is not None
                    and self._clock() - state.disk_gone_at <= AWAY.total_seconds()
                )
                if not waits and self._clock() - state.synced_at > SYNC_S:
                    self._sync(node, report)
                    state.asked = set()
                    state.synced_at = self._clock()
                if report.music.library:
                    self._look_up(node, state)
                self._check(node, report, state)
                if report.music.storage is not None:
                    more = self._withdraw(node) or more
                if node.leaving:
                    more = (has_disk and self._empty(node, state)) or more
                elif node.keeps_music and report.music.storage is not None and report.music.takes:
                    more = self._fill(node, report, state) or more
            except NodeError as exc:
                logger.info("The songs on node %s have to wait: %s", node.id, exc)
                state.rests_until = self._clock() + REST_S
        return more

    def _ask(self, node_id: int, op: str, timeout: float = ASK_S, **parameters: Any) -> bytes:
        answer = self._hub.run(self._hub.request(node_id, op, backup=False, **parameters), timeout)
        if answer.status != 200:
            self._hub.close(answer)
            raise NodeError(answer.status, f"{op} was answered with {answer.status}")
        try:
            return Body(self._hub, answer, time.monotonic() + timeout).rest(MAX_LIST_BYTES)
        except (TooSlow, NodeFailed) as exc:
            raise NodeError(504, str(exc) or "The node takes too long") from exc
        finally:
            self._hub.close(answer)

    def _sync(self, node: Node, report: Report) -> None:
        """The node says what it has: somebody may have changed something in its folder."""
        found = _listing(self._ask(node.id, "music_list")) if report.music and report.music.storage else {}
        with self._sessions() as db:
            begin_write(db)
            before = {
                (song.audio_id, song.kind): song
                for song in db.scalars(select(NodeSong).where(NodeSong.node_id == node.id))
            }
            for key, song in before.items():
                if song.foreign or found.get(key) != song.size:
                    db.delete(song)
            db.flush()
            for (audio_id, kind), size in found.items():
                known = before.get((audio_id, kind))
                if known is None or known.foreign or known.size != size:
                    db.add(NodeSong(node_id=node.id, audio_id=audio_id, kind=kind, size=size))
            db.commit()

    def _look_up(self, node: Node, state: _State) -> None:
        """The folder of another server on the node. It may have private songs, so the node only says
        something about ids that are asked for."""
        asked = state.asked if state.asked is not None else set()
        with self._sessions() as db:
            ids = [
                audio_id
                for audio_id in db.scalars(_shared(select(Track.youtube_id)))
                if audio_id not in asked
            ]
        for start in range(0, len(ids), MAX_IDS):
            chunk = ids[start : start + MAX_IDS]
            found = _listing(self._ask(node.id, "music_find", ids=chunk))
            with self._sessions() as db:
                begin_write(db)
                for (audio_id, kind), size in found.items():
                    if audio_id in chunk and db.get(NodeSong, (node.id, audio_id, kind)) is None:
                        db.add(
                            NodeSong(node_id=node.id, audio_id=audio_id, kind=kind, size=size, foreign=True)
                        )
                db.commit()
            asked.update(chunk)
        state.asked = asked

    # --- copies ---------------------------------------------------------------------------------------------

    def _withdraw(self, node: Node) -> bool:
        """What is private now must not stay with somebody else, whoever has put it there and whatever the
        node keeps otherwise. An id that this server does not know may belong to another one. When only nodes
        have the song, it comes back first. Whether there is more to do at once."""
        with self._sessions() as db:
            private: set[str | None] = set()
            for ids in db.execute(
                select(Track.youtube_id, Track.source_id).where(Track.private_to.is_not(None))
            ):
                private.update(ids)
            private -= _shared_ids(db)
            rows = db.execute(
                select(NodeSong.audio_id, NodeSong.kind, NodeSong.size).where(
                    NodeSong.node_id == node.id, ~NodeSong.foreign
                )
            )
            # The lossless file first: the other one can be made of it.
            leaving = sorted((row for row in rows if row[0] in private), key=lambda row: row[1] != "flac")
        end = self._clock() + TURN_S
        for audio_id, kind, size in leaving:
            if self._stop.is_set() or self._report(node.id) is None:
                return False
            if self._clock() > end:
                return True
            if not self._keeps(audio_id, kind):
                rel_path = paths.flac_rel_path if kind == "flac" else paths.audio_rel_path
                target = paths.absolute(self.settings, rel_path(audio_id))
                if not paths.has_space(self.settings, size) or not self.fetch(audio_id, kind, target):
                    logger.warning("The private song %s is only on nodes and cannot be fetched", audio_id)
                    continue
            with DELETING:
                if self._keeps(audio_id, kind):
                    self._drop(node, (audio_id, kind), forget=True)
        return False

    def _others(self, db: Session, node: Node) -> dict[Key, Elsewhere]:
        places: defaultdict[Key, set[str]] = defaultdict(set)
        delivered: set[Key] = set()
        nodes = {other.id: other for other in db.scalars(_counting(select(Node)).where(Node.id != node.id))}
        rows = db.execute(
            select(NodeSong.node_id, NodeSong.audio_id, NodeSong.kind).where(NodeSong.node_id.in_(nodes))
        )
        for node_id, audio_id, kind in rows:
            other = nodes[node_id]
            # Next to the server it is no second place, and in the place of this node neither.
            place = other.place.casefold()
            if place and place != node.place.casefold():
                places[audio_id, kind].add(place)
            else:
                places.setdefault((audio_id, kind), set())
            if self._delivers(other):
                delivered.add((audio_id, kind))
        return {key: Elsewhere(len(found), key in delivered) for key, found in places.items()}

    def _delivers(self, node: Node) -> bool:
        return node.delivers and self._state(node.id).reach == "ok"

    def _fill(self, node: Node, report: Report, state: _State) -> bool:
        if self._clock() < state.rests_until:
            return False
        assert report.music is not None and report.music.storage is not None
        here = sizes_here(self.settings)
        with self._sessions() as db:
            songs = songs_for_nodes(db, here)
            rows = db.execute(
                select(
                    NodeSong.audio_id, NodeSong.kind, NodeSong.size, NodeSong.foreign, NodeSong.sha256
                ).where(NodeSong.node_id == node.id)
            ).all()
            others = self._others(db, node)
            wanted = {song.key for song in songs}
            held = {(audio_id, kind): size for audio_id, kind, size, _, _ in rows}
            # What this server has put there. Another one may have filled the folder, and nobody else's
            # collection is deleted because this server does not know a song.
            ours = {
                (audio_id, kind)
                for audio_id, kind, _, foreign, sha256 in rows
                if not foreign and sha256 is not None
            }
            shared = _shared_ids(db)
            if not shared:
                # Rather a server that was set up anew than one without a single song.
                return False
            # Those are the business of `_withdraw`, which may have to wait.
            private = set(db.scalars(select(Track.youtube_id).where(Track.private_to.is_not(None))))
            private |= set(db.scalars(select(Track.source_id).where(Track.private_to.is_not(None))))
            gone = [key for key in ours if key[0] not in shared and key[0] not in private]
        for key in gone:
            self._drop(node, key, forget=False)
            held.pop(key)
            ours.discard(key)
        free = self._free(node, report)
        with self._sessions() as db:
            puts, drops = plan(
                songs,
                {key: size for key, size in held.items() if key in wanted},
                ours,
                others,
                free,
                delivers=self._delivers(node),
                takes=report.music.takes or "all",
                is_spare=self._spares(db, here),
            )
        state.waiting, state.waiting_bytes = len(puts), sum(song.size for song in puts)
        for key in drops:
            with DELETING:
                if self._keeps(*key):
                    self._drop(node, key, forget=True)
        end = self._clock() + TURN_S
        for song in puts:
            if self._stop.is_set() or self._report(node.id) is None:
                return False
            if self._clock() > end:
                return True
            status = self._put(node, song)
            if status == 507:
                # The disk has less room than the last report said.
                state.rests_until = self._clock() + REST_S
                return False
            state.waiting -= 1
            state.waiting_bytes -= song.size
        return False

    def _empty(self, node: Node, state: _State) -> bool:
        """The node will be removed: what nobody else has comes back to the server first."""
        with self._sessions() as db:
            only_here = self._only_on(db, node)
        state.waiting, state.waiting_bytes = len(only_here), sum(row.size for row in only_here)
        end = self._clock() + TURN_S
        for row in only_here:
            if self._stop.is_set() or not paths.has_space(self.settings, row.size):
                return False
            if self._clock() > end:
                return True
            rel_path = paths.flac_rel_path if row.kind == "flac" else paths.audio_rel_path
            target = paths.absolute(self.settings, rel_path(row.audio_id))
            if self._fetch_from(node.id, row.audio_id, row.kind, target, row.size, row.sha256):
                state.waiting -= 1
                state.waiting_bytes -= row.size
        return False

    def only_copies(self, db: Session, node: Node) -> int:
        """How many songs would be lost with this node."""
        return len({row.audio_id for row in self._only_on(db, node)})

    def _only_on(self, db: Session, node: Node) -> list[NodeSong]:
        """Also a song that became private and could not be brought back yet."""
        others = self._others(db, node)
        known = set(db.scalars(select(Track.youtube_id).where(Track.status == "ready")))
        return [
            row
            for row in db.scalars(select(NodeSong).where(NodeSong.node_id == node.id))
            if row.audio_id in known
            and others.get((row.audio_id, row.kind), Elsewhere()).places == 0
            and not self._has(db, row.audio_id, row.kind)
        ]

    def _free(self, node: Node, report: Report) -> int:
        """What is free there now. The last report may be a minute old."""
        assert report.music is not None and report.music.storage is not None
        storage = report.music.storage
        with self._sessions() as db:
            held = db.scalar(select(_bytes()).where(NodeSong.node_id == node.id, ~NodeSong.foreign))
        grown = max(0, (held or 0) - (storage.used_bytes - storage.deleted_bytes))
        return max(0, storage.free_bytes - grown)

    def _drop(self, node: Node, key: Key, *, forget: bool) -> None:
        try:
            self._ask(node.id, "music_drop", name=key[0], kind=key[1], forget=forget)
        except NodeError as exc:
            if exc.status != 404:
                raise
        with self._sessions() as db:
            row = db.get(NodeSong, (node.id, *key))
            if row is not None:
                db.delete(row)
                db.commit()

    def _put(self, node: Node, song: Copy) -> int | None:
        """The status of the node; None when the song is not here any more."""
        with self._sessions() as db:
            source = source_of(db, self.settings, song.audio_id, song.kind)
            place = place_of(db, song.audio_id)
        if source is None or place is None:
            return None
        try:
            size, sha256 = _measure(source)
            body = _in_threads(lambda: pieces(source))
            answer = self._hub.run(
                self._hub.request(
                    node.id,
                    "music_put",
                    body=body,
                    backup=False,
                    name=song.audio_id,
                    kind=song.kind,
                    size=size,
                    sha256=sha256,
                    path=place,
                ),
                SONG_S,
            )
        except OSError:
            return None
        self._hub.close(answer)
        if answer.status == 507:
            return 507
        if answer.status != 200:
            raise NodeError(answer.status, f"It refuses a song with {answer.status}")
        with self._sessions() as db:
            row = db.get(NodeSong, (node.id, *song.key)) or NodeSong(
                node_id=node.id, audio_id=song.audio_id, kind=song.kind
            )
            row.size, row.sha256, row.foreign = size, sha256, False
            db.add(row)
            db.commit()
        return 200

    def _is_here(self, db: Session, audio_id: str) -> bool:
        """The server can play it by itself: the AAC file can be made of the others."""
        return (
            source_of(db, self.settings, audio_id, "aac") is not None
            or originals.locate(db, self.settings, audio_id) is not None
            or source_of(db, self.settings, audio_id, "flac") is not None
        )

    def _has(self, db: Session, audio_id: str, kind: str) -> bool:
        """The server needs no node for this file. What was lossless does not count as here with AAC alone."""
        if kind == "flac":
            return source_of(db, self.settings, audio_id, "flac") is not None
        return self._is_here(db, audio_id)

    def _keeps(self, audio_id: str, kind: str) -> bool:
        with self._sessions() as db:
            return self._has(db, audio_id, kind)

    def _spares(self, db: Session, here: Mapping[str, int]) -> Callable[[Key], bool]:
        """`_has` for thousands of songs: those that were moved to the nodes are found out without asking the
        database for each."""
        filed = {row.source_id: row.path for row in db.scalars(select(LibraryFile))}
        in_folders = set(db.scalars(select(FolderFile.source_id).where(~FolderFile.missing)))

        def is_spare(key: Key) -> bool:
            audio_id, kind = key
            if f"{audio_id}{SUFFIXES[kind]}" in here:
                return True
            maybe = (
                f"{audio_id}.flac" in here
                or f"{audio_id}.original" in here
                or audio_id in in_folders
                or (audio_id in filed and (self.settings.library_dir / filed[audio_id]).is_file())
            )
            return maybe and self._has(db, audio_id, kind)

        return is_spare

    def is_only_there(self, db: Session, audio_id: str, kind: str) -> bool:
        """Nodes have this file and the server does not, also while they are away."""
        rows = select(NodeSong.node_id).where(NodeSong.audio_id == audio_id, NodeSong.kind == kind)
        return db.scalar(rows.limit(1)) is not None and not self._has(db, audio_id, kind)

    # --- back to the server ---------------------------------------------------------------------------------

    def _holders(self, db: Session, audio_id: str, kind: str) -> list[NodeSong]:
        rows = db.scalars(select(NodeSong).where(NodeSong.audio_id == audio_id, NodeSong.kind == kind))

        def speed(row: NodeSong) -> float:
            report = self._hub.report_of(row.node_id)
            return report.up_mbit or 0 if report is not None else 0

        return sorted((row for row in rows if self._can_read(row)), key=speed, reverse=True)

    def _can_read(self, row: NodeSong) -> bool:
        """The node is there, and the disk with this song as well."""
        report = self._report(row.node_id)
        return report is not None and (row.foreign or _has_disk(report))

    def has(self, db: Session, audio_id: str, kind: str) -> bool:
        """Whether a node that is there now could bring it."""
        return bool(self._holders(db, audio_id, kind))

    def fetch(self, audio_id: str, kind: str, target: Path) -> bool:
        """Bring a song to the server that it does not have any more."""
        with self._sessions() as db:
            holders = self._holders(db, audio_id, kind)
        for row in holders:
            if self._fetch_from(row.node_id, audio_id, kind, target, row.size, row.sha256):
                return True
        return False

    def _fetch_from(
        self, node_id: int, audio_id: str, kind: str, target: Path, size: int | None, sha256: str | None
    ) -> bool:
        part = target.with_name(f"{target.name}.{secrets.token_hex(4)}.part")
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            answer = self._hub.run(
                self._hub.request(node_id, "music_get", backup=False, name=audio_id, kind=kind), ASK_S
            )
            try:
                if answer.status != 200 or answer.size is None or answer.size > MAX_SONG_BYTES:
                    raise NodeError(answer.status, f"No song but status {answer.status}")
                if size is not None and answer.size != size:
                    raise NodeError(502, "The song has another size")
                Body(self._hub, answer, time.monotonic() + FETCH_S).copy(part, answer.size)
            finally:
                self._hub.close(answer)
            if sha256 is not None and _sha256(part) != sha256:
                raise NodeError(502, "The song is damaged")
            part.replace(target)
            return True
        except (NodeError, NodeFailed, TooSlow) as exc:
            logger.warning("Node %s could not bring a song: %s", node_id, exc)
            # Its list may be wrong. The next round asks again.
            self._state(node_id).synced_at = float("-inf")
            return False
        finally:
            part.unlink(missing_ok=True)

    def already_there(self, video_id: str, work_dir: Path) -> DownloadResult | None:
        """A song that the other server on a node has loaded before: faster than from YouTube, and nothing
        that its limits count."""
        with self._sessions() as db:
            node_ids = list(db.scalars(select(Node.id).order_by(Node.id)))
        for node_id in node_ids:
            report = self._report(node_id)
            if report is None or report.music is None or not report.music.library:
                continue
            try:
                found = _listing(self._ask(node_id, "music_find", QUICK_S, ids=[video_id]))
            except NodeError:
                continue
            size = found.get((video_id, "aac"))
            song, cover = work_dir / f"{video_id}.m4a", work_dir / f"{video_id}.jpg"
            if (
                size is None
                or not self._fetch_from(node_id, video_id, "cover", cover, None, None)
                or not self._fetch_from(node_id, video_id, "aac", song, size, None)
            ):
                continue
            try:
                info = media.probe_audio(song)
            except media.MediaError:
                continue
            known = VideoInfo(video_id, "", "", info.duration_s, None, {})
            return DownloadResult(audio_path=song, thumbnail_path=cover, info=known)
        return None

    # --- to the listeners -----------------------------------------------------------------------------------

    def _check(self, node: Node, report: Report, state: _State) -> None:
        """Whether listeners can reach the node. Only what the server sees itself counts."""
        assert report.music is not None
        url = report.music.url
        if url is None or not node.delivers:
            state.reach = "off"
            return
        if not node.place:
            # It has the line of the server, so nothing would be won.
            state.reach = "at_home"
            return
        if self._clock() - state.checked_at < CHECK_S:
            return
        state.checked_at = self._clock()
        key = self._key(node.id)
        self._ask(node.id, "music_key", key=key)
        nonce = secrets.token_hex(16)
        before = state.reach
        state.reach = _reach(self.answer_of(url, f"/check/{nonce}"), signature(key, f"check/{nonce}"))
        budget = self._budget(node.id)
        budget.limit = report.up_mbit * 1_000_000 / 8 if report.up_mbit else budget.limit
        if state.reach != before:
            logger.info("Listeners and node %s: %s", node.id, state.reach)
            self._hub.publish()
            self._hub.tell_listeners()

    def _key(self, node_id: int) -> str:
        with self._sessions() as db:
            node = db.get(Node, node_id)
            if node is None:
                raise NodeError(410, "The node was removed")
            if node.delivery_key is None:
                node.delivery_key = secrets.token_urlsafe(32)
                db.commit()
            return node.delivery_key

    def link(
        self,
        db: Session,
        audio_id: str,
        kind: str,
        who: str | None,
        rate: float,
        seconds: float,
        *,
        first: int | None = None,
        only_first: bool = False,
    ) -> str | None:
        """An address under which a listener gets the song from a node that has room for one more. `who` None:
        nobody listens, it is a download. `first`: the node that is asked before the others, or alone."""
        rows = db.execute(
            select(Node, NodeSong)
            .join(NodeSong, NodeSong.node_id == Node.id)
            .where(NodeSong.audio_id == audio_id, NodeSong.kind == kind, Node.delivers)
        )
        ready = []
        for node, song in rows:
            if (only_first and node.id != first) or not self._can_read(song):
                continue
            report = self._report(node.id)
            if (
                report is None
                or report.music is None
                or report.music.url is None
                or node.delivery_key is None
            ):
                continue
            if self._state(node.id).reach == "ok":
                ready.append((node, report.music.url, self._budget(node.id)))
        # Then the one with the most room left.
        ready.sort(
            key=lambda entry: (
                entry[0].id != first,
                entry[2].reserved() / (entry[2].limit or kbps(100_000)),
            )
        )
        for node, url, budget in ready:
            if who is None or budget.listen(who, audio_id, rate, seconds, must=False):
                name = f"{audio_id}{SUFFIXES[kind]}"
                until = (int(self._now()) // LINK_S + 2) * LINK_S
                assert node.delivery_key is not None
                return f"{url}/m/{until}.{signature(node.delivery_key, f'{until}/{name}')}/{name}"
        return None

    def choices(self, db: Session) -> list[tuple[Node, bool]]:
        """The nodes that a listener can prefer, and whether they send songs right now."""
        found = []
        nodes = db.scalars(
            select(Node)
            .where(Node.delivers, ~Node.leaving, Node.place != "", Node.delivery_key.is_not(None))
            .order_by(func.lower(Node.name), Node.id)
        )
        for node in nodes:
            report = self._hub.report_of(node.id)
            if report is not None and (report.music is None or report.music.url is None):
                # Whoever runs it does not want that any more.
                continue
            found.append((node, self._hub.alive(node.id) and self._state(node.id).reach == "ok"))
        return found

    def hosts(self) -> list[str]:
        """From where web pages may load songs."""
        with self._lock:
            ids = [node_id for node_id, state in self._states.items() if state.reach == "ok"]
        found = []
        for node_id in ids:
            report = self._hub.report_of(node_id)
            if report is not None and report.music is not None and report.music.url is not None:
                found.append(report.music.url)
        return sorted(set(found))

    # --- for the admin --------------------------------------------------------------------------------------

    def info(self, db: Session, node: Node) -> MusicInfo:
        count, size = db.execute(
            select(func.count(func.distinct(NodeSong.audio_id)), _bytes()).where(NodeSong.node_id == node.id)
        ).one()
        state = self._state(node.id)
        return MusicInfo(
            songs=count,
            bytes=size or 0,
            waiting=state.waiting if node.keeps_music or node.leaving else 0,
            waiting_bytes=state.waiting_bytes if node.keeps_music or node.leaving else 0,
            reach=state.reach if self._hub.alive(node.id) else "unknown",
            listeners=self._budget(node.id).listeners(),
        )


def _bytes() -> ColumnElement[int]:
    # The sum of large numbers would be a `Decimal`.
    return cast_to(func.sum(NodeSong.size), BigInteger)


def copies_by_place(db: Session, only: str | None = None) -> dict[Key, int]:
    """In how many places away from the server a file is. `only`: of this song."""
    statement = (
        _counting(select(NodeSong.audio_id, NodeSong.kind, func.lower(Node.place)))
        .join(Node, Node.id == NodeSong.node_id)
        .where(Node.place != "")
        .distinct()
    )
    if only is not None:
        statement = statement.where(NodeSong.audio_id == only)
    return Counter((audio_id, kind) for audio_id, kind, _ in db.execute(statement))


def song_files(db: Session, settings: Settings) -> list[Path]:
    """What the server has of shared songs that are in another place as well. The original only when the copy
    there has the same audio, which an MP3 or Opus file has not: nodes get it as AAC."""
    copies = copies_by_place(db)
    taken = set(db.scalars(select(Track.youtube_id).where(Track.private_to.is_not(None))))
    taken |= set(db.scalars(select(Track.source_id).where(Track.source_id.is_not(None))))
    filed = {row.source_id: row.path for row in db.scalars(select(LibraryFile))}
    files = []
    for audio_id, audio, uploaded in db.execute(
        _shared(select(Track.youtube_id, Track.source_audio, Track.uploaded))
    ):
        kind = "flac" if audio and audio["flac"] else "aac"
        if audio_id in taken or not copies.get((audio_id, kind)):
            continue
        for make in (paths.audio_rel_path, paths.flac_rel_path):
            files.append(paths.absolute(settings, make(audio_id)))
        # Without that knowledge a download from before is the AAC file itself.
        if not (kind == "flac" or (audio["codec"] == "aac" if audio else not uploaded)):
            continue
        files.append(paths.absolute(settings, paths.original_rel_path(audio_id)))
        if audio_id in filed:
            files.append(settings.library_dir / filed[audio_id])
    return files


# --- small things -------------------------------------------------------------------------------------------


def _counting(statement: Any) -> Any:
    """Only nodes whose copies are worth something: not those that go, or were away for long."""
    return statement.where(~Node.leaving, Node.last_seen_at > utcnow() - AWAY)


def _shared(statement: Any) -> Any:
    return statement.where(
        Track.private_to.is_(None), Track.temporary_until.is_(None), Track.status == "ready"
    )


def _shared_ids(db: Session) -> set[str]:
    """Also of songs that are being loaded again."""
    shared = select(Track.youtube_id).where(Track.private_to.is_(None), Track.temporary_until.is_(None))
    return set(db.scalars(shared))


def _has_disk(report: Report) -> bool:
    """False while a node that stores songs cannot get at them. What it reads from another server is not
    meant."""
    return report.music is not None and (report.music.storage is not None or not report.music.takes)


def signature(key: str, text: str) -> str:
    return hmac.new(key.encode(), text.encode(), hashlib.sha256).hexdigest()


def _listing(data: bytes) -> dict[Key, int]:
    """The node may send anything."""
    try:
        rows = json.loads(data)
        found = {}
        for audio_id, kind, size in rows:
            if (
                isinstance(audio_id, str)
                and _ID.fullmatch(audio_id)
                and kind in SUFFIXES
                and type(size) is int
                and 0 < size < 2**53
            ):
                found[audio_id, cast(str, kind)] = size
        return found
    except (ValueError, TypeError, RecursionError):
        raise NodeError(502, "The node sends a strange list") from None


def sizes_here(settings: Settings) -> dict[str, int]:
    """The files in the folder of the audio by their names."""
    found = {}
    for file in settings.audio_dir.glob("*/*.*"):
        try:
            found[file.name] = file.stat().st_size
        except OSError:
            continue
    return found


def songs_for_nodes(db: Session, here: Mapping[str, int]) -> list[Copy]:
    """Every file of a shared song that a node could have."""
    plays: Counter[int] = Counter()
    heard = (
        select(PlayHistory.track_id, func.count())
        .where(PlayHistory.played_at > utcnow() - RECENT)
        .group_by(PlayHistory.track_id)
    )
    for track_id, count in db.execute(heard):
        plays[track_id] = count
    rows = db.execute(
        _shared(
            select(Track.id, Track.youtube_id, Track.uploaded, Track.source_audio, Track.file_size)
        ).order_by(Track.id)
    )
    found = []
    for track_id, audio_id, uploaded, audio, file_size in rows:
        size = here.get(f"{audio_id}.m4a")
        if size is None and not (audio and audio["flac"]):
            # It is sent from the file with its name.
            size = file_size
        if size is not None:
            # Of a lossless song the FLAC file is what must not be lost.
            own = uploaded and not (audio and audio["flac"])
            found.append(Copy(audio_id, "aac", size, own, plays[track_id]))
        if audio and audio["flac"] and audio["size_bytes"] < MAX_SONG_BYTES:
            found.append(Copy(audio_id, "flac", audio["size_bytes"], uploaded, plays[track_id]))
    return found


def source_of(db: Session, settings: Settings, audio_id: str, kind: str) -> Path | FileView | None:
    """What listeners get, byte by byte. None: the server does not have it."""
    look = originals.lossless if kind == "flac" else originals.playable
    return look(db, settings, audio_id)


def place_of(db: Session, audio_id: str) -> str | None:
    """Where people find it in the folder: `Artist/Album/01 - Title`."""
    track = db.scalar(
        _shared(select(Track))
        .where(Track.youtube_id == audio_id)
        .options(joinedload(Track.artist), joinedload(Track.album).joinedload(Album.artist))
        .limit(1)
    )
    if track is None:
        return None
    artist = track.album.artist.name if track.album is not None else track.artist.name
    number = f"{track.track_number % 1000:02} - " if track.track_number is not None else ""
    parts = [artist, track.album.title if track.album is not None else "Singles", f"{number}{track.title}"]
    return "/".join(part.replace("/", "_")[:200] for part in parts)


def pieces(source: Path | FileView) -> Iterator[bytes]:
    if isinstance(source, FileView):
        yield from source.read(0, source.size)
        return
    with source.open("rb") as file:
        while chunk := file.read(CHUNK):
            yield chunk


def _measure(source: Path | FileView) -> tuple[int, str]:
    size, digest = 0, hashlib.sha256()
    for chunk in pieces(source):
        size += len(chunk)
        digest.update(chunk)
    return size, digest.hexdigest()


def _sha256(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


async def _in_threads(pieces: Callable[[], Iterator[bytes]]) -> AsyncIterator[bytes]:
    """The disk may be slow, and the event loop must not wait for it."""
    chunks = pieces()
    while (chunk := await asyncio.to_thread(next, chunks, None)) is not None:
        yield chunk


def _reach(answer: str | None, expected: str) -> Reach:
    if answer is None:
        return "no_answer"
    if answer == "only_ipv6":
        return "only_ipv6"
    return "ok" if hmac.compare_digest(answer.encode(), expected.encode()) else "wrong_answer"


class _Pinned(HTTPSConnection):
    """Goes to an address that was looked at before, and checks the certificate for the name."""

    def __init__(self, host: str, port: int, address: str) -> None:
        super().__init__(host, port, timeout=10, context=ssl.create_default_context())
        self._address = address

    def connect(self) -> None:
        plain = socket.create_connection((self._address, self.port), self.timeout)
        context = cast(ssl.SSLContext, self._context)  # type: ignore[attr-defined]
        self.sock = context.wrap_socket(plain, server_hostname=self.host)


def https_answer(url: str, path: str) -> str | None:
    """What a node answers from outside; None = nothing. Whoever runs the node chose the address, so it must
    not lead into the network of the server. Over IPv4, because not every phone has IPv6."""
    parts = urlsplit(url)
    host, port = parts.hostname or "", parts.port or 443
    try:
        found = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError:
        return None
    addresses = [entry[4][0] for entry in found if entry[0] == socket.AF_INET]
    if not addresses:
        return "only_ipv6" if found else None
    if not ipaddress.ip_address(addresses[0]).is_global:
        return None
    connection = _Pinned(host, port, str(addresses[0]))
    try:
        connection.request("GET", path)
        answer = connection.getresponse()
        return answer.read(200).decode(errors="replace") if answer.status == 200 else ""
    except (OSError, HTTPException):
        return None
    finally:
        connection.close()


def default_rate(track: Track, kind: str) -> float:
    """Bytes per second that a listener needs."""
    if kind == "flac":
        audio = track.source_audio or {}
        return kbps(audio.get("bitrate_kbps") or 1000)
    return kbps(track.bitrate or AAC_KBPS)
