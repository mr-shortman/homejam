---
title: Upload your own files and CDs
description: MP3, FLAC and more from your computer, or straight from a disc.
also: upload music, mp3, flac, own music, local files, bandcamp, itunes
---
::apps web, desktop

## Upload files {#upload}
::also drag and drop, which formats, mp3 flac ogg wav, upload folder, file size limit

Drag files or whole folders anywhere onto the window. Or: [[Downloads → Add → Upload own music]].

- **Formats:** MP3, FLAC, M4A, AAC, ALAC, OGG, Opus, WAV, AIFF, WMA, APE and more.
- **Size:** up to 1 GB per file.
- **Title, artist, album and cover** come from the tags of the file. Several artists are recognized when the tags list them one by one.

Uploading does not import yet. The files wait on the page [[Own music]] until you have checked them, for 7 days. There you correct details, leave out songs and decide whether they are [private](private). Then [[Import songs ({count})]].

Homejam keeps your uploaded file intact. See [where it stores songs](quality#names) and [when it creates an extra copy](folders#aac). If you plan to [move songs to nodes](nodes#space), back up your originals first.

:::tip A big collection on the server?
Do not upload it. Let Homejam [play the folder where it is](folders).
:::

## Songs you already have {#existing}
::also already in the library, overwrite, replace, duplicate upload, keep both

The same file is skipped by itself. For the same song from another source you choose:

| Choice | What happens |
|---|---|
| [[Overwrite]] | Your file replaces the audio. Likes, playlists, details and cover stay. It changes the sound for everybody |
| [[Keep as my private version]] | Your file stands next to the other one, only for you |
| [[Skip]] | Nothing changes |

A private file never replaces a song that others hear.

## Audio CDs {#cd}
::also rip cd, cd import, cd drive, disc, cdparanoia, optical

::apps desktop

The desktop app **for Linux** reads CDs in the drive of its computer, in full quality.

1. Insert the CD and open [[Downloads → Add → Import a CD]].
2. The server asks MusicBrainz what it is and loads the cover. Check the names and choose the edition.
   If it does not recognize the CD, search for the album, the artist or the barcode on the back of the case. Only editions with as many songs as your CD show up.
3. Tick the songs and start. You can hear each one while the next is read.

Songs that you have already get better sound, unless they are lossless. You decide that per song before the start. If a song has a read error, clean the disc and try that song again.

:::details The drive is not found or not readable
- The app needs the programs `cd-paranoia` and `flac`. The pacman package installs them, the AppImage brings them.
- "This user may not read the CD drive": add yourself to the group of `/dev/sr0`, usually `sudo usermod -aG optical $USER` (or `cdrom`), and log in again.
- CDs that begin with data are not supported.
:::
