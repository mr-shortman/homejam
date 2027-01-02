"""MusicBrainz metadata only. The server never sends recordings or their fingerprints."""

import json
import re
import threading
import time
import urllib.request
from collections.abc import Callable
from functools import lru_cache
from typing import Any
from urllib.parse import urlencode, urlsplit
from uuid import UUID

from pydantic import BaseModel

from homejam.errors import AppError
from homejam.pictures import MAX_PICTURE_BYTES, is_supported_picture
from homejam.spotify import HttpFetch, urllib_fetch

_AGENT = "Homejam/0.1 (https://github.com/mr-shortman/homejam)"
# "The web server is currently busy" is common and often over a second later.
_BUSY_TRIES = 3
# The Cover Art Archive only knows the address of a picture, the Internet Archive has it.
_PICTURE_HOSTS = re.compile(r"(?:[a-z0-9-]+\.)*archive\.org|coverartarchive\.org")
# EAN and UPC, also as it is printed: 4 260038 523674
_BARCODE = re.compile(r"\d(?:[ -]?\d){7,13}")
# More is not helpful to somebody who looks for one album.
_MAX_FOUND = 25
_QUERY_SPECIAL = re.compile(r'([+\-&|!(){}\[\]^"~*?:\\/])')


class Recording(BaseModel):
    id: UUID
    title: str
    artist: str
    album: str | None
    duration_ms: int | None
    disambiguation: str | None


class DiscTrack(BaseModel):
    title: str
    artist: str
    # The artists one by one, whom `artist` joins to a text like `A feat. B`.
    artists: list[str]
    recording_id: UUID


class DiscRelease(BaseModel):
    """One edition of an album, with the tracks of the disc that was asked for."""

    id: UUID
    title: str
    artist: str
    date: str | None
    country: str | None
    disambiguation: str | None
    disc: int
    has_cover: bool
    tracks: list[DiscTrack]


class FoundRelease(BaseModel):
    """One edition of an album that has a disc with the right number of songs."""

    id: UUID
    title: str
    artist: str
    date: str | None
    country: str | None
    disambiguation: str | None
    # "CD", "Digital Media", …: of the disc that fits
    format: str | None
    barcode: str | None


def _is_picture_url(url: str) -> bool:
    parts = urlsplit(url)
    return parts.scheme == "https" and _PICTURE_HOSTS.fullmatch(parts.hostname or "") is not None


class _PictureRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(
        self, req: urllib.request.Request, fp: Any, code: int, msg: str, headers: Any, newurl: str
    ) -> urllib.request.Request | None:
        if not _is_picture_url(newurl):
            raise OSError("The cover is somewhere else")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _load_picture(url: str) -> bytes:
    opener = urllib.request.build_opener(_PictureRedirects)
    with opener.open(urllib.request.Request(url, headers={"User-Agent": _AGENT}), timeout=20) as response:
        data: bytes = response.read(MAX_PICTURE_BYTES + 1)
    if len(data) > MAX_PICTURE_BYTES:
        raise OSError("The cover is too large")
    return data


def _name(credit: dict[str, Any]) -> str:
    name: str = credit.get("name") or credit.get("artist", {}).get("name", "")
    return name


def _credit(row: dict[str, Any]) -> str:
    return "".join(_name(credit) + credit.get("joinphrase", "") for credit in row.get("artist-credit", []))


def _credited(*rows: dict[str, Any]) -> dict[str, Any]:
    """The artists of the first of these that names any."""
    row = next((row for row in rows if _credit(row)), {})
    names = [_name(credit) for credit in row.get("artist-credit", [])]
    return {"artist": _credit(row), "artists": [name for name in names if name]}


def _term(value: str) -> str:
    return '"' + _QUERY_SPECIAL.sub(r"\\\1", value) + '"'


def _is_cd(name: str | None) -> bool:
    """Also "Enhanced CD", "HDCD" and the like."""
    return name is not None and "CD" in name


def _album_query(text: str) -> str | None:
    """Every word is in the title or the artist, in any order. None without a letter or a digit."""
    words = [_term(word) for word in text.split() if any(char.isalnum() for char in word)]
    if not words:
        return None
    query = " AND ".join(f"(release:{word} OR artist:{word})" for word in words)
    if _BARCODE.fullmatch(text.strip()):
        # Albums can be called like that as well.
        return f"(barcode:{re.sub(r'[ -]', '', text.strip())} OR ({query}))"
    return query


def _disc_release(release: dict[str, Any], medium: dict[str, Any]) -> DiscRelease:
    return DiscRelease(
        id=release["id"],
        title=release["title"],
        artist=_credit(release),
        date=release.get("date") or None,
        country=release.get("country") or None,
        disambiguation=release.get("disambiguation") or None,
        disc=medium["position"],
        has_cover=bool(release.get("cover-art-archive", {}).get("front")),
        tracks=[
            DiscTrack(
                title=t.get("title") or t["recording"]["title"],
                **_credited(t, t["recording"], release),
                recording_id=t["recording"]["id"],
            )
            for t in medium["tracks"]
        ],
    )


