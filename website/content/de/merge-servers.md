---
title: Zwei Server zusammenführen
description: Die Bibliothek eines anderen Homejam übernehmen, mit Konten, Playlists und Verlauf.
also: bibliotheken vereinen, bibliothek übertragen, server verbinden, bibliothek übernehmen
source: d57b3c8f9023
---
Aus zwei Homejam-Servern wird einer: Konten, Songs, Playlists, Lieblingssongs und Verlauf. Was da ist, bleibt, und was beide haben, steht nicht doppelt da. Der andere Server wird nicht verändert.

## So geht es {#steps}
::also übertragungscode, bibliothek senden, bibliothek empfangen

Beide Server brauchen eine aktuelle Version, und der empfangende darf nicht älter sein. Der sendende muss die Adresse des empfangenden erreichen, nicht umgekehrt. Ein Server zu Hause kann also an einen im Internet senden.

1. Öffne auf dem **empfangenden** Server [[Einstellungen → Verwaltung → Bibliothek eines anderen Servers]], drücke [[Bibliothek übernehmen]] und kopiere den Code. Er gilt 24 Stunden.
2. Füge ihn auf dem **sendenden** Server an derselben Stelle ein.
3. Der empfangende Server vergleicht beide und zeigt, was passieren wird. Prüfe es (siehe unten).
4. [[Jetzt zusammenführen]].

Beide sind solange benutzbar, und du kannst die Seite schließen. Eine verlorene Verbindung verzögert es nur. Die Bibliothek ändert sich erst ganz am Ende, auf einmal. Vorher wird die Datenbank als `data/backups/before-transfer.db` gesichert.

## Was du entscheidest {#choices}
::also konten zuordnen, besseres audio, gleicher playlist name

- **Konten:** wer zu wem wird, ein neues Konto, oder weggelassen. Neue Konten behalten ihr Passwort und sind nie Admins.
- **Songs, die hier eine andere Quelle haben:** das verlustfreie Audio übernehmen, das von hier behalten oder beide haben.
- **Playlists mit gleichem Namen:** zusammenführen oder getrennt lassen.

## Was nicht mitkommt {#not-included}
::also was fehlt nach dem zusammenführen

Anmeldungen, API-Tokens, Lautsprecher, Bridges, Analyzer, `cookies.txt`, die Liste der Importe, Warteschlangen und Radios.

Du kannst es später wiederholen: Dann kommt nur, was neu ist, nichts steht doppelt da.
