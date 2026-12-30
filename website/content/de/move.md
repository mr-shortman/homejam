---
title: Auf eine andere Platte oder einen anderen Rechner
description: Datenbank auf die SSD, Musik auf die große Platte, oder alles auf einen neuen Server.
also: umzug, migrieren, neuer server, rechner wechseln, server umziehen
source: d25d2f9915d4
---
## Zwei Platten {#two-disks}
::also ssd und hdd, zwei festplatten, musik auf andere platte verschieben, platte voll, homejam_media, datenbank und musik trennen, externe festplatte

Die Datenbank ist klein und mag eine schnelle Platte. Die Musik ist groß, und ihr ist es egal.

```sh
./setup.sh move
```

Das Skript fragt nach je einem Ordner:

| Ordner | Was darin ist |
|---|---|
| **Datenbank und Cover** (`HOMEJAM_DATA`), am besten auf einer SSD | lokales PostgreSQL, Cover, Datenbankabzüge, Modelle, `cookies.txt`, `backup.key` |
| **Musik** (`HOMEJAM_MEDIA`), auf der großen Platte | `music/` Songs mit lesbaren Namen, `audio/` private und geschnittene Songs sowie Kopien für die Wiedergabe, `uploads/` |

- Homejam kopiert die Musik im laufenden Betrieb. Für die letzten Änderungen stoppt es den Server und das lokale PostgreSQL. Eine externe Datenbank bleibt an ihrem Ort.
- Nach einem Fehler macht der Server mit den alten Ordnern weiter. Derselbe Befehl setzt dort fort, wo er aufgehört hat.
- Die alten Kopien bleiben, bis du sie löschst.
- Wähle einen **Ordner** auf der Platte, nicht die ganze Platte. Keiner der beiden darf im anderen liegen.
- Um nur die Datenbank zu verschieben, nenne für die Musik den jetzigen Ordner.

Ist die Platte mit der Musik nicht verbunden, startet der Server nicht. Das ist Absicht, sonst hielte er alle Songs für verloren.

## Auf einen anderen Rechner {#computer}
::also neuer server, raspberry pi auf pc, installation umziehen, rsync

**Mit einer kleinen Bibliothek:** `./setup.sh backup now` auf dem alten Rechner, `./setup.sh restore DATEI` auf dem [neuen](backup#restore).

**Mit viel Musik:**

1. Kopiere `setup.sh`, die Compose-Dateien und `.env` auf den neuen Rechner. Nutze dieselbe Version und behalte `SESSION_SECRET`. Passe Pfade, Proxy und `PUBLIC_URL` an. Bereite eine **neue, leere [Datenbank](database)** vor.
2. Kopiere bei laufendem Server den Inhalt des Datenordners mit `rsync -a --exclude=/postgres`. Kopiere auch separate Ordner für `HOMEJAM_MEDIA` oder `LIBRARY_FOLDER`.
3. Stoppe auf dem alten Rechner nur Homejam mit `docker compose stop homejam`. Lass PostgreSQL laufen. Erstelle mit `docker compose run --rm --no-deps --entrypoint python homejam -m homejam.backup` den letzten Datenbankabzug.
4. Wiederhole die Kopien und schließe `/postgres` weiterhin aus. Nutze `--delete` nur für eigene Zielordner, nachdem du die Pfade geprüft hast. Kopiere auf dem neuen Rechner im Datenordner als Benutzer 1000 die Datei `backups/latest.db` nach `homejam.db`. Starte `./setup.sh start`.
5. Gibt es eine neue Adresse? Starte `./setup.sh bridge`, `./setup.sh analyzer` und `./setup.sh node` dort neu, wo sie laufen. In den Apps: [[Einstellungen → Konto → Server wechseln]].
6. Heb die alten Daten auf, bis du ein Backup des neuen Servers einmal zurückgeholt hast.

:::warning Lass den alten Server ausgeschaltet
Übernimm den letzten Datenbankabzug in die neue Datenbank. Die Kopie eines laufenden PostgreSQL-Datenordners kann beschädigt sein. Binde schreibgeschützte Musikordner wieder ein und prüfe den [Umfang der Backups](backup#contents).
:::

## Zwei Server zusammenbringen {#merge}
::also server vereinen

Das ist etwas anderes: [Zwei Server zusammenführen](merge-servers).
