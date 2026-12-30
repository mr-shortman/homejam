"""Artist/album identity and the search index.

Every write path that creates, edits, merges or deletes tracks, artists or albums uses these functions.
None of them commits; the caller owns the transaction.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Sequence
from pathlib import Path

import sqlalchemy
from sqlalchemy import Connection, String, bindparam, cast, delete, exists, func, literal, or_, select, update
from sqlalchemy.dialects.postgresql import TSQUERY, TSVECTOR, insert
from sqlalchemy.orm import Session, aliased

from homejam import paths
from homejam.config import Settings
from homejam.db import begin_write
from homejam.fuzzy import FuzzyQuery, closest, levenshtein, normalize_name
from homejam.metadata import split_guests
from homejam.models import Album, AlbumFavorite, Artist, ArtistFavorite, Track, TrackGuest, TrackSearch
from homejam.visibility import ID_CHUNK, by_artist, in_library

MAX_WORD = 200
# The highest place that PostgreSQL remembers.
MAX_PLACE = 16_383
# `ts_rank` divides by the number of words.
BY_LENGTH = 2


def _identity(name: str) -> str:
    """The normalized name, or the name itself when it only has symbols (artist `!!!`, album `÷`)."""
    return normalize_name(name) or name.strip().casefold()


def get_or_create_artist(db: Session, name: str) -> Artist:
    """Match by normalized name; an existing artist's name never changes. Flushes so the id is set.
    `A feat. B` is the artist A: `metadata.title_with_guests` puts the rest into the title."""
    name = split_guests(name)[0]
    normalized = _identity(name)
    if not normalized:
        raise ValueError(f"artist name is empty after normalization: {name!r}")
    artist = db.scalar(select(Artist).where(Artist.name_normalized == normalized))
    if artist is not None:
        return artist
    artist = Artist(name=name.strip(), name_normalized=normalized)
    db.add(artist)
    db.flush()
    return artist


def set_guests(db: Session, track: Track, names: Iterable[str]) -> None:
    """The artists of the track besides `track.artist`, who may be among the names. Only names that the source
    lists one by one belong here: nobody can tell from a text like `A & B` whether these are two artists."""
    db.flush()
    guests = {get_or_create_artist(db, name).id: None for name in names if _identity(split_guests(name)[0])}
    guests.pop(track.artist.id, None)
    db.execute(delete(TrackGuest).where(TrackGuest.track_id == track.id))
    if guests:
        rows = [
            {"track_id": track.id, "artist_id": artist_id, "position": position}
            for position, artist_id in enumerate(guests)
        ]
        db.execute(insert(TrackGuest), rows)
    db.expire(track, ["guests"])


def get_or_create_album(db: Session, artist: Artist, title: str, year: int | None = None) -> Album:
    """Match by (artist_id, title_normalized); an existing album's year is only filled, never overwritten."""
    normalized = _identity(title)
    if not normalized:
        raise ValueError(f"album title is empty after normalization: {title!r}")
    album = db.scalar(select(Album).where(Album.artist_id == artist.id, Album.title_normalized == normalized))
    if album is not None:
        if year is not None and album.year is None:
            album.year = year
        return album
    album = Album(title=title.strip(), title_normalized=normalized, artist_id=artist.id, year=year)
    db.add(album)
    return album


def reindex_tracks(db: Session, track_ids: Iterable[int]) -> None:
    """Replace what the search knows about these tracks; deleted track ids just disappear."""
    all_ids = list(track_ids)
    db.flush()
    for start in range(0, len(all_ids), ID_CHUNK):
        _reindex(db, all_ids[start : start + ID_CHUNK])


def reindex_all(connection: Connection) -> None:
    with Session(connection) as db:
        reindex_tracks(db, db.scalars(select(Track.id)).all())


def _reindex(db: Session, ids: Sequence[int]) -> None:
    remove_from_index(db, ids)
    guests: dict[int, list[str]] = {}
    for track_id, name in db.execute(
        select(TrackGuest.track_id, Artist.name)
        .join(Artist, Artist.id == TrackGuest.artist_id)
        .where(TrackGuest.track_id.in_(ids))
    ):
        guests.setdefault(track_id, []).append(name)
    tracks = db.execute(
        select(Track.id, Track.title, Artist.name, Album.title)
        .join(Artist, Artist.id == Track.artist_id)
        .outerjoin(Album, Album.id == Track.album_id)
        .where(Track.id.in_(ids))
    )
    rows = [
        {"track_id": track_id, "words": _words(title, artist, *guests.get(track_id, ()), album or "")}
        for track_id, title, artist, album in tracks
    ]
    if rows:
        words = cast(bindparam("words", type_=String), TSVECTOR)
        db.connection().execute(insert(TrackSearch).values(words=words), rows)


def _split(text: str) -> list[str]:
    # PostgreSQL has a limit of 2 KB for a word.
    return [word[:MAX_WORD] for word in normalize_name(text).split()]


