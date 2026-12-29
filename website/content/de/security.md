---
title: Sicherheit
description: Was deinen Server schützt und was bei dir liegt.
also: sicher, hacker, im internet, absichern, datenschutz
source: 81c268b0ae2b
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

## Was deinen Server verlässt {#outgoing}
::also telemetrie, tracking, daten gesendet an, wer sieht meine daten, datenschutz, google sieht

Homejam hat keine Telemetrie und nirgendwo ein Konto. Mit anderen spricht der Server nur hierfür:

| Mit wem | Wann | Was |
|---|---|---|
| YouTube, YouTube Music | Suche, Download, Radio, Neuerscheinungen | Suchwörter und Kennungen von Songs, von der Adresse des Servers |
| SoundCloud | wenn du dort suchst oder einen Link einfügst | dasselbe |
| Spotify | Import per Link | die Adresse der Playlist |
| MusicBrainz, Cover Art Archive | CDs, „Aufnahme suchen“ | Kennung der CD, ISRC oder Titel und Künstler |

Sie sehen deinen Server, nicht dich als Person: keine Namen, keine Konten von Homejam. Titel privater Dateien werden nie von selbst gesendet.
