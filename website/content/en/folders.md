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
| You delete a file | the song still plays, but not lossless | nothing happens |

## Music folders {#music-folders}
::also play without copying, read-only, nas, five folders, scan, add folder

1. Run `./setup.sh server` and say yes to **More settings**. Name up to five folders.
2. In the app open [[Settings → Admin → Music folders]] and press [[Use folder]]. Choose who sees the songs: everybody, or one account.
3. The songs appear while they are read. Homejam looks for changes every 15 minutes, or at once with [[Look for changes now]].

The folders are connected **read-only**, so Homejam cannot change or delete anything in them. The files have to be readable for others: `chmod -R o+rX /path/to/music`.

:::note It still needs some space
For phones, parties and speakers every song also gets an AAC copy and its cover in the data folder, about 2 MB per minute of music.
:::

:::details By hand
Append `:compose.folders.yaml` to `COMPOSE_FILE` in `.env` and name the folders, then run `docker compose up -d`:

```sh title=".env"
MUSIC_FOLDER=/data/music
MUSIC_FOLDER_2=/mnt/nas/flac
```

Without Docker: `MUSIC_FOLDERS=/data/music;/mnt/nas/flac`.
:::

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
- **Deleted:** the song still plays from its copy. The admin area shows how many there are and removes them with one button.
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
COMPOSE_FILE=compose.yaml:compose.caddy.yaml:compose.music.yaml
IMPORT_USER=anna
IMPORT_FOLDER=/srv/music
IMPORT_PRIVATE=true
```
:::
