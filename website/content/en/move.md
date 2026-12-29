---
title: Move to another disk or computer
description: Database on the SSD, music on the big disk, or everything to a new server.
also: migrate, new server, change computer, relocate, transfer server
---
## Two disks {#two-disks}
::also ssd and hdd, move music to another disk, disk full, homejam_media, separate database and music, external drive

The database is small and wants a fast disk. The music is large and does not care.

```sh
./setup.sh move
```

The script asks for a folder for each:

| Folder | What is in it |
|---|---|
| **Database and covers** (`HOMEJAM_DATA`), best on an SSD | database, covers, database snapshots, models, `cookies.txt` |
| **Music** (`HOMEJAM_MEDIA`), on the large disk | `music/` originals, `audio/` copies for playing, `uploads/` |

- The music is copied while the server runs. It only stops for a moment at the end.
- After an error the server goes on with the old folders. The same command continues where it stopped.
- The old copies stay until you delete them.
- Choose a **folder** on the disk, not the whole disk. Neither folder may lie in the other one.
- To move only the database, name the present folder for the music.

If the disk with the music is not connected, the server does not start. That is on purpose, otherwise it would think that all songs are lost.

## To another computer {#computer}
::also new server, raspberry pi to pc, move installation, rsync

**With a small library:** `./setup.sh backup now` on the old computer, `./setup.sh restore FILE` on the [new one](backup#restore).

**With a lot of music:**

1. On the new computer put `setup.sh`, the Compose files and the `.env` of the old one into a folder. Keep `SESSION_SECRET`, change `PUBLIC_URL` if the address changes.
2. Copy the data folder with `rsync -a` while the old server still runs, and the music folder if there is one. This takes the longest.
3. Stop the old one with `./setup.sh stop`, run `rsync -a --delete` once more, and start the new one with `./setup.sh start`.
4. Is there a new address? Run `./setup.sh bridge` and `./setup.sh analyzer` again where they run. In the apps: [[Settings → Account → Change server]].
5. Keep the old data until you have restored a backup of the new server once.

:::warning Stop first, then copy
Never copy the database of a running server as the last step. Such a copy can be damaged.
:::

## Bring two servers together {#merge}
::also combine servers

That is something else: [Merge two servers](merge-servers).
