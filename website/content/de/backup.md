---
title: Backup und Zurückholen
description: Einmal in eine Datei, oder jede Nacht verschlüsselt an einen anderen Ort.
also: daten sichern, sicherung, platte kaputt, datenverlust, restic, snapshot
source: d2ba480134c8
---
:::warning Vor einer kaputten Platte schützt dich der Server nicht
Der Server behält die letzten 7 täglichen Datenbankkopien im Datenordner. Die Musik fehlt darin. Sichere ein vollständiges Backup auf einer anderen Platte oder einem anderen Rechner.
:::

## Automatische Backups auf einer Node {#nodes}
::also backup außer haus, backup schlüssel sichern, tägliches backup, restic, pause, unvollständig, aufbewahrung, backup-schlüssel sichern, schlüssel aufbewahren

[Richte eine Node ein](nodes#setup) und öffne [[Einstellungen → Verwaltung → Nodes und Backups]]. Bewahre den Schlüssel im Passwortmanager oder auf Papier getrennt vom Server auf. Bestätige mit [[Ich habe ihn woanders gespeichert]]. Ohne diesen Schlüssel kann ein Ersatzserver die Backups nicht lesen. Jede Node bekommt ein eigenes verschlüsseltes Backup.

- Unter [[Tägliches Backup um]] stellst du die Uhrzeit ein, die dein Browser anzeigt. [[Jetzt sichern]] startet einen zusätzlichen Lauf. Nach der ersten Sicherung gehen nur Änderungen über die Leitung.
- [[Pause]] hält auch geplante Backups für diese Node an, bis du [[Fortsetzen]] drückst. [[Abbrechen]] beendet nur den aktuellen Lauf.
- Unter [[Details]] siehst du Fortschritt, Geschwindigkeit, Verlauf und Fehler. Der Server behält 7 Tages-, 5 Wochen- und 12 Monatsstände und prüft jede Woche eine Stichprobe von 200 MB.

Ein unvollständiges Backup zählt nicht als vollständige Kopie. Schau im Verlauf nach unlesbaren Dateien oder einer fehlenden Platte, schließe sie wieder an und sichere erneut. Bis zur nächsten vollständigen Sicherung bleiben ältere Stände erhalten. Verliert der Server seinen Schlüssel, gib den gesicherten wieder ein. Ein neuer Schlüssel öffnet die alten Backups nicht.

## Einmal, in eine Datei {#now}
::also manuelles backup, tar datei, alles exportieren

```sh
./setup.sh backup now
```

Das Skript schreibt Datenbank, Einstellungen und lokal gespeicherte Musik in eine `.tar`-Datei. Die Musik spielt weiter. Wähle **eine andere Platte** und bewahre die Datei sicher auf. Sie enthält Passwörter und private Musik.

## Nächtliche Backups per systemd-Timer {#nightly}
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

## Von einer Node wiederherstellen {#restore-node}
::also node backup zurückholen, restore node, platte der node, restore-apply, fehlende dateien, before ordner

Richte zuerst mit `./setup.sh server` einen leeren Server ein. Halte den **ursprünglichen Backup-Schlüssel** bereit. Wähle auf dem Ersatzserver einen der beiden Wege.

- **Mit angeschlossener Platte der Node** rufst du `./setup.sh restore /mnt/disk/homejam-backup` mit dem tatsächlichen Backup-Ordner auf.
- **Über das Netz** fügst du auf dem neuen Server eine Node hinzu. Trage auf der bisherigen Node mit `./setup.sh node` die neue Serveradresse und den neuen Token ein. Behalte den bisherigen Backup-Ordner. Sobald die Verbindung steht, führe auf dem neuen Server `./setup.sh restore node` aus.

Gib den Schlüssel ein. Der Server bereitet die Wiederherstellung vor und füllt Lücken nach Möglichkeit aus älteren Backups. Wenn alles bereit ist, bestätigst du den Wechsel. Die bisherigen Daten kommen nach `before-…`. Bricht die Übertragung ab, wiederhole denselben Befehl. Nutze `./setup.sh restore-apply` nur, wenn das Skript dich nach einem Fehler im letzten Schritt dazu auffordert. Den bisherigen Datenbankstand findest du als `library.db` im gesicherten Ordner. Bei externer Datenbank rufe das Skript ohne `--yes` auf und bestätige das Ersetzen.

Erstelle über das Schlüsselsymbol neue Tokens für die Nodes. Lege wiederhergestellte Musikordner aus `restore/folders` im Medienverzeichnis zurück an ihren Platz und prüfe die Ordnereinstellungen. Kontrolliere Bibliothek und Wiedergabe, bevor du etwas löschst.

## Zurückholen {#restore}
::also wiederherstellen, retten, backup einspielen, neuer rechner nach absturz

Aus einer Datei, auch auf einem neuen Rechner. Leg `setup.sh` dorthin und starte:

```sh
./setup.sh restore homejam-2026-12-28-120000.tar
```

Bei einer Neuinstallation stellt das Skript die Bibliothek in [lokalem PostgreSQL](database#local) wieder her, auch wenn sie aus einer externen Datenbank stammt. Eine bestehende Installation behält ihre Datenbankeinstellungen. Der bisherige Datenordner bekommt die Endung `.before-DATE`. Hat sich die Adresse geändert, starte danach `./setup.sh server`.

Bei einer bestehenden externen Datenbank rufe den Befehl ohne `--yes` auf. Prüfe den Host, bevor du das Ersetzen bestätigst. Das Skript sichert die bisherige Bibliothek unter `data/before-DATE-external.db`.

:::details Aus dem nächtlichen Backup
```sh
sudo sh -c 'set -a; . /etc/homejam-backup.env; restic restore latest --target /restore'
```

Stoppe die Installation mit `docker compose down` und verschiebe die bisherigen Ordner an einen sicheren Ort. Lege Daten, Musik, gegebenenfalls den separaten Bibliotheksordner und `.env` an ihre vorgesehenen Plätze. Prüfe die Verbindungseinstellungen und verwende eine **eigene, leere Datenbank**. Kopiere im wiederhergestellten Datenordner `backups/latest.db` nach `homejam.db`. Prüfe, dass keine alten Dateien `homejam.db-wal` oder `homejam.db-shm` übrig sind. Gib Daten und Musik an Benutzer und Gruppe 1000 und starte `./setup.sh start`.
:::

Probier es einmal aus, bevor du es brauchst. Lass dabei keinen zweiten Server gleichzeitig mit denselben Lautsprechern laufen.

## Was ist enthalten? {#contents}
::also was wird gesichert, backup größe, musikordner enthalten, einstellungen, postgres backup, library_folder

Alle drei Methoden sichern die Bibliothek als portable SQLite-Datei, die Cover und die von Homejam gespeicherte Musik, auch in einem separaten `LIBRARY_FOLDER`. Das gilt für lokales und externes PostgreSQL. Der laufende Datenbestand in `postgres/` bleibt außen vor. Auch Archive aus der Zeit vor dem Umstieg von SQLite lassen sich einspielen.

- **Archiv und systemd-Timer.** Beide sichern `.env` mit. Sichere schreibgeschützte [Musikordner](folders) separat.
- **Node-Backups.** Sie enthalten den Sitzungsschlüssel. Hebe eine eigene Kopie von `.env` auf. Aktiviere unter [[Musikordner]] für jeden gewünschten Ordner [[Dateien auch auf den Nodes sichern]]. Ohne Originaldateien lassen sich nur vorhandene Kopien abspielen.
- **Für Musik, die nur auf Nodes liegt**, brauchst du diese Nodes weiter. Prüfe vor dem Entfernen, [welche abspielbaren Kopien dort liegen](nodes#copies).
