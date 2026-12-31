"""Files of other apps: what is read from them, and that they read what is written here."""

import io
import json
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

import pytest

from homejam.errors import AppError
from homejam.exchange import archive as archives
from homejam.exchange import dj, listens, model, playlist_files
from homejam.exchange.archive import ZipStream, open_archive, write_texts
from homejam.exchange.model import Collection, Entry, Named, Play, Song, SongList
from homejam.exchange.reading import read_file

VIDEO = "dQw4w9WgXcQ"
OTHER_VIDEO = "9bZkp7q19f0"
SPOTIFY = "4uLU6hMCjMI75M1A2tKUQC"
RECORDING = "8f3471b5-7e6a-48da-86a9-c1c07a0f47ae"
DATE = datetime(2024, 5, 6, 7, 8, 9)


def read(tmp_path: Path, name: str, content: str | bytes | dict[str, Any] | list[Any]) -> Collection:
    file = tmp_path / "file"
    if isinstance(content, dict | list):
        content = json.dumps(content)
    file.write_bytes(content.encode() if isinstance(content, str) else content)
    return read_file(file, name)


def archive(members: dict[str, Any]) -> bytes:
    file = io.BytesIO()
    with zipfile.ZipFile(file, "w") as packed:
        for name, content in members.items():
            packed.writestr(name, content if isinstance(content, str) else json.dumps(content))
    return file.getvalue()


def names(entries: list[Entry]) -> list[tuple[str, tuple[str, ...]]]:
    return [(entry.song.title, entry.song.artists) for entry in entries]


def sample() -> SongList:
    first = Song(
        'Weird, "quoted" & <title>',
        ("Tyler, The Creator", "Zoë"),
        "Album 1",
        track_number=1003,
        year=2019,
        duration_ms=215_000,
        isrc="USRC17607839",
        recording_id=RECORDING,
        youtube_id=VIDEO,
        added_at=DATE,
        collected=True,
    )
    second = Song("Song - Live", ("AC/DC",), duration_ms=61_000, added_at=DATE, collected=True)
    return SongList("Été / Mix", [Entry(first, DATE), Entry(second, DATE)], "Für den Sommer")


# --- both directions --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("suffix", "write"),
    [
        ("m3u8", playlist_files.write_m3u),
        ("csv", playlist_files.write_csv),
        ("xspf", playlist_files.write_xspf),
        ("jspf", playlist_files.write_jspf),
    ],
)
def test_playlist_comes_back(tmp_path: Path, suffix: str, write: Any) -> None:
    item = sample()
    content = b"".join(write(item, lambda song: f"Music/{song.title}.m4a"))
    found = read(tmp_path, f"Été.{suffix}", content)
    assert [entry.song.title for entry in found.lists[0].entries] == [e.song.title for e in item.entries]
    assert found.lists[0].entries[0].song.artists == ("Tyler, The Creator", "Zoë")
    assert found.lists[0].entries[0].song.duration_ms == 215_000
    assert found.lists[0].entries[0].song.album == "Album 1"
    assert found.lists[0].name == ("Été" if suffix == "csv" else "Été / Mix")
    if suffix != "m3u8":
        assert found.songs[0].youtube_id == VIDEO
        assert found.songs[1].youtube_id is None
    if suffix in ("csv", "jspf"):
        assert found.lists[0].entries[0].added_at == DATE


@pytest.mark.parametrize("write", [dj.write_rekordbox, dj.write_itunes])
def test_library_of_other_programs_comes_back(tmp_path: Path, write: Any) -> None:
    item = sample()
    songs = [entry.song for entry in item.entries]
    content = b"".join(write(songs, [item], lambda song: "Music/a b#1.m4a", "C:\\Users\\Zoë\\"))
    assert b"file://localhost/C:/Users/Zo%C3%AB/Music/a%20b%231.m4a" in content
    found = read(tmp_path, "library.xml", content)
    assert names(found.lists[0].entries) == names(item.entries)
    assert found.songs[0].track_number == 1003
    assert found.songs[0].year == 2019
    assert found.songs[0].duration_ms == 215_000
    assert all(song.collected for song in found.songs)


