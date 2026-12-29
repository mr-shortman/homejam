---
title: All server settings
description: Every variable in the .env file.
also: environment variables, .env, env file, reference, variables
---
The file `.env` lies next to `setup.sh`. `./setup.sh server` changes most of it with questions. After a change by hand run `docker compose up -d`. Lines of your own stay. The variables of the [bridge](speakers#variables) and the [analyzer](analyzer#daily) are on their pages.

## Address and proxy {#address}
::also public_url, trusted_proxies, session_secret, homejam_port, proxy_network

| Variable | Default | Meaning |
|---|---|---|
| `PUBLIC_URL` | required | The exact address that people open, with `https://` and without a path. Only `http://localhost` works without HTTPS |
| `SESSION_SECRET` | required | Random key with at least 32 characters. A new one logs everybody out and makes all tokens invalid |
| `HOMEJAM_PORT` | `8000` | Port on this computer for Tailscale or a proxy |
| `TRUSTED_PROXIES` | private networks | Addresses that may say who a visitor is. A single one is best |
| `PROXY_NETWORK` | unset | Docker network shared with your proxy |
| `TRAEFIK_HOST` | unset | Host of `PUBLIC_URL`, for a Traefik with labels |
| `TRAEFIK_ENTRYPOINT` | `websecure` | Its entry point for HTTPS |
| `TRAEFIK_CERTRESOLVER` | unset | Its certificate resolver, empty if it has the certificate already |
| `TRAEFIK_NETWORK_PREFIX` | `172.30.250` | Network of the bundled Traefik |

## Folders {#folders}
::also homejam_data, homejam_media, data folder, where is data stored, music_folder, library_folder

| Variable | Default | Meaning |
|---|---|---|
| `HOMEJAM_DATA` | `./data` | Folder for database, music, covers and snapshots |
| `HOMEJAM_MEDIA` | the data folder | Folder for the music on [another disk](move#two-disks) |
| `MUSIC_FOLDER`, `MUSIC_FOLDER_2` to `_5` | unset | [Music folders](folders) |
| `MUSIC_FOLDERS` | unset | The same without Docker, with `;` between the paths |
| `MUSIC_SCAN_MINUTES` | `15` | Time between two searches for changes in them |
| `LIBRARY_FOLDER` | `music` in the data | Where the [originals](quality#names) get readable names |
| `MIN_FREE_SPACE_MB` | `512` | Space on the disk to leave free |

## Downloads and imports {#downloads}
::also max_parallel_downloads, download_pause_s, import_folder, faster downloads, parallel

| Variable | Default | Meaning |
|---|---|---|
| `MAX_PARALLEL_DOWNLOADS` | `2` | Downloads at the same time |
| `MAX_PARALLEL_UPLOADS` | `2` | Own files converted at the same time |
| `DOWNLOAD_PAUSE_S` | `7` | Seconds between two downloads on average. Less makes a [block by YouTube](downloads#pace) more likely |
| `SEARCH_PAUSE_S` | `3` | Seconds between two searches of a Spotify import |
| `IMPORT_FOLDER` | unset | The [inbox](folders#inbox) |
| `IMPORT_USER` | unset | Account that owns what comes from there |
| `IMPORT_PRIVATE` | `true` | `false` shares it with everybody |
| `IMPORT_SCAN_SECONDS` | `60` | Pause between two looks into the inbox, at least 5 |

## Search by sound {#search}
::also sound_search, switch off sound search, memory

| Variable | Default | Meaning |
|---|---|---|
| `SOUND_SEARCH` | `true` | `false` switches off the search by a description. It needs up to 2 GB of memory while somebody uses it |

## Sources that change {#sources}
::also spotify_playlist_query_hash, spotify query hash, ytdlp_updates

| Variable | Default | Meaning |
|---|---|---|
| `SPOTIFY_PLAYLIST_QUERY_HASH`, `SPOTIFY_ARTIST_QUERY_HASH` | built in | Ids that the web player of Spotify uses. New ones repair imports that fail with `spotify_unavailable`, until there is an update |
| `YTDLP_UPDATES` | `false` | Only without Docker: updates yt-dlp by itself |

## Version, log and others {#other}
::also homejam_version, log_level, debug log, compose_file, data_dir

| Variable | Default | Meaning |
|---|---|---|
| `COMPOSE_FILE` | set by `setup.sh` | The [parts](by-hand#parts) that run here |
| `HOMEJAM_VERSION` | `latest` | Tag of the images, for [going back](updates#rollback) |
| `LOG_LEVEL` | `INFO` | `DEBUG` shows more |
| `DATA_DIR`, `MEDIA_DIR` | `/data`, `/media` | The folders as the server sees them. Leave them alone with Docker |
| `FRONTEND_DIST` | `/app/frontend` | The built web app |
