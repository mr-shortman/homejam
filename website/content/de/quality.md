---
title: Audioqualität
description: Was verlustfrei ist, wie du besseren Klang bekommst und wo die Originale liegen.
also: klangqualität, verlustfrei, flac streaming, bitrate, besserer klang, hifi
source: 73bfa3c12455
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

Hat der Server nur noch wenig Bandbreite für den Upload, kann ein neuer Stream in AAC starten. Eine [Node](nodes#delivery) kann Streams übernehmen. Du kannst auf jedem Gerät [eine bevorzugte Quelle wählen](nodes#source).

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

## Die Dateien auf der Festplatte {#names}
::also wo sind meine songs, lesbare dateinamen, data/music, musik exportieren, bibliotheksordner, eine datei pro song

Gemeinsame Downloads, Uploads und CDs legt Homejam in `music/` im Datenordner oder unter `HOMEJAM_MEDIA` ab. Dateien wie `Künstler/Album/01 - Titel.flac` können auch andere Programme lesen. Homejam schreibt Titel, Künstler, Album und Cover in Downloads. Bei Opus entfällt das Cover. Hochgeladene Dateien bleiben unverändert.

:::warning Das kann die einzige Kopie sein
Bearbeite die Songs in Homejam. Es benennt die Dateien für dich um. Wenn du sie selbst verwalten möchtest, nutze einen schreibgeschützten [Musikordner](folders).
:::

Private Songs, die vollständigen Aufnahmen geschnittener Songs und Kopien zum Abspielen bleiben in `audio/`. Dort liegen auch ältere Uploads, von denen nur noch eine Kopie zum Abspielen existiert.

Für eine andere Festplatte hänge `:compose.library.yaml` an `COMPOSE_FILE` an und setze `LIBRARY_FOLDER` auf einen eigenen Ordner, der dem Benutzer 1000 gehört. Halte ihn von den schreibgeschützten Musikordnern getrennt. Alle drei [Backup-Verfahren](backup#contents) sichern ihn mit.

Homejam kann FLAC und kompatible AAC-Dateien direkt aus dem Original streamen. Dabei lässt es Tags und Cover weg. Lies nach, [wann eine Kopie entsteht](folders#aac) und [was beim Update mit älteren Dateien passiert](updates#storage).
