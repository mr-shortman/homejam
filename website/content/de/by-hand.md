---
title: Von Hand installieren
description: Mit Docker Compose und deinem eigenen Editor statt mit setup.sh.
also: docker compose, manuelle installation, ohne skript, compose datei, portainer
source: a69f87f8202f
---
Du kannst Homejam mit Docker Compose ab Version 2.24 einrichten. Die folgenden Schritte verwenden die mitgelieferte PostgreSQL-Datenbank.

## Schritte {#steps}
::also git clone, env datei, session secret, setup code, einrichtungscode

1. Hol die Dateien, leg einen privaten Ordner für die Daten an und kopiere das Beispiel der Einstellungen:

   ```sh
   git clone https://github.com/mr-shortman/homejam && cd homejam
   sudo install -d -o 1000 -g 1000 -m 700 data
   cp .env.example .env && chmod 600 .env
   openssl rand -hex 32   # kommt in SESSION_SECRET
   openssl rand -hex 32   # zweiter Wert für POSTGRES_PASSWORD
   ```

2. Setze in `.env` `PUBLIC_URL` auf genau die Adresse, die alle öffnen, und `COMPOSE_FILE` auf die Teile, die du möchtest (siehe unten). Verwende für die beiden Schlüssel unterschiedliche Werte. Für [externes PostgreSQL](database#external) lass `:compose.postgres.yaml` weg und setze `DATABASE_URL`.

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
| `compose.yaml:compose.postgres.yaml` | Tailscale, ein Proxy auf diesem Rechner oder `http://localhost` |
| `compose.yaml:compose.postgres.yaml:compose.caddy.yaml` | eigene Domain mit Caddy |
| `compose.yaml:compose.postgres.yaml:compose.traefik.yaml` | eigene Domain mit Traefik |
| `compose.yaml:compose.postgres.yaml:compose.proxy.yaml` | eigener Proxy in Docker |

| Danach nach Belieben | Wofür |
|---|---|
| `compose.traefik-labels.yaml` | ein eigener Traefik, der Labels liest |
| `compose.folders.yaml` | [Musikordner](folders), nur lesend |
| `compose.media.yaml` | die Musik auf [einer anderen Platte](move#two-disks) |
| `compose.library.yaml` | [Songs mit lesbaren Namen](quality#names) in einem anderen Ordner ablegen |
| `compose.music.yaml` | der [Eingangsordner](folders#inbox), der automatisch importiert wird |
| `compose.bridge.yaml`, `compose.bridge-sound.yaml`, `compose.bridge-fifo.yaml` | [Lautsprecher](speakers), die Soundkarte, [Snapcast über einen Ordner](snapcast#docker) |
| `compose.analyzer.yaml`, `compose.analyzer-gpu.yaml` | der [Analyzer](analyzer), mit Grafikkarte |
| `compose.node.yaml` | Eigenständige [Node](nodes) auf einem anderen Rechner. Ergänze `compose.node-caddy.yaml` oder `compose.node-port.yaml` für direktes Streaming und `compose.node-library.yaml` für den Lesezugriff auf eine vorhandene Bibliothek |

## Eigene Änderungen {#own-changes}
::also eigene compose datei, override, erweitern

Ändere nicht die Dateien von Homejam, ein Update ersetzt sie. Schreib deine in eine neue, etwa `compose.mine.yaml`, und häng sie ans Ende von `COMPOSE_FILE`.

## Ohne Docker {#without-docker}
::also nativ, python, uv, bare metal, aus dem quellcode

Du brauchst Python 3.12 mit [uv](https://docs.astral.sh/uv/), [PostgreSQL](database#external), Node 24 mit pnpm, ffmpeg und Deno. Installiere für Node-Backups auch restic. [Mitmachen](contribute#run) zeigt den Start aus dem Quellcode. Setze `DATABASE_URL`, `DATA_DIR`, `PUBLIC_URL`, `SESSION_SECRET` und `FRONTEND_DIST` und schalte einen HTTPS-Proxy davor.
