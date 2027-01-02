---
title: Spotify-Playlists mitbringen
description: Homejam findet die Songs auf YouTube Music, du prüfst die Treffer.
also: spotify import, von spotify umziehen, playlist übertragen, von spotify wechseln, lieblingssongs spotify, csv
source: f0ae9eb69fec
---
Homejam holt keinen Ton von Spotify. Es liest die Liste der Songs und sucht jeden auf YouTube Music.

Für [Radio](radio), [Entdecken](explore) und [ähnliche Künstler](search#albums) kann der Server Spotify auch nach Vorschlägen fragen. Dafür brauchst du weder eine Anmeldung bei Spotify noch einen Playlist-Import.

## Mit einem Link {#link}
::also öffentliche playlist, künstler link, teilen link

1. In Spotify: Teilen → Link zur Playlist kopieren. Die Playlist muss öffentlich sein.
2. Füge den Link in die Suche von Homejam ein und importiere ihn.
3. Warte, bis alle Songs gesucht sind. Das dauert etwa drei Sekunden pro Song, und du kannst die Seite solange schließen.
4. Prüfe die Treffer (siehe unten) und starte den Import.

Ein Link bringt höchstens **500 Songs**. Für längere oder private Playlists und für deine Lieblingssongs nimm eine CSV-Datei.

## Mit einer CSV-Datei {#csv}
::also private playlist, lieblingssongs, exportify, mehr als 500, exportieren

1. Öffne [Exportify](https://exportify.net) im Browser, melde dich bei Spotify an und exportiere die Playlist. Du bekommst eine `.csv`-Datei.
2. In Homejam: [[Bibliothek → Neu → Aus einer anderen App importieren]], dann [[Datei auswählen]].

Eine Datei darf beliebig viele Songs haben, und die Daten, an denen du sie hinzugefügt hast, bleiben. Es geht jede CSV mit Spalten für Titel und Künstler. Songs, die schon in der Bibliothek sind, stehen sofort in der Playlist, die anderen nach deiner Prüfung.

**Alles auf einmal:** Fordere bei Spotify [deine Daten](https://www.spotify.com/account/privacy/) an. Im ZIP-Archiv, das ein paar Tage später kommt, stecken alle Playlists, Lieblingssongs und dein Hörverlauf. [Importiere es](import-export#import) auf demselben Weg.

## Die Treffer prüfen {#review}
::also treffer prüfen, falscher song, bewertung, kein treffer, kandidaten, remix statt original

[[Downloads → Prüfen]] zeigt jeden Song mit dem besten Treffer und einer Bewertung:

| Bewertung | Bedeutung |
|---|---|
| [[Gut]] | Titel, Künstler und Länge passen. Nichts zu tun |
| [[Prüfen]] | Wahrscheinlich richtig. Hör rein oder vergleiche |
| [[Schlecht]] | Wahrscheinlich falsch, oder es wurde nichts gefunden |
| [[Bekannter Treffer]] | Den hat auf diesem Server schon jemand bestätigt |

Der Filter [[Braucht Aufmerksamkeit]] zeigt nur, was du ansehen solltest. Öffne einen Song, um einen anderen Treffer zu wählen, mit anderen Wörtern zu suchen oder einen YouTube-Link einzufügen. [[Diesen Titel nicht importieren]] lässt ihn weg. Remixe, Cover und Live-Versionen verlieren Punkte, wenn der Name bei Spotify nichts davon sagt.

Drücke dann auf den Knopf mit der Anzahl der Songs. Du bekommst eine Playlist mit demselben Namen, und die Songs laden nacheinander.

:::note Es ist eine Kopie
Änderungen bei Spotify kommen später nicht nach. Importiere die Playlist dafür noch einmal: Songs, die schon da sind, werden nicht doppelt geladen.
:::

## Nicht gefunden oder nicht lesbar {#problems}
::also spotify_unavailable, spotify geht nicht, playlist nicht lesbar, private playlist fehler

- **„Spotify kennt diese Playlist nicht oder sie ist privat.“** Mach sie in Spotify öffentlich, oder nimm eine CSV-Datei.
- **„Spotify konnte nicht gelesen werden.“** Spotify hat etwas geändert. Aktualisiere den Server und nimm bis dahin eine CSV-Datei. Wer den Server betreibt, kann auch [neue Query-Hashes](configuration#sources) setzen.