def _words(*texts: str) -> str:
    """As a `tsvector`, with the places of the words. PostgreSQL would split names like `AC/DC` or `will.i.am`
    in its own way, and the search has to split them like everything else here."""
    places: dict[str, list[int]] = {}
    for place, word in enumerate((word for text in texts for word in _split(text)), 1):
        places.setdefault(word, []).append(min(place, MAX_PLACE))
    return " ".join(f"'{word}':{','.join(map(str, found))}" for word, found in places.items())


def remove_from_index(db: Session, track_ids: Collection[int]) -> None:
    db.execute(delete(TrackSearch).where(TrackSearch.track_id.in_(track_ids)))


def delete_fingerprints(db: Session) -> None:
    """Delete what is known about the sound of audio that no track has any more."""
    db.flush()
    for table in ("fingerprints", "fingerprint_failures"):
        db.execute(
            sqlalchemy.text(f"DELETE FROM {table} WHERE audio_id NOT IN (SELECT youtube_id FROM tracks)")
        )


def delete_orphans(db: Session) -> None:
    """Delete albums without tracks, then artists without tracks and without albums, and fingerprints.
    Artists that somebody likes stay: their next release may be the first thing the library gets of them."""
    delete_fingerprints(db)
    db.execute(
        sqlalchemy.text(
            "DELETE FROM albums WHERE id NOT IN (SELECT album_id FROM tracks WHERE album_id IS NOT NULL)"
        )
    )
    db.execute(
        sqlalchemy.text(
            "DELETE FROM artists WHERE id NOT IN (SELECT artist_id FROM tracks) "
            "AND id NOT IN (SELECT artist_id FROM albums) "
            "AND id NOT IN (SELECT artist_id FROM track_guests) "
            "AND id NOT IN (SELECT artist_id FROM artist_favorites)"
        )
    )


def is_source_shared(db: Session, youtube_id: str, except_ids: Collection[int]) -> bool:
    """Whether another track has the same source. Files belong to the source, not to the track, so private and
    shared tracks with one source use the same files."""
    statement = select(Track.id).where(Track.youtube_id == youtube_id, Track.id.not_in(except_ids))
    return db.scalar(statement.limit(1)) is not None


def _is_cover_needed(db: Session, cover_id: str, except_ids: Collection[int]) -> bool:
    """Whether another track shows this cover, or could because it came with its audio (`track_covers.py`)."""
    statement = select(Track.id).where(
        or_(Track.cover_id == cover_id, Track.youtube_id == cover_id, Track.source_id == cover_id),
        Track.id.not_in(except_ids),
    )
    return db.scalar(statement.limit(1)) is not None


def own_files(db: Session, settings: Settings, tracks: Sequence[Track]) -> list[Path]:
    """The audio and cover files that nobody needs without these tracks. The whole audio of a cut track can
    also belong to the uncut track and to other cuts."""
    ids = {track.id for track in tracks}
    files: list[str] = []
    covers = {id for track in tracks for id in (track.youtube_id, track.source_id, track.cover_id) if id}
    for cover_id in covers:
        if not _is_cover_needed(db, cover_id, ids):
            files += [paths.cover_rel_path(cover_id, size) for size in paths.COVER_SIZES]
    for track in tracks:
        is_own_cut = track.source_id is not None and not is_source_shared(db, track.youtube_id, ids)
        if is_own_cut and track.file_path is not None:
            files.extend([track.file_path, paths.flac_rel_path(track.youtube_id)])
        whole = track.source_id or track.youtube_id
        others = select(Track.id).where(
            or_(Track.youtube_id == whole, Track.source_id == whole), Track.id.not_in(ids)
        )
        if db.scalar(others.limit(1)) is None:
            files.extend(
                [paths.audio_rel_path(whole), paths.flac_rel_path(whole), paths.original_rel_path(whole)]
            )
    return [paths.absolute(settings, file) for file in files]


def unused_files(db: Session, settings: Settings, audio_ids: Collection[str]) -> list[Path]:
    """The files of these sources that no track needs any more. For tracks that already have another source:
    it reads the library once, also for thousands of them."""
    needed: set[str] = set()
    shown: set[str] = set()
    for youtube_id, source_id, cover_id in db.execute(
        select(Track.youtube_id, Track.source_id, Track.cover_id)
    ):
        needed.update((youtube_id, source_id or youtube_id))
        if cover_id is not None:
            shown.add(cover_id)
    files: list[str] = []
    for audio_id in set(audio_ids) - needed:
        files += [
            paths.audio_rel_path(audio_id),
            paths.flac_rel_path(audio_id),
            paths.original_rel_path(audio_id),
        ]
        if audio_id not in shown:
            files += [paths.cover_rel_path(audio_id, size) for size in paths.COVER_SIZES]
    return [paths.absolute(settings, file) for file in files]


def delete_tracks(db: Session, settings: Settings, tracks: Sequence[Track]) -> None:
    """Delete tracks with their files, and the albums and artists that only they had."""
    begin_write(db)
    files = own_files(db, settings, tracks)
    remove_from_index(db, [track.id for track in tracks])
    for track in tracks:
        db.delete(track)
    delete_orphans(db)
    # Last: an error of the database must not leave songs without their files.
    for file in files:
        file.unlink(missing_ok=True)


