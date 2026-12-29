---
title: Alle Befehle
description: Alles, was ./setup.sh kann.
also: setup.sh, kommandozeile, cli, terminal, skript befehle
source: 5785f16701f7
---
Starte sie im Ordner von Homejam, meist `~/homejam`. Ohne Befehl gibt es ein Menü.

## Übersicht {#overview}
::also setup.sh help, liste der befehle

| Befehl | Was er tut |
|---|---|
| `./setup.sh` | Menü |
| `./setup.sh server` | Server einrichten oder ändern: Adresse, HTTPS, Ordner, Grenzen |
| `./setup.sh bridge` | [Lautsprecher zu Hause](speakers) |
| `./setup.sh analyzer` | [Suche nach Klang](analyzer) |
| `./setup.sh apps` | [Apps](apps), mit QR-Code. Auch `apps computer`, `apps android`, `apps iphone`, `apps invite` |
| `./setup.sh invite` | [Einladung](accounts#invite) für ein weiteres Konto |
| `./setup.sh link` | Link für das [erste Konto](accounts#first) |
| `./setup.sh status` | Was läuft, Adresse, freier Platz |
| `./setup.sh logs` | Was der Server sagt. `logs bridge` für einen Teil, [k:Strg+C] beendet es |
| `./setup.sh start` `stop` `restart` | Starten, stoppen, neu starten |
| `./setup.sh update` | [Neue Version](updates) |
| `./setup.sh move` | [Datenbank oder Musik](move#two-disks) auf eine andere Platte verschieben |
| `./setup.sh backup` | [Backup](backup), einmal (`now`) oder jede Nacht (`nightly`) |
| `./setup.sh restore DATEI` | [Ein Backup zurückholen](backup#restore) |
| `./setup.sh remove` | Container entfernen. Die Musik bleibt |

## Optionen {#options}
::also --yes, --build, --lang, keine fragen, skript auf deutsch

| Option | Was sie tut |
|---|---|
| `--yes` | Keine Fragen: Vorschläge und Umgebungsvariablen |
| `--build` | Images hier bauen statt laden, in einem Klon des Repositorys |
| `--lang de` | Deutsch sprechen, oder `en` für Englisch. Sonst richtet es sich nach dem System |

## Normale Docker-Befehle {#docker}
::also docker compose befehle, docker logs, container neu starten

Das Skript hat keine Geheimnisse: Alles steht in der `.env` daneben, und `docker compose` kennt es auch.

```sh
docker compose ps
docker compose logs -f homejam
docker compose up -d
```
