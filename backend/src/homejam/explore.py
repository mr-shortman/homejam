"""What a user can discover: every day songs that are not in the library, artists like those they hear, mixes
for the day and a list for the week.

YouTube Music and Spotify are asked for songs that go with some the user likes (`taste.py`), never with what
others hear. Nothing is loaded: a song comes when somebody taps on it (`api/instant.py`). The page of a day is
stored, because making it takes some seconds, and so that it stays the same all day. The lists are made after
it (`explore_lists.py`), so nobody waits for them to see the rest."""

import logging
import math
import threading
import time
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from itertools import zip_longest
from typing import Any

from sqlalchemy import and_, delete, or_, select
from sqlalchemy.orm import Session, sessionmaker

from homejam import explore_lists as lists
from homejam import heard
from homejam.catalog import normalize_name
from homejam.db import begin_write
from homejam.events import EventBus, changed
from homejam.matching import normalize_text
from homejam.models import Artist, ExploreList, ExplorePage, RadioFeedback, User, utcnow
from homejam.radio import RECENT, SEED_WEIGHT, RadioHub, SpotifyRadio
from homejam.radio_rules import RadioEntry, artist_key, fuse
from homejam.radio_rules import select as select_songs
from homejam.spotify_suggestions import SpotifySuggestions
from homejam.taste import Seed, Taste, has_taste, taste_of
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
# What was shown on the last pages and lists stays away: about two weeks.
MAX_SHOWN = 1500
# Before the videos that were only in a list.
IN_LIST = "list:"
# Of so many candidates more some are searched for, because not every song is found.
SPARE_SEEDS = 2
# Who heard an artist that much elsewhere knows them: like a song two or three times this month.
KNOWN_ARTIST = 1.5
# After trouble the page is only made again when somebody opens it so long afterwards.
RETRY_S = 120.0
# The page is there without its lists, so there is no hurry.
LISTS_RETRY_S = 900.0
WEEK = timedelta(days=7)
# What a song of the library counts that the user has not heard yet; one that was heard this month counts 1.
NEVER_HEARD = 0.3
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
    # The mixes of today and the list of this week are being made.
    lists_loading: bool = False


@dataclass(frozen=True)
class _State:
    """What the page and the lists are made from."""

    # With the id it tells the account from a later one with the same name.
    created_at: datetime
    # Of the page that was there. Another one means that the taste changed meanwhile (`renew`).
    made_at: datetime | None
    taste: Taste
    # Normalized names of all artists in the library.
    artists: set[str]
    # Videos and channels that were there already, the latest last, and videos the user heard or skipped in a
    # radio.
    shown: list[str]
    recent: set[str]

    def is_known_artist(self, name: str) -> bool:
        return normalize_name(name) in self.artists or self.taste.artists.get(name, 0) >= KNOWN_ARTIST

    def is_new(self, entry: RadioEntry) -> bool:
        """Neither in the library nor heard in another app."""
        return not entry.known and heard.song_key(entry.artists[0], entry.title) not in self.taste.elsewhere

    def fresh_first(self, entries: Sequence[RadioEntry]) -> tuple[list[RadioEntry], list[RadioEntry]]:
        """What was nowhere lately, and the rest: first what was only in a list, then what stood on the page,
        each the longest ago first. Whoever hears only a few songs has seen everything that goes with them
        after some days."""
        places = {key: place for place, key in enumerate(self.shown)}

        def seen(entry: RadioEntry) -> tuple[int, int] | None:
            on_page, in_list = places.get(entry.youtube_id), places.get(IN_LIST + entry.youtube_id)
            if on_page is not None:
                return 1, on_page
            return (0, in_list) if in_list is not None else None

        ages = [(entry, seen(entry)) for entry in entries]
        again = [(age, place) for place, (_, age) in enumerate(ages) if age is not None]
        return [entry for entry, age in ages if age is None], [entries[place] for _, place in sorted(again)]


@dataclass(frozen=True)
class _Suggested:
    """What YouTube Music and Spotify play after some songs."""

    songs: dict[str, YtmRadioSong]
    # The rank of each video per source.
    ranks: dict[str, dict[str, int]]
    weights: dict[str, float]


