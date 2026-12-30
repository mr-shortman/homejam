---
title: What you need
description: The right computer, the right address, and a planner that writes the commands for you.
also: requirements, hardware, before you install, planning, which computer
---
## The computer {#hardware}
::also requirements, raspberry pi, nas, mini pc, hardware, how much ram, how much disk space, mac, windows server

A computer with **Linux** that is always on: a mini PC, an old laptop, or a Raspberry Pi 4 or newer. `setup.sh` installs everything else, also Docker.

| | At least |
|---|---|
| Processor | 64 bit, PC or ARM |
| Memory | 2 GB. With the [search by sound](sound-search) 4 GB |
| Disk | 2 GB for the program, plus your music |

At 4 MB per song, 100 GB holds about 25,000 songs before allowing for covers, the database and [playback copies](folders#aac). Lossless songs often take tens of MB each. Plan extra space for [backups](backup#contents) on a separate disk or [node](nodes).

:::note Only a Mac or Windows?
To look around, choose "Only try it out": that works with Docker Desktop on a Mac, too. For everyday use take Linux. [Speakers](speakers) need it in any case.
:::

## The address {#address}
::also which access, tailscale or domain, reach from outside, how to reach the server

This is the most important question. Phones need HTTPS, and each of these ways brings it. You can change your mind at any time with `./setup.sh server`.

| Way | Good for | You need |
|---|---|---|
| [Tailscale](access#tailscale) | your own devices and a few friends. Nothing is open to the internet | a free Tailscale account, and its app on every device |
| [Own domain](access#domain) | everybody with a link, also party guests | a domain that leads to your server, and the ports 80 and 443 open in the router |
| [Own proxy](access#traefik) | when Traefik, Caddy or nginx runs already | nothing more for a Traefik in Docker, the script finds it |

## Planner {#planner}
::also configurator, command generator, which options, wizard

Click together what you want. Below stands what you need and what to type.

::planner
