"""Who loads the music: the server itself, or one of the nodes that may (`node_loading.py`).

YouTube counts what comes over one line, so every line has its own pace and its own pause after a block. A
line belongs to a place: nodes where the server stands share the one of the server, and only take work off
it. A song goes to whoever has it soonest. What a node cannot do the server does itself, so a node that is
gone, blocked or too old costs some seconds and never a song. While YouTube blocks the server, such a song
waits for it (`ServerBlocked`).

YouTube Music is spread in `ytmusic.py`, request by request, over the routes that come from here."""

import logging
import shutil
import threading
import time
from collections import deque
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Literal

from homejam.config import Settings
from homejam.downloader import (
    BLOCK_CODES,
    BLOCKED,
    DOWNLOAD_BURST,
    NEEDS_SERVER,
    TRANSIENT_CODES,
    URGENT_BURST,
    Downloader,
    DownloadError,
    DownloadPacer,
    DownloadResult,
    PlaylistInfo,
    ProgressCallback,
    ServerBlocked,
    VideoInfo,
    YtDlpDownloader,
)
from homejam.models import Node, utcnow
from homejam.node_loading import NodeClient, NodeDownloader, NodeFailed
from homejam.nodes import NodeHub
from homejam.spotify import HttpFetch, urllib_fetch
from homejam.worker import Brake
from homejam.ytmusic import OWN_LEAD, RecentCount, RequestThrottle, Route

logger = logging.getLogger(__name__)

# How long a line rests after YouTube blocked it, as in the worker.
BLOCK_DELAYS = (15 * 60.0, 30 * 60.0, 60 * 60.0)
SPOTIFY_REST_S = 600.0
# After trouble with a node itself; doubled each time.
NODE_REST_S = 60.0
MAX_NODE_REST_S = 1800.0
# After so many songs in a row that a node could not load and the server could, its yt-dlp is probably old.
# While the server is blocked, errors that say nothing about the song count instead.
NODE_FAILURES = 3
FAILING_REST_S = 6 * 3600.0
# Songs that a node loads at once, and all nodes together: every one also needs a bit of the server.
NODE_SLOTS = 2
MAX_NODE_SLOTS = 8
# These are the same everywhere, so the word of a node is enough. Others may not be true for the server: it
# can stand in another country and have the cookies of an account.
CERTAIN_CODES = frozenset({"video_private", "live_stream"})
# How long one song takes, before anybody knows, and how much the last one counts.
FIRST_GUESS_S = 5.0
WEIGHT = 0.3
# The server still has to measure the loudness of its own songs.
MEASURE_S = 3.0
DAY_S = 24 * 3600.0

LoadState = Literal["off", "refused", "ready", "blocked", "resting", "failing"]


class Line:
    """The way to the internet of one place."""

    def __init__(self, settings: Settings, clock: Callable[[], float], place: str = "") -> None:
        self.pacer = DownloadPacer(
            settings.download_pause_s, burst=DOWNLOAD_BURST, urgent_burst=URGENT_BURST, clock=clock
        )
        self.brake = Brake(BLOCK_DELAYS, f"the nodes at {place!r}" if place else "the server")
        self.catalog = RequestThrottle(clock, time.sleep)
        self.spotify = RecentCount(clock)
        self.spotify_rests_until = 0.0


@dataclass(eq=False)
class Source:
    name: str
    line: Line
    downloader: Downloader
    fetch: HttpFetch
    slots: int
    # None: the server itself.
    node_id: int | None = None
    # What it does right now.
    songs: int = 0
    lookups: int = 0
    seconds: float = FIRST_GUESS_S
    # When songs were loaded.
    loaded: deque[float] = field(default_factory=deque)
    # Trouble with the node.
    troubles: int = 0
    rests_until: float = 0.0
    # Songs in a row that only it could not load. Requests to the catalogs may work all the same.
    failures: int = 0
    fails_until: float = 0.0
    # YouTube blocked it the last time.
    blocked: bool = False

    @property
    def is_own(self) -> bool:
        return self.node_id is None


