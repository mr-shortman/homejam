"""What Spotify suggests next to YouTube Music: the radio of a song and similar artists.

Only an extra. Spotify is asked without an account and in a way it may close any day, so trouble never raises
here: the answer is empty, the others go on with YouTube Music alone, and Spotify is left alone for a while.
The names become videos and channels of YouTube Music, which is where the music comes from."""

import logging
import threading
import time
from collections.abc import Callable, Hashable, Sequence
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from typing import Any, cast

from homejam.config import Settings
from homejam.matching import default_query, normalize_text
from homejam.radio_rules import RadioEntry, fuse, is_same_recording
from homejam.spotify import SpotifyCatalog, SpotifyError, SpotifyTrack
from homejam.ytmusic import YtmArtistRef, YtmSimilarArtists, YtmTrack, YtMusicClient, YtMusicError

logger = logging.getLogger(__name__)

CACHE_TTL_S = 6 * 3600.0
CACHE_MAX_ENTRIES = 1000
# Nothing is asked for so long after trouble with Spotify; doubled each time the next try fails, too.
PAUSE_S = 600.0
MAX_PAUSE_S = 6 * 3600.0
# Searches on YouTube Music at the same time.
PARALLEL = 4
# Similar artists that are shown, and how many of them are searched for because only Spotify named them.
MAX_ARTISTS = 16
MAX_ARTIST_SEARCHES = 8


class SpotifySuggestions:
    """The functions that return a client are called every time, so that tests can replace the clients."""

    def __init__(
        self,
        settings: Settings,
        spotify: Callable[[], SpotifyCatalog],
        music: Callable[[], YtMusicClient],
        *,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._enabled = bool(settings.spotify_search_query_hash)
        self._spotify = spotify
        self._music = music
        self.clock = clock
        self._lock = threading.Lock()
        self._cache: dict[Hashable, tuple[float, Any]] = {}
        self._paused_until = 0.0
        self._pause_s = 0.0

    def find(self, song: RadioEntry) -> str | None:
        """The id of the song on Spotify; None when nothing there is surely the same recording."""
        found = self._ask(
            ("song", song.title, *song.artists, song.duration_s),
            lambda: next(
                (
                    track.spotify_id
                    for track in self._spotify().search_tracks(default_query(song.title, song.artists))
                    if track.spotify_id is not None and is_same_recording(song, _entry(track))
                ),
                None,
            ),
        )
        return found

    def radio(self, spotify_id: str) -> list[RadioEntry]:
        """The radio of a song. Instead of a video every entry has a made-up id, see `videos`."""
        tracks = self._ask(("radio", spotify_id), lambda: self._spotify().song_radio(spotify_id))
        return [_entry(track) for track in tracks or () if track.spotify_id is not None]

    def videos(self, entries: Sequence[RadioEntry]) -> dict[str, YtmTrack]:
        """The songs on YouTube Music, by the made-up ids. Those without a sure match are left out."""

        def search(entry: RadioEntry) -> YtmTrack | None:
            for track in self._music().search_songs(default_query(entry.title, entry.artists)):
                if track.youtube_id is not None and track.artists and is_same_recording(entry, _named(track)):
                    return track
            return None

        found = self._search_all([(("video", e.youtube_id), partial(search, e)) for e in entries])
        return {e.youtube_id: track for e, track in zip(entries, found, strict=True) if track is not None}

    def artists(self, similar: YtmSimilarArtists) -> list[YtmArtistRef]:
        """Similar artists: those both name come first."""
        ours = {normalize_text(artist.name): artist for artist in similar.artists}
        names = (
            self._ask(
                ("artists", similar.name.casefold()), lambda: self._spotify().similar_artists(similar.name)
            )
            or ()
        )
        theirs = {key: name for name in names if (key := normalize_text(name))}
        if ours and not ours.keys() & theirs.keys():
            # Probably somebody else with the same name.
            theirs = {}
        ranks = {
            source: {key: rank for rank, key in enumerate(keys)}
            for source, keys in (("youtube", ours), ("spotify", theirs))
        }
        order = fuse(ranks, {"youtube": 1.0, "spotify": 1.0})[:MAX_ARTISTS]
        missing = [key for key in order if key not in ours][:MAX_ARTIST_SEARCHES]

        def search(key: str) -> YtmArtistRef | None:
            refs = self._music().search_artists(theirs[key])
            return next((ref for ref in refs if normalize_text(ref.name) == key), None)

        found = self._search_all([(("artist", key), partial(search, key)) for key in missing])
        ours |= {key: ref for key, ref in zip(missing, found, strict=True) if ref is not None}
        shown = {ref.channel_id: ref for key in order if (ref := ours.get(key)) is not None}
        return list(shown.values())

    # --- asking -------------------------------------------------------------------------------------------

    def _ask[T](self, key: Hashable, load: Callable[[], T]) -> T | None:
        """An answer of Spotify; None when there is none now."""
        if not self._enabled:
            return None
        is_known, known = self._cached(key)
        if is_known:
            return cast(T, known)
        with self._lock:
            if self.clock() < self._paused_until:
                return None
        try:
            answer = load()
        except SpotifyError as exc:
            with self._lock:
                now = self.clock()
                if now >= self._paused_until:
                    self._pause_s = min(self._pause_s * 2, MAX_PAUSE_S) if self._pause_s else PAUSE_S
                    self._paused_until = now + self._pause_s
                    logger.warning("No suggestions from Spotify for %d s: %s", self._pause_s, exc.detail)
            return None
        with self._lock:
            self._pause_s = 0.0
        self._remember(key, answer)
        return answer

    def _search_all[T](self, searches: Sequence[tuple[Hashable, Callable[[], T | None]]]) -> list[T | None]:
        """Answers of YouTube Music. What it does not answer now is asked again another time."""

        def run(search: tuple[Hashable, Callable[[], T | None]]) -> T | None:
            key, load = search
            is_known, known = self._cached(key)
            if is_known:
                return cast(T | None, known)
            try:
                answer = load()
            except YtMusicError as exc:
                logger.info("YouTube Music did not find a suggestion of Spotify: %s", exc.detail)
                return None
            self._remember(key, answer)
            return answer

        if not searches:
            return []
        with ThreadPoolExecutor(max_workers=PARALLEL) as pool:
            return list(pool.map(run, searches))

    def _cached(self, key: Hashable) -> tuple[bool, Any]:
        with self._lock:
            at, value = self._cache.get(key, (float("-inf"), None))
            return self.clock() - at < CACHE_TTL_S, value

    def _remember(self, key: Hashable, value: Any) -> None:
        with self._lock:
            self._cache.pop(key, None)
            while len(self._cache) >= CACHE_MAX_ENTRIES:
                del self._cache[next(iter(self._cache))]
            self._cache[key] = (self.clock(), value)


def _entry(track: SpotifyTrack) -> RadioEntry:
    # `Maniac - From "Flashdance"` is `Maniac (From "Flashdance")` everywhere else.
    title, *versions = track.title.split(" - ")
    return RadioEntry(
        youtube_id=f"spotify:{track.spotify_id}",
        title=" ".join([title, *(f"({version})" for version in versions)]),
        artists=list(track.artists),
        album=track.album,
        duration_s=round(track.duration_ms / 1000) if track.duration_ms is not None else None,
    )


def _named(track: YtmTrack) -> RadioEntry:
    return RadioEntry(
        youtube_id=track.youtube_id or "",
        title=track.title,
        artists=list(track.artists),
        duration_s=track.duration_s,
    )
