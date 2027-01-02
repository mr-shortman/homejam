# The file format of Homejam

What **Settings → Import and export** writes as `.homejam`, and what every Homejam server reads. It is meant to be read by other programs, too:
an ordinary ZIP archive with JSON (UTF-8) in it. `backend/src/homejam/exchange/archive.py` writes and reads it.

| File | Content |
|---|---|
| `homejam.json` | `{"format": "homejam", "version": 1, "created_at", "songs", "playlists"}`, the last two as numbers. An archive without it is not one of Homejam |
| `songs.jsonl` | One song per line, see below |
| `playlists.json` | `[{"id", "name", "description", "created_at", "cover", "songs": [{"song", "added_at"}]}]`, in the order of the playlist |
| `likes.json` | `[{"song", "added_at"}]`, the newest first |
| `plays.jsonl` | One play per line: `{"song", "played_at", "played_ms", "playlist"}`. `playlist` is the `id` of the playlist it came from |
| `favorites.json` | `{"albums": [{"artist", "title", "added_at"}], "artists": [{"name", "added_at"}]}` |
| `settings.json` | Settings of the account, as in the table `users` |
| `radio.json` | What the user did with songs of the radio: `[{"youtube_id", "seed_id", "result", "played_ms", "updated_at"}]` |
| `heard.jsonl` | What was heard in other apps before, also songs that are not in the library, one per line: `{"title", "artist", "album", "youtube_id", "months": {"2024-05": 12}}`. The same play may be in `plays.jsonl` |
| `covers/…jpg` | Pictures of songs and playlists |
| `audio/…` | The songs as FLAC or M4A files without tags, when the export has them |

Only the first file is required. `song` is always the `id` of a line in `songs.jsonl`. Times are UTC, like `2026-12-31T18:00:00Z`. A field without a value is
left out.

## A song

```json
{"id": 1, "title": "One More Time", "artists": ["Daft Punk", "Romanthony"], "album": "Discovery", "track": 1, "year": 2001,
 "duration_ms": 320000, "isrc": "GBDUW0000053", "added_at": "2026-12-24T10:00:00Z",
 "source": {"type": "youtube", "id": "A2VpR8HahKc", "title": "One More Time", "channel": "Daft Punk - Topic"},
 "audio": "audio/Daft Punk/Discovery/01 - One More Time.m4a", "cover": "covers/A2VpR8HahKc.jpg"}
```

- `title` and `artists` are needed, except when the source is a link. The first artist is the one the song is sorted under.
- `album_artist` only when it is not the first artist, `disc` only from the second one on. `recording_id` is the id on MusicBrainz.
- `source.type` is `youtube` (`id`), `soundcloud` (`url`) or `file` for songs somebody uploaded. The name of an uploaded file is not in the export.
  `source.cut_ms` is `[start, end]` when only a
  part of the audio is the song; the end is null when it goes on until the end. Audio in the archive is cut already.
- `collected` is false for a song that is only there because it was heard. It is not added to a library.
- `audio` and `cover` name files of the archive, below `audio/` and `covers/`.

## Limits

A server takes up to 200,000 songs from one file, and 1,000,000 songs, places in playlists and plays together. A line has at most 256 KB, each of the
other JSON files 96 MB and six million values. What a file says about a song is not trusted: audio from an archive only becomes the user's own new song, or replaces a failed
download of the same user.

## Other versions

Whoever reads the format ignores fields and files it does not know. So new ones need no new `version`. That number only grows when an older
server would misunderstand a file; it then refuses it.
