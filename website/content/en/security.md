---
title: Security
description: What protects your server, and what is up to you.
also: safe, hacker, internet exposure, hardening, privacy
---
## What Homejam does by itself {#built-in}
::also brute force, rate limit, protections, login limit

- **Nobody registers without an invite,** and the first account needs a code from the log.
- **Guessing passwords** is slowed down: 5 tries per minute and address, 20 failures per account in 15 minutes. Whoever is logged in already stays in.
- **HTTPS is required.** Only `http://localhost` works without it.
- **Audio is only for people who are logged in.** Party guests can search and queue, but hear nothing.
- **The container** has no administrator rights and cannot write to its own program files.

## What you should do {#checklist}
::also checklist, best practices, secure server, public server

- Use a password for the admin that you use nowhere else.
- Give accounts only to people you trust. Everybody can change shared songs and use disk space.
- With an own domain open only the ports 80 and 443, never 8000.
- [Update](updates) regularly, also the system and Docker.
- Keep a [backup](backup) on another computer.
- Keep `.env`, the data folder, logs and backups private. They contain keys and cookies.
- End a [party](party) with a public link when it is over.

## What leaves your server {#outgoing}
::also telemetry, tracking, who sees my data, privacy, what does google see, spotify suggestions, node operator

Homejam has no telemetry. External music services see the IP address making each request, which can be the server’s or a [node’s](nodes#loading). Homejam does not send them your Homejam account name.

| Service | When | What |
|---|---|---|
| YouTube, YouTube Music | Searches, downloads, radio, Explore and new releases | Search terms, song and artist IDs. For Explore also titles of shared own files and of songs from [imported histories](import-export#history) |
| SoundCloud | Search, links and playback | Search terms and track links |
| Spotify | Playlist imports, radio, Explore and similar artists | Playlist, song or artist IDs, titles and artist names. Spotify supplies suggestions, never audio |
| MusicBrainz, Cover Art Archive | CDs, finding a recording | Disc ID, ISRC, title and artist, release ID or your search for an album |

To turn off Spotify suggestions, leave [`SPOTIFY_SEARCH_QUERY_HASH`](configuration#sources) empty. Imports still work.

[Node backups](backup#nodes) are encrypted. The operator can see any searches and downloads assigned to the node, listen to [playable copies](nodes#copies) and see the listener’s IP address for [direct streams](nodes#delivery). Enable only the tasks you trust them with.
