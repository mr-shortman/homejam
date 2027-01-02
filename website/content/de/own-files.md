---
title: Eigene Dateien und CDs
description: MP3, FLAC und mehr von deinem Rechner, oder direkt von der Scheibe.
also: musik hochladen, mp3, flac, eigene musik, lokale dateien, bandcamp, itunes
source: 194ebcce138b
---
::apps web, desktop

## Dateien hochladen {#upload}
::also drag and drop, welche formate, mp3 flac ogg wav, ordner hochladen, maximale dateigröße

Zieh Dateien oder ganze Ordner irgendwo ins Fenster. Oder: [[Downloads → Hinzufügen → Eigene Musik hochladen]].

- **Formate:** MP3, FLAC, M4A, AAC, ALAC, OGG, Opus, WAV, AIFF, WMA, APE und mehr.
- **Größe:** bis 1 GB pro Datei.
- **Titel, Künstler, Album und Cover** kommen aus den Tags der Datei. Mehrere Künstler erkennt Homejam, wenn die Tags sie einzeln nennen.

Hochladen importiert noch nicht. Die Dateien warten auf der Seite [[Eigene Musik]], bis du sie geprüft hast, 7 Tage lang. Dort verbesserst du Angaben, lässt Songs weg und entscheidest, ob sie [privat](private) sind. Dann [[Songs importieren ({count})]].

Homejam lässt deine hochgeladene Datei unverändert. Lies nach, [wo die Songs liegen](quality#names) und [wann eine zusätzliche Kopie entsteht](folders#aac). Sichere die Originale, bevor du [Songs auf Nodes auslagerst](nodes#space).

:::tip Eine große Sammlung auf dem Server?
Lade sie nicht hoch. Lass Homejam [den Ordner dort abspielen, wo er liegt](folders).
:::

## Songs, die du schon hast {#existing}
::also schon in der bibliothek, überschreiben, ersetzen, doppelt hochgeladen, beide behalten

Dieselbe Datei wird von selbst übersprungen. Bei demselben Song aus einer anderen Quelle wählst du:

| Wahl | Was passiert |
|---|---|
| [[Überschreiben]] | Deine Datei ersetzt die Tonspur. Likes, Playlists, Angaben und Cover bleiben. Der Klang ändert sich für alle |
| [[Als private Version behalten]] | Deine Datei steht neben der anderen, nur für dich |
| [[Überspringen]] | Nichts ändert sich |

Eine private Datei ersetzt nie einen Song, den andere hören.

## Audio-CDs {#cd}
::also cd rippen, cd import, cd laufwerk, scheibe, cdparanoia, optical

::apps desktop

Die Desktop-App **für Linux** liest CDs im Laufwerk ihres Rechners ein, in voller Qualität.

1. Leg die CD ein und öffne [[Downloads → Hinzufügen → CD einlesen]].
2. Der Server fragt MusicBrainz, was es ist, und lädt das Cover. Prüfe die Namen und wähle die Ausgabe.
   Erkennt es die CD nicht, such nach dem Album, dem Künstler oder dem Barcode auf der Rückseite der Hülle. Es erscheinen nur Ausgaben mit so vielen Songs wie auf deiner CD.
3. Hake die Songs an und starte. Jeden fertigen kannst du hören, während der nächste gelesen wird.

Songs, die du schon hast, bekommen besseren Klang, wenn sie nicht schon verlustfrei sind. Das entscheidest du vor dem Start pro Song. Hat ein Song einen Lesefehler, putz die CD und versuch diesen Song noch einmal.

:::details Das Laufwerk wird nicht gefunden oder ist nicht lesbar
- Die App braucht die Programme `cd-paranoia` und `flac`. Das pacman-Paket installiert sie, das AppImage bringt sie mit.
- „Dieser Benutzer darf das CD-Laufwerk nicht lesen“: Nimm dich in die Gruppe von `/dev/sr0` auf, meist `sudo usermod -aG optical $USER` (oder `cdrom`), und melde dich neu am Rechner an.
- CDs, die mit Daten beginnen, gehen nicht.
:::