@dataclass
class _Asked:
    """The answers for one user while the page and the lists are made, so that nothing is asked twice."""

    seeds: list[RadioEntry]
    pages: dict[str, tuple[YtmRadioSong, ...]]


@dataclass(frozen=True)
class _MadeList:
    kind: str
    day: date
    number: int
    artists: list[str]
    songs: list[dict[str, Any]]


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
        # The same for the lists, where nobody has to know why.
        self._lists_after: dict[int, float] = {}

    def view(self, db: Session, user: User) -> DiscoveryView:
        """The page of today. With `loading` the caller has to run `make` in the background; it is safe to do
        that more than once."""
        now = self.now()
        row = db.get(ExplorePage, user.id)
        if row is not None and row.made_at.date() == now.date():
            if row.opened_at.date() != now.date():
                row.opened_at = now
                db.commit()
            return DiscoveryView(
                _read(row.data), loading=False, problem=None, lists_loading=self._wants_lists(user.id, row)
            )
        with self._lock:
            code, until = self._problems.get(user.id, ("", 0.0))
        if self.clock() < until:
            return DiscoveryView(None, loading=False, problem=code)
        if not has_taste(db, user.id):
            return DiscoveryView(Discovery((), ()), loading=False, problem=None)
        return DiscoveryView(None, loading=True, problem=None)

    def _wants_lists(self, user_id: int, row: ExplorePage) -> bool:
        if row.lists_made_at is not None and row.lists_made_at.date() == self.now().date():
            return False
        with self._lock:
            return self.clock() >= self._lists_after.get(user_id, -math.inf)

    def lists(self, db: Session, user: User) -> list[ExploreList]:
        """The mixes of today, then the lists of this week and of the last one."""
        today = self.now().date()
        rows = db.scalars(
            select(ExploreList)
            .where(
                ExploreList.user_id == user.id,
                or_(
                    and_(ExploreList.kind == "day", ExploreList.day == today),
                    and_(ExploreList.kind == "week", ExploreList.day >= _monday(today) - WEEK),
                ),
            )
            .order_by(ExploreList.kind, ExploreList.day.desc(), ExploreList.number)
        )
        return list(rows)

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
        """Make the page of today and then the lists, unless they are there or another thread is about to."""
        with self._lock:
            if user_id in self._making:
                return
            self._making.add(user_id)
        try:
            asked = self._make_page(user_id, opened)
            self._make_lists(user_id, asked)
        finally:
            with self._lock:
                self._making.discard(user_id)

    def _make_page(self, user_id: int, opened: bool) -> _Asked | None:
        problem: str | None = None
        asked: _Asked | None = None
        try:
            with self._session_factory() as db:
                user, row = db.get(User, user_id), db.get(ExplorePage, user_id)
                if user is None or (row is not None and row.made_at.date() == self.now().date()):
                    return None
                state = self._state(db, user, row)
            candidates = state.taste.seeds(SPARE_SEEDS * SEEDS)
            if not candidates:
                return None
            asked = _Asked(self._resolve(user_id, candidates, SEEDS), {})
            if not asked.seeds:
                raise YtMusicError("ytmusic_not_found", "None of the songs of the user was found")
            found = self._discover(user_id, state, asked)
            self._save(user_id, found, state, opened=opened)
        except YtMusicError as exc:
            logger.warning("Nothing to explore for user %s: %s", user_id, exc.detail)
            problem = exc.code
        except Exception:
            logger.exception("The explore page of user %s failed", user_id)
            problem = "ytmusic_unavailable"
        finally:
            with self._lock:
                if problem is None:
                    self._problems.pop(user_id, None)
                else:
                    self._problems[user_id] = problem, self.clock() + RETRY_S
        # The apps know it as the topic of all songs that are not in the library.
        self._bus.publish(changed("radio", user_id))
        return asked

    def _make_lists(self, user_id: int, asked: _Asked | None) -> None:
        """Trouble only means that there are none: the page itself is there."""
        try:
            with self._session_factory() as db:
                user, row = db.get(User, user_id), db.get(ExplorePage, user_id)
                if user is None or row is None or row.made_at.date() != self.now().date():
                    return
                if not self._wants_lists(user_id, row):
                    return
                state = self._state(db, user, row)
                has_week = any(
                    item.kind == "week" and item.day == _monday(self.now().date())
                    for item in self.lists(db, user)
                )
            candidates = state.taste.seeds(SPARE_SEEDS * lists.SEEDS)
            asked = _Asked(
                self._resolve(user_id, candidates, lists.SEEDS), asked.pages if asked is not None else {}
            )
            made = self._find_lists(user_id, state, asked, has_week)
            self._save_lists(user_id, made, state)
        except Exception as exc:
            if isinstance(exc, YtMusicError):
                logger.warning("No lists for user %s: %s", user_id, exc.detail)
            else:
                logger.exception("The lists of user %s failed", user_id)
            with self._lock:
                self._lists_after[user_id] = self.clock() + LISTS_RETRY_S
        self._bus.publish(changed("radio", user_id))

    def _state(self, db: Session, user: User, row: ExplorePage | None) -> _State:
        now = self.now()
        recent = select(RadioFeedback.youtube_id).where(
            RadioFeedback.user_id == user.id, RadioFeedback.updated_at >= now - RECENT
        )
        return _State(
            created_at=user.created_at,
            made_at=row.made_at if row is not None else None,
            taste=taste_of(db, user.id, now),
            artists=_artists(db, user.id),
            shown=list(row.shown) if row is not None else [],
            recent=set(db.scalars(recent)),
        )

    def _resolve(self, user_id: int, seeds: Sequence[Seed], limit: int) -> list[RadioEntry]:
        """The first of the seeds that YouTube Music has, with their videos. Own files and what was heard in
        other apps have to be searched for."""
        found: list[RadioEntry] = []
        videos: dict[str, str] = {}
        place = 0
        while len(found) < limit and place < len(seeds):
            batch = seeds[place : place + limit - len(found)]
            place += len(batch)
            tracks = self._spotify.videos([seed.entry for seed in batch if seed.unknown])
            for seed in batch:
                track = tracks.get(seed.entry.youtube_id)
                if not seed.unknown:
                    found.append(seed.entry)
                elif track is not None and track.youtube_id is not None:
                    values = {"youtube_id": track.youtube_id, "duration_s": track.duration_s}
                    found.append(seed.entry.model_copy(update=values))
                    if seed.heard_key is not None:
                        videos[seed.heard_key] = track.youtube_id
        if videos:
            with self._session_factory() as db:
                begin_write(db)
                heard.set_videos(db, user_id, videos)
                db.commit()
        return found

    def _save(self, user_id: int, found: Discovery, state: _State, *, opened: bool) -> None:
        new = [song.youtube_id for song in found.songs if song.youtube_id is not None]
        new += [entry.artist.channel_id for entry in found.artists]
        now = self.now()
        with self._session_factory() as db:
            begin_write(db)
            user = db.get(User, user_id)
            if user is None or user.created_at != state.created_at:
                return
            row = db.get(ExplorePage, user_id)
            if row is not None and row.made_at != state.made_at:
                return
            if row is None:
                row = ExplorePage(user_id=user_id, opened_at=now)
                db.add(row)
            elif opened:
                row.opened_at = now
            row.made_at, row.data = now, asdict(found)
            row.shown = _with_shown(state.shown, new)
            db.commit()

    def _save_lists(self, user_id: int, made: Sequence[_MadeList], state: _State) -> None:
        now = self.now()
        new = [IN_LIST + song["youtube_id"] for item in made for song in item.songs if song.get("youtube_id")]
        with self._session_factory() as db:
            begin_write(db)
            user, row = db.get(User, user_id), db.get(ExplorePage, user_id)
            if user is None or user.created_at != state.created_at:
                return
            if row is None or row.made_at != state.made_at:
                return
            old = or_(
                # Somebody may still look at the one of yesterday.
                and_(ExploreList.kind == "day", ExploreList.day < now.date() - timedelta(days=1)),
                and_(ExploreList.kind == "day", ExploreList.day == now.date()),
                and_(ExploreList.kind == "week", ExploreList.day < _monday(now.date()) - WEEK),
            )
            db.execute(delete(ExploreList).where(ExploreList.user_id == user_id, old))
            db.add_all(ExploreList(user_id=user_id, **vars(item)) for item in made)
            row.lists_made_at = now
            row.shown = _with_shown(row.shown, new)
            db.commit()

    # --- asking -------------------------------------------------------------------------------------------

    def _ask(self, seeds: Sequence[RadioEntry], asked: _Asked) -> None:
        music = self._music()
        missing = [seed for seed in seeds if seed.youtube_id not in asked.pages]
        if not missing:
            return
        with ThreadPoolExecutor(max_workers=PARALLEL) as pool:
            pages = _answers(pool, lambda seed: music.radio(seed.youtube_id).songs, missing)
        asked.pages |= {seed.youtube_id: page or () for seed, page in zip(missing, pages, strict=True)}

    def _suggested(
        self, seeds: Sequence[RadioEntry], asked: _Asked, radios: Sequence[SpotifyRadio | None]
    ) -> _Suggested:
        """All that goes with the seeds, without music videos. `radios` are those of the first seeds."""
        songs: dict[str, YtmRadioSong] = {}
        ranks: dict[str, dict[str, int]] = {}
        for seed in seeds:
            videos = ranks[seed.youtube_id] = {}
            for rank, song in enumerate(asked.pages[seed.youtube_id]):
                video_id = song.track.youtube_id or ""
                if video_id != seed.youtube_id and not song.is_video:
                    songs.setdefault(video_id, song)
                    videos.setdefault(video_id, rank)
        weights = dict.fromkeys(ranks, SEED_WEIGHT)
        spotify = [radio for radio in radios if radio is not None]
        weights |= {radio.source: radio.weight for radio in spotify}
        self._radio.add_spotify(seeds[0], songs, ranks, weights, spotify, ())
        return _Suggested(songs, ranks, weights)

    def _discover(self, user_id: int, state: _State, asked: _Asked) -> Discovery:
        seeds = asked.seeds
        self._ask(seeds, asked)
        with ThreadPoolExecutor(max_workers=PARALLEL) as pool:
            radios = list(pool.map(self._ask_spotify, seeds[:SPOTIFY_SEEDS]))
        known_channels: dict[str, str] = {}
        for seed in seeds:
            # The first entry is the song itself, and it tells where its artist is.
            own_song = next(
                (s.track for s in asked.pages[seed.youtube_id] if s.track.youtube_id == seed.youtube_id), None
            )
            channel_id = next(iter(own_song.artist_ids), None) if own_song is not None else None
            if channel_id is not None:
                known_channels[channel_id] = seed.artists[0]
        found = self._suggested(seeds, asked, radios)
        songs = found.songs
        orders = []
        for number, seed in enumerate(seeds):
            own = {seed.youtube_id: found.ranks[seed.youtube_id]}
            radio = radios[number] if number < len(radios) else None
            if radio is not None:
                own[radio.source] = found.ranks[radio.source]
            orders.append([video_id for video_id in fuse(own, found.weights) if video_id in songs])
        order = [songs[video_id] for video_id in _in_turn(orders)]
        with self._session_factory() as db:
            entries = [entry for entry in self._radio.look_up(db, user_id, order) if state.is_new(entry)]
        if not order:
            raise YtMusicError("ytmusic_unavailable", "YouTube Music suggested nothing")
        fresh, again = state.fresh_first(entries)
        chosen = select_songs(seeds[0], fresh, seeds, state.recent, size=SONGS, mostly_new=False)
        if len(chosen) < SONGS:
            used = [*seeds, *chosen]
            size = SONGS - len(chosen)
            chosen += select_songs(seeds[0], again, used, state.recent, size=size, mostly_new=False)
        return Discovery(
            songs=tuple(songs[entry.youtube_id].track for entry in chosen),
            artists=self._new_artists(self._music(), known_channels, state),
        )

    def _find_lists(self, user_id: int, state: _State, asked: _Asked, has_week: bool) -> list[_MadeList]:
        if not asked.seeds:
            return []
        self._ask(asked.seeds, asked)
        around = [
            lists.artists_around(
                seed, [_entry_of(song) for song in asked.pages[seed.youtube_id] if not song.is_video]
            )
            for seed in asked.seeds
        ]
        taste = state.taste
        # What the user hears most tends to be the first mix, and the others have their days, too.
        groups = taste.picker.order(
            "mixes",
            lists.groups_of(around),
            lambda places: asked.seeds[places[0]].youtube_id,
            lambda places: 0.1 + sum(taste.artists.get(artist_key(asked.seeds[p]), 0) for p in places),
        )
        tracks: dict[str, YtmTrack] = {}
        found: list[list[RadioEntry]] = []
        for places in groups:
            seeds = [asked.seeds[place] for place in places]
            suggested = self._suggested(seeds, asked, [self._ask_spotify(seeds[0])])
            songs = suggested.songs
            order = [songs[id_] for id_ in fuse(suggested.ranks, suggested.weights) if id_ in songs]
            tracks |= {video_id: song.track for video_id, song in songs.items()}
            with self._session_factory() as db:
                entries = self._radio.look_up(db, user_id, order)
            found.append([entry for entry in entries if entry.youtube_id not in state.recent])

        # The list of the week first: it lasts longer, and nothing is in two lists.
        today = self.now().date()
        used: list[RadioEntry] = []
        made: list[_MadeList] = []
        parts = [state.fresh_first([e for e in entries if state.is_new(e)]) for entries in found]
        if not has_week:
            by_id = {entry.youtube_id: entry for entries in found for entry in entries}
            turns = [_in_turn([[e.youtube_id for e in part[n]] for part in parts]) for n in (0, 1)]
            new = [by_id[video_id] for turn in turns for video_id in turn]
            week = lists.week_of(new, asked.seeds, state.is_known_artist)
            if len(week) >= lists.SMALLEST_WEEK:
                made.append(_made("week", _monday(today), 0, week, week, tracks))
                used = list(week)
        number = 0
        for places, entries, part in zip(groups, found, parts, strict=True):
            if number == lists.MIXES:
                break
            affinity = _affinity([around[place] for place in places])
            familiar = _familiar(taste, affinity, entries, f"mix {places}")
            mix = lists.mix_of(familiar, [*part[0], *part[1]], used)
            if len(mix) < lists.SMALLEST_MIX:
                continue
            number += 1
            names = [asked.seeds[place] for place in places]
            made.append(_made("day", today, number, mix, [*names, *mix], tracks))
            used += mix
        return made

    def _ask_spotify(self, seed: RadioEntry) -> SpotifyRadio | None:
        spotify_id = self._spotify.find(seed)
        songs = self._spotify.radio(spotify_id) if spotify_id is not None else []
        return SpotifyRadio(f"spotify:{spotify_id}", SEED_WEIGHT, songs) if songs else None

    def _new_artists(
        self, music: YtMusicClient, known_channels: dict[str, str], state: _State
    ) -> tuple[NewArtist, ...]:
        """Artists like those of the user, with their best-known songs. Those that several name come first,
        and those that were there already last."""
        channels = list(known_channels)[:KNOWN_ARTISTS]
        shown = {key: place for place, key in enumerate(state.shown)}
        with ThreadPoolExecutor(max_workers=PARALLEL) as pool:
            answers = _answers(pool, lambda channel: music.similar_artists(channel).artists, channels)
            refs: dict[str, YtmArtistRef] = {}
            similar_to: dict[str, str] = {}
            ranks: dict[str, dict[str, int]] = {}
            for channel, artists in zip(channels, answers, strict=True):
                ranks[channel] = {}
                for rank, ref in enumerate(artists or ()):
                    if state.is_known_artist(normalize_text(ref.name)):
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


