---
title: Listen offline
description: On a plane, in the basement, or to save mobile data.
also: offline, without internet, airplane, flight mode, download to phone, no connection, travel, train
---
## Keep music on the device {#download}
::also download playlist, save for offline, download album to phone, liked songs offline

Press [[Download]] on a playlist, an album or your liked songs, or choose it in the menu of a song. A downloaded playlist stays in step: new songs load, removed ones go.

| | Browser, desktop | Android, iPhone app |
|---|---|---|
| Loads while the app is closed | no, keep it open | yes |
| Waits for Wi-Fi | no | yes, unless you switch off [[Download only over Wi-Fi]] |

[[Settings → Offline → Downloads on this device]] shows the used space and what is there.

## Without a connection {#no-connection}
::also what works offline, gray songs, changes without internet, like offline

The app notices by itself that the server is gone and shows what is on the device. Songs that are missing are gray. You can go on to:

- like songs, change, create and delete playlists. All that is sent later
- listen as usual. The plays arrive later with the right time

You need a connection for online searches, [Explore](explore), imports, radios and parties, and for following, forking and merging playlists.

If a change is not possible any more later, for example because the playlist was deleted, the app tells you.

## Offline mode {#mode}
::also switch off internet, save mobile data, data usage, force offline

[[Settings → Offline → Offline mode]] makes the app behave as if there was no internet, although there is. Good for a weak connection or to save data. Other devices cannot control this one meanwhile, and it leaves a party. The switch counts only for this device.

## Where the files are {#place}
::also storage location, sd card, external drive, change folder, move downloads

::apps web, desktop, android, iphone

[[Settings → Offline → Storage location]] lets you choose a folder, for example on another drive or a memory card. Your downloads move there. Homejam makes a folder of its own in it; do not put anything of yours in there.

- Coming from the storage of the app, the songs are loaded once more, because files in your folder get names and tags.

- In browsers this only works in Chrome and Edge on a computer.
- If the folder is gone, for example because the drive is not connected, the app waits for it and deletes nothing.

## Downloads for DJ software and other players {#files}
::also dj mixer, usb stick, rekordbox, serato, traktor, readable file names, mp3, flac, tags, export playlist, copy music to stick, file format

::apps web, desktop, android, iphone

Choose a folder as [the storage location](#place), for example on a USB stick. Every downloaded playlist and album is a folder in it, with files other programs can read:

```
Homejam/
  Party 2026/
    Daft Punk - One More Time.m4a
    Peggy Gou - Nanana.m4a
  Sunset/
    Daft Punk - One More Time.m4a
```

The files have title, artist, album and cover in them. A song in two playlists is there twice. Under [[File format]] you choose for this device:

| | Good for |
|---|---|
| AAC | most players and DJ software; small and not converted once more |
| Best quality | FLAC for songs the server has lossless, otherwise AAC. The player has to read FLAC |
| MP3, 320 kbit/s | nearly every device. The server converts every song, which takes longer and loses a little quality |

The folder follows your playlists: a song you remove from a playlist disappears from its folder, too. For a set that must not change, copy the files somewhere else.

## Mobile data {#data}
::also data usage, wifi only, mobile data, cache, how much data

Allow about 4 MB per song and up to 60 MB for a lossless one. The phone apps can preload about 10 seconds of the next song, even if you skip it.

Android caches streamed audio. On iPhone, the app can also fetch the next AAC song as a file halfway through the current song, so the beginning may load twice. Each app keeps up to 1 GB temporarily. For reliable offline playback, download the music explicitly.

## Log out and change accounts {#logout}
::also do downloads stay, downloads deleted, logging out

Logging out keeps the downloads on the device. When **another** account logs in, they are deleted.

## Downloads are gone or do not start {#problems}
::also device full, downloads disappeared, iphone deletes downloads, download stuck

- **"The device is full":** free some space, or remove downloads.
- **Waiting for Wi-Fi:** a hotspot counts as mobile data, too.
- **iPhone, web app:** iOS may clear the storage of web pages that were not opened for a long time. Put Homejam on the home screen and open it now and then.
