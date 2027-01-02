---
title: Zwei Server zusammenführen
description: Die Bibliothek eines anderen Homejam übernehmen, mit Konten, Playlists und Verlauf.
also: bibliotheken vereinen, bibliothek übertragen, server verbinden, bibliothek übernehmen
source: 9039267427cd
---
Aus zwei Homejam-Servern wird einer: Konten, Songs, Playlists, Lieblingssongs und Verlauf. Was da ist, bleibt, und was beide haben, steht nicht doppelt da. Der andere Server wird nicht verändert.

## So geht es {#steps}
::also übertragungscode, bibliothek senden, bibliothek empfangen

Beide Server brauchen eine aktuelle Version, und der empfangende darf nicht älter sein. Der sendende muss die Adresse des empfangenden erreichen, nicht umgekehrt. Ein Server zu Hause kann also an einen im Internet senden.

1. Öffne auf dem **empfangenden** Server [[Einstellungen → Verwaltung → Musik → Bibliothek eines anderen Servers]], drücke [[Bibliothek übernehmen]] und kopiere den Code. Er gilt 24 Stunden.
2. Füge den Code auf dem **sendenden** Server an derselben Stelle ein und drücke [[Diese Bibliothek senden]].
3. Der empfangende Server vergleicht beide und zeigt, was passieren wird. Prüfe es (siehe unten).
4. [[Jetzt zusammenführen]].

Beide sind solange benutzbar, und du kannst die Seite schließen. Eine verlorene Verbindung verzögert es nur. Die Bibliothek ändert sich erst ganz am Ende, auf einmal. Vorher wird die Datenbank als `data/backups/before-transfer.db` gesichert.

## Was du entscheidest {#choices}
::also konten zuordnen, besseres audio, gleicher playlist name

- **Konten:** wer zu wem wird, ein neues Konto, oder weggelassen. Neue Konten behalten ihr Passwort und sind nie Admins.
- **Songs, die hier eine andere Quelle haben:** das verlustfreie Audio übernehmen, das von hier behalten oder beide haben.
- **Playlists mit gleichem Namen:** zusammenführen oder getrennt lassen.

## Wenn die Übertragung stockt {#retry}
::also übertragung unterbrochen, noch einmal versuchen, proxy upload limit, fortsetzen, zu wenig platz, songs fehlen

Lies die Meldung auf beiden Servern. Nach einem Verbindungsabbruch oder bei voller Festplatte geht es automatisch weiter, sobald das Problem behoben ist. Aktuelle Server senden große Dateien in Teilen von 4 MB. Der Proxy auf der Empfangsseite muss Anfragen von mindestens 5 MB ohne zusätzliche Anmeldung durchlassen.

Behebe andere Fehler und drücke auf dem sendenden Server [[Noch einmal versuchen]], wenn der Knopf erscheint. Du kannst denselben Code verwenden, solange er gültig ist und die Übertragung nicht abgebrochen wurde. Songs, die nur auf [Nodes](nodes#space) liegen, holt der Sender von dort. Ist eine solche Node nicht erreichbar, wartet die Übertragung. Um ohne ihre Songs weiterzumachen, entferne die Node auf dem Sender. Einzelne unlesbare Songs bleiben zurück. Schau ins Protokoll des Senders und wiederhole die Übertragung nach der Reparatur der Datei.

## Was nicht mitkommt {#not-included}
::also was fehlt nach dem zusammenführen

Anmeldungen, API-Tokens, Lautsprecher, Bridges, Analyzer, Nodes, `cookies.txt`, die Liste der Importe, Warteschlangen und Radios.

Du kannst es später wiederholen: Dann kommt nur, was neu ist, nichts steht doppelt da.