def renew(db: Session, user_id: int) -> None:
    """The taste of the user is another one now, after a history was imported or deleted: what was made from
    the old one goes. The caller commits and publishes `radio`."""
    row = db.get(ExplorePage, user_id)
    if row is None:
        return
    now = utcnow()
    # A moment that no page has, so that one that is being made right now does not count.
    row.made_at, row.lists_made_at = now - timedelta(days=1), None
    since = _monday(now.date())
    db.execute(delete(ExploreList).where(ExploreList.user_id == user_id, ExploreList.day >= since))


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


def _in_turn(parts: Sequence[Sequence[str]]) -> list[str]:
    """The first of every list, then the second of every list, …, each once. As one list by rank, what most of
    them name would come first: the greatest hits, which everybody knows."""
    return list(dict.fromkeys(item for row in zip_longest(*parts) for item in row if item is not None))


def _monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def _with_shown(shown: Sequence[str], new: Sequence[str]) -> list[str]:
    now_new = set(new)
    return [*(key for key in shown if key not in now_new), *new][-MAX_SHOWN:]


def _affinity(around: Sequence[dict[str, float]]) -> dict[str, float]:
    """How well artists fit into a mix, 1 for the best."""
    total: dict[str, float] = {}
    for artists in around:
        for name, weight in artists.items():
            total[name] = total.get(name, 0) + weight
    best = max(total.values())
    return {name: weight / best for name, weight in total.items()}


