---
title: Sicherheit
description: Was deinen Server schützt und was bei dir liegt.
also: sicher, hacker, im internet, absichern, datenschutz
source: 187440c4d515
---
## Was Homejam von selbst tut {#built-in}
::also brute force, rate limit, schutz, anmeldeversuche

- **Niemand registriert sich ohne Einladung,** und das erste Konto braucht einen Code aus dem Log.
- **Passwörter raten** wird gebremst: 5 Versuche pro Minute und Adresse, 20 Fehlversuche pro Konto in 15 Minuten. Wer schon angemeldet ist, bleibt drin.
- **HTTPS ist Pflicht.** Nur `http://localhost` geht ohne.
- **Ton bekommt nur, wer angemeldet ist.** Partygäste können suchen und einreihen, aber nichts hören.
- **Der Container** hat keine Administratorrechte und kann seine eigenen Programmdateien nicht ändern.

## Was du tun solltest {#checklist}
::also checkliste, server absichern, öffentlicher server

- Nimm für den Admin ein Passwort, das du sonst nirgends benutzt.
- Gib Konten nur Leuten, denen du vertraust. Jeder kann geteilte Songs ändern und Platz verbrauchen.
- Öffne mit eigener Domain nur die Ports 80 und 443, nie 8000.
- [Aktualisiere](updates) regelmäßig, auch das System und Docker.
- Bewahre ein [Backup](backup) auf einem anderen Rechner auf.
- Halte `.env`, Datenordner, Logs und Backups privat. Sie enthalten Schlüssel und Cookies.
- Beende eine [Party](party) mit öffentlichem Link, wenn sie vorbei ist.

## Was den Server verlässt {#outgoing}
::also telemetrie, tracking, wer sieht meine daten, datenschutz, was sieht google, spotify vorschläge, node betreiber

Homejam sammelt keine Telemetrie. Externe Musikdienste sehen die IP-Adresse, von der die Anfrage kommt. Das kann die des Servers oder einer [Node](nodes#loading) sein. Deinen Homejam-Benutzernamen sendet Homejam dabei nicht mit.

| Dienst | Wann | Was |
|---|---|---|
| YouTube, YouTube Music | Suche, Downloads, Radio, Entdecken und Neuerscheinungen | Suchbegriffe, Song- und Künstler-IDs. Für Entdecken auch Titel geteilter eigener Dateien und von Songs aus [importierten Verläufen](import-export#history) |
| SoundCloud | Suche, Links und Wiedergabe | Suchbegriffe und Links zu Songs |
| Spotify | Playlist-Importe, Radio, Entdecken und ähnliche Künstler | IDs von Playlists, Songs oder Künstlern, Titel und Künstlernamen. Spotify liefert Vorschläge, nie Audio |
| MusicBrainz, Cover Art Archive | CDs, Aufnahme suchen | Disc-ID, ISRC, Titel und Künstler, ID der Veröffentlichung oder deine Suche nach einem Album |

Um Spotify-Vorschläge abzuschalten, lass [`SPOTIFY_SEARCH_QUERY_HASH`](configuration#sources) leer. Importe funktionieren weiter.

[Node-Backups](backup#nodes) sind verschlüsselt. Wer die Node betreibt, sieht die ihr zugewiesenen Suchanfragen und Downloads, kann [abspielbare Kopien](nodes#copies) hören und sieht bei [direkten Streams](nodes#delivery) die IP-Adresse der Hörer. Erlaube nur Aufgaben, für die du der Person vertraust.
