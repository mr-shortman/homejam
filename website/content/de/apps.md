---
title: Die Apps holen
description: Für Browser, Android, iPhone, Linux und Windows.
also: app installieren, handy app, app herunterladen, client
source: 5130b967e1df
---
`./setup.sh apps` auf dem Server führt dich und zeigt einen QR-Code fürs Handy. Jede App beginnt mit denselben zwei Schritten: die **Adresse deines Servers**, dann deine **Anmeldung**. Mit Tailscale muss das Gerät zuerst im Tailnet sein.

## Welche nehme ich? {#compare}
::also vergleich, unterschiede der apps, was kann die app

| | Browser | Desktop | Android | iPhone-App |
|---|---|---|---|---|
| Abspielen, suchen, Playlists, Radio, Entdecken, Party | ✓ | ✓ | ✓ | ✓ |
| Offline hören | ✓ | ✓ | ✓ | ✓ |
| Downloads laufen weiter, wenn sie zu ist | – | – | ✓ | ✓ |
| Überblenden | ✓, nicht am iPhone | ✓ | ✓ | ✓ |
| Dateien hochladen, Spotify-Importe prüfen | ✓ | ✓ | – | – |
| Songs schneiden, ihre Quelle ändern | ✓ | ✓ | – | – |
| Einladungen, Verwaltung, Lautsprecher einrichten | ✓ | ✓ | – | – |
| Audio-CDs einlesen | – | Linux | – | – |
| Song als Klingelton | – | – | ✓ | – |

Was eine Handy-App nicht kann, ist einen Tipp entfernt: Sie öffnet dafür den Browser.

## Browser {#browser}
::also pwa, web app installieren, chrome, firefox, safari, edge, mac, macos, zum home-bildschirm

Öffne die Adresse deines Servers. Das war's. Als App mit eigenem Fenster und Symbol:

- **Chrome, Edge:** [[Einstellungen → Offline → App installieren]]
- **Safari auf dem Mac:** Ablage → Zum Dock hinzufügen
- **iPhone und iPad:** siehe unten

## Android {#android}
::also apk, apk installieren, unbekannte quellen, play store, android update

Android 8 oder neuer. Die App ist nicht im Play Store, sie kommt von deinem eigenen Server.

1. Öffne die Adresse deines Servers im Browser des Handys und melde dich an.
2. [[Einstellungen → Offline]], dann der Download unter [[Android-App]].
3. Öffne die Datei und erlaube dem Browser, sie zu installieren.

