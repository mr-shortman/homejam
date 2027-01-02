---
title: Eine vorhandene Sammlung benutzen
description: Ordner auf dem Server dort abspielen, wo sie liegen, oder Dateien in einen Eingangsordner legen.
also: vorhandene bibliothek, nas, musikordner, einbinden, netzlaufwerk, große sammlung
source: 7f81d7456f7b
---
Es gibt zwei Wege, und sie tun das Gegenteil voneinander:

| | Musikordner | Eingangsordner |
|---|---|---|
| Gut für | eine Sammlung, die du selbst in Ordnung hältst | Dateien, die Teil von Homejam werden sollen |
| Was Homejam tut | spielt sie dort, wo sie liegen, ändert nichts | kopiert sie in seine Bibliothek |
| Du löschst eine Datei | der Song spielt nur, solange es eine AAC-Kopie gibt | nichts passiert |

## Musikordner {#music-folders}
::also ohne kopieren abspielen, nur lesend, nas, fünf ordner, durchsuchen, ordner hinzufügen

1. Starte `./setup.sh server` und sag Ja zu **Weitere Einstellungen**. Nenne bis zu fünf Ordner.
2. Öffne in der App [[Einstellungen → Verwaltung → Musik → Musikordner]] und drücke [[Ordner benutzen]]. Wähle, wer die Songs sieht: alle oder ein Konto.
3. Die Songs erscheinen, während sie gelesen werden. Homejam sucht alle 15 Minuten nach Änderungen, oder sofort mit [[Jetzt nach Änderungen suchen]].

Die Ordner sind **nur lesend** verbunden, Homejam kann darin also nichts ändern oder löschen. Die Dateien müssen für andere lesbar sein: `chmod -R o+rX /pfad/zur/musik`.

:::details Von Hand
Häng `:compose.folders.yaml` an `COMPOSE_FILE` in `.env` an und nenne die Ordner, dann `docker compose up -d`:

```sh title=".env"
MUSIC_FOLDER=/data/music
MUSIC_FOLDER_2=/mnt/nas/flac
```

Ohne Docker: `MUSIC_FOLDERS=/data/music;/mnt/nas/flac`.
:::

## Wann legt Homejam eine Kopie an? {#aac}
::also alle songs im voraus umwandeln, aac-kopien, music_copies_gb, cache größe, erster start langsam

Homejam speichert jedes Cover und spielt FLAC sowie kompatibles AAC in M4A oder MP4 direkt ab. Für andere verlustfreie Formate wie WAV und ALAC legt es eine FLAC-Kopie an. Bei Formaten wie MP3 und Opus behält es eine AAC-Kopie.

Offline-Downloads, Partys, Lautsprecher und Geräte ohne FLAC brauchen AAC. Verlustfreie Songs wandelt Homejam normalerweise erst um, wenn jemand AAC braucht. Das gilt auch für Uploads und CDs. Auf einem PC dauert das etwa 2 Sekunden, auf einem Raspberry Pi 4 etwa 10 Sekunden. Homejam behält die zuletzt genutzten Kopien, standardmäßig bis zu 5 GB (`MUSIC_COPIES_GB`).

Damit jeder Song sofort startet, aktiviere [[Einstellungen → Verwaltung → Musik → Alle Songs im Voraus umwandeln]]. Rechne für die gesamte Bibliothek mit etwa 2 MB pro Minute verlustfreier Musik. Schaltest du das wieder aus, löscht Homejam überzählige Kopien. Um die Originale zu sichern, [nimm den Musikordner ins Node-Backup auf](backup#contents).

## Wie Namen gelesen werden {#names}
::also tags, ordnerstruktur, dateinamen, künstler album titel, cover.jpg, falsche namen

Zuerst zählen die Tags. Was sie nicht sagen, kommt vom Ort der Datei:

```sh
Artist/Album (1999)/01 - Title.flac
Artist/Album/CD 1/01 - Title.flac
```

Hat eine Datei kein Bild in sich, gilt `cover.jpg`, `folder.jpg`, `front.jpg` oder `album.jpg` daneben.

## Wenn sich Dateien ändern {#changes}
::also dateien umbenennen, dateien verschieben, tags ändern, datei fehlt, laufwerk nicht verbunden, nicht mehr benutzen

- **Verschoben, umbenannt oder neu getaggt:** Homejam erkennt den Song am Klang. Likes und Playlists bleiben, und auch, was du in der App verbessert hast.
- **Gelöschte Dateien** siehst du in der Verwaltung. Nur Songs mit AAC-Kopie spielen noch. Dort kannst du die fehlenden Songs entfernen.
- **Das Laufwerk ist nicht verbunden:** Ein leerer Ordner ändert nichts. Homejam wartet, bis die Dateien wieder da sind.
- **Ein Song, den die Bibliothek schon anderswoher hat,** wartet unter [Audioqualität](quality) auf deine Entscheidung.
- **[[Nicht mehr benutzen]]** nimmt die Songs aus Bibliothek, Playlists und Likes. Die Dateien bleiben.

## Eingangsordner {#inbox}
::also automatischer import, ordner überwachen, import ordner, auto import, inbox

Was du in diesen Ordner legst, wird von selbst importiert. `./setup.sh server` fragt unter **Weitere Einstellungen** danach: nach dem Ordner und dem Konto, dem die Songs gehören. Sie sind privat, wenn du nichts anderes sagst.

- Homejam sieht einmal pro Minute nach, auch in Unterordnern. Versteckte Dateien und Verknüpfungen bleiben außen vor.
- Kopiere große Dateien erst unter einer anderen Endung und benenne sie am Schluss um, damit keine halbe Datei gelesen wird.
- Eine einmal gelesene Datei wird nicht wieder gelesen, auch wenn du den Song gelöscht hast. Ändere ihr Datum (`touch`), um sie noch einmal zu importieren.
- Gibt es den Song schon, wartet er unter [[Downloads → Audioqualität]].

:::details Von Hand
```sh title=".env"
COMPOSE_FILE=compose.yaml:compose.postgres.yaml:compose.caddy.yaml:compose.music.yaml
IMPORT_USER=anna
IMPORT_FOLDER=/srv/music
IMPORT_PRIVATE=true
```
:::