def merge_artists(db: Session, source: Artist, target: Artist) -> list[int]:
    """Move all albums and tracks of `source` to `target`, merging albums by normalized title and
    deleting the source artist. Returns the ids of all its tracks; does not commit."""
    if source.id == target.id:
        return []
    source_albums = list(db.scalars(select(Album).where(Album.artist_id == source.id)))
    for album in source_albums:
        target_album = db.scalar(
            select(Album).where(
                Album.artist_id == target.id, Album.title_normalized == album.title_normalized
            )
        )
        if target_album is not None:
            if target_album.year is None and album.year is not None:
                target_album.year = album.year
            for track in db.scalars(select(Track).where(Track.album_id == album.id)):
                track.album_id = target_album.id
                track.album = target_album
            db.execute(
                insert(AlbumFavorite)
                .from_select(
                    ["user_id", "album_id", "created_at"],
                    select(AlbumFavorite.user_id, literal(target_album.id), AlbumFavorite.created_at).where(
                        AlbumFavorite.album_id == album.id
                    ),
                )
                .on_conflict_do_nothing()
            )
            db.delete(album)
        else:
            album.artist_id = target.id
            album.artist = target
    db.flush()
    tracks = list(db.scalars(select(Track).where(by_artist([source.id]))))
    moved_ids = [track.id for track in tracks]
    for track in tracks:
        if track.artist_id == source.id:
            track.artist_id = target.id
            track.artist = target
    db.execute(
        insert(ArtistFavorite)
        .from_select(
            ["user_id", "artist_id", "created_at", "imported"],
            select(
                ArtistFavorite.user_id, literal(target.id), ArtistFavorite.created_at, ArtistFavorite.imported
            ).where(ArtistFavorite.artist_id == source.id),
        )
        .on_conflict_do_nothing()
    )
    db.flush()
    other = aliased(TrackGuest)
    is_guest = exists().where(other.track_id == TrackGuest.track_id, other.artist_id == target.id)
    db.execute(
        update(TrackGuest)
        .where(TrackGuest.artist_id == source.id, ~is_guest)
        .values(artist_id=target.id)
        .execution_options(synchronize_session=False)
    )
    # What is left names an artist twice: both as guests, or one of them as the artist of the track.
    own = select(Track.id).where(Track.artist_id == target.id)
    db.execute(
        delete(TrackGuest)
        .where(
            or_(
                TrackGuest.artist_id == source.id,
                (TrackGuest.artist_id == target.id) & TrackGuest.track_id.in_(own),
            )
        )
        .execution_options(synchronize_session=False)
    )
    for track in tracks:
        db.expire(track, ["guests"])
    db.delete(source)
    db.flush()
    reindex_tracks(db, moved_ids)
    return moved_ids


def fuzzy_distance(a: str, b: str) -> int:
    return levenshtein(normalize_name(a), normalize_name(b))


def words_query(text: str) -> str | None:
    """A `tsquery` for tracks that have a word with each of these beginnings; None when there are no words."""
    return " & ".join(f"'{word}':*" for word in _split(text)) or None


def search_track_ids(db: Session, user_id: int, text: str, limit: int) -> list[int]:
    """Ids of the tracks in the library of the user matching the text, the best ones first: those where the
    words are close together and that have few others."""
    words = words_query(text)
    if words is None:
        return []
    query = cast(words, TSQUERY)
    return list(
        db.scalars(
            select(TrackSearch.track_id)
            .join(Track, Track.id == TrackSearch.track_id)
            .where(TrackSearch.words.op("@@")(query), in_library(user_id))
            .order_by(func.ts_rank(TrackSearch.words, query, BY_LENGTH).desc(), TrackSearch.track_id)
            .limit(limit)
        )
    )


def search_track_ids_fuzzy(
    db: Session,
    user_id: int,
    text: str,
    limit: int,
    exclude: Collection[int] = (),
    careful: bool = False,
) -> list[int]:
    """Ids of the tracks in the library of the user whose title, artist and album match the text despite typos
    (`fuzzy.FuzzyQuery`), closest first, then newest first; ids in `exclude` are skipped."""
    query = FuzzyQuery(text, careful)
    if not query.enabled or limit <= 0:
        return []
    skipped = set(exclude)
    guests: dict[int, list[str]] = {}
    for track_id, name in db.execute(
        select(TrackGuest.track_id, Artist.name).join(Artist, Artist.id == TrackGuest.artist_id)
    ):
        guests.setdefault(track_id, []).append(name)
    rows = db.execute(
        select(Track.id, Track.title, Artist.name, Album.title)
        .join(Artist, Artist.id == Track.artist_id)
        .outerjoin(Album, Album.id == Track.album_id)
        .where(in_library(user_id))
        .order_by(Track.added_at.desc(), Track.id.desc())
    )
    scored: list[tuple[int, int]] = []
    for track_id, title, artist, album in rows:
        if track_id in skipped:
            continue
        score = query.score(title, " ".join((artist, *guests.get(track_id, ()))), album)
        if score is not None:
            scored.append((score, track_id))
    return closest(scored, limit)
