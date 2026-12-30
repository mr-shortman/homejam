---
title: Backup and restore
description: Once into one file, or every night encrypted to another place.
also: save data, disaster, disk broken, data loss, restic, snapshot
---
:::warning The server does not protect you from a broken disk
The server keeps the last 7 daily database snapshots in the data folder. These snapshots exclude audio. Save a full backup on another disk or computer.
:::

## Automatic backups to a node {#nodes}
::also offsite backup, node backup key, daily backup, restic, pause, incomplete backup, retention, save backup key, store the key

[Set up a node](nodes#setup), then open [[Settings → Admin → Nodes and backups]]. Save the key in a password manager or on paper away from the server. Confirm [[I have stored it somewhere else]]. Without that key a replacement server cannot read the backups. Each node gets its own encrypted backup.

- [[Daily backup at]] sets the time shown in your browser. [[Back up now]] starts an extra run. After the first backup, only changes travel over the network.
- [[Pause]] stops scheduled backups for this node too, until you press [[Go on]]. [[Cancel]] cancels just the current run.
- [[Details]] shows progress, speed, history and errors. The server keeps 7 daily, 5 weekly and 12 monthly versions and checks a 200 MB sample every week.

An incomplete backup doesn't count as a full copy. Check the history for unreadable files or a missing drive, reconnect the drive and run another backup. Older versions stay until a complete backup succeeds. If the server loses its key, enter the saved one. A new key cannot open old backups.

## Once, into one file {#now}
::also manual backup, tar file, export everything

```sh
./setup.sh backup now
```

The script writes the database, settings and locally stored music to a `.tar` while playback continues. Choose **another disk** and protect the file. It contains passwords and private music.

## Nightly backups with a systemd timer {#nightly}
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

## Restore from a node {#restore-node}
::also recover from node, restore node, node disk, restore-apply, missing files, before folder

Set up an empty server with `./setup.sh server` first. Have the **original backup key** ready. Choose one method on the replacement server.

- **With the node disk connected**, run `./setup.sh restore /mnt/disk/homejam-backup` with the actual backup folder.
- **Over the network**, add a node on the new server. On the old node, set the new server address and token using `./setup.sh node` and keep the original backup folder. Once it connects, run `./setup.sh restore node` on the new server.

Enter the key. The server prepares the restore, using older backups to fill gaps if needed. Confirm when ready. The current data moves to `before-…`. If fetching stops, repeat the same command. Only use `./setup.sh restore-apply` if the script asks for it after a failure in the final step. The previous database snapshot is `library.db` in the saved folder. For an external database, run without `--yes` and confirm the replacement.

Issue fresh tokens for the nodes using the key icon. Put any restored music folders from `restore/folders` in the media directory back in place and check the folder settings. Verify the library and playback before deleting anything.

## Restore {#restore}
::also bring back, recover, restore backup, new computer after crash

From a file, also on a new computer. Put `setup.sh` there and run:

```sh
./setup.sh restore homejam-2026-12-28-120000.tar
```

On a fresh installation the script restores to local [PostgreSQL](database#local), even if the backup came from an external database. An existing installation keeps its database settings and moves the previous data folder to `.before-DATE`. If the address changed, run `./setup.sh server` afterwards.

For an existing external database, run without `--yes`. Check the host before confirming replacement. The script saves the previous library as `data/before-DATE-external.db`.

:::details From the nightly backup
```sh
sudo sh -c 'set -a; . /etc/homejam-backup.env; restic restore latest --target /restore'
```

Stop the installation with `docker compose down` and move its old folders aside. Restore the data, music, any separate library folder and `.env` to their intended paths. Check the connection settings and use a **separate, empty database**. In the restored data folder, copy `backups/latest.db` to `homejam.db`. Check that no old `homejam.db-wal` or `homejam.db-shm` files remain. Give the data and music to user and group 1000 and run `./setup.sh start`.
:::

Try it once before you need it. Do not let a second server run with the same speakers at the same time.

## What is in it? {#contents}
::also what is saved, backup size, music folders included, settings, postgres backup, library_folder

All three methods include a portable SQLite snapshot of the library, covers and music stored by Homejam, including a separate `LIBRARY_FOLDER`. This works with local and external PostgreSQL. The live `postgres/` folder is excluded. You can also restore archives made before the switch from SQLite.

- **Archive and systemd timer.** Both include `.env`. Back up your read-only [music folders](folders) separately.
- **Node backups.** These include the session secret. Keep your own copy of `.env`. For each music folder you want included, enable [[Also back up its files to the nodes]] under [[Music folders]]. Without the original files, only existing copies can play.
- **Music stored only on nodes** still needs those nodes. Check [what is stored as a playable copy](nodes#copies) before removing one.
