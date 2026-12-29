---
title: Backup and restore
description: Once into one file, or every night encrypted to another place.
also: save data, disaster, disk broken, data loss, restic, snapshot
---
:::warning The server does not protect you from a broken disk
It writes a snapshot of its database every day and keeps the last 7, but on the same disk, and without the music.
:::

## Once, into one file {#now}
::also manual backup, tar file, export everything

```sh
./setup.sh backup now
```

Settings, database and all music go into one `.tar`, while the music plays on. Name a folder on **another disk** when the script asks. The file contains passwords and private songs, so keep it safe.

## Every night, encrypted {#nightly}
::also automatic backup, restic, rest-server, sftp, scheduled backup, systemd timer

```sh
./setup.sh backup nightly
```

The script installs [restic](https://restic.net) and asks for a place:

| Place | Example |
|---|---|
| Another disk | `/mnt/backup/homejam` |
| Another computer with SSH | `sftp:user@host:/homejam` |
| A rest-server | `rest:http://host:8000/homejam/` |

It runs at about 3:30 every night, and only what is new is copied. Old versions stay.

:::warning Keep the password somewhere else
The script shows it once at the end. Without it **nobody** can read the backup, not even you.
:::

Look now and then whether it works: `sudo systemctl status homejam-backup` and `sudo journalctl -u homejam-backup`.

## Restore {#restore}
::also bring back, recover, restore backup, new computer after crash

From a file, also on a new computer. Put `setup.sh` there and run:

```sh
./setup.sh restore homejam-2026-12-28-120000.tar
```

What is there before is only renamed, not deleted. If the address is another one now, run `./setup.sh server` afterwards.

:::details From the nightly backup
```sh
sudo sh -c 'set -a; . /etc/homejam-backup.env; restic restore latest --target /restore'
```

The folders come back with their full paths. Stop the server, put the data folder, the music folder if there is one, and `.env` in their places. Copy `backups/latest.db` to `homejam.db`; there must be no `homejam.db-wal` or `homejam.db-shm` from before. Let everything belong to 1000:1000 and start the server.
:::

Try it once before you need it. Do not let a second server run with the same speakers at the same time.

## What is in it {#contents}
::also what is saved, backup size, what does the backup contain

Database (accounts, playlists, likes, history), music, covers, `cookies.txt` and `.env`. Not in it: [music folders](folders) of your own and a `LIBRARY_FOLDER` elsewhere, because they do not belong to Homejam's folder.
