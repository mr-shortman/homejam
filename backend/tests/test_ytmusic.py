"""YouTube Music client tests: response parsing, paging, cache and errors. The payloads are
shortened copies of real responses; nothing touches the network."""

import json
import urllib.error
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any, cast

import pytest

from homejam.ytmusic import BULK_RESERVE, REQUEST_BURST, WebYtMusicClient, YtmRelease, YtMusicError

ARTIST_ID = "UCRr1xG_2WIDs18a6cIiCxeA"
ALBUM_ID = "MPREb_K8qWMWVqXGi"
PLAYLIST_ID = "OLAK5uy_kNhM2yaBTOVwrcZJepB1C9P3-n5_Sfy5c"

Reply = dict[str, Any] | int | Exception


class FakeApi:
    """An `HttpFetch` that answers from `reply(endpoint, body)` and records the requests."""

    def __init__(self, reply: Callable[[str, dict[str, Any]], Reply]) -> None:
        self.reply = reply
        self.requests: list[tuple[str, dict[str, Any], dict[str, str]]] = []

    def __call__(
        self, method: str, url: str, headers: dict[str, str], body: bytes | None
    ) -> tuple[int, bytes]:
        assert method == "POST" and body is not None
        endpoint = url.split("/v1/")[1].split("?")[0]
        payload = json.loads(body)
        self.requests.append((endpoint, payload, headers))
        answer = self.reply(endpoint, payload)
        if isinstance(answer, Exception):
            raise answer
        if isinstance(answer, int):
            return answer, b"error"
        return 200, json.dumps(answer).encode()


def client_for(api: FakeApi, clock: Callable[[], float] = lambda: 0.0) -> WebYtMusicClient:
    return WebYtMusicClient(fetch=api, clock=clock, sleep=lambda seconds: None)


def runs(*parts: str | tuple[str, str]) -> dict[str, Any]:
    """Text runs; a tuple is a run that links to a browse id."""
    return {
        "runs": [
            {"text": part}
            if isinstance(part, str)
            else {"text": part[0], "navigationEndpoint": {"browseEndpoint": {"browseId": part[1]}}}
            for part in parts
        ]
    }


def thumbnail(*widths: int) -> dict[str, Any]:
    images = [{"url": f"https://img.test/{width}.jpg", "width": width} for width in widths]
    return {"musicThumbnailRenderer": {"thumbnail": {"thumbnails": images}}}


def row(
    *columns: dict[str, Any],
    video_id: str | None = None,
    browse_id: str | None = None,
    playlist_id: str | None = None,
    duration: str | None = None,
) -> dict[str, Any]:
    item: dict[str, Any] = {
        "thumbnail": thumbnail(60, 120),
        "flexColumns": [{"musicResponsiveListItemFlexColumnRenderer": {"text": text}} for text in columns],
    }
    if video_id is not None:
        item["playlistItemData"] = {"videoId": video_id}
    if browse_id is not None:
        item["navigationEndpoint"] = {"browseEndpoint": {"browseId": browse_id}}
    if playlist_id is not None:
        item["overlay"] = [{"playlistId": f"RDAMPL{playlist_id}"}, {"playlistId": playlist_id}]
    if duration is not None:
        item["fixedColumns"] = [{"musicResponsiveListItemFixedColumnRenderer": {"text": runs(duration)}}]
    return {"musicResponsiveListItemRenderer": item}


def search_page(*rows: dict[str, Any]) -> dict[str, Any]:
    return {
        "contents": {"sectionListRenderer": {"contents": [{"musicShelfRenderer": {"contents": list(rows)}}]}}
    }


def release_item(browse_id: str, title: str, kind: str, year: str, playlist_id: str) -> dict[str, Any]:
    return {
        "musicTwoRowItemRenderer": {
            "thumbnailRenderer": thumbnail(226, 544),
            "title": runs(title),
            "subtitle": runs(kind, " • ", year),
            "navigationEndpoint": {"browseEndpoint": {"browseId": browse_id}},
            "thumbnailOverlay": {"watchPlaylistEndpoint": {"playlistId": playlist_id}},
        }
    }


