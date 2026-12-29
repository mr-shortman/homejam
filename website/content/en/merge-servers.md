---
title: Merge two servers
description: Take over the library of another Homejam, with accounts, playlists and history.
also: combine libraries, transfer library, join servers, take over library
---
Two Homejam servers become one: accounts, songs, playlists, liked songs and history. What is there stays, and what both have does not appear twice. The other server is not changed.

## How it goes {#steps}
::also transfer code, send library, receive library

Both servers need a current version, and the receiving one may not be older. The sending server has to reach the address of the receiving one, not the other way round. So a server at home can send to one on the internet.

1. On the **receiving** server open [[Settings → Admin → Library of another server]], press [[Take over a library]] and copy the code. It is valid for 24 hours.
2. On the **sending** server paste it in the same place.
3. The receiving server compares both and shows what will happen. Check it (below).
4. [[Merge now]].

Both can be used meanwhile, and you can close the page. A lost connection only delays it. The library changes at the very end, all at once. Before that the database is saved as `data/backups/before-transfer.db`.

## What you decide {#choices}
::also account mapping, better audio, same playlist name

- **Accounts:** who becomes whom, a new account, or left out. New accounts keep their password and are never admins.
- **Songs with another source here:** take over the lossless audio, keep the one from here, or have both.
- **Playlists with the same name:** merge them or keep them apart.

## Not taken over {#not-included}
::also what is missing after merge

Logins, API tokens, speakers, bridges, analyzers, `cookies.txt`, the list of imports, queues and radios.

You can repeat it later: only what is new is brought over, nothing appears twice.
