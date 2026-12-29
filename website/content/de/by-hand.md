---
title: Von Hand installieren
description: Mit Docker Compose und deinem eigenen Editor statt mit setup.sh.
also: docker compose, manuelle installation, ohne skript, compose datei, portainer
source: fa2a2b213765
---
`setup.sh` schreibt nur eine Datei namens `.env` und ruft `docker compose` auf. Beides kannst du selbst. Du brauchst Docker Compose 2.24 oder neuer.

## Schritte {#steps}
::also git clone, env datei, session secret, setup code, einrichtungscode

1. Hol die Dateien, leg einen privaten Ordner für die Daten an und kopiere das Beispiel der Einstellungen:

   ```sh
   git clone https://github.com/mr-shortman/homejam && cd homejam
   sudo install -d -o 1000 -g 1000 -m 700 data
   cp .env.example .env && chmod 600 .env
   openssl rand -hex 32   # kommt in SESSION_SECRET
   ```

2. Setze in `.env` `PUBLIC_URL` auf genau die Adresse, die alle öffnen, und `COMPOSE_FILE` auf die Teile, die du möchtest (siehe unten).

3. Starte es und öffne den Link aus dem Log. Er enthält den Code für das erste Konto, damit niemand schneller ist als du:

   ```sh
   docker compose up -d
   docker compose logs homejam | grep "Setup code"
   ```

Der Container läuft als Benutzer und Gruppe 1000, der Datenordner muss also ihnen gehören.

## Die Teile {#parts}
::also compose_file, compose dateien, overlay, compose.yaml

`COMPOSE_FILE` nennt die Teile, die auf diesem Rechner laufen, mit `:` dazwischen. Jeder normale `docker compose`-Befehl kennt sie dann. Beginne mit einem aus der ersten Gruppe und häng aus der zweiten an, was du magst.

| Anfang | Wofür |
|---|---|
| `compose.yaml` | Tailscale, ein Proxy auf diesem Rechner oder `http://localhost` |
| `compose.yaml:compose.caddy.yaml` | eigene Domain mit Caddy |
| `compose.yaml:compose.traefik.yaml` | eigene Domain mit Traefik |
| `compose.yaml:compose.proxy.yaml` | eigener Proxy in Docker |

| Danach nach Belieben | Wofür |
|---|---|
| `compose.traefik-labels.yaml` | ein eigener Traefik, der Labels liest |
| `compose.folders.yaml` | [Musikordner](folders), nur lesend |
| `compose.media.yaml` | die Musik auf [einer anderen Platte](move#two-disks) |
| `compose.library.yaml` | die Originale in [einem anderen Ordner](quality#names) |
| `compose.music.yaml` | der [Eingangsordner](folders#inbox), der automatisch importiert wird |
| `compose.bridge.yaml`, `compose.bridge-sound.yaml`, `compose.bridge-fifo.yaml` | [Lautsprecher](speakers), die Soundkarte, [Snapcast über einen Ordner](snapcast#docker) |
| `compose.analyzer.yaml`, `compose.analyzer-gpu.yaml` | der [Analyzer](analyzer), mit Grafikkarte |

## Eigene Änderungen {#own-changes}
::also eigene compose datei, override, erweitern

Ändere nicht die Dateien von Homejam, ein Update ersetzt sie. Schreib deine in eine neue, etwa `compose.mine.yaml`, und häng sie ans Ende von `COMPOSE_FILE`.

## Ohne Docker {#without-docker}
::also nativ, python, uv, bare metal, aus dem quellcode

Das geht, aber du kümmerst dich um alles selbst: Python 3.12 mit [uv](https://docs.astral.sh/uv/), Node 24 mit pnpm zum Bauen der Web-App, ffmpeg und Deno für YouTube. [Mitmachen](contribute#run) zeigt, wie du es aus dem Quellcode startest. Setze `DATA_DIR`, `PUBLIC_URL`, `SESSION_SECRET` und `FRONTEND_DIST` und stell einen Proxy mit HTTPS davor.
