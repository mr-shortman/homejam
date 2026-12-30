---
title: PostgreSQL-Datenbank
description: Die mitgelieferte Datenbank nutzen, von SQLite umsteigen oder eine eigene Datenbank anbinden.
also: datenbank, postgres, postgresql, datenbankserver, speicherort, homejam.db
source: 46f26a5fe256
---
Homejam speichert Konten, Playlists, Songdetails und Hörverlauf in PostgreSQL. Die [Audiodateien](quality#names) liegen auf der Festplatte. Ein [vollständiges Backup](backup#contents) sichert beides.

## Mitgelieferte Datenbank nutzen {#local}
::also lokales postgres, postgres_password, compose.postgres.yaml, datenbankpasswort, wo liegt die datenbank

Bei `./setup.sh server` kannst du die Vorgaben übernehmen. Das Skript startet PostgreSQL 18 neben Homejam und erzeugt dafür ein eigenes Passwort in `.env`. Die Dateien liegen unter `HOMEJAM_DATA` im Ordner `postgres/18`. Die Datenbank hat keinen öffentlichen Port.

Wenn du [von Hand installierst](by-hand#steps), binde `compose.postgres.yaml` ein und setze vor dem ersten Start `POSTGRES_PASSWORD`. Bewahre diesen Wert auf. Änderst du ihn nur in `.env`, verliert Homejam den Zugriff auf die bestehende Datenbank.

`./setup.sh status` zeigt, ob die Datenbank lokal oder extern läuft.

## Von SQLite umsteigen {#upgrade}
::also sqlite auf postgres umstellen, erstes update, before-date.db, migration, alte bibliothek

1. Erstelle **vor** dem Update ein [Backup](backup#now). Sichere externe Musikordner separat. Ältere Versionen können auch [die Songs anders ablegen](updates#storage).
2. Starte `./setup.sh update`. Das Skript ergänzt Datenbank und Passwort automatisch. Bei einer manuellen Installation richtest du beides wie oben beschrieben vor dem Start der neuen Version ein.
3. Homejam übernimmt `data/homejam.db` in eine leere PostgreSQL-Datenbank. Das kann einige Minuten dauern. Mit `./setup.sh logs homejam` verfolgst du den Fortschritt.
4. Nach erfolgreicher Übernahme heißt die alte Datei `data/before-DATE.db`. Behalte sie, bis du die Bibliothek und ein neues Backup geprüft hast. Scheitert der Import, bleibt die Originaldatei an ihrem Platz.

## Externe Datenbank verwenden {#external}
::also externer postgresql server, externes postgres, database_url, eigene datenbank, host.docker.internal

Wähle bei einer Neuinstallation in `./setup.sh server` die **weiteren Einstellungen** und bestätige **Eine externe PostgreSQL-Datenbank verwenden?**. Homejam braucht eine eigene leere Datenbank ab PostgreSQL 14, einen Benutzer, dem sie gehört, und Platz für bis zu 300 Verbindungen. Verbinde dich direkt oder nutze einen Pooler im Sitzungsmodus.

Bei einer manuellen Installation entfernst du `:compose.postgres.yaml` aus `COMPOSE_FILE` und trägst die Verbindungsadresse mit deinen Zugangsdaten in `.env` ein. Halte die Datei geheim.

```sh title=".env"
DATABASE_URL=postgresql://homejam:password@db.example.com:5432/homejam?sslmode=require
```

Für eine Datenbank auf dem Docker-Host verwende `host.docker.internal`. Kodiere Sonderzeichen im Passwort, etwa `@` als `%40`. Das Beispiel setzt TLS voraus.

## Später die Datenbank wechseln {#switch}
::also datenbank wechseln, datenbank umziehen, anderer datenbankserver, postgres version, letzter snapshot

Wenn du nur die Adresse änderst, bleibt die Bibliothek zurück. Erstelle zuerst ein [vollständiges Backup](backup#now), sichere `.env` und bereite eine leere Zieldatenbank vor. Stoppe Homejam, während die bisherige Datenbank noch läuft, und erstelle einen letzten Datenbankabzug.

```sh
docker compose stop homejam
docker compose run --rm --no-deps --entrypoint python homejam -m homejam.backup
docker compose down
```

Kopiere im Datenordner als Benutzer 1000 die Datei `backups/latest.db` nach `homejam.db`. Prüfe vorher, ob dort noch eine ältere Datei auf die Übernahme wartet. Richte die neue Datenbank ein und starte `./setup.sh start`. Behalte die alte Datenbank, bis du die neue geprüft hast. Den Wechsel zurück zu lokalem PostgreSQL oder auf eine neue Hauptversion beschreibt die [Serveranleitung](https://github.com/mr-shortman/homejam/blob/main/docs/server.md#database).

## Der Start bricht zum Schutz der Bibliothek ab {#startup}
::also datenbank leer, datenbank enthält bereits eine bibliothek, keine verbindung, .homejam-library, start fehlgeschlagen

- **Zwei Bibliotheken.** Enthalten `homejam.db` und PostgreSQL jeweils eine Bibliothek, hält Homejam an. Um PostgreSQL weiterzuverwenden, verschiebe die Datei an einen sicheren Ort. Um die Datei zu übernehmen, verbinde eine leere Datenbank.
- **Unerwartet leere Datenbank.** Wenn im Datenordner die Markierung `.homejam-library` liegt, prüfe `DATABASE_URL` und die Festplatte mit PostgreSQL. Verbinde die ursprüngliche Datenbank wieder oder [spiele ein Backup ein](backup#restore).
- **Verbindung fehlgeschlagen.** Prüfe Adresse und Zugangsdaten. Bei der mitgelieferten Datenbank helfen `./setup.sh logs postgres` und ein Vergleich mit dem ursprünglichen Passwort in `.env`.
