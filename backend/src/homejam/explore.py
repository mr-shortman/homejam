"""What a user can discover: every day songs that are not in the library, and artists like those they hear.

YouTube Music and Spotify are asked for songs that go with some the user heard or liked lately, never with
what others hear. Nothing is loaded: a song comes when somebody taps on it (`api/instant.py`). The page of a
day is stored, because making it takes some seconds, and so that it stays the same all day."""

import logging
import threading
import time
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from itertools import zip_longest
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from homejam.catalog import normalize_name
from homejam.db import begin_write
from homejam.events import EventBus, changed
from homejam.models import Artist, ExplorePage, RadioFeedback, User, utcnow
from homejam.radio import RECENT, SEED_WEIGHT, RadioHub, SpotifyRadio, track_entry
from homejam.radio_rules import RadioEntry, fuse
from homejam.radio_rules import select as select_songs
from homejam.spotify_suggestions import SpotifySuggestions
from homejam.suggestions import seeds
from homejam.visibility import artist_track_counts
from homejam.ytmusic import YtmArtistRef, YtmRadioSong, YtmTrack, YtMusicClient, YtMusicError

logger = logging.getLogger(__name__)

# So many songs of the user are asked about. With fewer the page is all of one kind.
SEEDS = 6
# Spotify takes longer: each of its songs has to be searched for on YouTube Music.
SPOTIFY_SEEDS = 3
SONGS = 30
# Artists whose similar ones are looked for, and how many of those are shown with their best songs.
KNOWN_ARTISTS = 4
ARTISTS = 8
SONGS_PER_ARTIST = 5
# Requests at the same time.
PARALLEL = 4
# What was shown on the last pages stays away: about two weeks.
MAX_SHOWN = 600
# After trouble the page is only made again when somebody opens it so long afterwards.
RETRY_S = 120.0
# For whom did not look for so long nothing is prepared.
PREPARE_FOR = timedelta(days=14)


@dataclass(frozen=True)
class NewArtist:
    artist: YtmArtistRef
    # The artist of the user it is similar to.
    similar_to: str
    songs: tuple[YtmTrack, ...]


@dataclass(frozen=True)
class Discovery:
    songs: tuple[YtmTrack, ...]
    artists: tuple[NewArtist, ...]


@dataclass(frozen=True)
class DiscoveryView:
    # Of today; None as long as it is being made or cannot be made.
    discovery: Discovery | None
    loading: bool
    # The code of a `YtMusicError`.
    problem: str | None


@dataclass(frozen=True)
class _Taste:
    """What the page is made from."""

    # With the id it tells the account from a later one: SQLite gives the id of a deleted user again.
    created_at: datetime
    seeds: list[RadioEntry]
    # Normalized names of all artists in the library.
    artists: set[str]
    # Videos and channels that were there already, the latest last, and videos the user heard or skipped in a
    # radio.
    shown: list[str]
    recent: set[str]


