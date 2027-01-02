---
title: Offline hören
description: Im Flugzeug, im Keller, oder um Datenvolumen zu sparen.
also: offline, ohne internet, flugzeug, flugmodus, aufs handy laden, kein netz, reise, bahn, unterwegs
source: bc43623afebe
---
## Musik auf dem Gerät behalten {#download}
::also playlist herunterladen, offline speichern, album aufs handy, lieblingssongs offline

Drücke [[Herunterladen]] bei einer Playlist, einem Album oder deinen Lieblingssongs, oder wähle es im Menü eines Songs. Eine heruntergeladene Playlist bleibt aktuell: Neue Songs laden nach, entfernte gehen.

| | Browser, Desktop | Android, iPhone-App |
|---|---|---|
| Lädt, wenn die App zu ist | nein, lass sie offen | ja |
| Wartet auf WLAN | nein | ja, außer du schaltest [[Nur im WLAN herunterladen]] aus |

[[Einstellungen → Offline → Downloads auf diesem Gerät]] zeigt den belegten Platz und was da ist.

## Ohne Verbindung {#no-connection}
::also was geht offline, graue songs, änderungen ohne internet, offline liken

Die App merkt selbst, dass der Server weg ist, und zeigt, was auf dem Gerät liegt. Fehlende Songs sind grau. Du kannst weiter:

- Songs liken, Playlists ändern, anlegen und löschen. Das wird später alles gesendet
- wie gewohnt hören. Gehörtes kommt später mit der richtigen Zeit an

Eine Verbindung brauchst du für die Online-Suche, [Entdecken](explore), Importe, Radios und Partys und zum Folgen, Forken und Zusammenfügen von Playlists.

Ist eine Änderung später nicht mehr möglich, etwa weil die Playlist gelöscht wurde, sagt dir die App Bescheid.

## Offlinemodus {#mode}
::also internet ausschalten, datenvolumen sparen, datenverbrauch, offline erzwingen

[[Einstellungen → Offline → Offlinemodus]] lässt die App so tun, als gäbe es kein Internet, obwohl welches da ist. Gut bei schlechtem Netz oder um Daten zu sparen. Andere Geräte können dieses solange nicht steuern, und es verlässt eine Party. Der Schalter gilt nur für dieses Gerät.

## Wo die Dateien liegen {#place}
::also speicherort, sd-karte, externe festplatte, ordner ändern, downloads verschieben

::apps web, desktop, android, iphone

Unter [[Einstellungen → Offline → Speicherort]] wählst du einen Ordner, etwa auf einem anderen Laufwerk oder einer Speicherkarte. Deine Downloads ziehen dorthin um. Homejam legt darin einen eigenen Ordner an; leg nichts von dir hinein.

- Aus dem Speicher der App kommend werden die Songs noch einmal geladen, denn in deinem Ordner bekommen die Dateien Namen und Tags.

- In Browsern geht das nur mit Chrome und Edge am Rechner.
- Ist der Ordner weg, etwa weil das Laufwerk nicht verbunden ist, wartet die App darauf und löscht nichts.

## Downloads für DJ-Software und andere Player {#files}
::also dj mischpult, usb-stick, rekordbox, serato, traktor, lesbare dateinamen, mp3, flac, tags, playlist exportieren, musik auf stick kopieren, dateiformat

::apps web, desktop, android, iphone

Wähle einen Ordner als [Speicherort](#place), etwa auf einem USB-Stick. Jede heruntergeladene Playlist und jedes Album ist darin ein Ordner mit Dateien, die andere Programme lesen können:

```
Homejam/
  Party 2026/
    Daft Punk - One More Time.m4a
    Peggy Gou - Nanana.m4a
  Sunset/
    Daft Punk - One More Time.m4a
```

Titel, Künstler, Album und Cover stehen in den Dateien. Ein Song in zwei Playlists liegt doppelt da. Unter [[Dateiformat]] wählst du für dieses Gerät:

| | Gut für |
|---|---|
| AAC | die meisten Player und DJ-Programme; klein und nicht noch einmal umgewandelt |
| Beste Qualität | FLAC bei Songs, die der Server verlustfrei hat, sonst AAC. Der Player muss FLAC lesen können |
| MP3, 320 kbit/s | fast jedes Gerät. Der Server wandelt jeden Song um, das dauert länger und kostet etwas Qualität |

Der Ordner folgt deinen Playlists: Nimmst du einen Song aus einer Playlist, verschwindet er auch aus ihrem Ordner. Für ein Set, das sich nicht ändern darf, kopiere die Dateien woandershin.

## Mobile Daten {#data}
::also datenverbrauch, nur wlan, mobile daten, cache, wie viel datenvolumen

Rechne mit etwa 4 MB pro Song, bei verlustfreier Musik mit bis zu 60 MB. Die Handy-Apps können etwa 10 Sekunden des nächsten Songs vorladen, auch wenn du ihn überspringst.

Android speichert gestreamte Musik zwischen. Ab der Hälfte des laufenden Songs kann das iPhone den nächsten AAC-Song zusätzlich als Datei laden. Der Anfang kann so zweimal übertragen werden. Jede App speichert vorübergehend bis zu 1 GB. Wenn du offline hören willst, lade die Musik gezielt herunter.

## Abmelden und Konto wechseln {#logout}
::also bleiben downloads, downloads gelöscht, abmelden

Beim Abmelden bleiben die Downloads auf dem Gerät. Meldet sich ein **anderes** Konto an, werden sie gelöscht.

## Downloads sind weg oder starten nicht {#problems}
::also gerät voll, downloads verschwunden, iphone löscht downloads, download hängt

- **„Das Gerät ist voll“:** Schaff Platz, oder entferne Downloads.
- **Wartet auf WLAN:** Auch ein Hotspot zählt als mobile Daten.
- **iPhone, Web-App:** iOS darf den Speicher von Webseiten leeren, die lange nicht geöffnet wurden. Leg Homejam auf den Home-Bildschirm und öffne es ab und zu.
