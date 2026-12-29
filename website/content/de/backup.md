---
title: Backup und Zurückholen
description: Einmal in eine Datei, oder jede Nacht verschlüsselt an einen anderen Ort.
also: daten sichern, sicherung, platte kaputt, datenverlust, restic, snapshot
source: c65c8f6d9825
---
:::warning Vor einer kaputten Platte schützt dich der Server nicht
Er schreibt jeden Tag eine Kopie seiner Datenbank und behält die letzten 7, aber auf derselben Platte und ohne die Musik.
:::

## Einmal, in eine Datei {#now}
::also manuelles backup, tar datei, alles exportieren

```sh
./setup.sh backup now
```

Einstellungen, Datenbank und die ganze Musik kommen in eine `.tar`, während die Musik weiterspielt. Nenne einen Ordner auf **einer anderen Platte**, wenn das Skript fragt. Die Datei enthält Passwörter und private Songs, bewahre sie sicher auf.

## Jede Nacht, verschlüsselt {#nightly}
::also automatisches backup, restic, rest-server, sftp, geplantes backup, systemd timer

```sh
./setup.sh backup nightly
```

Das Skript installiert [restic](https://restic.net) und fragt nach einem Ziel:

| Ziel | Beispiel |
|---|---|
| Eine andere Platte | `/mnt/backup/homejam` |
| Ein anderer Rechner mit SSH | `sftp:user@host:/homejam` |
| Ein rest-server | `rest:http://host:8000/homejam/` |

Es läuft jede Nacht gegen 3:30 Uhr und kopiert nur, was neu ist. Alte Stände bleiben.

:::warning Bewahre das Passwort woanders auf
Das Skript zeigt es am Ende einmal. Ohne es kann **niemand** das Backup lesen, auch du nicht.
:::

Sieh ab und zu nach, ob es läuft: `sudo systemctl status homejam-backup` und `sudo journalctl -u homejam-backup`.

## Zurückholen {#restore}
::also wiederherstellen, retten, backup einspielen, neuer rechner nach absturz

Aus einer Datei, auch auf einem neuen Rechner. Leg `setup.sh` dorthin und starte:

```sh
./setup.sh restore homejam-2026-12-28-120000.tar
```

Was vorher da ist, wird nur umbenannt, nicht gelöscht. Ist die Adresse jetzt eine andere, starte danach `./setup.sh server`.

:::details Aus dem nächtlichen Backup
```sh
sudo sh -c 'set -a; . /etc/homejam-backup.env; restic restore latest --target /restore'
```

Die Ordner kommen mit ihren vollen Pfaden zurück. Stoppe den Server und leg den Datenordner, den Musikordner, falls es einen gibt, und `.env` an ihre Plätze. Kopiere `backups/latest.db` nach `homejam.db`; ein `homejam.db-wal` oder `homejam.db-shm` von vorher darf es nicht geben. Lass alles 1000:1000 gehören und starte den Server.
:::

Probier es einmal aus, bevor du es brauchst. Lass dabei keinen zweiten Server gleichzeitig mit denselben Lautsprechern laufen.

## Was drin ist {#contents}
::also was wird gesichert, größe des backups, was enthält das backup

Datenbank (Konten, Playlists, Likes, Verlauf), Musik, Cover, `cookies.txt` und `.env`. Nicht drin: eigene [Musikordner](folders) und ein `LIBRARY_FOLDER` anderswo, weil sie nicht zu Homejams Ordner gehören.
