---
title: Auf eine andere Platte oder einen anderen Rechner
description: Datenbank auf die SSD, Musik auf die große Platte, oder alles auf einen neuen Server.
also: umzug, migrieren, neuer server, rechner wechseln, server umziehen
source: 2a03c1012ab2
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
| **Datenbank und Cover** (`HOMEJAM_DATA`), am besten auf einer SSD | Datenbank, Cover, Kopien der Datenbank, Modelle, `cookies.txt` |
| **Musik** (`HOMEJAM_MEDIA`), auf der großen Platte | `music/` Originale, `audio/` Kopien zum Abspielen, `uploads/` |

- Die Musik wird kopiert, während der Server läuft. Nur am Ende steht er kurz still.
- Nach einem Fehler macht der Server mit den alten Ordnern weiter. Derselbe Befehl setzt dort fort, wo er aufgehört hat.
- Die alten Kopien bleiben, bis du sie löschst.
- Wähle einen **Ordner** auf der Platte, nicht die ganze Platte. Keiner der beiden darf im anderen liegen.
- Um nur die Datenbank zu verschieben, nenne für die Musik den jetzigen Ordner.

Ist die Platte mit der Musik nicht verbunden, startet der Server nicht. Das ist Absicht, sonst hielte er alle Songs für verloren.

## Auf einen anderen Rechner {#computer}
::also neuer server, raspberry pi auf pc, installation umziehen, rsync

**Mit einer kleinen Bibliothek:** `./setup.sh backup now` auf dem alten Rechner, `./setup.sh restore DATEI` auf dem [neuen](backup#restore).

**Mit viel Musik:**

1. Leg auf dem neuen Rechner `setup.sh`, die Compose-Dateien und die `.env` des alten in einen Ordner. Behalte `SESSION_SECRET`, ändere `PUBLIC_URL`, wenn sich die Adresse ändert.
2. Kopiere den Datenordner mit `rsync -a`, während der alte Server noch läuft, und auch den Musikordner, falls es einen gibt. Das dauert am längsten.
3. Stoppe den alten mit `./setup.sh stop`, lass noch einmal `rsync -a --delete` laufen und starte den neuen mit `./setup.sh start`.
4. Gibt es eine neue Adresse? Starte `./setup.sh bridge` und `./setup.sh analyzer` dort neu, wo sie laufen. In den Apps: [[Einstellungen → Konto → Server wechseln]].
5. Heb die alten Daten auf, bis du ein Backup des neuen Servers einmal zurückgeholt hast.

:::warning Erst stoppen, dann kopieren
Kopiere als letzten Schritt nie die Datenbank eines laufenden Servers. So eine Kopie kann beschädigt sein.
:::

## Zwei Server zusammenbringen {#merge}
::also server vereinen

Das ist etwas anderes: [Zwei Server zusammenführen](merge-servers).
