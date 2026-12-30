---
title: Update
description: One command. Do it regularly, and first of all when downloads fail.
also: new version, upgrade, update server, latest version, yt-dlp update
---
Before an upgrade from SQLite or the older layout with separate audio files, make a [full backup](backup#now) and read [what changes](#storage).

If you use an external `LIBRARY_FOLDER`, save a separate copy before updating. Older backup scripts could leave this folder out.

```sh
cd ~/homejam
./setup.sh update
```

This loads the new files and images and restarts what has changed. The music pauses for a moment, nobody has to log in again.

Run `./setup.sh update` on each [node](nodes#loading) you set up with the script, too.

## The first update with PostgreSQL and the new music layout {#storage}
::also first upgrade, database conversion, sqlite migration, missing songs after downgrade, duplicate files, free space

- The script sets up [PostgreSQL and imports the SQLite library](database#upgrade). The first start can take several minutes. If both databases contain a library, [check the data before continuing](database#startup).
- Homejam gives older downloads [readable names](quality#names) and removes redundant files after verifying the audio. Music keeps playing while it works. Thousands of songs can take about an hour on a Raspberry Pi.

Keep the pre-update backup. Older versions can look for songs in the wrong place, even if you bring back the old database.

## Why so often? {#why}
::also yt-dlp outdated, youtube changes, how often update

YouTube changes often, and then old versions cannot download any more. There is a new image not only for a new version of Homejam but also whenever yt-dlp has one, the part that reads YouTube. Once a month is a good habit, and at once when downloads suddenly fail.

## Update the apps {#apps}
::also update android app, update desktop app, app version

| App | How |
|---|---|
| Web app | By itself |
| Android | A hint appears on the home page. `./setup.sh update` brings the new version to your server |
| Linux, pacman | With the system |
| Linux, AppImage | By itself when it quits, or [[Settings → Devices → Restart]] |
| Windows | Load and start the installer again |
| iPhone app | [By cable](apps#iphone) |

Update the server first, then the apps.

## Go back to an older version {#rollback}
::also downgrade, rollback, homejam_version, pin version, broken update

1. Take a [backup](backup) from before the update. An older version cannot read a newer database.
2. Set `HOMEJAM_VERSION` in `.env` to an older tag from [the list](https://github.com/mr-shortman/homejam/pkgs/container/homejam).
3. Restore the matching files and database with the setup script and Compose files from that version. A version from before PostgreSQL needs the old SQLite configuration and library. [Rollback instructions](https://github.com/mr-shortman/homejam/blob/main/docs/server.md#updates)

## Update by hand {#by-hand}
::also docker compose pull, git pull

For the first upgrade from SQLite, run `git pull`, then [configure PostgreSQL](by-hand#steps) **before** starting the new image. For later updates use the following command.

```sh
git pull && docker compose pull && docker compose up -d
```

:::details From a version called betterspotify
Until December 2026 Homejam was called betterspotify. The server renames its data by itself at the first start. Rename the service in Compose files of your own, too, and add `--remove-orphans` to the first `docker compose up`, otherwise the old container keeps the port. The phone apps have new names for the system: install them anew, log in, and delete the old ones.
:::