def grid(items: list[dict[str, Any]], token: str | None) -> dict[str, Any]:
    result: dict[str, Any] = {"items": items}
    if token is not None:
        result["continuations"] = [{"nextContinuationData": {"continuation": token}}]
    return result


def artist_page(items: list[dict[str, Any]], token: str | None = None) -> dict[str, Any]:
    return {
        "responseContext": {"visitorData": "visitor-1"},
        "header": {"musicHeaderRenderer": {"title": runs("Daft Punk")}},
        "contents": {"sectionListRenderer": {"contents": [{"gridRenderer": grid(items, token)}]}},
    }


def album_page() -> dict[str, Any]:
    header = {
        "thumbnail": thumbnail(60, 226, 544),
        "title": runs("Random Access Memories"),
        "subtitle": runs("Album", " • ", "2013"),
        "straplineTextOne": runs(("Daft Punk", ARTIST_ID)),
        "buttons": [{"playlistId": PLAYLIST_ID}],
    }
    video = row(runs("Give Life Back to Music"), runs("Daft Punk"), video_id="IluRBvnYMoY")
    return {
        "contents": {
            "tabs": [{"musicResponsiveHeaderRenderer": header}],
            "secondaryContents": {"musicShelfRenderer": {"contents": [video]}},
        }
    }


def playlist_page(rows: list[dict[str, Any]], token: str | None = None) -> dict[str, Any]:
    items = list(rows)
    if token is not None:
        items.append(
            {"continuationItemRenderer": {"continuationEndpoint": {"continuationCommand": {"token": token}}}}
        )
    return {
        "responseContext": {"visitorData": "visitor-2"},
        "contents": {"secondaryContents": {"musicPlaylistShelfRenderer": {"contents": items}}},
    }


def test_search_reads_songs_albums_and_artists() -> None:
    song = row(
        runs("Get Lucky (feat. Pharrell Williams)"),
        runs(
            ("Daft Punk", ARTIST_ID),
            " & ",
            "Pharrell Williams",
            " • ",
            ("Random Access Memories", ALBUM_ID),
            " • ",
            "6:10",
        ),
        runs("1.9B plays"),
        video_id="4D7u5KF7SP8",
    )
    without_album = row(runs("Loose"), runs("Somebody", " • ", "1:02:03"), video_id="abcdefghijk")
    album = row(
        runs("Random Access Memories"),
        runs("Album", " • ", ("Daft Punk", ARTIST_ID), " • ", "2013"),
        browse_id=ALBUM_ID,
        playlist_id=PLAYLIST_ID,
    )
    artist = row(runs("Daft Punk"), runs("Artist", " • ", "75.7M monthly audience"), browse_id=ARTIST_ID)
    profile = row(runs("Some user"), runs("Profile"), browse_id="VLnope")

    def reply(endpoint: str, body: dict[str, Any]) -> Reply:
        assert endpoint == "search"
        assert body["query"] == "daft punk"
        pages = {
            "EgWKAQII": search_page(song, without_album, row(runs("No video"), runs("X"))),
            "EgWKAQIY": search_page(album),
            "EgWKAQIg": search_page(artist, profile),
        }
        return pages[body["params"][:8]]

    result = client_for(FakeApi(reply)).search(" daft  punk ")

    assert [song.youtube_id for song in result.songs] == ["4D7u5KF7SP8", "abcdefghijk"]
    first, second = result.songs
    assert first.title == "Get Lucky (feat. Pharrell Williams)"
    assert first.artists == ("Daft Punk", "Pharrell Williams")
    assert first.artist_ids == (ARTIST_ID, None)
    assert first.album == "Random Access Memories"
    assert first.duration_s == 370
    assert first.thumbnail_url == "https://img.test/120.jpg"
    assert (second.artists, second.album, second.duration_s) == (("Somebody",), None, 3723)
    [release] = result.albums
    assert (release.browse_id, release.playlist_id) == (ALBUM_ID, PLAYLIST_ID)
    assert (release.title, release.artists, release.kind, release.year) == (
        "Random Access Memories",
        ("Daft Punk",),
        "album",
        2013,
    )
    assert release.artist_ids == (ARTIST_ID,)
    assert [(ref.channel_id, ref.name) for ref in result.artists] == [(ARTIST_ID, "Daft Punk")]


