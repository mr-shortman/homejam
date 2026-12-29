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
::also telemetry, tracking, data sent to, who sees my data, privacy, google sees

Homejam has no telemetry and no account anywhere. The server talks to others only for these things:

| To whom | When | What |
|---|---|---|
| YouTube, YouTube Music | search, download, radio, new releases | search words and song ids, from the address of the server |
| SoundCloud | when you search there or paste a link | the same |
| Spotify | import by link | the address of the playlist |
| MusicBrainz, Cover Art Archive | CDs, "Find recording" | ID of the disc, ISRC, or title and artist |

They see your server, not you as a person: no names, no accounts of Homejam. Titles of private files are never sent on their own accord.
