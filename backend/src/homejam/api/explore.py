"""Explore page: songs and artists for today, new releases, and the mixes of YouTube Music for moods."""

from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request
from sqlalchemy.orm import Session

from homejam.api.ytmusic import YtmTrackOut, get_ytmusic, ytm_track_outs
from homejam.db import get_db
from homejam.errors import AppError
from homejam.explore import Discovery, ExploreHub
from homejam.models import User, utcnow
from homejam.releases import NewReleaseOut, new_releases
from homejam.schemas import ApiModel
from homejam.security import current_user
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
    if view.loading:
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
    )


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