def _unavailable() -> AppError:
    return AppError(503, "musicbrainz_unavailable", "MusicBrainz is not available")


class MusicBrainz:
    """One service per process. Bound the queue and share the one request per second across all users."""

    def __init__(
        self, fetch: HttpFetch = urllib_fetch, load_picture: Callable[[str], bytes] = _load_picture
    ) -> None:
        self._fetch = fetch
        self._load_picture = load_picture
        self._lock = threading.Lock()
        self._next = 0.0
        self._cached = lru_cache(maxsize=64)(self._load)

    def _load(self, url: str, hour: int) -> dict[str, Any]:
        try:
            for _ in range(_BUSY_TRIES):
                time.sleep(max(0, self._next - time.monotonic()))
                status, data = self._fetch(
                    "GET", url, {"User-Agent": _AGENT, "Accept": "application/json"}, None
                )
                self._next = time.monotonic() + 1.05
                if status != 503:
                    break
            if status == 404:
                return {}
            if status != 200:
                raise _unavailable()
            body = json.loads(data)
            if not isinstance(body, dict):
                raise _unavailable()
            return body
        except (OSError, ValueError) as exc:
            raise _unavailable() from exc

    def _get(self, resource: str, **params: str) -> dict[str, Any]:
        url = f"https://musicbrainz.org/ws/2/{resource}?" + urlencode({"fmt": "json", **params})
        if not self._lock.acquire(timeout=3):
            raise _unavailable()
        try:
            return self._cached(url, int(time.monotonic() // 3600))
        finally:
            self._lock.release()

    def _recordings(self, query: str) -> list[dict[str, Any]]:
        found: list[dict[str, Any]] = self._get("recording", query=query, limit="10").get("recordings", [])
        return found

    def search(self, title: str, artist: str, duration: int | None, isrc: str | None) -> list[Recording]:
        """By the ISRC. Without one, or when MusicBrainz does not know it, by title and artist."""
        by_name = f"recording:{_term(title)} AND artist:{_term(artist)}"
        try:
            found = self._recordings(f"isrc:{isrc}") if isrc else []
            matches = []
            for item in found or self._recordings(by_name):
                releases = item.get("releases") or []
                matches.append(
                    Recording(
                        id=item["id"],
                        title=item["title"],
                        artist=_credit(item),
                        album=releases[0].get("title") if releases else None,
                        duration_ms=item.get("length"),
                        disambiguation=item.get("disambiguation") or None,
                    )
                )
            if duration:
                matches.sort(key=lambda hit: abs((hit.duration_ms or 0) - 1000 * duration))
            return matches
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise _unavailable() from exc

    def disc(self, disc_id: str, count: int) -> list[DiscRelease]:
        """The editions with this disc, those with a cover first. Empty for a disc nobody has entered."""
        result = self._get(f"discid/{disc_id}", inc="recordings artist-credits", cdstubs="no")
        releases = []
        try:
            for release in result.get("releases", []):
                for medium in release["media"]:
                    tracks = medium.get("tracks", [])
                    if len(tracks) != count or not any(d["id"] == disc_id for d in medium.get("discs", [])):
                        continue
                    releases.append(_disc_release(release, medium))
                    break
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise _unavailable() from exc
        return sorted(releases, key=lambda found: (not found.has_cover, found.date or "9999"))

    def find_albums(self, text: str, count: int) -> list[FoundRelease]:
        """By title, artist or barcode, for a disc that nobody has entered. CDs first."""
        query = _album_query(text)
        if query is None:
            return []
        result = self._get("release", query=f"{query} AND tracksmedium:{count}", limit="100")
        found = []
        try:
            for release in result.get("releases", []):
                formats = [m.get("format") for m in release["media"] if m.get("track-count") == count]
                if not formats:
                    continue
                found.append(
                    FoundRelease(
                        id=release["id"],
                        title=release["title"],
                        artist=_credit(release),
                        date=release.get("date") or None,
                        country=release.get("country") or None,
                        disambiguation=release.get("disambiguation") or None,
                        format=next((name for name in formats if _is_cd(name)), formats[0]),
                        barcode=release.get("barcode") or None,
                    )
                )
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise _unavailable() from exc
        return sorted(found, key=lambda entry: not _is_cd(entry.format))[:_MAX_FOUND]

    def release(self, release_id: UUID, count: int) -> list[DiscRelease]:
        """The discs of one edition with this number of songs. A set can have several."""
        release = self._get(f"release/{release_id}", inc="recordings artist-credits")
        try:
            media = [m for m in release.get("media", []) if len(m.get("tracks", [])) == count]
            return [_disc_release(release, medium) for medium in media]
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise _unavailable() from exc

    def cover(self, release_id: UUID) -> bytes:
        """The front of a release, from the Cover Art Archive."""
        try:
            data = self._load_picture(f"https://coverartarchive.org/release/{release_id}/front-1200")
        except (OSError, ValueError) as exc:
            raise AppError(502, "cover_download_failed", "The picture could not be loaded") from exc
        if not is_supported_picture(data):
            raise AppError(502, "cover_download_failed", "The picture could not be loaded")
        return data
