---
title: All commands
description: Everything ./setup.sh can do.
also: setup.sh, command line, cli, terminal, script commands
---
Run them in the folder of Homejam, usually `~/homejam`. Without a command there is a menu.

## Overview {#overview}
::also setup.sh help, list of commands

| Command | What it does |
|---|---|
| `./setup.sh` | Menu |
| `./setup.sh server` | Set up or change the server: address, HTTPS, folders, limits |
| `./setup.sh bridge` | [Speakers at home](speakers) |
| `./setup.sh analyzer` | [Search by sound](analyzer) |
| `./setup.sh node` | [Connect a node](nodes#setup) for backups and music |
| `./setup.sh apps` | [Apps](apps), with a QR code. Also `apps computer`, `apps android`, `apps iphone`, `apps invite` |
| `./setup.sh invite` | [Invite](accounts#invite) for one more account |
| `./setup.sh link` | Link for the [first account](accounts#first) |
| `./setup.sh status` | Running services, address, free space and whether [PostgreSQL](database) runs locally or externally |
| `./setup.sh logs` | Follow the logs. Use `logs homejam`, `logs postgres` or `logs bridge` for one service. Stop with [k:Ctrl+C] |
| `./setup.sh start` `stop` `restart` | Start, stop, start again |
| `./setup.sh update` | [New version](updates) |
| `./setup.sh move` | Move the [database or music](move#two-disks) to another disk |
| `./setup.sh backup` | [Backup](backup), once (`now`) or every night (`nightly`) |
| `./setup.sh restore FILE` | [Bring a backup back](backup#restore) |
| `./setup.sh restore node` | [Restore over the network](backup#restore-node). Replace `node` with the path to a mounted backup folder for a local restore |
| `./setup.sh restore-apply` | Finish an interrupted restore when the script asks |
| `./setup.sh disk-for-node FOLDER` | Write the songs for a node [to an external disk](nodes#disk) |
| `./setup.sh fill-node FOLDER` | Take them from that disk into the node here |
| `./setup.sh remove` | Remove the containers. The music stays |

## Options {#options}
::also --yes, --build, --lang, no questions, german script

| Option | What it does |
|---|---|
| `--yes` | Use defaults and environment variables. Omit it when [restoring to an external database](backup#restore) to confirm the replacement |
| `--build` | Build the images here instead of loading them, in a clone of the repository |
| `--lang de` | Speak German, or `en` for English. Otherwise it follows the system |

## Plain Docker commands {#docker}
::also docker compose commands, docker logs, container restart

The script keeps no secrets: everything is in the `.env` next to it, and `docker compose` knows it, too.

```sh
docker compose ps
docker compose logs -f homejam
docker compose up -d
```
