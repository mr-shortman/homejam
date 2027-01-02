"""The lists of the explore page: mixes for today, and what is new this week. Pure rules, without network and
database; `ExploreHub` asks for the songs and stores the lists.

The mixes follow from what YouTube Music plays after songs of the user: songs whose radios name the same
artists belong together. So nobody has to know genres, and it works without an analyzer."""

import math
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence

from homejam.radio_rules import RANK_BASE, RadioEntry, artist_key, is_same_song

# Songs that are asked about, and the mixes they become.
SEEDS = 16
MIXES = 4
# Groups that are less alike have nothing to do with each other: measured with 20 artists of five genres,
# those of one genre were at 0.09 and more, and different genres at 0.05 and less.
FOREIGN = 0.05
# Groups that are less alike stay apart when there are not too many of them.
ALIKE = 0.3
# No more of all seeds in one group, otherwise one mix has everything.
LARGEST = 0.45

SONGS_IN_MIX = 45
# So many of them are not in the library, and more when it has little that fits.
NEW_IN_MIX = 15
MAX_NEW_IN_MIX = 30
# With fewer songs it is no list.
SMALLEST_MIX = 12
SONGS_IN_WEEK = 30
SMALLEST_WEEK = 10
PER_ARTIST = 3
ARTIST_NAMES = 4


def artists_around(seed: RadioEntry, radio: Sequence[RadioEntry]) -> dict[str, float]:
    """How much the artists have to do with a song, by their normalized names. The first is its own."""
    found: defaultdict[str, float] = defaultdict(float)
    for rank, entry in enumerate(radio):
        found[artist_key(entry)] += 1 / (RANK_BASE + rank)
    found[artist_key(seed)] = max(found.values(), default=1.0)
    return dict(found)


def _likeness(a: Mapping[str, float], b: Mapping[str, float]) -> float:
    small, large = sorted((a, b), key=len)
    product = sum(weight * large[name] for name, weight in small.items() if name in large)
    lengths = math.hypot(*a.values()) * math.hypot(*b.values())
    return product / lengths if lengths else 0.0


def groups_of(around: Sequence[Mapping[str, float]]) -> list[list[int]]:
    """Puts seeds that have the same artists around them together: lists of their places. The two groups that
    are most alike become one, as long as there are too many or they are nearly the same. There can be more
    than `MIXES` in the end: a mix of two genres would be none."""
    if not around:
        return []
    # Artists that come after everything say nothing about a song.
    counts = Counter(name for artists in around for name in artists)
    total = len(around)
    # With the root the many artists of a radio count, and not only the first one.
    weighted = [
        {name: math.sqrt(weight) * math.log(1 + total / counts[name]) for name, weight in artists.items()}
        for artists in around
    ]
    alike = {(a, b): _likeness(weighted[a], weighted[b]) for a in range(total) for b in range(a + 1, total)}
    groups = [[place] for place in range(total)]
    largest = max(2, math.ceil(total * LARGEST))

    def between(a: list[int], b: list[int]) -> float:
        return sum(alike[min(x, y), max(x, y)] for x in a for y in b) / (len(a) * len(b))

    while True:
        pairs = [
            (between(groups[a], groups[b]), a, b)
            for a in range(len(groups))
            for b in range(a + 1, len(groups))
            if len(groups[a]) + len(groups[b]) <= largest
        ]
        likeness, a, b = max(pairs, default=(0.0, 0, 0))
        if likeness < (FOREIGN if len(groups) > MIXES else ALIKE):
            return groups
        groups[a] = sorted(groups[a] + groups[b])
        del groups[b]


def pick(
    candidates: Iterable[RadioEntry],
    used: Sequence[RadioEntry],
    size: int,
    per_artist: int = PER_ARTIST,
    chosen: Sequence[RadioEntry] = (),
) -> list[RadioEntry]:
    """`chosen` and the first candidates after it that are none of `used`, not too many of one artist."""
    result = list(chosen)
    counts = Counter(artist_key(entry) for entry in result)
    for entry in candidates:
        if len(result) >= size:
            break
        if counts[artist_key(entry)] >= per_artist:
            continue
        if any(is_same_song(entry, other) for other in (*used, *result)):
            continue
        result.append(entry)
        counts[artist_key(entry)] += 1
    return result


def mix_of(
    familiar: Sequence[RadioEntry], new: Sequence[RadioEntry], used: Sequence[RadioEntry]
) -> list[RadioEntry]:
    """One mix: two songs the user knows, then a new one. Both lists begin with what fits best."""
    known = pick(familiar, used, SONGS_IN_MIX - NEW_IN_MIX)
    if len(known) < SONGS_IN_MIX - NEW_IN_MIX:
        # Not many artists: then more of each.
        known = pick(familiar, used, SONGS_IN_MIX - NEW_IN_MIX, 2 * PER_ARTIST, known)
    others = pick(new, [*used, *known], min(MAX_NEW_IN_MIX, SONGS_IN_MIX - len(known)))
    # Two thirds and one third, also at the end of the list.
    order = [((place + 0.5) / len(known), 0, entry) for place, entry in enumerate(known)]
    order += [((place + 0.5) / len(others), 1, entry) for place, entry in enumerate(others)]
    return apart([entry for _, _, entry in sorted(order, key=lambda row: row[:2])])


def apart(entries: Sequence[RadioEntry]) -> list[RadioEntry]:
    """Nearly the same order, but not the same artist twice in a row as long as there is another one."""
    left = list(entries)
    result: list[RadioEntry] = []
    while left:
        last = artist_key(result[-1]) if result else None
        place = next((n for n, entry in enumerate(left) if artist_key(entry) != last), 0)
        result.append(left.pop(place))
    return result


def week_of(
    candidates: Sequence[RadioEntry], used: Sequence[RadioEntry], is_known_artist: Callable[[str], bool]
) -> list[RadioEntry]:
    """New songs, one of each artist, and first of artists the user does not know."""
    strangers = [entry for entry in candidates if not is_known_artist(artist_key(entry))]
    chosen = pick(strangers, used, SONGS_IN_WEEK, 1)
    if len(chosen) < SONGS_IN_WEEK:
        chosen = pick(candidates, used, SONGS_IN_WEEK, 1, chosen)
    if len(chosen) < SONGS_IN_WEEK:
        chosen = pick(candidates, used, SONGS_IN_WEEK, 2, chosen)
    return apart(chosen)


def names_of(entries: Iterable[RadioEntry]) -> list[str]:
    """The first artists, to say what a list is about."""
    names: dict[str, str] = {}
    for entry in entries:
        names.setdefault(artist_key(entry), entry.artists[0])
    return list(names.values())[:ARTIST_NAMES]