def _familiar(
    taste: Taste, affinity: dict[str, float], suggested: Sequence[RadioEntry], kind: str
) -> list[RadioEntry]:
    """Songs the user knows that fit a mix, in the order of the day: of the library, and what they heard in
    another app that was suggested for it."""
    named = {entry.track_id for entry in suggested if entry.known}
    found: list[tuple[str | int, RadioEntry, float]] = []
    for song in taste.library:
        fit = affinity.get(song.artist_key, 0)
        if not fit:
            continue
        entry = RadioEntry(
            youtube_id=song.youtube_id, title=song.title, artists=[song.artist], known=True, track_id=song.id
        )
        # Squared, because of most artists there are many that hardly fit.
        found.append((song.id, entry, fit**2 * (NEVER_HEARD + song.weight) * (2 if song.id in named else 1)))
    for entry in suggested:
        key = heard.song_key(entry.artists[0], entry.title)
        if not entry.known and key in taste.elsewhere:
            fit = affinity.get(artist_key(entry), 0)
            found.append((key, entry, 2 * fit**2 * (NEVER_HEARD + taste.elsewhere[key]) + 1e-9))
    ordered = taste.picker.order(kind, found, lambda row: row[0], lambda row: row[2])
    return [entry for _, entry, _ in ordered]