def test_plays_come_back(tmp_path: Path) -> None:
    song = sample().entries[0].song
    plays = [Play(song, DATE, 200_000), Play(song, datetime(2025, 1, 1), 100_000)]
    log = read(tmp_path, ".scrobbler.log", b"".join(listens.write_scrobbler_log(plays)))
    table = read(tmp_path, "scrobbles.csv", b"".join(listens.write_scrobbles(plays)))
    packed = {name: b"".join(lines).decode() for name, lines in listens.write_listens(plays)}
    assert list(packed) == ["listens/2024/5.jsonl", "listens/2025/1.jsonl"]
    brainz = read(tmp_path, "export.zip", archive(packed))
    for found in (log, table, brainz):
        assert sorted(play.played_at for play in found.plays) == [DATE, datetime(2025, 1, 1)]
        assert found.songs[0].title == song.title
        assert found.songs[0].recording_id == RECORDING
        assert len(found.songs) == 1
    assert brainz.songs[0].youtube_id == VIDEO
    assert (log.format, table.format, brainz.format) == ("lastfm", "lastfm", "listenbrainz")


def test_homejam_archive_comes_back(tmp_path: Path) -> None:
    item = sample()
    item.key, item.created_at = "7", DATE
    first, second = (entry.song for entry in item.entries)
    first.cut = (1000, None)
    second.soundcloud_url = "https://soundcloud.com/a/b"
    heard = Song("Only heard", ("Somebody",))
    found = Collection("homejam", songs=[first, second, heard], lists=[item], likes=[Entry(second, DATE)])
    found.plays = [Play(heard, DATE, 40_000, "7")]
    found.albums, found.artists = [Named("AC/DC", "Album", DATE)], [Named("AC/DC", None, DATE)]
    found.settings, found.radio = {"crossfade_s": 3}, [{"youtube_id": VIDEO, "result": "kept"}]
    stream = ZipStream()
    data = b"".join((*write_texts(stream, found, DATE), *stream.close()))
    back = read(tmp_path, "x.homejam", data)
    for before, after in zip(found.songs, back.songs, strict=True):
        assert vars(before) == vars(after)
    assert (back.lists[0].name, back.lists[0].description, back.lists[0].created_at) == (
        item.name,
        item.description,
        DATE,
    )
    assert [entry.song for entry in back.lists[0].entries] == back.songs[:2]
    assert back.likes[0].song is back.songs[1]
    assert (back.plays[0].song, back.plays[0].list_key) == (back.songs[2], "7")
    assert vars(back.albums[0]) == vars(found.albums[0])
    assert (back.settings, back.radio) == (found.settings, found.radio)


def test_newer_or_foreign_archive_is_refused(tmp_path: Path) -> None:
    with pytest.raises(AppError) as newer:
        read(tmp_path, "a.homejam", archive({"homejam.json": {"format": "homejam", "version": 2}}))
    assert newer.value.code == "exchange_too_new"
    with pytest.raises(AppError) as foreign:
        read(tmp_path, "a.zip", archive({"homejam.json": {"version": 1}}))
    assert foreign.value.code == "exchange_unreadable"


def test_paths_in_an_archive_stay_in_their_folders(tmp_path: Path) -> None:
    line = {"id": 1, "title": "T", "artists": ["A"], "audio": "../../etc/passwd", "cover": "homejam.json"}
    members = {
        "homejam.json": {"format": "homejam", "version": 1},
        "songs.jsonl": line,
        "../../etc/passwd": "x",
    }
    song = read(tmp_path, "a.homejam", archive(members)).songs[0]
    assert (song.audio, song.cover) == (None, None)


# --- M3U, CSV and XML from elsewhere ------------------------------------------------------------------------


