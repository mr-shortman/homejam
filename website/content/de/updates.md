---
title: Aktualisieren
description: Ein Befehl. Mach es regelmäßig und als Erstes, wenn Downloads scheitern.
also: neue version, upgrade, server aktualisieren, neueste version, yt-dlp update
source: 244c46dfce31
---
```sh
cd ~/homejam
./setup.sh update
```

Das lädt die neuen Dateien und Images und startet neu, was sich geändert hat. Die Musik pausiert kurz, neu anmelden muss sich niemand.

## Warum so oft? {#why}
::also yt-dlp veraltet, youtube ändert sich, wie oft aktualisieren

YouTube ändert sich oft, und dann können alte Versionen nichts mehr laden. Ein neues Image gibt es nicht nur für eine neue Version von Homejam, sondern auch immer, wenn yt-dlp eine hat, der Teil, der YouTube liest. Einmal im Monat ist eine gute Gewohnheit, und sofort, wenn Downloads plötzlich scheitern.

## Die Apps aktualisieren {#apps}
::also android app aktualisieren, desktop app aktualisieren, app version

| App | Wie |
|---|---|
| Web-App | Von selbst |
| Android | Auf der Startseite erscheint ein Hinweis. `./setup.sh update` bringt die neue Version auf deinen Server |
| Linux, pacman | Mit dem System |
| Linux, AppImage | Von selbst beim Beenden, oder [[Einstellungen → Geräte → Neu starten]] |
| Windows | Das Installationsprogramm neu laden und starten |
| iPhone-App | [Per Kabel](apps#iphone) |

Aktualisiere zuerst den Server, dann die Apps.

## Zurück zu einer älteren Version {#rollback}
::also downgrade, rollback, homejam_version, version festlegen, update kaputt

1. Nimm ein [Backup](backup) von vor dem Update. Eine ältere Version kann eine neuere Datenbank nicht lesen.
2. Setze `HOMEJAM_VERSION` in `.env` auf einen älteren Tag aus [der Liste](https://github.com/mr-shortman/homejam/pkgs/container/homejam).
3. Hol das Backup zurück: `./setup.sh restore DATEI`

## Von Hand aktualisieren {#by-hand}
::also docker compose pull, git pull

```sh
git pull && docker compose pull && docker compose up -d
```

:::details Von einer Version namens betterspotify
Bis Dezember 2026 hieß Homejam betterspotify. Der Server benennt seine Daten beim ersten Start selbst um. Benenne den Dienst auch in eigenen Compose-Dateien um und häng an das erste `docker compose up` ein `--remove-orphans`, sonst behält der alte Container den Port. Die Handy-Apps heißen für das System neu: Installiere sie neu, melde dich an und lösche die alten.
:::