@dataclass(frozen=True)
class LoadInfo:
    """How a node, or the server itself, takes part."""

    state: LoadState
    until: datetime | None
    songs_today: int
    songs_now: int


class _Interrupted(Exception):
    """The one who wants the song stopped it. Not an error of the source."""

    def __init__(self, reason: Exception) -> None:
        super().__init__(str(reason))
        self.reason = reason


class Sources:
    def __init__(
        self,
        settings: Settings,
        hub: NodeHub,
        *,
        fetch: HttpFetch = urllib_fetch,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._settings = settings
        self._hub = hub
        self._clock = clock
        self._lock = threading.Lock()
        own_line = Line(settings, clock)
        self._lines: dict[str, Line] = {"": own_line}
        self._nodes: dict[int, Source] = {}
        # Nodes whose admin does not want that they load music.
        self._off: set[int] = set()
        self._spotify: Source | None = None
        self.own = Source(
            "server",
            own_line,
            YtDlpDownloader(settings, pacer=own_line.pacer),
            fetch,
            settings.max_parallel_downloads,
        )

    # --- the nodes ------------------------------------------------------------------------------------------

    def adopt(self, node: Node) -> None:
        """A node connects, or an admin changed it."""
        (self._hub.near.discard if node.place else self._hub.near.add)(node.id)
        with self._lock:
            place = node.place.casefold()
            line = self._lines.setdefault(place, Line(self._settings, self._clock, place))
            (self._off.discard if node.loads_music else self._off.add)(node.id)
            source = self._nodes.get(node.id)
            if source is not None and source.line is line:
                return
            client = NodeClient(self._hub, node.id)
            downloader = NodeDownloader(self._settings, client, line.pacer)
            if source is None:
                self._nodes[node.id] = Source(
                    f"node {node.id}", line, downloader, client.fetch, NODE_SLOTS, node.id
                )
            else:
                source.line, source.downloader = line, downloader

    def forget(self, node_id: int) -> None:
        with self._lock:
            self._nodes.pop(node_id, None)
            self._off.discard(node_id)

    def _is_ready(self, source: Source) -> bool:
        """Whether it takes part, apart from a block by YouTube."""
        if source.node_id is None:
            return True
        report = self._hub.report_of(source.node_id)
        return (
            source.node_id not in self._off
            and report is not None
            and report.ytdlp is not None
            and self._hub.alive(source.node_id)
            and self._clock() >= source.rests_until
        )

    def _ready(self) -> list[Source]:
        """The server first."""
        return [source for source in (self.own, *self._nodes.values()) if self._is_ready(source)]

    def _with_ytdlp(self) -> list[Source]:
        return [source for source in self._ready() if self._clock() >= source.fails_until]

    def extra_slots(self) -> int:
        """So many songs more can be loaded at once than by the server alone. On its own line more songs at
        once would not be faster."""
        with self._lock:
            helping = [
                source
                for source in self._with_ytdlp()
                if source.line is not self.own.line and source.line.brake.code() is None
            ]
        return min(MAX_NODE_SLOTS, sum(source.slots for source in helping))

    def lines(self) -> int:
        """How many can be used now."""
        with self._lock:
            return len({id(source.line) for source in self._ready() if source.line.brake.code() is None}) or 1

    def release(self) -> None:
        """Try the line of the server again at once, because something changed, such as the cookies."""
        self.own.line.brake.release()

    def own_block(self) -> str | None:
        """The error code when YouTube blocks the server now."""
        return self.own.line.brake.code()

    # --- songs ----------------------------------------------------------------------------------------------

    @contextmanager
    def loading(
        self, tried: Sequence[Source], *, youtube: bool, urgent: bool = False
    ) -> Iterator[Source | None]:
        """The best source for a song that is not one of `tried`, busy as long as this lasts."""
        with self._lock:
            source = self._best(tried, youtube=youtube, urgent=urgent)
            if source is not None:
                source.songs += 1
        try:
            yield source
        finally:
            if source is not None:
                with self._lock:
                    source.songs -= 1

    def _best(self, tried: Sequence[Source], *, youtube: bool, urgent: bool) -> Source | None:
        left = [source for source in self._with_ytdlp() if source not in tried]
        if youtube:
            left = [source for source in left if source.line.brake.code() is None]
            if self.own.line.brake.testing:
                # Its line was blocked. The server shows whether that is over: a node there may be blocked
                # for a reason of its own, and would block the line again before the server ever had a turn.
                left = [source for source in left if source.is_own or source.line is not self.own.line]
        # What a node could not do the server knows better than the next node.
        if self.own in left and any(not source.is_own for source in tried):
            return self.own
        left = [source for source in left if source.songs < source.slots] or left

        def ready_in(source: Source) -> float:
            return (
                source.line.pacer.delay(urgent=urgent) + source.seconds + (MEASURE_S if source.is_own else 0)
            )

        return min(left, key=ready_in, default=None)

    @contextmanager
    def looking(self, tried: Sequence[Source]) -> Iterator[Source | None]:
        """The best source for a short question. The server has the shortest way, so it answers unless it is
        busy with others. One that YouTube blocks comes last: some questions work all the same."""
        with self._lock:
            left = [source for source in self._with_ytdlp() if source not in tried]
            source = min(
                left,
                key=lambda source: (source.line.brake.code() is not None, source.lookups, not source.is_own),
                default=None,
            )
            if source is not None:
                source.lookups += 1
        try:
            yield source
        finally:
            if source is not None:
                with self._lock:
                    source.lookups -= 1

    def worked(self, source: Source, seconds: float | None = None) -> None:
        """With `seconds` it was a song."""
        with self._lock:
            source.troubles = 0
            if seconds is not None:
                source.failures = 0
                source.seconds += WEIGHT * (seconds - source.seconds)
                source.loaded.append(self._clock())
                self._forget_old(source)

    def blocked(self, source: Source, code: str) -> None:
        source.line.brake.pull(code)
        with self._lock:
            source.blocked = True

    def unblocked(self, source: Source) -> None:
        """It got a song from YouTube."""
        source.line.brake.loaded()
        if source.line.brake.code() is not None:
            return  # It began before the block.
        with self._lock:
            source.blocked = False
            suspects = [
                node
                for node in self._nodes.values()
                if source.is_own and node.line is source.line and node.blocked
            ]
            for node in suspects:
                node.blocked = False
        for node in suspects:
            # When that happens again and again it is not the line.
            self.failed(node)

    def failed(self, source: Source) -> None:
        """The server could load what this node could not, or the error is not about the song."""
        with self._lock:
            source.failures += 1
            if source.failures < NODE_FAILURES:
                return
            source.fails_until = self._clock() + FAILING_REST_S
        logger.warning("The %s could not load the last songs. Is its yt-dlp too old?", source.name)

    def trouble(self, source: Source, error: Exception) -> None:
        """The node itself does not work."""
        if source.is_own:
            return
        with self._lock:
            if self._clock() < source.rests_until:
                return  # They were asked at the same time.
            rest = min(NODE_REST_S * 2**source.troubles, MAX_NODE_REST_S)
            source.troubles = min(source.troubles + 1, 10)
            source.rests_until = self._clock() + rest
        logger.info("The %s loads nothing for %.0f s: %s", source.name, rest, error)

    # --- catalogs -------------------------------------------------------------------------------------------

    def catalog_routes(self) -> list[Route]:
        """The lines of the nodes to YouTube Music. That of the server the client has itself."""
        with self._lock:
            by_line = {id(self.own.line): self.own}
            for source in self._ready():
                by_line.setdefault(id(source.line), source)
            return [
                Route(source.name, source.line.catalog, self._watched(source))
                for source in by_line.values()
                if not source.is_own
            ]

    def _watched(self, source: Source) -> HttpFetch:
        def fetch(method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, bytes]:
            try:
                answer = source.fetch(method, url, headers, body)
            except ConnectionError as exc:
                self.trouble(source, exc)
                raise
            self.worked(source)
            return answer

        return fetch

    def fetch_spotify(
        self, method: str, url: str, headers: dict[str, str], body: bytes | None
    ) -> tuple[int, bytes]:
        """An `HttpFetch`. The token was made for one line, so requests stay there, and change only when
        Spotify has enough of it, or when others had much less to do."""
        tried: list[Source] = []
        while True:
            source = self._for_spotify(tried)
            tried.append(source)
            try:
                status, data = self._watched(source)(method, url, headers, body)
            except OSError:
                if source.is_own or self.own in tried:
                    raise
                continue
            if status == 429:
                with self._lock:
                    source.line.spotify_rests_until = self._clock() + SPOTIFY_REST_S
                if self._for_spotify(tried) not in tried:
                    continue
            return status, data

    def _for_spotify(self, tried: Sequence[Source]) -> Source:
        with self._lock:
            now = self._clock()
            left = [
                source
                for source in self._ready()
                if source not in tried and now >= source.line.spotify_rests_until
            ]

            def rank(source: Source) -> float:
                lead = 0.0 if source is (self._spotify or self.own) else OWN_LEAD
                return source.line.spotify.value() + lead

            source = min(left, key=rank, default=self.own)
            self._spotify = source
            source.line.spotify.add()
            return source

    # --- how it is ------------------------------------------------------------------------------------------

    def _forget_old(self, source: Source) -> None:
        while source.loaded and source.loaded[0] < self._clock() - DAY_S:
            source.loaded.popleft()

    def info(self, node_id: int | None) -> LoadInfo:
        """None: about the server itself."""
        with self._lock:
            source = self.own if node_id is None else self._nodes.get(node_id)
            state, until = self._state(source, node_id)
            if source is None:
                return LoadInfo(state, until, 0, 0)
            self._forget_old(source)
            return LoadInfo(state, until, len(source.loaded), source.songs)

    def _state(self, source: Source | None, node_id: int | None) -> tuple[LoadState, datetime | None]:
        if node_id is not None:
            report = self._hub.report_of(node_id)
            if node_id in self._off:
                return "off", None
            if source is None or report is None or report.ytdlp is None:
                return "refused", None
            if self._clock() < source.fails_until:
                return "failing", None
            if self._clock() < source.rests_until:
                return "resting", None
        if source is not None and (until := source.line.brake.until()) is not None:
            return "blocked", until
        return "ready", None


class SharedDownloader:
    """The `Downloader` of the server. It gives everything to one of the sources, and to the next one when
    that fails."""

    def __init__(self, sources: Sources, songs: YtDlpDownloader, clock: Callable[[], float]) -> None:
        self._sources = sources
        self._songs = songs
        self._clock = clock

    # --- songs ----------------------------------------------------------------------------------------------

    def download(
        self, video_id: str, work_dir: Path, progress: ProgressCallback, *, urgent: bool = False
    ) -> DownloadResult:
        return self._load(
            lambda downloader, watched: downloader.download(video_id, work_dir, watched, urgent=urgent),
            work_dir,
            progress,
            youtube=True,
            urgent=urgent,
        )

    def download_url(
        self, url: str, work_dir: Path, progress: ProgressCallback, *, urgent: bool = False
    ) -> DownloadResult:
        return self._load(
            lambda downloader, watched: downloader.download_url(url, work_dir, watched, urgent=urgent),
            work_dir,
            progress,
            youtube=False,
            urgent=urgent,
        )

    def _load(
        self,
        load: Callable[[Downloader, ProgressCallback], DownloadResult],
        work_dir: Path,
        progress: ProgressCallback,
        *,
        youtube: bool,
        urgent: bool,
    ) -> DownloadResult:
        tried: list[Source] = []
        problems: dict[Source, DownloadError] = {}
        while True:
            with self._sources.loading(tried, youtube=youtube, urgent=urgent) as source:
                if source is None:
                    if youtube and self._sources.own not in tried and self._sources.own_block() is None:
                        continue  # The block has just ended.
                    raise self._verdict(problems, youtube=youtube)
                if tried:
                    # What the last one left behind.
                    shutil.rmtree(work_dir, ignore_errors=True)
                    work_dir.mkdir(parents=True, exist_ok=True)
                tried.append(source)
                began: list[float] = []

                def watched(value: float, began: list[float] = began) -> None:
                    # The first one comes after the pause that keeps the pace.
                    began.append(self._clock())
                    try:
                        progress(value)
                    except Exception as exc:
                        raise _Interrupted(exc) from exc

                try:
                    result = load(source.downloader, watched)
                except _Interrupted as exc:
                    raise exc.reason from None
                except DownloadError as exc:
                    problems[source] = exc
                    if exc.code in BLOCK_CODES:
                        if youtube:
                            self._sources.blocked(source, exc.code)
                        continue
                    if isinstance(exc, NodeFailed):
                        self._sources.trouble(source, exc)
                    if source.is_own:
                        raise
                    continue
            if youtube:
                self._sources.unblocked(source)
            self._sources.worked(source, self._clock() - began[0] if began else None)
            for other, problem in problems.items():
                if source.is_own and _is_fault_of_node(problem):
                    self._sources.failed(other)
            return result

    def _verdict(self, problems: dict[Source, DownloadError], *, youtube: bool) -> DownloadError:
        """Nobody is left who could try it, and YouTube blocks the server. What a node says may be its own
        fault, so the song waits for the server unless the error is a certain one."""
        own = self._sources.own
        refused = problems.pop(own, None)
        if not youtube:
            return refused or DownloadError("network_error", "Nobody can load the song")
        node_code = None
        for source, problem in problems.items():
            if problem.code in BLOCK_CODES or isinstance(problem, NodeFailed):
                continue
            if problem.code in CERTAIN_CODES:
                return problem
            node_code = node_code or problem.code
            if problem.code in TRANSIENT_CODES:
                self._sources.failed(source)
        block = refused.code if refused is not None else self._sources.own_block()
        in_vain = any(problem.code not in BLOCK_CODES for problem in problems.values())
        return ServerBlocked(
            block or "youtube_rate_limited",
            NEEDS_SERVER if in_vain else BLOCKED,
            # Without a block any more: at once.
            until=own.line.brake.until() or utcnow(),
            asked=refused is not None,
            node_code=node_code,
        )

    # --- questions ------------------------------------------------------------------------------------------

    def video_info(self, video_id: str) -> VideoInfo:
        return self._ask(lambda downloader: downloader.video_info(video_id))

    def fetch_video_info(self, url: str) -> VideoInfo:
        return self._ask(lambda downloader: downloader.fetch_video_info(url))

    def playlist_info(self, playlist_id: str, limit: int = 500) -> PlaylistInfo:
        return self._ask(lambda downloader: downloader.playlist_info(playlist_id, limit))

    def search_videos(self, query: str, limit: int = 20) -> list[VideoInfo]:
        return self._ask(lambda downloader: downloader.search_videos(query, limit))

    def search_soundcloud(self, query: str, limit: int = 20) -> list[VideoInfo]:
        return self._ask(lambda downloader: downloader.search_soundcloud(query, limit))

    def search(self, query: str, limit: int = 8) -> list[VideoInfo]:
        """`ytmusic.py` spreads these by itself. With more lines there may be more of them."""
        return self._songs.search(query, limit, cost=1 / self._sources.lines())

    def resolve_short_link(self, url: str) -> str:
        return self._songs.resolve_short_link(url)

    def _ask[T](self, question: Callable[[Downloader], T]) -> T:
        tried: list[Source] = []
        problems: dict[Source, DownloadError] = {}
        while True:
            with self._sources.looking(tried) as source:
                if source is None:
                    raise problems.get(self._sources.own) or next(iter(problems.values()))
                tried.append(source)
                try:
                    return question(source.downloader)
                except DownloadError as exc:
                    problems[source] = exc
                    if isinstance(exc, NodeFailed):
                        self._sources.trouble(source, exc)
                    if source.is_own and exc.code not in BLOCK_CODES:
                        raise


def _is_fault_of_node(problem: DownloadError) -> bool:
    """The server got the song, so its yt-dlp or its line is worse. Large songs are never for a node."""
    return problem.code not in BLOCK_CODES | {"too_large"} and not isinstance(problem, NodeFailed)
