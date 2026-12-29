---
title: Audioqualität
description: Was verlustfrei ist, wie du besseren Klang bekommst und wo die Originale liegen.
also: klangqualität, verlustfrei, flac streaming, bitrate, besserer klang, hifi
source: a87c0cc90e14
---
::apps web, desktop

[[Downloads → Audioqualität]] zeigt deine Bibliothek, die am längsten gehörten Songs zuerst, und wie gut die Quelle von jedem ist.

## Was du hörst {#playback}
::also welches format, aac oder flac, streaming qualität, offline qualität, lautsprecher qualität

| Wo | Format |
|---|---|
| Browser, Desktop und Handys, online | FLAC, wenn die Quelle verlustfrei ist, sonst AAC |
| Downloads für offline, Partys, Lautsprecher | immer AAC, weil es jedes Gerät abspielen kann |

Was von YouTube kommt, ist nie verlustfrei. Dafür brauchst du eigene Dateien, CDs oder einen Musikordner. Eine MP3 in FLAC umzuwandeln bringt nichts zurück, was fehlt.

## Einen Song durch eine bessere Datei ersetzen {#replace}
::also qualität verbessern, mp3 durch flac ersetzen, bessere version, vorschläge, dateien vergleichen

1. Zieh die Dateien auf die Seite [[Audioqualität]], oder leg sie in den [Eingangsordner](folders#inbox).
2. Homejam vergleicht sie mit der Bibliothek, über ihre MusicBrainz-Kennung oder über Künstler, Titel und Länge.
3. Prüfe, dass es dieselbe Aufnahme ist und keine andere Ausgabe, und drücke [[Tonspur ersetzen]].

Likes, Playlists und Verlauf bleiben. Die Änderung gilt für alle und entfernt einen [Schnitt](edit-songs#cut). [[Überspringen]] verwirft nur die vorgeschlagene Datei.

## Original unbekannt {#unknown}
::also unbekannte qualität, original wiederherstellen, keine messwerte, alte songs

„Unbekannt“ heißt, dass Homejam keine Messwerte hat, meist weil der Song vor langer Zeit importiert wurde und nur die AAC-Kopie da ist. Hast du noch genau die Datei, die du damals hochgeladen hast, füge sie hinzu, und [[Original wiederherstellen]] bringt sie zurück.

[[Aufnahme suchen]] in den Details eines Songs fragt MusicBrainz, welche Aufnahme es ist. Dafür verlassen nur der ISRC oder Titel und Künstler deinen Server, nie der Ton.

## Die Dateien auf der Platte {#names}
::also wo liegen meine songs, lesbare dateinamen, data/music, musik exportieren, dateien in anderen programmen, library folder

Die Originale liegen als `Artist/Album/01 - Title.flac` in `music` im Datenordner, auch andere Programme können sie also benutzen. Downloads tragen Titel, Künstler, Album und Cover als Tags. Dateien, die du hochgeladen hast, behalten jedes Byte.

Homejam benennt eine Datei um, wenn du ihren Song änderst. Ändere dort selbst nichts; dafür ist ein [Musikordner](folders) da. Private und geschnittene Songs liegen nicht dort, sondern unter einer Nummer in `audio`.

Sollen sie woanders liegen, häng `:compose.library.yaml` an `COMPOSE_FILE` an und setze `LIBRARY_FOLDER`. Dieser Ordner gehört dann nicht zu den Backups von `setup.sh`.

:::note Wie viel Platz?
Verlustfreie Songs gibt es bis zu dreimal: das Original, ein FLAC zum Streamen und eine AAC-Kopie. Bei FLAC-Dateien sind die ersten beiden etwa gleich groß.
:::
