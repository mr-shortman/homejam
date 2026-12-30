---
title: Use a collection you already have
description: Play folders on the server where they are, or drop files into an inbox.
also: existing library, nas, music folder, mount, network drive, large collection
---
There are two ways, and they do opposite things:

| | Music folder | Inbox |
|---|---|---|
| Good for | a collection that you keep in order yourself | files that should become part of Homejam |
| What Homejam does | plays them where they are, changes nothing | copies them into its library |
| You delete a file | the song plays only while an AAC copy exists | nothing happens |

## Music folders {#music-folders}
::also play without copying, read-only, nas, five folders, scan, add folder

1. Run `./setup.sh server` and say yes to **More settings**. Name up to five folders.
2. In the app open [[Settings → Admin → Music folders]] and press [[Use folder]]. Choose who sees the songs: everybody, or one account.
3. The songs appear while they are read. Homejam looks for changes every 15 minutes, or at once with [[Look for changes now]].

The folders are connected **read-only**, so Homejam cannot change or delete anything in them. The files have to be readable for others: `chmod -R o+rX /path/to/music`.

:::details By hand
Append `:compose.folders.yaml` to `COMPOSE_FILE` in `.env` and name the folders, then run `docker compose up -d`:

```sh title=".env"
MUSIC_FOLDER=/data/music
MUSIC_FOLDER_2=/mnt/nas/flac
```

Without Docker: `MUSIC_FOLDERS=/data/music;/mnt/nas/flac`.
:::

## When does Homejam make a copy? {#aac}
::also convert all songs in advance, aac copies, music_copies_gb, cache size, slow first play

Homejam saves each cover and plays FLAC and compatible AAC in M4A or MP4 directly. It makes a FLAC copy of other lossless formats such as WAV and ALAC, and keeps an AAC copy of formats such as MP3 and Opus.

Offline downloads, parties, speakers and devices without FLAC support need AAC. Homejam usually converts lossless songs the first time someone needs AAC, including uploads and CDs. This takes about 2 seconds on a PC or 10 on a Raspberry Pi 4. It keeps recent copies up to 5 GB by default (`MUSIC_COPIES_GB`).

For instant playback, turn on [[Settings → Admin → Music folders → Convert all songs in advance]]. Allow about 2 MB per minute of lossless music across the library. Turning it off removes excess copies. To protect your source files, [include the music folder in node backups](backup#contents).

## How names are read {#names}
::also tags, folder structure, file names, artist album title, cover.jpg, wrong names

Tags count first. What they do not say comes from the place of the file:

```sh
Artist/Album (1999)/01 - Title.flac
Artist/Album/CD 1/01 - Title.flac
```

If a file has no picture inside, `cover.jpg`, `folder.jpg`, `front.jpg` or `album.jpg` next to it is used.

## When files change {#changes}
::also rename files, move files, retag, file missing, drive not connected, stop using

- **Moved, renamed or retagged:** Homejam recognizes the song by its sound. Likes and playlists stay, and so does what you corrected in the app.
- **Deleted files** appear in the admin area. Only songs with an AAC copy still play. You can remove the missing songs there.
- **The drive is not connected:** an empty folder changes nothing. Homejam waits until the files are back.
- **A song the library has from elsewhere** waits under [Audio quality](quality) for your decision.
- **[[Stop using]]** takes the songs out of the library, playlists and likes. The files stay.

## Inbox {#inbox}
::also automatic import, watch folder, import folder, auto import, drop folder

Everything you put into this folder is imported by itself. `./setup.sh server` asks for it under **More settings**: the folder, and the account that owns the songs. They are private unless you say otherwise.

- Homejam looks once per minute, also into subfolders. Hidden files and links are left out.
- Copy large files under another ending first and rename them at the end, so that no half file is read.
- A file that was read once is not read again, also after you deleted the song. Change its date (`touch`) to import it again.
- If the song exists already, it waits under [[Downloads → Audio quality]].

:::details By hand
```sh title=".env"
COMPOSE_FILE=compose.yaml:compose.postgres.yaml:compose.caddy.yaml:compose.music.yaml
IMPORT_USER=anna
IMPORT_FOLDER=/srv/music
IMPORT_PRIVATE=true
```
:::
