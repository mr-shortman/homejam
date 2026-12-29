"""The small web page for people without an account. They reach a public party by its link and may look at the
queue, search the shared library and, unless the host is against it, the sources of the server, and add
songs. No audio, no other endpoint of the app, no private track."""

from __future__ import annotations

from collections.abc import Collection
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from homejam import catalog
from homejam.api.covers import cover_response
from homejam.api.imports import get_downloader
from homejam.api.instant import entry_of
from homejam.api.party import AddedByOut, FailureOut, get_party, may_prepare
from homejam.api.ytmusic import get_ytmusic
from homejam.config import Settings
from homejam.db import get_db
from homejam.downloader import Downloader, DownloadError
from homejam.errors import AppError
from homejam.models import Track
from homejam.party import MAX_GUEST_NAME, PartyHub
from homejam.party_songs import FoundSongs
from homejam.radio_rules import RadioEntry
from homejam.ratelimit import RateLimiter, address_key
from homejam.ytmusic import YtMusicClient, YtMusicError
from homejam.ytmusic_import import ytmusic_app_error

router = APIRouter(prefix="/api/party-guest", tags=["party"], max_body_size=8 * 1024)

GUEST_COOKIE = "bs_party"
GUEST_COOKIE_AGE_S = 7 * 24 * 3600
MAX_RESULTS = 30
MAX_SHOWN = 100
# Nobody: leaves the shared tracks (`visibility.py`).
NOBODY = -1
# A guest must not fill the evening, or the disk, with one mix of ten hours.
MAX_SONG_S = 15 * 60
ONLINE_RESULTS = 20

OnlineSource = Literal["ytmusic", "youtube", "soundcloud"]


class LinkInfoOut(BaseModel):
    party_id: str
    host_name: str


class JoinIn(BaseModel):
    link: str = Field(min_length=1, max_length=64)
    # Without a name the guest stays anonymous.
    name: str | None = Field(default=None, max_length=200)


class AddIn(BaseModel):
    track_id: int = Field(ge=0, le=2**63 - 1)


class AddOnlineIn(BaseModel):
    """One of the last results of the online search."""

    youtube_id: str = Field(min_length=1, max_length=64)


class GuestTrackOut(BaseModel):
    id: int
    youtube_id: str
    title: str
    artist: str
    cover_id: str | None
    duration_s: int | None


class GuestSongOut(BaseModel):
    """A result of the online search."""

    youtube_id: str
    title: str
    artist: str
    thumbnail_url: str | None
    duration_s: int | None


class GuestEntryOut(BaseModel):
    id: int
    # It is still being loaded, and others play before it.
    loading: bool
    track: GuestTrackOut
    added_by: AddedByOut | None
    mine: bool


class GuestViewOut(BaseModel):
    party_id: str
    host_name: str
    name: str | None
    is_playing: bool
    position_ms: int
    duration_ms: int
    songs_left: int
    # Whether the online search is allowed.
    online: bool
    # The last song of this guest that could not be loaded.
    failure: FailureOut | None
    current: GuestEntryOut | None
    upcoming: list[GuestEntryOut]


def _limit(limiter: RateLimiter, key: str) -> None:
    if not limiter.hit(key):
        raise AppError(429, "rate_limited", "Too many requests, try again later")


def _address(request: Request) -> str:
    return address_key(request.client.host) if request.client is not None else "unknown"


def join_limit(request: Request) -> None:
    _limit(request.app.state.party_limiter, _address(request))


def _guest_cookie(settings: Settings) -> str:
    return "__Host-" + GUEST_COOKIE if settings.secure_cookies else GUEST_COOKIE


def guest_token(request: Request) -> str:
    token = request.cookies.get(_guest_cookie(request.app.state.settings))
    if not token:
        raise AppError(401, "not_a_guest", "Join the party first")
    return token


def _tracks(db: Session, track_ids: Collection[int]) -> dict[int, GuestTrackOut]:
    statement = (
        select(Track)
        .where(Track.id.in_(track_ids), Track.private_to.is_(None))
        .options(selectinload(Track.artist), selectinload(Track.guests))
    )
    return {
        track.id: GuestTrackOut(
            id=track.id,
            youtube_id=track.youtube_id,
            title=track.title,
            artist=track.artist_names,
            cover_id=track.cover_id,
            duration_s=track.duration_s,
        )
        for track in db.scalars(statement)
    }


