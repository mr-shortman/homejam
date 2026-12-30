---
title: Wie es innen funktioniert
description: Für Neugierige, was zwischen einem Tipp und dem Ton passiert.
also: technik, architektur, aufbau, tech stack, unter der haube
source: a39da4f1883c
---
Nichts davon brauchst du, um Homejam zu benutzen. Die ganze Geschichte mit allen Entscheidungen steht auf Englisch in [architecture.md](https://github.com/mr-shortman/homejam/blob/main/docs/architecture.md).

## Der Weg eines Songs {#song}
::also ablauf eines downloads, formate, umwandlung aac flac, was passiert beim import

::songway

1. **yt-dlp** lädt den Ton, oder deine Datei kommt an.
2. Homejam behält das **Original** eines Uploads. Beim [Auslagern auf Nodes](nodes#space) können später auch die lokalen Originale gelöscht werden.
3. **ffmpeg** misst die Lautstärke. Homejam streamt FLAC und kompatibles AAC direkt. Für verlustfreie Songs [erstellt es eine AAC-Kopie](folders#aac) in der Regel erst, wenn ein Gerät sie braucht.
4. Das Cover wird gespeichert und seine Hauptfarbe gemessen. Das ist die Farbe, die die App annimmt.
5. Alle Apps erfahren es sofort über die offene Verbindung.

## Eine Warteschlange, viele Geräte {#sync}
::also synchronisierung, events, sse, sitzung, konflikt

Der Server hält den einzigen gültigen Stand deiner Wiedergabe. Eine App tut sofort, was du tippst, und sagt es dem Server. War ein anderes Gerät schneller, übernimmt sie den neuen Stand und wiederholt deinen Tipp einmal. Jede App hat eine offene Verbindung (`/api/events`), über die Änderungen im selben Moment ankommen. Das Abspielen selbst ist ein normaler Download einer Datei, der überall beginnen kann.

## Partys im Takt {#party}
::also party synchronisierung, uhr, wie bleiben partys synchron

Der Server ist die Uhr. Er sagt, in welchem Moment ein Song beginnt, und jeder Lautsprecher vergleicht sich mehrmals pro Sekunde damit. Kleine Unterschiede schließt er, indem er eine Weile 2 Prozent schneller oder langsamer spielt, was niemand hört. Große mit einem Sprung.

## Suche nach Klang {#sound}
::also mulan, moss-music, embeddings, vektoren, fingerabdruck, ki

Der Analyzer macht aus jedem Song eine lange Reihe von Zahlen, einen Fingerabdruck seines Klangs. Das Modell **MuQ-MuLan** tut dasselbe mit Texten, und zwar so, dass ein Text und ein passender Song nah beieinander liegen. Mit einer Grafikkarte schreibt **MOSS-Music** außerdem zu jedem Song einen kurzen Text, der Stimmungen und Liedtexte besser kennt. Der Server vergleicht beides.

## Woraus es gemacht ist {#stack}
::also python, fastapi, postgresql, sqlite, react, electron, swift, kotlin, programmiersprache

| Teil | Gebaut mit |
|---|---|
| Server | Python, FastAPI, PostgreSQL, ffmpeg, yt-dlp |
| Datenbanksicherungen und Übertragungen zwischen Servern | SQLite |
| Bridge und Analyzer | Python |
| Node und verschlüsselte Backups | Python, restic |
| Web-App | React, TypeScript, Vite |
| Desktop-App | Electron um die Web-App |
| Android-App | Kotlin, Compose, Media3 |
| iPhone-App | Swift, SwiftUI |

Homejam läuft in einem Prozess und ist für einen Haushalt und Freundeskreis ausgelegt. PostgreSQL läuft separat.

## Der Datenordner {#data}
::also ordnerstruktur, homejam.db, was ist in data, datenbankdatei

| Pfad | Was es ist |
|---|---|
| `postgres/18/` | Lokale PostgreSQL-Datenbank mit Konten, Songdetails, Playlists und Verlauf |
| `homejam.db` | SQLite-Datei für den [Import in eine leere Datenbank](database#upgrade) |
| `music/` | [Songs mit lesbaren Namen](quality#names) |
| `audio/` | Kopien zum Abspielen, private und geschnittene Songs |
| `covers/` | Bilder |
| `backups/` | Die letzten 7 Kopien der Datenbank |
| `backup.key` | Schlüssel der [Node-Backups](backup#nodes). Bewahre eine Kopie außerhalb des Servers auf |
| `models/` | Textteil der Suche nach Klang |
| `apps/` | Die Android-App, die der Server verteilt |
| `cookies.txt` | Cookies für YouTube, falls es welche gibt |
