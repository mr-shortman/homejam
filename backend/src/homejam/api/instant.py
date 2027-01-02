"""Hearing a song at once that is not in the library: it is borrowed like one of a radio and loaded before all
others. Of a list the songs after it follow (`follow.py`)."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Sequence
from typing import Annotated, cast

from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field, StringConstraints, model_validator
from sqlalchemy.orm import Session, sessionmaker

from homejam.api.imports import get_downloader, get_preview_cache
from homejam.db import get_db
from homejam.downloader import Downloader, DownloadError
from homejam.errors import AppError
from homejam.follow import FollowHub
from homejam.importer import PreviewCache, get_soundcloud_info, parse_ref
from homejam.metadata import extract_metadata
from homejam.models import Track, User
from homejam.radio import RadioHub
from homejam.radio_rules import RadioEntry
from homejam.schemas import TrackOut, track_out
from homejam.security import current_user
from homejam.soundcloud import SoundcloudRef
from homejam.visibility import get_visible_track, is_visible
from homejam.worker import Worker
from homejam.youtube_url import VIDEO_ID_RE, UrlError

router = APIRouter(prefix="/api", tags=["instant"])

# So long one request waits for the song. The app then asks again, so that no proxy gives up.
HOLD_S = 8.0
MAX_NEXT = 200
_POLL_S = 0.1

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


class NextSongIn(BaseModel):
    """A song of YouTube Music, or a track of the library."""

    youtube_id: str | None = Field(default=None, pattern=VIDEO_ID_RE.pattern)
    track_id: int | None = Field(default=None, ge=0, le=2**63 - 1)
    title: Name
    artists: list[Name] = Field(min_length=1, max_length=50)
    album: Name | None = None
    duration_s: int | None = Field(default=None, ge=0, le=7 * 24 * 3600)

    @model_validator(mode="after")
    def _has_source(self) -> NextSongIn:
        if self.youtube_id is None and self.track_id is None:
            raise ValueError("youtube_id or track_id is needed")
        return self


class SongIn(BaseModel):
    """What the search said about the song, so that nobody has to be asked again before it is loaded."""

    url: str = Field(max_length=2000)
    title: Name
    # Of a song of YouTube Music. The title of a video is taken apart instead.
    artists: list[Name] = Field(default=[], max_length=50)
    album: Name | None = None
    channel: str = Field(default="", max_length=300)
    duration_s: int | None = Field(default=None, ge=0, le=7 * 24 * 3600)


class InstantIn(SongIn):
    # This tap was asked about before, and the song was still loading.
    again: bool = False
    # The songs after it in a list. The app then plays it with the context `explore` and the id of its track.
    # Also when there are none: an earlier list with the same first song must not go on.
    then: list[NextSongIn] | None = Field(default=None, max_length=MAX_NEXT)


def entry_of(
    youtube_id: str,
    title: str,
    artists: Sequence[str],
    album: str | None,
    channel: str,
    duration_s: int | None,
) -> RadioEntry:
    """What a search said about a song. Without artists it is a video, whose title is taken apart."""
    is_video = not artists
    if is_video:
        guess = extract_metadata({"title": title, "channel": channel})
        title, artists = guess.title, [guess.artist]
    return RadioEntry(
        youtube_id=youtube_id,
        title=title,
        artists=list(artists),
        album=album,
        duration_s=duration_s,
        is_video=is_video,
    )


def song_of(body: SongIn, downloader: Downloader, cache: PreviewCache) -> tuple[RadioEntry, str | None]:
    """The song, and its link when it is from SoundCloud, which is asked about it."""
    try:
        ref = parse_ref(downloader, body.url, "video")
        if isinstance(ref, SoundcloudRef):
            info = get_soundcloud_info(downloader, cache, ref.url)
            youtube_id, soundcloud_url = info.youtube_id, ref.url
        else:
            youtube_id, soundcloud_url = cast(str, ref.video_id), None
    except UrlError as exc:
        raise AppError(400, exc.code, str(exc)) from exc
    except DownloadError as exc:
        raise AppError(422, exc.code, exc.detail) from exc
    entry = entry_of(youtube_id, body.title, body.artists, body.album, body.channel, body.duration_s)
    return entry, soundcloud_url


@router.post("/instant", response_model=TrackOut)
async def play_now(
    body: InstantIn,
    request: Request,
    db: Session = Depends(get_db),
    downloader: Downloader = Depends(get_downloader),
    cache: PreviewCache = Depends(get_preview_cache),
    user: User = Depends(current_user),
) -> TrackOut:
    """The track as soon as it can be played. Not `ready` means: it still loads, ask again."""
    hub: RadioHub = request.app.state.radio
    worker: Worker = request.app.state.worker
    follow: FollowHub = request.app.state.follow
    sessions: sessionmaker[Session] = request.app.state.sessionmaker
    user_id = user.id
    # No connection is kept while the song loads.
    db.close()
    song, soundcloud_url = await run_in_threadpool(song_of, body, downloader, cache)

    def look() -> TrackOut:
        with sessions() as own:
            me = own.get(User, user_id)
            if me is None:
                raise AppError(401, "not_authenticated", "Not authenticated")
            track = hub.lend(own, me, song, soundcloud_url, blocked=worker.brake.code(), again=body.again)
            if track.status not in ("ready", "failed"):
                worker.hurry(track.id)
            return track_out(own, track, me)

    def look_again(last: TrackOut) -> TrackOut:
        with sessions() as own:
            me, track = own.get(User, user_id), own.get(Track, last.id)
            # An id of a deleted track may belong to another song by now, even to one of somebody else.
            is_same = track is not None and track.youtube_id == last.youtube_id
            if me is not None and track is not None and is_same and is_visible(track, user_id):
                return last if track.status == last.status else track_out(own, track, me)
        # Another radio was started and took back what it had not loaded yet.
        return look()

    def finish(done: TrackOut) -> None:
        with sessions() as own:
            hub.finished(own, user_id, done.id, done.youtube_id)

    end = time.monotonic() + HOLD_S
    out = await run_in_threadpool(look)
    while out.status not in ("ready", "failed") and time.monotonic() < end:
        await asyncio.sleep(_POLL_S)
        out = await run_in_threadpool(look_again, out)
    if out.status in ("ready", "failed"):
        await run_in_threadpool(finish, out)
    if out.status == "failed":
        raise AppError(422, out.error_code or "unknown_error", "The song could not be loaded")
    if out.status == "ready" and body.then is not None:
        await run_in_threadpool(follow.remember, user_id, out.id, _entries(body.then))
    return out


def _entries(songs: Sequence[NextSongIn]) -> list[RadioEntry]:
    return [RadioEntry(**{**song.model_dump(), "youtube_id": song.youtube_id or ""}) for song in songs]


class ThenIn(BaseModel):
    track_id: int = Field(ge=0, le=2**63 - 1)
    then: list[NextSongIn] = Field(max_length=MAX_NEXT)


@router.post("/instant/then", status_code=204)
def play_then(
    body: ThenIn, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)
) -> None:
    """What follows a track of the library in a list. The app plays the track itself at once, with the context
    `explore` and its id."""
    follow: FollowHub = request.app.state.follow
    follow.remember(user.id, get_visible_track(db, body.track_id, user.id).id, _entries(body.then))