def _view(db: Session, party: PartyHub, token: str) -> dict[str, Any]:
    view = party.guest_view(token)
    entries = view.pop("entries")[: MAX_SHOWN + 1]
    guest_id, loading = view.pop("guest_id"), view.pop("loading")
    tracks = _tracks(db, {entry.track_id for entry in entries})
    shown = [
        {
            "id": entry.id,
            "loading": entry.track_id in loading,
            "track": tracks[entry.track_id],
            "added_by": entry.added_by,
            "mine": entry.added_by is not None
            and (entry.added_by["kind"], entry.added_by["id"]) == ("guest", guest_id),
        }
        if entry.track_id in tracks
        else None
        for entry in entries
    ]
    return {
        **view,
        "current": shown[0] if shown else None,
        "upcoming": [entry for entry in shown[1:] if entry is not None],
    }


@router.get("/link", response_model=LinkInfoOut, dependencies=[Depends(join_limit)])
def link_info(
    link: Annotated[str, Query(min_length=1, max_length=64)], party: PartyHub = Depends(get_party)
) -> Any:
    """Whose party it is, before joining."""
    return party.link_info(link)


@router.post("/join", response_model=GuestViewOut, dependencies=[Depends(join_limit)])
def join(
    body: JoinIn,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    party: PartyHub = Depends(get_party),
) -> Any:
    settings: Settings = request.app.state.settings
    name = " ".join((body.name or "").split())[:MAX_GUEST_NAME] or None
    token = party.guest_join(body.link, name)
    response.set_cookie(
        key=_guest_cookie(settings),
        value=token,
        max_age=GUEST_COOKIE_AGE_S,
        httponly=True,
        samesite="lax",
        path="/",
        secure=settings.secure_cookies,
    )
    return _view(db, party, token)


@router.get("", response_model=GuestViewOut)
def get_view(
    db: Session = Depends(get_db), token: str = Depends(guest_token), party: PartyHub = Depends(get_party)
) -> Any:
    return _view(db, party, token)


@router.post("/leave", status_code=204)
def leave(
    request: Request,
    response: Response,
    token: str = Depends(guest_token),
    party: PartyHub = Depends(get_party),
) -> None:
    party.guest_leave(token)
    settings: Settings = request.app.state.settings
    response.delete_cookie(
        key=_guest_cookie(settings), path="/", secure=settings.secure_cookies, httponly=True
    )


@router.get("/search", response_model=list[GuestTrackOut])
def search(
    request: Request,
    q: Annotated[str, Query(max_length=200)] = "",
    db: Session = Depends(get_db),
    token: str = Depends(guest_token),
    party: PartyHub = Depends(get_party),
) -> Any:
    party.guest_view(token)
    _limit(request.app.state.party_search_limiter, token)
    ids = catalog.search_track_ids(db, NOBODY, q.strip(), MAX_RESULTS)
    if len(ids) < MAX_RESULTS and q.strip():
        ids += catalog.search_track_ids_fuzzy(
            db, NOBODY, q.strip(), MAX_RESULTS - len(ids), exclude=ids, careful=bool(ids)
        )
    ready = set(db.scalars(select(Track.id).where(Track.id.in_(ids), Track.status == "ready")))
    tracks = _tracks(db, ready)
    return [tracks[track_id] for track_id in ids if track_id in tracks]


def _limit_online(request: Request, what: str, token: str, party_id: str) -> None:
    """Each guest has a limit, and all of a party together: a guest can join as often as they like."""
    _limit(getattr(request.app.state, f"party_{what}_limiter"), token)
    _limit(getattr(request.app.state, f"party_{what}_limiter_all"), party_id)


