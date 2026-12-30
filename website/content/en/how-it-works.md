---
title: How it works inside
description: For the curious, what happens between a tap and the sound.
also: technology, architecture, internals, tech stack, under the hood
---
You need none of this to use Homejam. The full story with all decisions is in [architecture.md](https://github.com/mr-shortman/homejam/blob/main/docs/architecture.md).

## The way of a song {#song}
::also download process, formats, aac flac conversion, what happens on import

::songway

1. **yt-dlp** loads the audio, or your file arrives.
2. Homejam keeps the **original** of an upload. [Moving songs to nodes](nodes#space) can later remove the local files, including the original.
3. **ffmpeg** measures loudness. Homejam streams FLAC and compatible AAC directly. For lossless songs it usually [makes an AAC copy](folders#aac) only when a device needs one.
4. The cover is saved, and its main color is measured. That is the color the app takes on.
5. All apps hear of it at once through the open connection.

## One queue, many devices {#sync}
::also synchronization, events, sse, session, conflict

The server holds the only valid state of your playback. An app does what you tap at once and tells the server. If another device was faster, the app takes the new state and repeats your tap once. Every app has one open connection (`/api/events`) through which changes arrive in a moment. Playing itself is an ordinary download of a file that can start anywhere.

## Parties in time {#party}
::also party synchronization, clock, how do parties stay in sync

The server is the clock. It says at which moment a song begins, and every speaker compares itself with that several times per second. Small differences are closed by playing 2 percent faster or slower for a while, which nobody hears. Large ones by a jump.

## Search by sound {#sound}
::also mulan, moss-music, embeddings, vectors, fingerprint, ai

The analyzer turns every song into a long row of numbers, a fingerprint of its sound. The model **MuQ-MuLan** does the same with texts, so that a text and a song that fit lie close together. With a graphics card **MOSS-Music** also writes a short text about each song, which knows moods and lyrics better. The server compares both.

## What it is made of {#stack}
::also python, fastapi, postgresql, sqlite, react, electron, swift, kotlin, programming language

| Part | Built with |
|---|---|
| Server | Python, FastAPI, PostgreSQL, ffmpeg, yt-dlp |
| Portable database snapshots and transfers | SQLite |
| Bridge and analyzer | Python |
| Node and encrypted backups | Python, restic |
| Web app | React, TypeScript, Vite |
| Desktop app | Electron around the web app |
| Android app | Kotlin, Compose, Media3 |
| iPhone app | Swift, SwiftUI |

The Homejam application runs in one process. It is designed for a household and a circle of friends. PostgreSQL runs separately.

## The data folder {#data}
::also folder structure, homejam.db, what is in data, database file

| Path | What it is |
|---|---|
| `postgres/18/` | Local PostgreSQL database with accounts, song details, playlists and history |
| `homejam.db` | SQLite file waiting for [import into an empty database](database#upgrade) |
| `music/` | [Songs with readable names](quality#names) |
| `audio/` | Copies for playing, private and cut songs |
| `covers/` | Pictures |
| `backups/` | The last 7 snapshots of the database |
| `backup.key` | Key to the [node backups](backup#nodes). Keep a copy off the server |
| `models/` | Text part of the search by sound |
| `apps/` | The Android app that the server hands out |
| `cookies.txt` | Cookies for YouTube, if there are any |
