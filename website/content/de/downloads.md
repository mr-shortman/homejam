---
title: Downloads verfolgen
description: Was gerade lädt, was dich braucht und was du tust, wenn etwas scheitert.
also: importe, download seite, fortschritt, download warteschlange, pfeil mit zahl
source: ebd78144872c
---
Der Pfeil oben in der Web-App öffnet [[Downloads]]. Eine Zahl daneben sagt, wie viele Songs laden, ein Punkt bedeutet, dass etwas dich braucht.

## Die Seite {#page}
::also braucht dich, lädt gerade, fertig, archiv

| Teil | Was dort steht |
|---|---|
| [[Braucht dich]] | Spotify-Treffer zum Prüfen, wartende Uploads, Importe mit gescheiterten Songs |
| [[Lädt gerade]] | Was unterwegs ist, mit Fortschritt |
| [[Fertig]] | Abgeschlossene. Nach einem Tag wandern sie von selbst ins Archiv |
| [[Archiv]] | Alles von früher. [[Archiv leeren]] löscht die Einträge, nie die geladenen Songs |

## Stoppen, wiederholen, löschen {#actions}
::also download abbrechen, import stoppen, erneut versuchen, import löschen, fehlgeschlagene wiederholen

- **[[Stoppen]]** behält Songs, die geladen sind. Die anderen verschwinden wieder aus der Bibliothek.
- **[[Erneut versuchen]]** lädt nur, was gescheitert ist.
- **[[Löschen]]** entfernt den Eintrag. Songs, die nie geladen wurden, gehen mit, geladene bleiben.

## Warum ist das so langsam? {#pace}
::also langsame downloads, pause zwischen downloads, beschleunigen, rate limit, 7 sekunden, hängt, dauert ewig

Damit YouTube den Zugang nicht sperrt, lässt Homejam pro Anschluss etwa 7 Sekunden zwischen zwei Downloadstarts. Nach einer Ruhezeit können die ersten drei ohne Pause starten. Songs, die du abspielen willst, haben Vorrang vor großen Importen.

Sperrt YouTube einen Anschluss, können [Nodes an anderen Orten](nodes#loading) weiterladen. Sind alle verfügbaren Anschlüsse gesperrt, versucht es Homejam nach 15 Minuten, dann nach 30 und schließlich nach einer Stunde automatisch wieder. SoundCloud und eigene Dateien laufen weiter.

Wer den Server betreibt, kann die Pause mit [`DOWNLOAD_PAUSE_S`](configuration#downloads) ändern. Eine kürzere macht Sperren wahrscheinlicher.

## Ein Song scheitert {#failed}
::also download fehlgeschlagen, nicht verfügbar, altersbeschränkung, ländersperre, bot-prüfung

Der Eintrag sagt, warum. Alle Gründe und was hilft stehen unter [Fehlermeldungen](errors#downloads). Zwei Antworten lösen die meisten: [den Server aktualisieren](updates) und eine [cookies.txt](admin#cookies) hochladen.
