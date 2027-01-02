---
title: Konten und Einladungen
description: Das erste Konto, weitere Leute, Passwörter und Anmeldungen.
also: benutzer, nutzer, familie, freunde, mehrere benutzer
source: e92c43824ae1
---
## Das erste Konto {#first}
::also einrichtungscode, setup link, admin konto, admin anlegen, link verloren

Es wird der **Admin**. `setup.sh` legt es für dich an oder zeigt einen Link, in dem ein Code steckt. Der Code verhindert, dass Fremde schneller sind, wenn der Server schon im Internet steht. Link verloren?

```sh
./setup.sh link
```

## Jemanden einladen {#invite}
::also freund einladen, freundin, mitbewohner, einladungslink, nutzer hinzufügen, konto erstellen, registrieren, einladung abgelaufen, qr-code

Ohne Einladung kommt niemand hinein. Als Admin:

- In der App: [[Einstellungen → Verwaltung → Nutzer und Einladungen → Einladung erstellen]]. Schick den Link, oder lass den QR-Code scannen.
- Auf dem Server: `./setup.sh invite`

Jeder Link legt **ein** Konto an und gilt **7 Tage**. [[Widerrufen]] beendet ihn früher. Mit Tailscale muss die andere Person zuerst in dein Tailnet.

Ein Benutzername hat 3 bis 32 Zeichen: Buchstaben, Ziffern, `_`, `.` und `-`. Ein Passwort hat mindestens 10.

## Wer sieht was {#sharing}
::also rechte, berechtigungen, können andere meine musik sehen, gemeinsame bibliothek, privatsphäre zwischen nutzern

| Gehört allen | Nur deins |
|---|---|
| Die Bibliothek: Songs, Alben, Künstler | Likes, Lieblingsalben, Verlauf, Warteschlange, Radios |
| Angaben, Cover und Schnitte geteilter Songs. Eine Änderung gilt für alle | Deine Playlists, bis du sie [teilst](playlists#share) |
| | [Private Songs](private) |
| | Deine Einstellungen und Geräte |

Einen geteilten Song darf jeder verbessern. Löschen dürfen ihn nur, wer ihn importiert hat, und Admins.

## Passwort ändern {#password}
::also neues passwort, passwort wechseln

[[Einstellungen → Konto → Passwort]]. Alle anderen Anmeldungen enden, du meldest dich also auf deinen übrigen Geräten neu an.

## Passwort vergessen {#forgot}
::also passwort zurücksetzen, passwort verloren, ausgesperrt, admin passwort verloren

Einen Link „Passwort vergessen“ gibt es nicht, weil der Server keine Mails schicken kann. Solange du irgendwo angemeldet bist, kommst du dort an deine Musik, aber zum Ändern brauchst du das alte Passwort. Der ehrliche Ausweg: Ein Admin löscht das Konto und schickt eine neue Einladung. Geteilte Songs bleiben; Playlists, Likes, Verlauf und private Songs des Kontos sind weg.

Für das einzige Admin-Konto gibt es keinen Weg zurück. Mach rechtzeitig jemanden zum zweiten Admin.

## Anmeldungen sehen und beenden {#sessions}
::also aktive sitzungen, überall abmelden, handy verloren, gestohlen, gerät abmelden

[[Einstellungen → Konto → Aktive Sitzungen]] listet jeden Browser und jede App, die angemeldet ist. [[Abmelden]] beendet eine davon, etwa auf einem verlorenen Handy. Von selbst endet eine Anmeldung nach 30 Tagen ohne Benutzung und auf jeden Fall nach 90 Tagen.

## Jemanden entfernen {#remove}
::also nutzer löschen, konto löschen, zum admin machen, rolle ändern

[[Einstellungen → Verwaltung → Nutzer und Einladungen]]. Dort machst du auch jemanden zum Admin und zurück. Löschst du ein Konto, gehen seine Playlists, Likes, sein Verlauf und seine privaten Songs mit. Was es in die gemeinsame Bibliothek gebracht hat, bleibt, und löschen können das dann nur noch Admins. Mindestens einen Admin gibt es immer.
