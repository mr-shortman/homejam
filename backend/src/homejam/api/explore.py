"""Explore page: songs, artists and lists made for the user, new releases, and the mixes of YouTube Music for
moods."""

from datetime import date
from typing import Annotated, Literal, cast

from fastapi import APIRouter, BackgroundTasks, Depends, Path, Query, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from homejam.api.history import MAX_ID
from homejam.api.playlists import PlaylistName, publish_playlist
from homejam.api.ytmusic import YtmTrackOut, get_ytmusic, ytm_track_outs
from homejam.db import begin_write, get_db
from homejam.errors import AppError
from homejam.events import publish_changed
from homejam.explore import Discovery, ExploreHub, list_song, renew
from homejam.heard import forget, heard_songs
from homejam.models import ExploreList, Track, User, utcnow
from homejam.playlists import PlaylistOut, playlist_outs
from homejam.radio import RadioHub
from homejam.radio_rules import RadioEntry
from homejam.releases import NewReleaseOut, new_releases
from homejam.schemas import ApiModel, TrackOut, track_outs
from homejam.security import current_user
from homejam.visibility import in_library
from homejam.ytmusic import MIX_ID_RE, MOOD_ID_RE, YtMusicClient, YtMusicError
from homejam.ytmusic_import import ytmusic_app_error

router = APIRouter(prefix="/api/explore", tags=["explore"])

Language = Annotated[Literal["en", "de"], Query()]


class NewArtistOut(ApiModel):
    channel_id: str
    name: str
    thumbnail_url: str | None
    # The artist of the user it is similar to.
    similar_to: str
    songs: list[YtmTrackOut]


class ExploreListOut(ApiModel):
    """A mix of the day (`number` counts from 1), or the new songs of a week, which begins at `day`."""

    id: int
    kind: Literal["day", "week"]
    day: date
    number: int
    # Names of some artists it is about.
    artists: list[str]
    # Pictures of up to four songs.
    covers: list[str]
    song_count: int


class ListSongOut(YtmTrackOut):
    # When it is in the library, and then it plays without being loaded.
    track: TrackOut | None


class ExploreListPageOut(ExploreListOut):
    songs: list[ListSongOut]


class ExploreOut(ApiModel):
    # The songs and artists of today are still being looked for; `changed` for the topic `radio` says when
    # they are there.
    loading: bool
    # Why there are none today, as an error code.
    problem: str | None
    songs: list[YtmTrackOut]
    artists: list[NewArtistOut]
    # Of artists the user likes, without those that are in the library.
    releases: list[NewReleaseOut]
    # The mixes of today, the list of this week and the one of last week. While they are made the rest is
    # there already.
    lists: list[ExploreListOut]
    lists_loading: bool


class MoodOut(ApiModel):
    id: str
    title: str


class MoodGroupOut(ApiModel):
    title: str
    moods: list[MoodOut]


class MixRefOut(ApiModel):
    id: str
    title: str
    thumbnail_url: str | None


class MixGroupOut(ApiModel):
    title: str
    mixes: list[MixRefOut]


class MoodPageOut(ApiModel):
    title: str
    groups: list[MixGroupOut]


class MixOut(ApiModel):
    id: str
    title: str
    description: str | None
    thumbnail_url: str | None
    songs: list[YtmTrackOut]


