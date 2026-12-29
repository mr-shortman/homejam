---
title: Suche nach Klang
description: Beschreibe eine Stimmung, einen Ort oder ein Instrument und finde passende Songs.
also: nach stimmung suchen, musik beschreiben, ki suche, ähnlicher klang, klingt ähnlich, semantische suche
source: f4e9eb4e7945
---
::apps web, desktop, android, iphone

## Beschreib, was du hören willst {#describe}
::also nach klang, beispiele, stimmungssuche, nach gefühl suchen

Wechsle auf der Suchseite von [[Nach Namen]] zu [[Nach Klang]] und schreib einen Satz, auf Deutsch oder Englisch:

- [[Nachts allein im Regen Auto fahren]]
- [[Wütender Straßenrap mit hartem Bass]]
- [[Ruhige Akustikgitarre am Lagerfeuer]]

Die Songs deiner Bibliothek, die am besten passen, kommen zuerst. YouTube wird dabei nicht durchsucht.

## Songs, die ähnlich klingen {#similar}
::also klingt ähnlich, ähnliche songs, mehr davon

[[Klingt ähnlich]] im Menü eines Songs listet die nächsten Verwandten in deiner Bibliothek. Das geht auch, wenn die Suche nach einer Beschreibung ausgeschaltet ist.

## Eine Beschreibung verbessern {#description}
::also analyse, beschreibung bearbeiten, falsches genre, falsche stimmung

::apps web, desktop

Ein Analyzer mit Grafikkarte schreibt zu jedem Song einen kurzen Text: Genre, Stimmung, Instrumente, wozu er passt. Ab und zu liegt er daneben. [[Bearbeiten → Analyse]] im Menü eines Songs zeigt den Text und lässt dich einen besseren schreiben, der dann für alle gilt. [[Wiederherstellen]] holt den alten zurück.

## Es funktioniert nicht {#problems}
::also noch kein song analysiert, ausgeschaltet, nicht analysiert, klangsuche fehlt

| Was du siehst | Was es bedeutet |
|---|---|
| „Es wurde noch kein Song analysiert“ | Ein Admin muss erst einen [Analyzer](analyzer) einrichten |
| „Die Songs werden gerade analysiert“ | Es geht von selbst los, sobald der Analyzer den Teil geschickt hat, der Texte versteht |
| „Die Suche nach Klang ist ausgeschaltet“ | Der Server hat zu wenig Arbeitsspeicher. [`SOUND_SEARCH`](configuration#search) schaltet sie ein |
| Ein neuer Song fehlt | Er wird analysiert, wenn der Rechner mit dem Analyzer das nächste Mal an ist |
| Ein privater Song fehlt | Private Songs werden nur analysiert, wenn du es [erlaubst](private#analyze) |

Die erste Suche nach einer Weile dauert ein paar Sekunden, weil der Server das Modell laden muss.
