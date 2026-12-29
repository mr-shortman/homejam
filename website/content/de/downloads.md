---
title: Downloads verfolgen
description: Was gerade lädt, was dich braucht und was du tust, wenn etwas scheitert.
also: importe, download seite, fortschritt, download warteschlange, pfeil mit zahl
source: fd1bd592309c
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

Mit Absicht. Zwischen zwei Downloads liegen etwa 7 Sekunden, weil YouTube Server sperrt, die zu oft fragen. Hundert Songs dauern rund 12 Minuten. Nach einer Ruhezeit starten die ersten drei sofort, und einzelne Songs kommen vor Alben und Playlists.

Begrenzt YouTube den Server trotzdem, wartet alles: 15 Minuten, dann 30, dann eine Stunde. Danach geht es von selbst weiter. Knöpfe drücken hilft nicht. SoundCloud und eigene Dateien laufen solange weiter.

Wer den Server betreibt, kann die Pause mit [`DOWNLOAD_PAUSE_S`](configuration#downloads) ändern. Eine kürzere macht Sperren wahrscheinlicher.

## Ein Song scheitert {#failed}
::also download fehlgeschlagen, nicht verfügbar, altersbeschränkung, ländersperre, bot-prüfung

Der Eintrag sagt, warum. Alle Gründe und was hilft stehen unter [Fehlermeldungen](errors#downloads). Zwei Antworten lösen die meisten: [den Server aktualisieren](updates) und eine [cookies.txt](admin#cookies) hochladen.