@router.get("/search/online", response_model=list[GuestSongOut])
def search_online(
    request: Request,
    q: Annotated[str, Query(max_length=200)] = "",
    source: OnlineSource = "ytmusic",
    music: YtMusicClient = Depends(get_ytmusic),
    downloader: Downloader = Depends(get_downloader),
    token: str = Depends(guest_token),
    party: PartyHub = Depends(get_party),
) -> Any:
    current = party.guest_party(token, online=True)
    query = " ".join(q.split())
    if not query:
        return []
    _limit_online(request, "online", token, current.id)
    found = _search(source, query, music, downloader)
    remembered: FoundSongs = request.app.state.party_found
    for song, soundcloud_url, _thumbnail in found:
        remembered.remember(song, soundcloud_url)
    return [
        GuestSongOut(
            youtube_id=song.youtube_id,
            title=song.title,
            artist=", ".join(song.artists),
            thumbnail_url=thumbnail,
            duration_s=song.duration_s,
        )
        for song, _url, thumbnail in found
    ]


def _search(
    source: OnlineSource, query: str, music: YtMusicClient, downloader: Downloader
) -> list[tuple[RadioEntry, str | None, str | None]]:
    """Song, link when it is from SoundCloud, and picture; without what is too long for a guest."""
    found: list[tuple[RadioEntry, str | None, str | None]] = []
    if source == "ytmusic":
        try:
            songs = music.search_songs(query)
        except YtMusicError as exc:
            raise ytmusic_app_error(exc) from exc
        for song in songs:
            if song.youtube_id is not None and song.artists:
                entry = entry_of(song.youtube_id, song.title, song.artists, song.album, "", song.duration_s)
                found.append((entry, None, song.thumbnail_url))
    else:
        is_youtube = source == "youtube"
        try:
            search = downloader.search_videos if is_youtube else downloader.search_soundcloud
            videos = search(query, ONLINE_RESULTS)
        except DownloadError as exc:
            # The codes of the downloads speak of YouTube.
            raise AppError(502, exc.code if is_youtube else "soundcloud_unavailable", exc.detail) from exc
        for video in videos:
            entry = entry_of(video.youtube_id, video.title, (), None, video.channel, video.duration_s)
            url = None if is_youtube else str(video.raw["webpage_url"])
            found.append((entry, url, video.thumbnail_url))
    return [item for item in found if item[0].duration_s is not None and item[0].duration_s <= MAX_SONG_S]


def _found(request: Request, youtube_id: str) -> tuple[RadioEntry, str | None]:
    remembered: FoundSongs = request.app.state.party_found
    song = remembered.get(youtube_id)
    if song is None:
        raise AppError(404, "track_not_found", "Search for the song again")
    return song


@router.post("/songs/prepare", status_code=204)
def prepare(
    body: AddOnlineIn,
    request: Request,
    token: str = Depends(guest_token),
    party: PartyHub = Depends(get_party),
) -> None:
    """The best result, as in `api/party.py`."""
    current = party.guest_party(token, online=True)
    if party.can_prepare(current) and may_prepare(request):
        party.prepare(current, *_found(request, body.youtube_id))


@router.post("/songs", response_model=GuestViewOut)
def add_online(
    body: AddOnlineIn,
    request: Request,
    db: Session = Depends(get_db),
    token: str = Depends(guest_token),
    party: PartyHub = Depends(get_party),
) -> Any:
    current = party.guest_party(token, online=True)
    song, soundcloud_url = _found(request, body.youtube_id)
    _limit_online(request, "song", token, current.id)
    party.guest_add_song(token, song, soundcloud_url)
    return _view(db, party, token)


@router.post("/queue", response_model=GuestViewOut)
def add(
    body: AddIn,
    db: Session = Depends(get_db),
    token: str = Depends(guest_token),
    party: PartyHub = Depends(get_party),
) -> Any:
    party.guest_add(token, body.track_id)
    return _view(db, party, token)


@router.delete("/queue/{entry_id}", response_model=GuestViewOut)
def remove(
    entry_id: int,
    db: Session = Depends(get_db),
    token: str = Depends(guest_token),
    party: PartyHub = Depends(get_party),
) -> Any:
    party.guest_remove(token, entry_id)
    return _view(db, party, token)


@router.get("/covers/{cover_id}")
def cover(
    cover_id: str,
    request: Request,
    size: int = 120,
    db: Session = Depends(get_db),
    token: str = Depends(guest_token),
    party: PartyHub = Depends(get_party),
) -> FileResponse:
    party.guest_view(token)
    return cover_response(db, request.app.state.settings, cover_id, size, ())
