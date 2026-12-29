---
title: Install by hand
description: With Docker Compose and your own editor instead of setup.sh.
also: docker compose, manual installation, without script, compose file, portainer
---
`setup.sh` only writes a file named `.env` and calls `docker compose`. You can do both yourself. You need Docker Compose 2.24 or newer.

## Steps {#steps}
::also git clone, env file, session secret, setup code

1. Get the files, make a private folder for the data and copy the example of the settings:

   ```sh
   git clone https://github.com/mr-shortman/homejam && cd homejam
   sudo install -d -o 1000 -g 1000 -m 700 data
   cp .env.example .env && chmod 600 .env
   openssl rand -hex 32   # paste into SESSION_SECRET
   ```

2. Set `PUBLIC_URL` in `.env` to the exact address that people will open, and `COMPOSE_FILE` to the parts you want (below).

3. Start it and open the link from the log. It contains the code for the first account, so that nobody else can be faster:

   ```sh
   docker compose up -d
   docker compose logs homejam | grep "Setup code"
   ```

The container runs as user and group 1000, so the data folder has to belong to them.

## The parts {#parts}
::also compose_file, compose files, overlay, compose.yaml

`COMPOSE_FILE` names the parts that run on this computer, with `:` between them. Every plain `docker compose` command then knows them. Begin with one of the first group and add as many of the second as you like.

| Beginning | For |
|---|---|
| `compose.yaml` | Tailscale, a proxy on this computer, or `http://localhost` |
| `compose.yaml:compose.caddy.yaml` | own domain with Caddy |
| `compose.yaml:compose.traefik.yaml` | own domain with Traefik |
| `compose.yaml:compose.proxy.yaml` | own proxy in Docker |

| Then as you like | For |
|---|---|
| `compose.traefik-labels.yaml` | a Traefik of your own that reads labels |
| `compose.folders.yaml` | [music folders](folders), read-only |
| `compose.media.yaml` | the music on [another disk](move#two-disks) |
| `compose.library.yaml` | the originals in [another folder](quality#names) |
| `compose.music.yaml` | the [inbox](folders#inbox) that is imported automatically |
| `compose.bridge.yaml`, `compose.bridge-sound.yaml`, `compose.bridge-fifo.yaml` | [speakers](speakers), the sound card, [Snapcast through a folder](snapcast#docker) |
| `compose.analyzer.yaml`, `compose.analyzer-gpu.yaml` | the [analyzer](analyzer), with a graphics card |

## Your own changes {#own-changes}
::also custom compose, override, extend

Do not change the files of Homejam, an update replaces them. Write yours into a new one, for example `compose.mine.yaml`, and add it at the end of `COMPOSE_FILE`.

## Without Docker {#without-docker}
::also native, python, uv, bare metal, from source

Possible, but you take care of everything yourself: Python 3.12 with [uv](https://docs.astral.sh/uv/), Node 24 with pnpm to build the web app, ffmpeg, and Deno for YouTube. [Contribute](contribute#run) shows how to start it from the source. Set `DATA_DIR`, `PUBLIC_URL`, `SESSION_SECRET` and `FRONTEND_DIST`, and put a proxy with HTTPS in front.
