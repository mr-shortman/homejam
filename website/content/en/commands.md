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
| `./setup.sh apps` | [Apps](apps), with a QR code. Also `apps computer`, `apps android`, `apps iphone`, `apps invite` |
| `./setup.sh invite` | [Invite](accounts#invite) for one more account |
| `./setup.sh link` | Link for the [first account](accounts#first) |
| `./setup.sh status` | What runs, address, free space |
| `./setup.sh logs` | What the server says. `logs bridge` for one part, [k:Ctrl+C] ends it |
| `./setup.sh start` `stop` `restart` | Start, stop, start again |
| `./setup.sh update` | [New version](updates) |
| `./setup.sh move` | Move the [database or music](move#two-disks) to another disk |
| `./setup.sh backup` | [Backup](backup), once (`now`) or every night (`nightly`) |
| `./setup.sh restore FILE` | [Bring a backup back](backup#restore) |
| `./setup.sh remove` | Remove the containers. The music stays |

## Options {#options}
::also --yes, --build, --lang, no questions, german script

| Option | What it does |
|---|---|
| `--yes` | No questions: what is suggested, and environment variables |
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