@router.get("", response_model=ExploreOut)
def get_explore(
    request: Request,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> ExploreOut:
    hub: ExploreHub = request.app.state.explore
    view = hub.view(db, user)
    if view.loading or view.lists_loading:
        background.add_task(hub.make, user.id)
    found = view.discovery or Discovery((), ())
    # All at once, because the library is asked for every list.
    songs = [*found.songs, *(song for entry in found.artists for song in entry.songs)]
    outs = iter(ytm_track_outs(db, user, songs))
    return ExploreOut(
        loading=view.loading,
        problem=view.problem,
        songs=[next(outs) for _ in found.songs],
        artists=[
            NewArtistOut(
                channel_id=entry.artist.channel_id,
                name=entry.artist.name,
                thumbnail_url=entry.artist.thumbnail_url,
                similar_to=entry.similar_to,
                songs=[next(outs) for _ in entry.songs],
            )
            for entry in found.artists
        ],
        releases=[release for release in new_releases(db, user, utcnow()) if release.album_id is None],
        lists=[_list_out(item) for item in hub.lists(db, user)],
        lists_loading=view.lists_loading,
    )


def _list_out(item: ExploreList) -> ExploreListOut:
    pictures = dict.fromkeys(song["thumbnail_url"] for song in item.songs if song.get("thumbnail_url"))
    return ExploreListOut(
        id=item.id,
        kind=cast(Literal["day", "week"], item.kind),
        day=item.day,
        number=item.number,
        artists=item.artists,
        covers=list(pictures)[:4],
        song_count=len(item.songs),
    )


def _get_list(db: Session, user: User, list_id: int) -> ExploreList:
    item = db.get(ExploreList, list_id)
    if item is None or item.user_id != user.id:
        raise AppError(404, "explore_list_not_found", "This list is not there any more")
    return item


def _list_songs(db: Session, user: User, item: ExploreList) -> list[ListSongOut]:
    """Without songs that were deleted from the library meanwhile."""
    outs = iter(ytm_track_outs(db, user, [list_song(song) for song in item.songs if "track_id" not in song]))
    songs = [song["track_id"] if "track_id" in song else next(outs) for song in item.songs]
    ids = [song if isinstance(song, int) else song.existing_track_id for song in songs]
    rows = db.scalars(
        select(Track)
        .where(Track.id.in_([id_ for id_ in ids if id_ is not None]), in_library(user.id))
        .options(selectinload(Track.artist), selectinload(Track.album), selectinload(Track.added_by_user))
    ).all()
    tracks = {track.id: track for track in track_outs(db, rows, user) if track.status == "ready"}
    sources = {track.id: track.source_id or track.youtube_id for track in rows}
    found = []
    for song in songs:
        if not isinstance(song, int):
            track = tracks.get(song.existing_track_id) if song.existing_track_id is not None else None
            found.append(ListSongOut(**song.model_dump(), track=track))
        elif (track := tracks.get(song)) is not None:
            artists = [track.artist, *track.guests]
            found.append(
                ListSongOut(
                    youtube_id=sources[song],
                    title=track.title,
                    artists=[artist.name for artist in artists],
                    artist_ids=[None] * len(artists),
                    album=track.album.title if track.album is not None else None,
                    duration_s=track.duration_s,
                    thumbnail_url=None,
                    existing_track_id=song,
                    track=track,
                )
            )
    return found


ListId = Annotated[int, Path(ge=0, le=MAX_ID)]


@router.get("/lists/{list_id}", response_model=ExploreListPageOut)
def get_list(
    list_id: ListId, db: Session = Depends(get_db), user: User = Depends(current_user)
) -> ExploreListPageOut:
    item = _get_list(db, user, list_id)
    return ExploreListPageOut(**_list_out(item).model_dump(), songs=_list_songs(db, user, item))


class ListPlaylistIn(BaseModel):
    name: PlaylistName


@router.post("/lists/{list_id}/playlist", response_model=PlaylistOut, status_code=201)
def keep_list(
    body: ListPlaylistIn,
    list_id: ListId,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> PlaylistOut:
    """A new private playlist with the songs of the list. Those that are not in the library are imported."""
    hub: RadioHub = request.app.state.radio
    songs = [
        RadioEntry(
            youtube_id=song.youtube_id or "",
            title=song.title,
            artists=song.artists,
            album=song.album,
            duration_s=song.duration_s,
            thumbnail_url=song.thumbnail_url,
            track_id=song.track.id if song.track is not None else None,
        )
        for song in _list_songs(db, user, _get_list(db, user, list_id))
    ]
    if not songs:
        raise AppError(422, "empty_playlist", "Nothing of the list is there any more")
    playlist = hub.make_playlist_of(db, user, body.name, songs)
    publish_playlist(request, playlist)
    return playlist_outs(db, [playlist], user)[0]


class HeardOut(ApiModel):
    """What the user heard in other apps, from the histories they imported."""

    songs: int
    plays: int


@router.get("/heard", response_model=HeardOut)
def get_heard(db: Session = Depends(get_db), user: User = Depends(current_user)) -> HeardOut:
    songs = heard_songs(db, user.id)
    return HeardOut(songs=len(songs), plays=sum(sum(song.months.values()) for song in songs))


@router.delete("/heard", status_code=204)
def delete_heard(request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)) -> None:
    """Forget it. What was made from it goes, too."""
    begin_write(db)
    forget(db, user.id)
    renew(db, user.id)
    db.commit()
    publish_changed(request, "radio", user.id)


@router.get("/moods", response_model=list[MoodGroupOut])
def get_moods(
    language: Language = "en",
    client: YtMusicClient = Depends(get_ytmusic),
    user: User = Depends(current_user),
) -> list[MoodGroupOut]:
    try:
        groups = client.moods(language)
    except YtMusicError as exc:
        raise ytmusic_app_error(exc) from exc
    return [
        MoodGroupOut(title=g.title, moods=[MoodOut(id=mood.mood_id, title=mood.title) for mood in g.moods])
        for g in groups
    ]


@router.get("/moods/{mood_id}", response_model=MoodPageOut)
def get_mood(
    mood_id: str,
    language: Language = "en",
    client: YtMusicClient = Depends(get_ytmusic),
    user: User = Depends(current_user),
) -> MoodPageOut:
    if not MOOD_ID_RE.fullmatch(mood_id):
        raise AppError(404, "ytmusic_not_found", "Not a mood of YouTube Music")
    try:
        page = client.mood(mood_id, language)
    except YtMusicError as exc:
        raise ytmusic_app_error(exc) from exc
    return MoodPageOut(
        title=page.title,
        groups=[
            MixGroupOut(
                title=group.title,
                mixes=[
                    MixRefOut(id=mix.mix_id, title=mix.title, thumbnail_url=mix.thumbnail_url)
                    for mix in group.mixes
                ],
            )
            for group in page.groups
        ],
    )


@router.get("/mixes/{mix_id}", response_model=MixOut)
def get_mix(
    mix_id: str,
    language: Language = "en",
    db: Session = Depends(get_db),
    client: YtMusicClient = Depends(get_ytmusic),
    user: User = Depends(current_user),
) -> MixOut:
    if not MIX_ID_RE.fullmatch(mix_id):
        raise AppError(404, "ytmusic_not_found", "Not a mix of YouTube Music")
    try:
        mix = client.mix(mix_id, language)
    except YtMusicError as exc:
        raise ytmusic_app_error(exc) from exc
    return MixOut(
        id=mix_id,
        title=mix.title,
        description=mix.description,
        thumbnail_url=mix.thumbnail_url,
        songs=ytm_track_outs(db, user, mix.songs),
    )
