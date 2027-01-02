---
title: Importieren und exportieren
description: Nimm deine Musik, Playlists und deinen Hörverlauf in ein anderes Homejam oder eine andere App mit, oder hol sie von dort.
also: import, export, meine daten sichern, zu anderer app wechseln, playlists übertragen, homejam datei, m3u, csv, rekordbox, itunes, last.fm, listenbrainz, google takeout
source: 429fd9fd8583
---
[[Einstellungen → Import und Export]] im Browser oder in der Desktop-App. Das kann jeder mit den eigenen Daten tun. Für einen ganzen Server gibt es [zwei Server zusammenführen](merge-servers) und das [Backup](backup).

## Eine Datei importieren {#import}
::also playlist importieren, m3u import, csv import, spotify daten, youtube music takeout, itunes mediathek, rekordbox import, scrobbles importieren, tunemymusic, soundiiz

1. [[Datei auswählen]]. Homejam erkennt selbst, was es ist.
2. Hake an, was du willst. Bei jeder Playlist steht, wie viele ihrer Songs du schon hast.
3. [[Importieren]].

Songs aus der Bibliothek stehen sofort in ihren Playlists. Die anderen sucht Homejam auf YouTube Music, und du [prüfst die Treffer](spotify#review), bevor etwas geladen wird. Danach kommen sie an ihren Platz zwischen den anderen.

| Von | Datei | Was mitkommt |
|---|---|---|
| Homejam | `.homejam` | Alles, auch die Songs selbst, wenn sie im Export stecken |
| Spotify | das ZIP-Archiv mit [deinen Daten](https://www.spotify.com/account/privacy/) oder eine CSV von [Exportify](https://exportify.net) | Playlists, Lieblingssongs, Favoriten, Hörverlauf |
| YouTube Music | das ZIP-Archiv von [Google Takeout](https://takeout.google.com). Nimm für den Verlauf JSON | Playlists, Mediathek, Verlauf. Diese Songs müssen nicht gesucht werden |
| Andere Dienste | CSV von TuneMyMusic oder Soundiiz | Playlists, Lieblingssongs |
| iTunes, Apple Music, rekordbox | die XML-Datei der Mediathek | Playlists, die Songs der Mediathek |
| Last.fm, ListenBrainz | CSV oder `.scrobbler.log`, der ZIP-Export von ListenBrainz | Hörverlauf |
| Player | M3U, XSPF, JSPF | Playlists |

Auch ein ZIP-Archiv mit mehreren solcher Dateien geht.

Wiedergaben von Songs aus deiner Bibliothek kommen in deinen Verlauf. Importiere die Datei noch einmal, wenn du mehr davon hast: Nichts zählt doppelt.

**Playlists mit gleichem Namen** bekommen die neuen Songs. Willst du lieber eine zweite, wähle [[Neue anlegen]].

## Dein Hörverlauf von Spotify {#history}
::also spotify verlauf, hörverlauf, erweiterter streamingverlauf, bessere empfehlungen, endsong, streaming history json

Daraus lernt Homejam, was du magst. Auch Songs, die du nicht hast, zählen: Für sie wird nichts geladen, aber deine [Mixe und Vorschläge](explore#lists) werden besser.

1. Öffne [Spotifys Datenschutz-Seite](https://www.spotify.com/account/privacy/) und fordere den **erweiterten Streamingverlauf** an. Darin steht alles, was du je gehört hast, und es dauert bis zu 30 Tage. Die Kontodaten kommen schneller, enthalten aber nur das letzte Jahr.
2. Spotify schickt dir eine E-Mail mit einem ZIP-Archiv. Entpacke es nicht.
3. Importiere es wie oben beschrieben und lass [[Hörverlauf]] angehakt.
4. Wähle [[Deine Mixe ansehen]].

Andere Verläufe, etwa von Last.fm, gehen genauso. Homejam merkt sich nur, wie oft du einen Song in welchem Monat gehört hast. Das sieht sonst niemand. Zum Löschen öffne [[Einstellungen → Privatsphäre]] und nimm [[In anderen Apps gehört]].

## Exportieren {#export}
::also bibliothek exportieren, playlist exportieren, playlist mit songs herunterladen, usb stick, dj software, serato, traktor, an last.fm scrobbeln

1. Wähle das Format.
2. Hake die Playlists an und was sonst in die Datei soll.
3. [[Exportieren]]. Der Browser lädt die Datei herunter.

| Format | Wofür |
|---|---|
| Homejam | Ein anderes Homejam, oder als eigene Kopie von allem. [Das Format ist offen](https://github.com/mr-shortman/homejam/blob/main/docs/homejam-format.md) |
| M3U, XSPF | VLC, Autoradios und andere Player |
| CSV | TuneMyMusic, Soundiiz, Tabellenprogramme |
| JSPF, ListenBrainz | Playlists und Hörverlauf für ListenBrainz |
| rekordbox, iTunes | DJ-Software, Musik auf dem Mac |
| Last.fm, Scrobbler | Hörverlauf als Tabelle oder als `.scrobbler.log` |

### Mit oder ohne die Songs {#audio}
::also export mit audio, mp3 dateien exportieren, flac exportieren, songs fehlen nach import

- [[Ohne]]: eine kleine Datei. Ein anderes Homejam lädt die Songs neu. Songs, die jemand [hochgeladen](own-files) hat, gibt es nur auf diesem Server; dort werden sie deshalb auf YouTube Music gesucht.
- [[AAC, klein]] und [[Beste Qualität]]: Die Songs stecken in einem ZIP-Archiv, für andere Programme mit Titel, Künstler und Cover. Das können viele Gigabyte sein.

Trag für rekordbox und iTunes auch den [[Ordner auf deinem Computer]] ein, in den du das Archiv entpackst. Dort suchen diese Programme die Songs.

Songs, die andere [privat](private) halten, sind nie in deiner Datei.
