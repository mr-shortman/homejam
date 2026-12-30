---
title: Audio quality
description: What is lossless, how to get better sound, and where the original files are.
also: sound quality, lossless, flac streaming, bitrate, better sound, hifi
---
::apps web, desktop

[[Downloads → Audio quality]] lists your library with the songs you have listened to longest first, and says how good the source of each one is.

## What you hear {#playback}
::also which format, aac or flac, stream quality, offline quality, speaker quality

| Where | Format |
|---|---|
| Browser, desktop and phones, online | FLAC when the source is lossless, otherwise AAC |
| Downloads for offline, parties, speakers | always AAC, because every device can play it |

What comes from YouTube is never lossless. For that you need your own files, CDs or a music folder. Converting an MP3 to FLAC does not bring back what is missing.

When the server has little upload bandwidth left, it may send AAC for a new stream. A [node](nodes#delivery) can take over some streams. You can [choose a preferred source](nodes#source) on each device.

## Replace a song with a better file {#replace}
::also upgrade quality, replace mp3 with flac, better version, proposals, compare files

1. Drop the files on the page [[Audio quality]], or put them into the [inbox](folders#inbox).
2. Homejam compares them with the library, by their MusicBrainz id or by artist, title and length.
3. Check that it is the same recording, not another edition, and press [[Replace audio]].

Likes, playlists and history stay. The change counts for everybody and removes a [cut](edit-songs#cut). [[Skip]] throws away only the proposed file.

## Original unknown {#unknown}
::also unknown quality, restore original, no measurements, old songs

"Unknown" means that Homejam has no measurements, usually because the song was imported a long time ago and only the AAC copy exists. If you still have the exact file you once uploaded, add it, and [[Restore original]] brings it back.

[[Find recording]] in the details of a song asks MusicBrainz which recording it is. Only the ISRC, or title and artist, leave your server for that, never the sound.

## The files on disk {#names}
::also where are my songs, readable file names, data/music, export music, library folder, one file per song

Homejam stores shared downloads, uploads and CDs in `music/` under the data folder or `HOMEJAM_MEDIA`. Other players can read files such as `Artist/Album/01 - Title.flac`. Homejam adds the title, artist, album and cover to downloads. Opus files get no cover. Uploads keep their original tags and contents.

:::warning This may be the only copy
Edit songs in Homejam. It renames the files for you. If you want to manage the files yourself, use a read-only [music folder](folders).
:::

Private songs, the full recordings of cut songs and playback copies stay in `audio/`. This also includes older uploads for which only a playback copy survives.

To use another disk, append `:compose.library.yaml` to `COMPOSE_FILE` and set `LIBRARY_FOLDER` to a separate folder owned by user 1000. Keep it separate from the read-only music folders. All three [backup methods](backup#contents) include it.

Homejam can stream FLAC and compatible AAC straight from the original, omitting tags and artwork. See [when it makes a copy](folders#aac) and [what happens to older files during an update](updates#storage).