class ExploreHub:
    """`make` blocks and belongs into a thread. The function that returns a client is called every time, so
    that tests can replace the client."""

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        bus: EventBus,
        radio: RadioHub,
        *,
        music: Callable[[], YtMusicClient],
        spotify: SpotifySuggestions,
    ) -> None:
        self._session_factory = session_factory
        self._bus = bus
        self._radio = radio
        self._music = music
        self._spotify = spotify
        self.clock: Callable[[], float] = time.monotonic
        self.now: Callable[[], datetime] = utcnow
        self._lock = threading.Lock()
        self._making: set[int] = set()
        # Per user the code of the trouble and until when it counts.
        self._problems: dict[int, tuple[str, float]] = {}

    def view(self, db: Session, user: User) -> DiscoveryView:
        """The page of today. With `loading` the caller has to run `make` in the background; it is safe to do
        that more than once."""
        now = self.now()
        row = db.get(ExplorePage, user.id)
        if row is not None and row.made_at.date() == now.date():
            if row.opened_at.date() != now.date():
                row.opened_at = now
                db.commit()
            return DiscoveryView(_read(row.data), loading=False, problem=None)
        with self._lock:
            code, until = self._problems.get(user.id, ("", 0.0))
        if self.clock() < until:
            return DiscoveryView(None, loading=False, problem=code)
        if not seeds(db, user, now, 1):
            return DiscoveryView(Discovery((), ()), loading=False, problem=None)
        return DiscoveryView(None, loading=True, problem=None)

    def pictures(self, db: Session, user: User, count: int) -> list[str]:
        """Covers of the last page, for the card that leads to it."""
        row = db.get(ExplorePage, user.id)
        songs = _read(row.data).songs if row is not None else ()
        urls = dict.fromkeys(song.thumbnail_url for song in songs if song.thumbnail_url is not None)
        return list(urls)[:count]

    def prepare(self) -> None:
        """The pages of today for those who look at them, so that nobody has to wait."""
        now = self.now()
        with self._session_factory() as db:
            user_ids = db.scalars(
                select(ExplorePage.user_id).where(ExplorePage.opened_at > now - PREPARE_FOR)
            ).all()
        for user_id in user_ids:
            self.make(user_id, opened=False)

    def make(self, user_id: int, *, opened: bool = True) -> None:
        """Make the page of today, unless it is there or another thread is about to."""
        with self._lock:
            if user_id in self._making:
                return
            self._making.add(user_id)
        problem: str | None = None
        try:
            with self._session_factory() as db:
                user, row = db.get(User, user_id), db.get(ExplorePage, user_id)
                if user is None or (row is not None and row.made_at.date() == self.now().date()):
                    return
                taste = self._taste(db, user, row)
            if not taste.seeds:
                return
            found = self._discover(user_id, taste)
            self._save(user_id, found, taste, opened=opened)
        except YtMusicError as exc:
            logger.warning("Nothing to explore for user %s: %s", user_id, exc.detail)
            problem = exc.code
        except Exception:
            logger.exception("The explore page of user %s failed", user_id)
            problem = "ytmusic_unavailable"
        finally:
            with self._lock:
                self._making.discard(user_id)
                if problem is None:
                    self._problems.pop(user_id, None)
                else:
                    self._problems[user_id] = problem, self.clock() + RETRY_S
        # The apps know it as the topic of all songs that are not in the library.
        self._bus.publish(changed("radio", user_id))

    def _taste(self, db: Session, user: User, row: ExplorePage | None) -> _Taste:
        now = self.now()
        recent = select(RadioFeedback.youtube_id).where(
            RadioFeedback.user_id == user.id, RadioFeedback.updated_at >= now - RECENT
        )
        return _Taste(
            created_at=user.created_at,
            # Of a cut song YouTube knows the whole one.
            seeds=[
                track_entry(track).model_copy(update={"youtube_id": track.source_id or track.youtube_id})
                for track in seeds(db, user, now, SEEDS)
            ],
            artists=_artists(db, user.id),
            shown=list(row.shown) if row is not None else [],
            recent=set(db.scalars(recent)),
        )

    def _save(self, user_id: int, found: Discovery, taste: _Taste, *, opened: bool) -> None:
        new = [song.youtube_id for song in found.songs if song.youtube_id is not None]
        new += [entry.artist.channel_id for entry in found.artists]
        now = self.now()
        with self._session_factory() as db:
            begin_write(db)
            user = db.get(User, user_id)
            if user is None or user.created_at != taste.created_at:
                return
            row = db.get(ExplorePage, user_id)
            if row is None:
                row = ExplorePage(user_id=user_id, opened_at=now)
                db.add(row)
            elif opened:
                row.opened_at = now
            row.made_at, row.data = now, asdict(found)
            now_new = set(new)
            row.shown = [*(key for key in taste.shown if key not in now_new), *new][-MAX_SHOWN:]
            db.commit()

    # --- asking -------------------------------------------------------------------------------------------

    def _discover(self, user_id: int, taste: _Taste) -> Discovery:
        music = self._music()
        with ThreadPoolExecutor(max_workers=PARALLEL) as pool:
            pages = _answers(pool, lambda seed: music.radio(seed.youtube_id).songs, taste.seeds)
            radios = list(pool.map(self._ask_spotify, taste.seeds[:SPOTIFY_SEEDS]))
        songs: dict[str, YtmRadioSong] = {}
        ranks: dict[str, dict[str, int]] = {}
        known_channels: dict[str, str] = {}
        for seed, page in zip(taste.seeds, pages, strict=True):
            ranks[seed.youtube_id] = {}
            for rank, song in enumerate(page or ()):
                video_id = song.track.youtube_id or ""
                if video_id == seed.youtube_id:
                    # The first entry is the song itself, and it tells where its artist is.
                    channel_id = next(iter(song.track.artist_ids), None)
                    if channel_id is not None:
                        known_channels[channel_id] = seed.artists[0]
                elif not song.is_video:
                    songs.setdefault(video_id, song)
                    ranks[seed.youtube_id].setdefault(video_id, rank)
        weights = dict.fromkeys(ranks, SEED_WEIGHT)
        spotify = [radio for radio in radios if radio is not None]
        weights |= {radio.source: radio.weight for radio in spotify}
        self._radio.add_spotify(taste.seeds[0], songs, ranks, weights, spotify, ())
        lists = []
        for number, seed in enumerate(taste.seeds):
            own = {seed.youtube_id: ranks[seed.youtube_id]}
            radio = radios[number] if number < len(radios) else None
            if radio is not None:
                own[radio.source] = ranks[radio.source]
            lists.append([video_id for video_id in fuse(own, weights) if video_id in songs])
        order = [songs[video_id] for video_id in _in_turn(lists)]
        with self._session_factory() as db:
            entries = [entry for entry in self._radio.look_up(db, user_id, order) if not entry.known]
        if not order:
            raise YtMusicError("ytmusic_unavailable", "YouTube Music suggested nothing")
        shown = {key: place for place, key in enumerate(taste.shown)}
        fresh = [entry for entry in entries if entry.youtube_id not in shown]
        chosen = select_songs(taste.seeds[0], fresh, taste.seeds, taste.recent, size=SONGS, mostly_new=False)
        if len(chosen) < SONGS:
            # Whoever hears only a few songs has seen everything that goes with them after some days.
            again = sorted((e for e in entries if e.youtube_id in shown), key=lambda e: shown[e.youtube_id])
            used = [*taste.seeds, *chosen]
            size = SONGS - len(chosen)
            chosen += select_songs(taste.seeds[0], again, used, taste.recent, size=size, mostly_new=False)
        return Discovery(
            songs=tuple(songs[entry.youtube_id].track for entry in chosen),
            artists=self._new_artists(music, known_channels, taste),
        )

    def _ask_spotify(self, seed: RadioEntry) -> SpotifyRadio | None:
        spotify_id = self._spotify.find(seed)
        songs = self._spotify.radio(spotify_id) if spotify_id is not None else []
        return SpotifyRadio(f"spotify:{spotify_id}", SEED_WEIGHT, songs) if songs else None

    def _new_artists(
        self, music: YtMusicClient, known_channels: dict[str, str], taste: _Taste
    ) -> tuple[NewArtist, ...]:
        """Artists like those of the user, with their best-known songs. Those that several name come first,
        and those that were there already last."""
        channels = list(known_channels)[:KNOWN_ARTISTS]
        shown = {key: place for place, key in enumerate(taste.shown)}
        with ThreadPoolExecutor(max_workers=PARALLEL) as pool:
            answers = _answers(pool, lambda channel: music.similar_artists(channel).artists, channels)
            refs: dict[str, YtmArtistRef] = {}
            similar_to: dict[str, str] = {}
            ranks: dict[str, dict[str, int]] = {}
            for channel, artists in zip(channels, answers, strict=True):
                ranks[channel] = {}
                for rank, ref in enumerate(artists or ()):
                    if normalize_name(ref.name) in taste.artists:
                        continue
                    refs.setdefault(ref.channel_id, ref)
                    similar_to.setdefault(ref.channel_id, known_channels[channel])
                    ranks[channel].setdefault(ref.channel_id, rank)
            order = fuse(ranks, dict.fromkeys(ranks, 1.0))
            order = sorted(order, key=lambda channel_id: shown.get(channel_id, -1))[:ARTISTS]
            best = _answers(pool, music.artist_songs, order)
        return tuple(
            NewArtist(refs[channel_id], similar_to[channel_id], tuple(songs[:SONGS_PER_ARTIST]))
            for channel_id, songs in zip(order, best, strict=True)
            if songs
        )