def test_m3u_without_infos_uses_the_names_of_the_files(tmp_path: Path) -> None:
    content = (
        "#EXTM3U\r\nC:\\Music\\Daft Punk\\Discovery\\01 - One More Time.mp3\r\n"
        "/home/me/Moby - Porcelain.flac\r\n"
        f'https://youtu.be/{VIDEO}\r\n#EXTINF:-1 tvg-id="x",Queen - Jealousy\r\nfile:///a/b%20c.mp3\r\n'
    )
    found = read(tmp_path, "Alt.m3u", content.encode("cp1252"))
    assert names(found.lists[0].entries) == [
        ("One More Time", ("Daft Punk",)),
        ("Porcelain", ("Moby",)),
        ("", ()),
        ("Jealousy", ("Queen",)),
    ]
    assert found.songs[0].album == "Discovery"
    assert found.songs[2].youtube_id == VIDEO
    assert found.lists[0].name == "Alt"


def test_exportify(tmp_path: Path) -> None:
    content = (
        "\ufeffTrack URI,Track Name,Artist URI(s),Artist Name(s),Album Name,Track Duration (ms),Added At\n"
        f'spotify:track:{SPOTIFY},One,,"A,B",Album,1000,2024-05-06T07:08:09Z\n'
    )
    found = read(tmp_path, "liked_songs.csv", content)
    assert found.lists == []
    assert names(found.likes) == [("One", ("A", "B"))]
    assert (found.likes[0].added_at, found.songs[0].spotify_id) == (DATE, SPOTIFY)


def test_tunemymusic_has_several_lists_in_one_file(tmp_path: Path) -> None:
    content = (
        "Track name,Artist name,Album,Playlist name,Type,ISRC,Spotify - id\n"
        f"One,A,X,Party,Playlist,USRC17607839,{SPOTIFY}\nTwo,B,,Chill,Playlist,,\n"
        "Three,C,,,Favorite,,\n,D,Album D,,Album,,\n,E,,,Artist,,\n"
    )
    found = read(tmp_path, "My Library.csv", content)
    assert [(item.name, len(item.entries)) for item in found.lists] == [("Party", 1), ("Chill", 1)]
    assert names(found.likes) == [("Three", ("C",))]
    assert (found.albums[0].artist, found.albums[0].album, found.artists[0].artist) == ("D", "Album D", "E")


def test_csv_with_other_separators(tmp_path: Path) -> None:
    found = read(tmp_path, "x.csv", "title;artist;duration\nOne;Tyler, The Creator;3:35\n")
    assert names(found.lists[0].entries) == [("One", ("Tyler, The Creator",))]
    assert found.songs[0].duration_ms == 215_000


def test_itunes_leaves_out_its_own_lists(tmp_path: Path) -> None:
    import plistlib

    library = {
        "Tracks": {
            "1": {"Track ID": 1, "Name": "One", "Artist": "A", "Loved": True},
            "2": {"Track ID": 2, "Name": "Cast", "Artist": "P", "Podcast": True},
        },
        "Playlists": [
            {"Name": "Library", "Master": True, "Playlist Items": [{"Track ID": 1}]},
            {"Name": "Music", "Distinguished Kind": 4, "Playlist Items": [{"Track ID": 1}]},
            {"Name": "Mine", "Playlist Items": [{"Track ID": 1}, {"Track ID": 2}]},
        ],
    }
    found = read(tmp_path, "Library.xml", plistlib.dumps(library))
    assert [(item.name, len(item.entries)) for item in found.lists] == [("Mine", 1)]
    assert names(found.likes) == [("One", ("A",))]


def test_rekordbox_folders_become_names(tmp_path: Path) -> None:
    root = ElementTree.fromstring(
        '<DJ_PLAYLISTS Version="1.0.0"><COLLECTION><TRACK TrackID="1" Name="One" Artist="A" TotalTime="5" '
        'Location="file://localhost/C:/a.mp3"/></COLLECTION><PLAYLISTS><NODE Type="0" Name="ROOT">'
        '<NODE Type="0" Name="Club"><NODE Type="1" Name="Late" KeyType="1"><TRACK Key="file://localhost/C:/a.mp3"/>'
        "</NODE></NODE></NODE></PLAYLISTS></DJ_PLAYLISTS>"
    )
    found = read(tmp_path, "rekordbox.xml", ElementTree.tostring(root))
    assert [(item.name, len(item.entries)) for item in found.lists] == [("Club / Late", 1)]


