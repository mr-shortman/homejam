---
title: Was du brauchst
description: Der richtige Rechner, die richtige Adresse und ein Planer, der dir die Befehle schreibt.
also: voraussetzungen, hardware, vor der installation, planung, welcher rechner
source: 972dfd655146
---
## Der Rechner {#hardware}
::also voraussetzungen, raspberry pi, nas, mini pc, hardware, wie viel arbeitsspeicher, wie viel speicherplatz, mac, windows server

Ein Rechner mit **Linux**, der immer an ist: ein Mini-PC, ein alter Laptop oder ein Raspberry Pi 4 oder neuer. `setup.sh` installiert alles andere, auch Docker.

| | Mindestens |
|---|---|
| Prozessor | 64 Bit, PC oder ARM |
| Arbeitsspeicher | 2 GB. Mit der [Suche nach Klang](sound-search) 4 GB |
| Festplatte | 2 GB für das Programm, dazu deine Musik |

Bei 4 MB pro Song passen auf 100 GB rund 25.000 Songs. Für Cover, Datenbank und [Kopien zum Abspielen](folders#aac) brauchst du zusätzlich Platz. Verlustfreie Songs belegen oft mehrere Dutzend MB pro Stück. Plane für [Backups](backup#contents) Platz auf einer anderen Platte oder einer [Node](nodes) ein.

:::note Nur ein Mac oder Windows da?
Zum Umsehen wähle „Nur ausprobieren“: Das geht auch mit Docker Desktop auf einem Mac. Für jeden Tag nimm Linux. [Lautsprecher](speakers) brauchen es auf jeden Fall.
:::

## Die Adresse {#address}
::also welcher zugang, tailscale oder domain, von außen erreichen, von unterwegs, wie erreiche ich den server

Das ist die wichtigste Frage. Handys brauchen HTTPS, und jeder dieser Wege bringt es mit. Mit `./setup.sh server` kannst du dich jederzeit umentscheiden.

| Weg | Gut für | Du brauchst |
|---|---|---|
| [Tailscale](access#tailscale) | deine eigenen Geräte und ein paar Freunde. Nichts ist zum Internet offen | ein kostenloses Tailscale-Konto und dessen App auf jedem Gerät |
| [Eigene Domain](access#domain) | alle, die einen Link haben, auch Partygäste | eine Domain, die zu deinem Server führt, und die Ports 80 und 443 im Router offen |
| [Eigener Proxy](access#traefik) | wenn Traefik, Caddy oder nginx schon läuft | bei einem Traefik in Docker nichts weiter, das Skript findet ihn |

## Planer {#planner}
::also konfigurator, befehl erzeugen, welche optionen, assistent

Klick zusammen, was du möchtest. Darunter steht, was du brauchst und was du tippst.

::planner
