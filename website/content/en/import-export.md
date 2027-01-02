---
title: Import and export
description: Take your music, playlists and history to another Homejam or another app, and bring them from there.
also: import, export, backup of my data, move to another app, transfer playlists, homejam file, m3u, csv, rekordbox, itunes, last.fm, listenbrainz, google takeout
---
[[Settings → Import and export]] in the browser or the desktop app. Everybody can do this with their own data. To move a whole server, use [merge two servers](merge-servers) or a [backup](backup).

## Import a file {#import}
::also import playlist, m3u import, csv import, spotify data, youtube music takeout, itunes library, rekordbox import, scrobbles import, tunemymusic, soundiiz

1. [[Choose a file]]. Homejam finds out by itself what it is.
2. Tick what you want. Every playlist says how many of its songs you have already.
3. [[Import]].

Songs that are in the library stand in their playlists at once. The others are searched for on YouTube Music, and you [check the matches](spotify#review) before anything is downloaded. After that they go to their places between the others.

| From | File | What it brings |
|---|---|---|
| Homejam | `.homejam` | Everything, also the songs themselves when the export has them |
| Spotify | the ZIP archive with [your data](https://www.spotify.com/account/privacy/), or a CSV from [Exportify](https://exportify.net) | Playlists, liked songs, favorites, history |
| YouTube Music | the ZIP archive of [Google Takeout](https://takeout.google.com). Choose JSON for the history | Playlists, library, history. These songs need no search |
| Other services | CSV from TuneMyMusic or Soundiiz | Playlists, liked songs |
| iTunes, Apple Music, rekordbox | the XML file of the library | Playlists, the songs of the library |
| Last.fm, ListenBrainz | CSV or `.scrobbler.log`, the ZIP export of ListenBrainz | History |
| Players | M3U, XSPF, JSPF | Playlists |

A ZIP archive with several of these files works as well.

Plays of songs in your library join your history. Import the file again when you have more of them: nothing is counted twice.

**Playlists with the same name** get the new songs. If you would rather have a second one, choose [[Make new ones]].

## Your history from Spotify {#history}
::also spotify history, listening history, extended streaming history, better recommendations, endsong, streaming history json

Homejam learns from it what you like. Songs you don't have count as well: nothing is downloaded for them, but your [mixes and suggestions](explore#lists) get better.

1. Open [Spotify's privacy page](https://www.spotify.com/account/privacy/) and request the **extended streaming history**. It has everything you ever heard and takes up to 30 days. The account data comes sooner, but only has the last year.
2. Spotify sends you an e-mail with a ZIP archive. Don't unpack it.
3. Import it as described above and leave [[What you heard]] ticked.
4. Choose [[See your mixes]].

Other histories, for example from Last.fm, work the same way. Homejam only remembers how often you heard a song in which month. Nobody else sees it. To delete it, open [[Settings → Account]] and use [[Heard in other apps]].

## Export {#export}
::also export library, export playlist, download playlist with songs, usb stick, dj software, serato, traktor, scrobble to last.fm

1. Choose the format.
2. Tick the playlists and what else should be in the file.
3. [[Export]]. The browser downloads the file.

| Format | For |
|---|---|
| Homejam | Another Homejam, or as your own copy of everything. [The format is open](https://github.com/mr-shortman/homejam/blob/main/docs/homejam-format.md) |
| M3U, XSPF | VLC, car radios and other players |
| CSV | TuneMyMusic, Soundiiz, spreadsheets |
| JSPF, ListenBrainz | Playlists and history for ListenBrainz |
| rekordbox, iTunes | DJ software, Music on the Mac |
| Last.fm, Scrobbler | History as a table or as `.scrobbler.log` |

### With or without the songs {#audio}
::also export with audio, export mp3 files, export flac, songs missing after import

- [[Without]]: a small file. Another Homejam downloads the songs again. Songs that somebody [uploaded](own-files) exist only on this server, so they are searched for on YouTube Music there.
- [[AAC, small]] and [[Best quality]]: the songs are in a ZIP archive, with title, artist and cover for other programs. That can be many gigabytes.

For rekordbox and iTunes also enter the [[Folder on your computer]] where you will unpack the archive. These programs look for the songs there.

Songs that others keep [private](private) are never in your file.