# --- Spotify, Google, Last.fm -------------------------------------------------------------------------------


def test_spotify_data(tmp_path: Path) -> None:
    uri = f"spotify:track:{SPOTIFY}"
    track = {"trackName": "One", "artistName": "A", "albumName": "X", "trackUri": uri}
    folder = "Spotify Account Data"
    members = {
        f"{folder}/YourLibrary.json": {
            "tracks": [{"artist": "A", "album": "X", "track": "One", "uri": uri}],
            "albums": [{"artist": "A", "album": "X", "uri": "spotify:album:1"}],
            "shows": [],
            "artists": [{"name": "A", "uri": "spotify:artist:1"}],
        },
        f"{folder}/Playlist1.json": {
            "playlists": [
                {
                    "name": "Mine",
                    "lastModifiedDate": "2024-05-06",
                    "description": "Hi",
                    "items": [
                        {"track": track, "episode": None, "localTrack": None, "addedDate": "2024-05-06"},
                        {"track": None, "episode": {"episodeName": "E"}, "addedDate": "2024-05-06"},
                    ],
                }
            ]
        },
        f"{folder}/StreamingHistory_music_0.json": [
            {"endTime": "2024-05-06 07:08", "artistName": "A", "trackName": "One", "msPlayed": 100_000},
            {"endTime": "2024-05-06 07:09", "artistName": "A", "trackName": "One", "msPlayed": 5_000},
        ],
        f"{folder}/Streaming_History_Audio_2020-2021_1.json": [
            {
                "ts": "2021-05-06T07:08:09Z",
                "ms_played": 100_000,
                "master_metadata_track_name": "One",
                "master_metadata_album_artist_name": "A",
                "master_metadata_album_album_name": "X",
                "spotify_track_uri": uri,
            }
        ],
        f"{folder}/Payments.json": {"creation_date": "2020"},
    }
    found = read(tmp_path, "my_spotify_data.zip", archive(members))
    assert found.format == "spotify"
    assert [(item.name, item.description, len(item.entries)) for item in found.lists] == [("Mine", "Hi", 1)]
    assert len(found.likes) == len(found.albums) == len(found.artists) == 1
    assert found.likes[0].song is found.lists[0].entries[0].song
    assert [play.played_at for play in found.plays] == [
        datetime(2024, 5, 6, 7, 8),
        datetime(2021, 5, 6, 7, 8, 9),
    ]


def test_takeout_in_german(tmp_path: Path) -> None:
    folder = "Takeout/YouTube und YouTube Music"
    members = {
        f"{folder}/Playlists/Party-Videos.csv": (
            f"Video-ID,Zeitstempel der Erstellung des Playlist-Videos\n{VIDEO},2024-05-06T07:08:09+00:00\n"
        ),
        f"{folder}/Playlists/Playlists.csv": "Playlist-ID,Titel\nPL123456789012345678,Party\n",
        f"{folder}/Musik/Musikmediathek-Titel.csv": (
            f"Video-ID,Songtitel,Albumtitel,Name des Künstlers 1,Name 2\n{OTHER_VIDEO},One,X,A,B\n"
        ),
        f"{folder}/Verlauf/Wiedergabeverlauf.json": [
            {
                "header": "YouTube Music",
                "title": "Two angesehen",
                "titleUrl": f"https://music.youtube.com/watch?v={VIDEO}",
                "subtitles": [{"name": "C - Topic", "url": "x"}],
                "time": "2024-05-06T07:08:09.123Z",
            },
            {
                "header": "YouTube",
                "title": "Some video angesehen",
                "titleUrl": "https://www.youtube.com/watch?v=aaaaaaaaaaa",
                "time": "2024-05-06T07:08:09Z",
            },
        ],
    }
    found = read(tmp_path, "takeout.zip", archive(members))
    assert found.format == "takeout"
    assert [(item.name, item.entries[0].added_at) for item in found.lists] == [("Party", DATE)]
    # The history knows the name of the video in the playlist.
    songs = {song.youtube_id: song for song in found.songs}
    assert set(songs) == {VIDEO, OTHER_VIDEO}
    assert (songs[VIDEO].title, songs[VIDEO].artists, songs[VIDEO].collected) == ("Two", ("C",), False)
    assert (songs[OTHER_VIDEO].artists, songs[OTHER_VIDEO].collected) == (("A", "B"), True)
    assert len(found.plays) == 1