@pytest.mark.parametrize(
    ("query", "name"),
    [
        ("raf 3.0", "RAF Camora (RAF 3.0)"),
        ("raf camora", "RAF Camora"),
        ("hoch 2", "RAF Camora"),
        ("nazar", "RAF Camora"),
        ("...", "RAF Camora"),
    ],
)
def test_search_names_an_artist_who_renamed_as_searched(query: str, name: str) -> None:
    album = row(
        runs("Hoch 2"),
        runs("Album", " • ", ("RAF 3.0", ARTIST_ID), " & ", "Nazar", " • ", "2013"),
        browse_id=ALBUM_ID,
    )
    artist = row(runs("RAF Camora"), runs("Artist"), browse_id=ARTIST_ID)

    def reply(endpoint: str, body: dict[str, Any]) -> Reply:
        pages = {"EgWKAQIY": search_page(album), "EgWKAQIg": search_page(artist)}
        return pages.get(body["params"][:8], search_page())

    result = client_for(FakeApi(reply)).search(query)

    assert [(artist.channel_id, artist.name) for artist in result.artists] == [(ARTIST_ID, name)]


def test_album_takes_the_audio_tracks_of_the_playlist_not_the_music_videos() -> None:
    rows = [
        row(runs("Give Life Back to Music"), runs("Daft Punk"), video_id="zKSsP2084nU", duration="4:36"),
        row(runs("Gone"), runs("Daft Punk")),
    ]

    def reply(endpoint: str, body: dict[str, Any]) -> Reply:
        if body.get("continuation") == "next-page":
            more = [row(runs("Contact"), runs(), video_id="UoF1dFWKsVk", duration="6:24")]
            return {
                "onResponseReceivedActions": [{"appendContinuationItemsAction": {"continuationItems": more}}]
            }
        return {ALBUM_ID: album_page(), f"VL{PLAYLIST_ID}": playlist_page(rows, "next-page")}[
            body["browseId"]
        ]

    api = FakeApi(reply)
    album = client_for(api).album(ALBUM_ID)

    assert album.release.title == "Random Access Memories"
    assert album.release.artists == ("Daft Punk",)
    assert album.release.year == 2013
    assert album.release.thumbnail_url == "https://img.test/226.jpg"
    assert [(track.youtube_id, track.title, track.duration_s) for track in album.tracks] == [
        ("zKSsP2084nU", "Give Life Back to Music", 276),
        (None, "Gone", None),
        ("UoF1dFWKsVk", "Contact", 384),
    ]
    assert album.tracks[2].artists == ("Daft Punk",)
    assert album.release.artist_ids == (ARTIST_ID,)
    assert [track.artist_ids for track in album.tracks] == [(None,), (None,), (ARTIST_ID,)]
    assert api.requests[-1][1]["context"]["client"]["visitorData"] == "visitor-2"


def test_artist_follows_all_pages_with_the_visitor_id() -> None:
    first = [release_item(ALBUM_ID, "Random Access Memories", "Album", "2013", PLAYLIST_ID)]
    second = [
        release_item(ALBUM_ID, "Random Access Memories", "Album", "2013", PLAYLIST_ID),
        release_item("MPREb_ePmUY37w4pZ", "Around the World", "EP", "1997", "OLAK5uy_ep"),
        release_item("MPREb_uWQeJO6Z53u", "One More Time", "Single", "2000", "OLAK5uy_single"),
    ]

    def reply(endpoint: str, body: dict[str, Any]) -> Reply:
        if "continuation" in body:
            assert body["continuation"] == "page-2"
            return {"continuationContents": {"gridContinuation": grid(second, None)}}
        assert body["browseId"] == f"MPAD{ARTIST_ID}"
        return artist_page(first, "page-2")

    api = FakeApi(reply)
    artist = client_for(api).artist(ARTIST_ID)

    assert artist.name == "Daft Punk"
    assert artist.truncated is False
    assert [(item.title, item.kind, item.year, item.playlist_id) for item in artist.releases] == [
        ("Random Access Memories", "album", 2013, PLAYLIST_ID),
        ("Around the World", "ep", 1997, "OLAK5uy_ep"),
        ("One More Time", "single", 2000, "OLAK5uy_single"),
    ]
    _, body, headers = api.requests[1]
    assert body["context"]["client"]["visitorData"] == "visitor-1"
    assert headers["X-Goog-Visitor-Id"] == "visitor-1"


