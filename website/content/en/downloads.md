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

To avoid YouTube limits, Homejam normally leaves about 7 seconds between download starts on each connection. After a break, the first three can start without the pause. Songs you want to play take priority over bulk imports.

If YouTube blocks one connection, [nodes in other places](nodes#loading) can keep going. If all available connections are blocked, Homejam retries automatically after 15 minutes, then 30, then an hour. SoundCloud and your own files can still go ahead.

Whoever runs the server can change the pause with [`DOWNLOAD_PAUSE_S`](configuration#downloads). A shorter one makes blocks more likely.

## A song fails {#failed}
::also download failed, unavailable, age restricted, geo blocked, bot check

The entry says why. All reasons and what helps are under [Error messages](errors#downloads). Two answers fix most of them: [update the server](updates), and upload a [cookies.txt](admin#cookies).
