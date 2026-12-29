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

## The files on the disk {#names}
::also where are my songs, readable file names, data/music, export music, use files in other programs, library folder

The originals lie as `Artist/Album/01 - Title.flac` in `music` inside the data folder, so other programs can use them, too. Downloads carry title, artist, album and cover as tags. Files that you uploaded keep every byte.

Homejam renames a file when you change its song. Do not change anything there yourself; a [music folder](folders) is made for that. Private songs and cut songs are not there but in `audio`, under a number.

To have them elsewhere, append `:compose.library.yaml` to `COMPOSE_FILE` and set `LIBRARY_FOLDER`. That folder is then not part of the backups of `setup.sh`.

:::note How much space?
Lossless songs exist up to three times: the original, a FLAC for streaming and an AAC copy. With FLAC files the first two are about equal in size.
:::