def test_last_fm(tmp_path: Path) -> None:
    bare = read(tmp_path, "me.csv", '"A","X","One","04 Jan 2021, 10:11"\n"A","X","Two","04 Jan 2021 10:15"\n')
    assert [play.song.title for play in bare.plays] == ["One", "Two"]
    header = "uts,utc_time,artist,artist_mbid,album,album_mbid,track,track_mbid\n"
    loved = read(tmp_path, "lovedtracks-me-1.csv", header + f"1714979289,x,A,,X,,One,{RECORDING}\n")
    assert (names(loved.likes), loved.plays) == ([("One", ("A",))], [])
    track = {"artist": {"#text": "A", "mbid": ""}, "name": "One", "album": {"#text": "X"}}
    pages = [[{**track, "date": {"uts": "1714979289"}}, {**track, "@attr": {"nowplaying": "true"}}]]
    assert [play.played_at for play in read(tmp_path, "x.json", pages).plays] == [DATE]


# --- what is no music ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "content", "code"),
    [
        ("a.txt", b"hello world", "exchange_unknown_format"),
        ("a.png", b"\x89PNG\r\n\x1a\n\0\0\0", "exchange_unknown_format"),
        ("a.json", b'{"a": 1}', "exchange_unknown_format"),
        ("a.json", b'{"a": ', "exchange_unreadable"),
        ("a.xml", b"<a", "exchange_unreadable"),
        ("a.xml", b"<html/>", "exchange_unknown_format"),
        ("a.m3u", b"#EXTM3U\n", "exchange_empty"),
        ("a.csv", b"title,artist\n", "exchange_empty"),
        ("a.zip", archive({"readme.md": "x"}), "exchange_unknown_format"),
        ("a.zip", archive({"a.csv": "title,artist\nOne,A\n"})[:-30], "exchange_unknown_format"),
    ],
    # The contents would be the names of the tests.
    ids=range(10),
)
def test_other_files_are_refused(tmp_path: Path, name: str, content: bytes, code: str) -> None:
    with pytest.raises(AppError) as error:
        read(tmp_path, name, content)
    assert error.value.code == code


def test_entities_do_not_grow(tmp_path: Path) -> None:
    levels = "".join(f'<!ENTITY e{level} "{f"&e{level - 1};" * 10}">' for level in range(1, 10))
    bomb = f'<!DOCTYPE x [<!ENTITY e0 "{"a" * 1000}">{levels}]><playlist><title>&e9;</title></playlist>'
    with pytest.raises(AppError) as error:
        read(tmp_path, "a.xspf", bomb)
    assert error.value.code == "exchange_unreadable"


def test_titles_are_no_formulas(tmp_path: Path) -> None:
    titles = (
        "=1+2",
        "@SUM(A1)",
        "-1+cmd|' /C calc'!A0",
        "- Intro",
        "+44",
        "'=quoted",
        "+3+4",
        "-6/5",
        "+A17",
        "- bc 8",
    )
    songs = [Song(title, ("=A",), "=B") for title in titles]
    table = b"".join(playlist_files.write_csv(SongList("x", [Entry(song) for song in songs]), str))
    assert (
        b"\n=" not in table
        and b",=" not in table
        and b"\n+44," in table
        and b"\n+A17" not in table
        and b"\n- Intro," in table
    )
    found = read(tmp_path, "x.csv", table)
    assert [song.title for song in found.songs] == list(titles)
    assert (found.songs[0].artists, found.songs[0].album) == (("=A",), "=B")
    scrobbles = b"".join(listens.write_scrobbles([Play(songs[0], DATE)]))
    assert b",=" not in scrobbles
    assert read(tmp_path, "y.csv", scrobbles).songs[0].title == "=1+2"


