---
title: Follow your downloads
description: What is loading, what needs you, and what to do when something fails.
also: imports, download page, progress, download queue, arrow with number
---
The arrow at the top of the web app opens [[Downloads]]. A number next to it says how many songs are loading, a dot means that something needs you.

## The page {#page}
::also needs you, loading, done, archive

| Part | What is there |
|---|---|
| [[Needs you]] | Matches of Spotify to review, uploads that wait, imports with failed songs |
| [[Loading]] | What is on its way, with progress |
| [[Done]] | Finished ones. After a day they move to the archive by themselves |
| [[Archive]] | Everything from before. [[Clear archive]] deletes the entries, never the loaded songs |

## Stop, retry, delete {#actions}
::also cancel download, stop import, try again, delete import, retry failed

- **[[Stop]]** keeps songs that are loaded. The others disappear from the library again.
- **[[Try again]]** loads only what failed.
- **[[Delete]]** removes the entry. Songs that never loaded go with it, loaded ones stay.

## Why is it slow? {#pace}
::also slow downloads, pause between downloads, speed up, rate limit, 7 seconds, stuck, hangs

On purpose. About 7 seconds lie between two downloads, because YouTube blocks servers that ask too often. A hundred songs take about 12 minutes. After a rest the first three start at once, and single songs go before albums and playlists.

If YouTube limits the server all the same, everything waits: 15 minutes, then 30, then an hour. After that it goes on by itself. Pressing buttons does not help. SoundCloud and your own files go on meanwhile.

Whoever runs the server can change the pause with [`DOWNLOAD_PAUSE_S`](configuration#downloads). A shorter one makes blocks more likely.

## A song fails {#failed}
::also download failed, unavailable, age restricted, geo blocked, bot check

The entry says why. All reasons and what helps are under [Error messages](errors#downloads). Two answers fix most of them: [update the server](updates), and upload a [cookies.txt](admin#cookies).
