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
| **Database and covers** (`HOMEJAM_DATA`), best on an SSD | local PostgreSQL, covers, database snapshots, models, `cookies.txt`, `backup.key` |
| **Music** (`HOMEJAM_MEDIA`), on the large disk | `music/` songs with readable names, `audio/` private songs, cuts and playback copies, `uploads/` |

- Homejam copies music while you listen. It stops the server and local PostgreSQL for the last changes. An external database stays in place.
- After an error the server goes on with the old folders. The same command continues where it stopped.
- The old copies stay until you delete them.
- Choose a **folder** on the disk, not the whole disk. Neither folder may lie in the other one.
- To move only the database, name the present folder for the music.

If the disk with the music is not connected, the server does not start. That is on purpose, otherwise it would think that all songs are lost.

## To another computer {#computer}
::also new server, raspberry pi to pc, move installation, rsync

**With a small library:** `./setup.sh backup now` on the old computer, `./setup.sh restore FILE` on the [new one](backup#restore).

**With a lot of music:**

1. Put `setup.sh`, the Compose files and `.env` on the new computer. Use the same version and keep `SESSION_SECRET`. Adjust the paths, proxy and `PUBLIC_URL`. Prepare a **new, empty [database](database)**.
2. While the old server runs, copy the contents of its data directory with `rsync -a --exclude=/postgres`. Copy a separate `HOMEJAM_MEDIA` or `LIBRARY_FOLDER` as well.
3. On the old computer, stop only Homejam with `docker compose stop homejam`. Leave PostgreSQL running. Create the final snapshot with `docker compose run --rm --no-deps --entrypoint python homejam -m homejam.backup`.
4. Repeat the copies, still excluding `/postgres`. Use `--delete` only for dedicated destination folders after checking the paths. On the new computer copy `backups/latest.db` to `homejam.db` in the data directory as user 1000. Run `./setup.sh start`.
5. Is there a new address? Run `./setup.sh bridge`, `./setup.sh analyzer` and `./setup.sh node` again where they run. In the apps: [[Settings → Account → Change server]].
6. Keep the old data until you have restored a backup of the new server once.

:::warning Keep the old server stopped
Use the final snapshot to populate the new database. Copying a live PostgreSQL directory can corrupt the copy. Reconnect any read-only music folders and check [what the backups cover](backup#contents).
:::

## Bring two servers together {#merge}
::also combine servers

That is something else: [Merge two servers](merge-servers).
