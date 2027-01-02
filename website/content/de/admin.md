---
title: Die Verwaltung
description: Alles unter Einstellungen → Verwaltung.
also: administration, admin seite, server verwalten, admin bereich
source: a2d534ec2b03
---
[[Einstellungen → Verwaltung]] sehen nur Admins, im Browser und in der Desktop-App. Die Handy-Apps führen aus ihren Einstellungen dorthin.

![Die Übersicht der Verwaltung](admin)

## Die Seiten {#sections}
::also nutzer, speicher, alle importe, letztes backup, yt-dlp version, übersicht

| Seite | Wofür sie da ist |
|---|---|
| [[Übersicht]] | Was dich braucht, wie es um alles steht und wie viel Platz noch frei ist |
| [[Nutzer und Einladungen]] | [Links erstellen und widerrufen](accounts#invite), [Rollen und löschen](accounts#remove) |
| [[Musik]] | [Musikordner benutzen](folders) und [zwei Server zusammenführen](merge-servers) |
| [[Downloads]] | Wann der letzte Download geklappt hat, die Version von yt-dlp, das YouTube liest, die [Cookies](#cookies) und [[Alle Importe]] aller Nutzer, ohne private |
| [[Nodes und Backups]] | [Nodes](nodes) verbinden, Upload und Speicher des Servers begrenzen, den [Backup-Schlüssel](backup#nodes) sichern und den Fortschritt prüfen |
| [[Klanganalyse]] | [Analyzer](analyzer) und ihr Fortschritt |

Die Übersicht beginnt mit [[Braucht dich]]: eine Node mit einem Problem, eine fast volle Platte, ein Musikordner, der sich nicht lesen lässt, ein Backup-Schlüssel, der noch nicht gespeichert ist. Sonst steht dort [[Alles in Ordnung]].

Solange unter [[Speicher]] noch [[Wird berechnet…]] steht, misst der Server die Ordner im Hintergrund. Die Werte erscheinen von selbst. Ein roter Punkt an den Einstellungen und ein Hinweis auf der Startseite melden Admins [Probleme mit Nodes](backup#nodes).

## cookies.txt für YouTube {#cookies}
::also youtube bot-prüfung, bestätige dass du kein bot bist, roboter, altersbeschränkung, cookies hochladen, netscape format, cookies exportieren

Manche Videos sind nur für Angemeldete: solche mit Altersbeschränkung, oder alle, wenn YouTube deinen Server für einen Roboter hält. Die Cookies eines YouTube-Kontos helfen.

:::warning Nimm ein Konto, auf das du verzichten kannst
YouTube kann ein Konto sperren, das ein Server benutzt. Leg nur dafür ein neues Google-Konto an.
:::

1. Öffne ein **privates Fenster** im Browser und melde dich mit diesem Konto bei YouTube an.
2. Exportiere die Cookies von youtube.com mit einer Erweiterung, die das Netscape-Format schreibt, etwa „Get cookies.txt LOCALLY“.
3. Schließ das private Fenster, ohne dich abzumelden, sonst werden die Cookies ungültig.
4. [[Einstellungen → Verwaltung → Downloads → cookies.txt hochladen]]

Wartende Downloads gehen sofort weiter. Kommt die Prüfung nach Wochen wieder, exportiere neue.
