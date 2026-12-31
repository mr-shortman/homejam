---
title: Alle Befehle
description: Alles, was ./setup.sh kann.
also: setup.sh, kommandozeile, cli, terminal, skript befehle
source: b75516649e00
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
| `./setup.sh node` | [Node für Backups und Musik verbinden](nodes#setup) |
| `./setup.sh apps` | [Apps](apps), mit QR-Code. Auch `apps computer`, `apps android`, `apps iphone`, `apps invite` |
| `./setup.sh invite` | [Einladung](accounts#invite) für ein weiteres Konto |
| `./setup.sh link` | Link für das [erste Konto](accounts#first) |
| `./setup.sh status` | Laufende Dienste, Adresse, freier Platz und ob [PostgreSQL](database) lokal oder extern läuft |
| `./setup.sh logs` | Zeigt die Protokolle an. Für einen Dienst nimm `logs homejam`, `logs postgres` oder `logs bridge`. Mit [k:Strg+C] beenden |
| `./setup.sh start` `stop` `restart` | Starten, stoppen, neu starten |
| `./setup.sh update` | [Neue Version](updates) |
| `./setup.sh move` | [Datenbank oder Musik](move#two-disks) auf eine andere Platte verschieben |
| `./setup.sh backup` | [Backup](backup), einmal (`now`) oder jede Nacht (`nightly`) |
| `./setup.sh restore DATEI` | [Ein Backup zurückholen](backup#restore) |
| `./setup.sh restore node` | [Über das Netz wiederherstellen](backup#restore-node). Für eine lokale Wiederherstellung ersetze `node` durch den Pfad zum eingebundenen Backup-Ordner |
| `./setup.sh restore-apply` | Eine unterbrochene Wiederherstellung abschließen, wenn das Skript dazu auffordert |
| `./setup.sh disk-for-node ORDNER` | Songs für eine Node [auf eine externe Platte](nodes#disk) schreiben |
| `./setup.sh fill-node ORDNER` | Sie von dieser Platte in die Node hier übernehmen |
| `./setup.sh remove` | Container entfernen. Die Musik bleibt |

## Optionen {#options}
::also --yes, --build, --lang, keine fragen, skript auf deutsch

| Option | Was sie tut |
|---|---|
| `--yes` | Übernimmt Vorgaben und Umgebungsvariablen. Lass die Option beim [Wiederherstellen in einer externen Datenbank](backup#restore) weg, damit du das Ersetzen bestätigen kannst |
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