def _answers[S, T](pool: ThreadPoolExecutor, ask: Callable[[S], T], questions: Sequence[S]) -> list[T | None]:
    """None for what YouTube Music does not answer. A block, or no answer at all, is an error."""
    trouble: list[YtMusicError] = []

    def answer(question: S) -> T | None:
        try:
            return ask(question)
        except YtMusicError as exc:
            if exc.code != "ytmusic_not_found":
                trouble.append(exc)
            return None

    answers = list(pool.map(answer, questions))
    blocked = next((exc for exc in trouble if exc.code == "ytmusic_rate_limited"), None)
    if blocked is not None or (trouble and len(trouble) == len(questions)):
        raise blocked or trouble[0]
    return answers


def _in_turn(lists: Sequence[Sequence[str]]) -> list[str]:
    """The first of every list, then the second of every list, …, each once. As one list by rank, what most of
    them name would come first: the greatest hits, which everybody knows."""
    return list(dict.fromkeys(item for row in zip_longest(*lists) for item in row if item is not None))


def _artists(db: Session, user_id: int) -> set[str]:
    """Normalized names of all artists the user has songs of, guests included."""
    counts = artist_track_counts(user_id)
    names = select(Artist.name_normalized).join(counts, counts.c.artist_id == Artist.id)
    return set(db.scalars(names))


def _track(data: dict[str, Any]) -> YtmTrack:
    return YtmTrack(**{**data, "artists": tuple(data["artists"]), "artist_ids": tuple(data["artist_ids"])})


def _read(data: dict[str, Any]) -> Discovery:
    return Discovery(
        songs=tuple(map(_track, data["songs"])),
        artists=tuple(
            NewArtist(
                YtmArtistRef(**entry["artist"]), entry["similar_to"], tuple(map(_track, entry["songs"]))
            )
            for entry in data["artists"]
        ),
    )