@pytest.mark.parametrize(
    ("page", "expected"),
    [
        ({"publishDate": "2026-10-15T21:00:33-07:00"}, datetime(2026, 10, 16, 4, 0, 33)),
        ({"publishDate": "soon"}, None),
        ({}, None),
    ],
)
def test_the_date_of_a_song_is_in_utc(page: dict[str, Any], expected: datetime | None) -> None:
    api = FakeApi(lambda endpoint, body: {"microformat": {"microformatDataRenderer": page}})
    assert client_for(api).published_at("dQw4w9WgXcQ") == expected
    assert api.requests[0][0] == "player"


def test_unknown_ids_are_not_found() -> None:
    broken_artist: dict[str, Any] = {"header": {"musicHeaderRenderer": {"title": {}}}, "contents": {}}
    client = client_for(FakeApi(lambda endpoint, body: broken_artist))
    with pytest.raises(YtMusicError) as artist_error:
        client.artist(ARTIST_ID)
    assert artist_error.value.code == "ytmusic_not_found"
    with pytest.raises(YtMusicError) as album_error:
        client.album(ALBUM_ID)
    assert album_error.value.code == "ytmusic_not_found"
    with pytest.raises(YtMusicError) as status_error:
        client_for(FakeApi(lambda endpoint, body: 404)).album(ALBUM_ID)
    assert status_error.value.code == "ytmusic_not_found"


def test_temporary_errors_are_retried() -> None:
    replies: list[Reply] = [urllib.error.URLError("down"), 503, search_page()]
    api = FakeApi(lambda endpoint, body: replies.pop(0))
    assert client_for(api).search_songs("x") == ()
    assert len(api.requests) == 3


@pytest.mark.parametrize(("reply", "attempts"), [(500, 3), (403, 1), ({"unexpected": True}, 1)])
def test_lasting_errors_make_it_unavailable(reply: Reply, attempts: int) -> None:
    api = FakeApi(lambda endpoint, body: reply)
    with pytest.raises(YtMusicError) as exc_info:
        client_for(api).search_songs("x")
    assert exc_info.value.code == "ytmusic_unavailable"
    assert len(api.requests) == attempts


def test_results_are_cached_for_ten_minutes() -> None:
    now = 0.0
    api = FakeApi(lambda endpoint, body: search_page())
    client = client_for(api, clock=lambda: now)
    client.search_songs("Daft Punk")
    client.search_songs(" daft  punk")
    assert len(api.requests) == 1
    now = 601.0
    client.search_songs("Daft Punk")
    assert len(api.requests) == 2