Später aktualisiert sich die App selbst von deinem Server: Oben auf der Startseite erscheint ein Hinweis. Kein Download in den Einstellungen? Dann verteilt der Server sie noch nicht: Starte dort `./setup.sh apps android` oder nimm [Homejam.apk](https://github.com/mr-shortman/homejam/releases/download/android/Homejam.apk) von GitHub.

## iPhone und iPad {#iphone}
::also ios, zum home-bildschirm, safari, app store, startbildschirm, ipa, sideload, iloader

Für die meisten ist die Web-App richtig:

1. Öffne die Adresse deines Servers in **Safari** und melde dich an.
2. Tippe auf **Teilen**, dann auf **Zum Home-Bildschirm**.

Sie spielt auch bei gesperrtem Bildschirm und kann Musik offline behalten. Wegen der Regeln von iOS kann sie nicht überblenden und keine eigene Lautstärke haben, und zwischen zwei Songs kann eine winzige Lücke sein.

:::details Die native App
Es gibt auch eine native App mit Überblenden, lückenloser Wiedergabe und Downloads im Hintergrund. Apple erlaubt sie ohne App Store nur mit etwas Aufwand: Du installierst sie per Kabel, und weil die Signatur eines kostenlosen Apple-Kontos nach **7 Tagen** endet, wiederholst du das jede Woche. Sie braucht iOS 26 oder neuer.

1. Installiere [iloader](https://github.com/nab138/iloader/releases) und `usbmuxd` auf dem Rechner. Verbinde das entsperrte iPhone und tippe auf „Diesem Computer vertrauen“.
2. Lade `homejam.ipa` von GitHub: Actions → „iOS app“ → neuester Lauf. Dafür brauchst du ein GitHub-Konto.
3. Melde dich in iloader mit einem Apple-Konto an und importiere die Datei. Nimm immer dasselbe Konto und lösche die App vor einem Update nicht, dann bleiben Anmeldung und Downloads.
4. Beim ersten Mal am iPhone: Einstellungen → Allgemein → VPN und Geräteverwaltung → dem Konto vertrauen, und Einstellungen → Datenschutz & Sicherheit → Entwicklermodus einschalten.

Lädt iloader ewig Geräte: Schließ es, zieh das iPhone ab, `sudo systemctl restart usbmuxd`, entsperre das iPhone und verbinde es wieder.
:::

## Linux {#linux}
::also appimage, arch, pacman, cachyos, ubuntu, debian, fedora, tray, autostart

`./setup.sh apps computer` installiert die richtige Version und trägt die Adresse deines Servers ein. Von Hand:

:::tabs
== Arch und Verwandte
Die Releases auf GitHub sind ein pacman-Repository. Vertraue einmal seinem Schlüssel:

```sh
curl -fLO https://github.com/mr-shortman/homejam/releases/latest/download/homejam.asc
sudo pacman-key --add homejam.asc
sudo pacman-key --lsign-key FDCF8880D79252300C90E5B1554D607D171A7447
```

Häng das ans Ende von `/etc/pacman.conf` und starte `sudo pacman -Syu homejam`. Updates kommen dann mit denen des Systems.

```ini title="/etc/pacman.conf"
[homejam]
SigLevel = Required
Server = https://github.com/mr-shortman/homejam/releases/latest/download
```
== Andere Distributionen
Lade das [AppImage](https://github.com/mr-shortman/homejam/releases/latest/download/Homejam-x86_64.AppImage), mach es ausführbar und starte es:

```sh
chmod +x Homejam-x86_64.AppImage
./Homejam-x86_64.AppImage
```

Es lädt neue Versionen selbst und ersetzt seine Datei beim Beenden. Leg es also in einen Ordner, in den du schreiben darfst.
:::

## Windows {#windows}
::also exe, smartscreen, der computer wurde durch windows geschützt, unbekannter herausgeber

Lade und starte [Homejam-Setup.exe](https://github.com/mr-shortman/homejam/releases/latest/download/Homejam-Setup.exe). Sie ist nicht signiert, deshalb warnt Windows: **Weitere Informationen** → **Trotzdem ausführen**. Sie braucht keinen Administrator. Für ein Update lade und starte sie noch einmal.

## Die Desktop-App im Alltag {#desktop}
::also tray, fenster schließen, medientasten, autostart, minimieren, beenden, gnome tray symbol fehlt

- **Fenster schließen** lässt die Musik weiterspielen. **Beenden** steht im Tray-Menü, oder [k:Strg+Q].
- **Medientasten** der Tastatur funktionieren, auch im Hintergrund.
- **Autostart:** [[Einstellungen → Geräte → Beim Anmelden starten]]. Der Rechner ist dann immer als [Gerät](devices) da.
- **GNOME** zeigt Tray-Symbole nur mit der Erweiterung „AppIndicator and KStatusNotifierItem Support“. Ohne sie starte die App noch einmal, um das Fenster zurückzuholen.

## Einen Link an Homejam teilen {#share}
::also teilen menü, kurzbefehl, siri, link aus youtube schicken, token

::apps web, android, iphone

Etwas in der YouTube-App gefunden? Teile es direkt in deine Bibliothek.

- **Android:** Teilen → Homejam, mit der App oder der installierten Web-App.
- **iPhone:** mit einem eigenen Kurzbefehl. [[Einstellungen → Import und Export → Teilen vom iPhone]] erstellt ein Token und zeigt Schritt für Schritt, wie du den Kurzbefehl baust. Das Token kann nur importieren, sonst nichts.