def _made(
    kind: str,
    day: date,
    number: int,
    entries: Sequence[RadioEntry],
    names: Sequence[RadioEntry],
    tracks: dict[str, YtmTrack],
) -> _MadeList:
    songs: list[dict[str, Any]] = [
        {"track_id": entry.track_id} if entry.known else asdict(tracks[entry.youtube_id]) for entry in entries
    ]
    return _MadeList(kind, day, number, lists.names_of(names), songs)


def _entry_of(song: YtmRadioSong) -> RadioEntry:
    return RadioEntry(
        youtube_id=song.track.youtube_id or "", title=song.track.title, artists=list(song.track.artists)
    )


def _artists(db: Session, user_id: int) -> set[str]:
    """Normalized names of all artists the user has songs of, guests included."""
    counts = artist_track_counts(user_id)
    names = select(Artist.name_normalized).join(counts, counts.c.artist_id == Artist.id)
    return set(db.scalars(names))


def list_song(data: dict[str, Any]) -> YtmTrack:
    return YtmTrack(**{**data, "artists": tuple(data["artists"]), "artist_ids": tuple(data["artist_ids"])})


def _read(data: dict[str, Any]) -> Discovery:
    return Discovery(
        songs=tuple(map(list_song, data["songs"])),
        artists=tuple(
            NewArtist(
                YtmArtistRef(**entry["artist"]), entry["similar_to"], tuple(map(list_song, entry["songs"]))
            )
            for entry in data["artists"]
        ),
    )