class FakeTime:
    def __init__(self) -> None:
        self.now = 1000.0
        self.slept = 0.0

    def clock(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds
        self.slept += seconds


def error_code(call: Callable[[], object]) -> str:
    with pytest.raises(YtMusicError) as exc_info:
        call()
    return exc_info.value.code


def test_a_block_pauses_all_requests_without_a_retry() -> None:
    fake_time = FakeTime()
    reply: Reply = search_page()
    api = FakeApi(lambda endpoint, body: reply)
    client = WebYtMusicClient(fetch=api, clock=fake_time.clock, sleep=fake_time.sleep)
    client.search_songs("cached")
    reply = 429
    assert error_code(lambda: client.search_songs("a")) == "ytmusic_rate_limited"
    assert len(api.requests) == 2
    assert error_code(lambda: client.album(ALBUM_ID)) == "ytmusic_rate_limited"
    assert client.search_songs("cached") == ()
    assert len(api.requests) == 2

    # Still blocked after the pause: the next one is twice as long.
    fake_time.now += 301
    assert error_code(lambda: client.search_songs("a")) == "ytmusic_rate_limited"
    assert len(api.requests) == 3
    fake_time.now += 301
    assert error_code(lambda: client.search_songs("a")) == "ytmusic_rate_limited"
    assert len(api.requests) == 3

    # A success starts over with the short pause.
    fake_time.now += 300
    reply = search_page()
    assert client.search_songs("a") == ()
    reply = 429
    assert error_code(lambda: client.search_songs("b")) == "ytmusic_rate_limited"
    fake_time.now += 301
    reply = search_page()
    assert client.search_songs("b") == ()


def test_parallel_blocked_requests_count_once() -> None:
    fake_time = FakeTime()
    reply: Reply = 429
    client = WebYtMusicClient(
        fetch=FakeApi(lambda endpoint, body: reply), clock=fake_time.clock, sleep=fake_time.sleep
    )
    assert error_code(lambda: client.search("a")) == "ytmusic_rate_limited"
    fake_time.now += 301
    reply = search_page()
    assert client.search("a").songs == ()


@pytest.mark.parametrize("status", [200, 403, 503])
def test_the_unusual_traffic_page_is_a_block(status: int) -> None:
    calls: list[str] = []

    def fetch(method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, bytes]:
        calls.append(url)
        return status, b"<html>Our systems have detected unusual traffic from your network</html>"

    client = WebYtMusicClient(fetch=fetch, clock=lambda: 0.0, sleep=lambda seconds: None)
    assert error_code(lambda: client.search_songs("x")) == "ytmusic_rate_limited"
    assert len(calls) == 1


def test_requests_above_the_burst_wait() -> None:
    fake_time = FakeTime()
    api = FakeApi(lambda endpoint, body: search_page())
    client = WebYtMusicClient(fetch=api, clock=fake_time.clock, sleep=fake_time.sleep)
    for n in range(REQUEST_BURST):
        client.search_songs(f"song {n}")
    assert fake_time.slept == 0
    for n in range(8):
        client.search_songs(f"more {n}")
    assert fake_time.slept == pytest.approx(2.0)


def test_bulk_requests_leave_room_for_searches() -> None:
    fake_time = FakeTime()
    api = FakeApi(lambda endpoint, body: search_page() if endpoint == "search" else playlist_page([]))
    client = WebYtMusicClient(fetch=api, clock=fake_time.clock, sleep=fake_time.sleep)

    def load(n: int) -> None:
        release = YtmRelease(ALBUM_ID, f"OLAK5uy_{n}", "Album", ("Artist",), "album", None, None)
        client.release_tracks(release)

    for n in range(REQUEST_BURST - BULK_RESERVE):
        load(n)
    assert fake_time.slept == 0
    load(999)
    slept = fake_time.slept
    assert slept > 0
    for n in range(BULK_RESERVE):
        client.search_songs(f"song {n}")
    assert fake_time.slept == slept


# --- radio ----------------------------------------------------------------------------------------------


def test_radio_reads_songs_and_music_videos_but_no_uploads_of_users() -> None:
    page: dict[str, Any] = json.loads(
        (Path(__file__).parent / "data" / "ytmusic_radio.json").read_text("utf-8")
    )
    api = FakeApi(lambda endpoint, body: page)
    radio = client_for(api).radio("HOsxn6IkZ9Q")

    [(endpoint, body, _)] = api.requests
    assert endpoint == "next"
    assert (body["videoId"], body["playlistId"]) == ("HOsxn6IkZ9Q", "RDAMVMHOsxn6IkZ9Q")
    songs = [(song.track.title, song.track.artists, song.track.album, song.is_video) for song in radio.songs]
    assert songs == [
        ("Apostle's Warning", ("Mobb Deep",), "Hell On Earth", False),
        ("The Enemy (feat. Fat Joe)", ("Big L",), "The Big Picture", False),
        # The second line of a music video has its views where a song has the album.
        ("Nichts mit euch zu tun haben", ("Waving The Guns",), None, True),
        ("Licht für dich", ("Estikay", "Sido"), "Licht für dich", False),
    ]
    assert radio.songs[0].track.duration_s == 242
    assert radio.songs[0].track.thumbnail_url == "https://img.test/HOsxn6IkZ9Q/226.jpg"
    assert radio.next == ("next-songs", "fake-visitor")


def test_radio_goes_on_with_the_same_visitor() -> None:
    first: dict[str, Any] = json.loads(
        (Path(__file__).parent / "data" / "ytmusic_radio.json").read_text("utf-8")
    )
    tab = first["contents"]["singleColumnMusicWatchNextResultsRenderer"]["tabbedRenderer"]
    content = tab["watchNextTabbedResultsRenderer"]["tabs"][0]["tabRenderer"]["content"]
    panel = content["musicQueueRenderer"]["content"]["playlistPanelRenderer"]
    more = {"contents": panel["contents"][:1]}

    def reply(endpoint: str, body: dict[str, Any]) -> Reply:
        return {"contents": {}, "continuationContents": {"playlistPanelContinuation": more}}

    api = FakeApi(reply)
    page = client_for(api).radio_page(("next-songs", "fake-visitor"))
    [(_, body, headers)] = api.requests
    assert body["continuation"] == "next-songs"
    assert headers["X-Goog-Visitor-Id"] == "fake-visitor"
    assert [song.track.title for song in page.songs] == ["Apostle's Warning"]
    assert page.next is None


def test_radio_reports_a_block_and_a_changed_format() -> None:
    assert error_code(lambda: client_for(FakeApi(lambda *_: 429)).radio("x")) == "ytmusic_rate_limited"
    assert error_code(lambda: client_for(FakeApi(lambda *_: {})).radio("x")) == "ytmusic_unavailable"


def test_similar_artists_are_the_artist_cards_of_the_page() -> None:
    def card(title: str, browse_id: str) -> dict[str, Any]:
        return {
            "musicTwoRowItemRenderer": {
                "title": runs(title),
                "navigationEndpoint": {"browseEndpoint": {"browseId": browse_id}},
                "thumbnailRenderer": thumbnail(60, 226),
            }
        }

    page = {
        "header": {"musicImmersiveHeaderRenderer": {"title": runs("Daft Punk")}},
        "contents": [card("Discovery", ALBUM_ID), card("Justice", "UC" + "j" * 22), card("A video", "")],
    }
    api = FakeApi(lambda endpoint, body: page)
    client = client_for(api)

    similar = client.similar_artists(ARTIST_ID)

    assert similar.name == "Daft Punk"
    assert [(artist.name, artist.channel_id) for artist in similar.artists] == [("Justice", "UC" + "j" * 22)]
    assert similar.artists[0].thumbnail_url is not None
    client.similar_artists(ARTIST_ID)
    assert len(api.requests) == 1


def test_the_best_songs_of_an_artist() -> None:
    def song(title: str, video_id: str, kind: str = "MUSIC_VIDEO_TYPE_ATV") -> dict[str, Any]:
        item = row(
            runs(title), runs(("Radiohead", ARTIST_ID)), runs("2.4B plays"), runs(("Pablo Honey", ALBUM_ID)),
            video_id=video_id,
        )  # fmt: skip
        item["musicResponsiveListItemRenderer"]["overlay"] = {"musicVideoType": kind}
        return item

    page = {
        "contents": {
            "musicShelfRenderer": {
                "contents": [
                    song("Creep", "zFYEYRcjK2g"),
                    song("Creep (Video)", "XFkzRNyygfk", "MUSIC_VIDEO_TYPE_OMV"),
                ]
            }
        }
    }
    client = client_for(FakeApi(lambda endpoint, body: page))
    (creep,) = client.artist_songs(ARTIST_ID)
    assert (creep.youtube_id, creep.title, creep.artists) == ("zFYEYRcjK2g", "Creep", ("Radiohead",))
    assert (creep.album, creep.duration_s, creep.artist_ids) == ("Pablo Honey", None, (ARTIST_ID,))


MIX_ID = "RDCLAK5uy_nRFKmL13urbE"


def mix_card(title: str, browse_id: str) -> dict[str, Any]:
    return {
        "musicTwoRowItemRenderer": {
            "title": runs(title),
            "navigationEndpoint": {"browseEndpoint": {"browseId": browse_id}},
            "thumbnailRenderer": thumbnail(226),
        }
    }


def test_moods_are_read_in_the_language_of_the_user() -> None:
    def button(title: str, params: str, page: str = "FEmusic_moods_and_genres_category") -> dict[str, Any]:
        endpoint = {"browseEndpoint": {"browseId": page, "params": params}}
        return {"musicNavigationButtonRenderer": {"buttonText": runs(title), "clickCommand": endpoint}}

    def grid(title: str, *items: dict[str, Any]) -> dict[str, Any]:
        header = {"gridHeaderRenderer": {"title": runs(title)}}
        return {"gridRenderer": {"header": header, "items": list(items)}}

    page = {
        "contents": [
            grid(
                "Stimmungen", button("Traurig", "ggMPOg1uX3"), button("Neu", "abcdef", "FEmusic_new_releases")
            ),
            grid("Leer"),
            grid("Genres", button("Rock", "ggMPOg1uX4")),
        ]
    }
    api = FakeApi(lambda endpoint, body: page)
    client = client_for(api)
    groups = client.moods("de")
    assert [(g.title, [(m.title, m.mood_id) for m in g.moods]) for g in groups] == [
        ("Stimmungen", [("Traurig", "ggMPOg1uX3")]),
        ("Genres", [("Rock", "ggMPOg1uX4")]),
    ]
    client.moods("de")
    assert [body["context"]["client"]["hl"] for _, body, _ in api.requests] == ["de"]
    client.moods("en")
    assert len(api.requests) == 2


def test_a_mood_has_only_the_mixes_of_youtube_music() -> None:
    def shelf(title: str, *cards: dict[str, Any]) -> dict[str, Any]:
        header = {"musicCarouselShelfBasicHeaderRenderer": {"title": runs(title)}}
        return {"musicCarouselShelfRenderer": {"header": header, "contents": list(cards)}}

    page = {
        "header": {"musicHeaderRenderer": {"title": runs("Sad")}},
        "contents": [
            shelf("Breakup", mix_card("Burn the photos", f"VL{MIX_ID}"), mix_card("An album", ALBUM_ID)),
            shelf("Community", mix_card("Of somebody", "VLPLabcdefghijk")),
        ],
    }
    mood = client_for(FakeApi(lambda endpoint, body: page)).mood("ggMPOg1uX3", "en")
    assert mood.title == "Sad"
    assert [(g.title, [(m.title, m.mix_id) for m in g.mixes]) for g in mood.groups] == [
        ("Breakup", [("Burn the photos", MIX_ID)])
    ]
    empty = client_for(FakeApi(lambda endpoint, body: {"contents": []}))
    with pytest.raises(YtMusicError) as error:
        empty.mood("ggMPOg1uX3", "en")
    assert error.value.code == "ytmusic_not_found"


def test_a_mix_has_the_songs_of_its_radio() -> None:
    header = {
        "title": runs("Burn the photos"),
        "description": {"musicDescriptionShelfRenderer": {"description": runs("After a breakup.")}},
        "thumbnail": thumbnail(226),
    }
    radio = json.loads((Path(__file__).parent / "data" / "ytmusic_radio.json").read_text())

    def reply(endpoint: str, body: dict[str, Any]) -> Reply:
        if endpoint == "browse":
            assert body["browseId"] == f"VL{MIX_ID}"
            return {"contents": {"musicResponsiveHeaderRenderer": header}}
        assert body["playlistId"] == f"RDAMPL{MIX_ID}"
        return cast(Reply, radio)

    mix = client_for(FakeApi(reply)).mix(MIX_ID, "en")
    assert (mix.title, mix.description) == ("Burn the photos", "After a breakup.")
    assert mix.songs and all(song.youtube_id and song.artists for song in mix.songs)
