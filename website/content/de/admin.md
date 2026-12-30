---
title: Die Verwaltung
description: Alles unter Einstellungen → Verwaltung.
also: administration, admin seite, server verwalten, admin bereich
source: 0cc709756dd3
---
[[Einstellungen → Verwaltung]] sehen nur Admins, im Browser und in der Desktop-App.

![Die Verwaltung mit Nutzern, Einladungen und Speicher](admin)

## Die Abschnitte {#sections}
::also nutzer, speicher, alle importe, letztes backup, yt-dlp version

| Abschnitt | Wofür er da ist |
|---|---|
| [[Nutzer]] | [Rollen und löschen](accounts#remove) |
| [[Einladungen]] | [Links erstellen und widerrufen](accounts#invite) |
| [[Speicher]] | Wie viel Audio, Cover, Datenbank und Backups brauchen und was frei ist |
| [[Nodes und Backups]] | [Nodes](nodes) verbinden, Upload und Speicher des Servers begrenzen, den [Backup-Schlüssel](backup#nodes) sichern und den Fortschritt prüfen |
| [[Musikordner]] | [Ordner benutzen](folders) und nach Änderungen suchen |
| [[Bibliothek eines anderen Servers]] | [Zwei Server zusammenführen](merge-servers) |
| [[Klanganalyse]] | [Analyzer](analyzer) und ihr Fortschritt |
| **yt-dlp** | Version des Teils, der YouTube liest, und wann der letzte Download geklappt hat |
| [[Cookies]] | Siehe unten |
| [[Alle Importe]] | Die Downloads aller Nutzer, ohne private |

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
4. [[Einstellungen → Verwaltung → Cookies → cookies.txt hochladen]]

Wartende Downloads gehen sofort weiter. Kommt die Prüfung nach Wochen wieder, exportiere neue.