def test_archive_with_files_of_several_apps(tmp_path: Path) -> None:
    playlist = {
        "playlists": [{"name": "First", "items": [{"track": {"trackName": "One", "artistName": "A"}}]}]
    }
    packed = tmp_path / "x.zip"
    with zipfile.ZipFile(packed, "w") as file:
        file.writestr("Playlist1.json", json.dumps(playlist))
        file.writestr("Second.csv", "Track Name,Artist Name\nTwo,B\n")
        # Of another app, with a name that Spotify uses.
        third = {"title": "Third", "track": [{"title": "Three", "creator": "C"}]}
        file.writestr("Playlist.json", json.dumps({"playlist": third}))
    found = read_file(packed, "x.zip")
    assert (found.format, [item.name for item in found.lists]) == ("mixed", ["First", "Third", "Second"])


def test_cuts_of_one_mix_stay_apart() -> None:
    found = Collection("homejam")
    url = "https://soundcloud.com/a/mix"
    for cut in ((0, 1000), (1000, 2000), (0, 1000)):
        found.add(Song("Mix", ("A",), soundcloud_url=url, cut=cut))
    assert [song.cut for song in found.songs] == [(0, 1000), (1000, 2000)]


def test_too_much_in_a_small_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(model, "MAX_SONGS", 10)
    table = "Track Name,Artist Name\n" + "".join(f"Song {number},A\n" for number in range(20))
    for name, content in (("x.csv", table.encode()), ("x.zip", archive({"x.csv": table}))):
        with pytest.raises(AppError) as error:
            read(tmp_path, name, content)
        assert error.value.code == "too_large"


def test_archive_with_too_many_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data = archive({f"{number}.csv": "x" for number in range(50)})
    monkeypatch.setattr(archives, "_MAX_DIRECTORY", 1000)
    # Before Python has read the list.
    monkeypatch.setattr(archives.zipfile, "ZipFile", None)
    with pytest.raises(AppError) as error:
        read(tmp_path, "x.zip", data)
    assert error.value.code == "exchange_unreadable"


def test_the_list_of_a_large_archive_is_measured(tmp_path: Path) -> None:
    """Beyond 65,535 files the end of an archive has other fields."""
    packed = tmp_path / "x.zip"
    with zipfile.ZipFile(packed, "w") as file:
        for number in range(66_000):
            file.writestr(f"{number}", b"")
    size = packed.stat().st_size
    length = archives._directory_bytes(packed)
    assert size * 0.4 < length < size
    # Something before the archive, like the program that unpacks it.
    behind = tmp_path / "y.zip"
    behind.write_bytes(b"x" * 100_000 + packed.read_bytes())
    assert archives._directory_bytes(behind) == length
    with open_archive(packed) as opened:
        assert len(opened.members) == 66_000


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("x.json", b"[" + b"{}," * 200 + b"{}]"),
        ("x.xml", b"<DJ_PLAYLISTS>" + b"<a/>" * 200 + b"</DJ_PLAYLISTS>"),
        ("x.xml", b"<!DOCTYPE plist><plist>" + b"<a/>" * 200 + b"</plist>"),
        ("x.csv", b"Track Name,Artist Name,Album,Type\n" + b",A,B,artist\n" * 20),
    ],
)
def test_many_small_things(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str, content: bytes
) -> None:
    for module in (archives, dj, playlist_files):
        monkeypatch.setattr(module, "MAX_VALUES", 50)
    monkeypatch.setattr(model, "MAX_RECORDS", 10)
    with pytest.raises(AppError) as error:
        read(tmp_path, name, content)
    assert error.value.code == "too_large"


def test_a_line_that_is_too_long(tmp_path: Path) -> None:
    def listen(title: str, **info: Any) -> str:
        track = {"track_name": title, "artist_name": "A", "additional_info": info}
        return json.dumps({"listened_at": 1_700_000_000, "track_metadata": track})

    lines = [listen("One"), listen("Long", tags=["x"] * 100_000), listen("Two")]
    found = read(tmp_path, "listens.jsonl", "\n".join(lines))
    assert [play.song.title for play in found.plays] == ["One", "Two"]
