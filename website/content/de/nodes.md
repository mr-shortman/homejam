---
title: Eine Node einrichten
description: Sichere deine Musik an einem anderen Ort, verteile Downloads oder streame über eine zweite Leitung.
also: nodes und backups, zweiter rechner, außer haus, homejam-node, zusätzliche festplatte
source: 014ef2765b36
---
Eine Node ist ein Programm auf einem weiteren Rechner. Sie verbindet sich mit deinem Server. Konten, Zugriffsrechte und Playlists verwaltet weiter der Server. Für Backups eignet sich ein Rechner in einem anderen Gebäude, der immer an sein kann. Er braucht Platz auf der Platte und Zugang zu deinem Server. Einen offenen Port braucht er nur für [direktes Streaming](#delivery).

## Rechner verbinden {#setup}
::also node installieren, node hinzufügen, token, setup.sh node, docker compose, node einrichten, wie richte ich eine node ein

Führe auf dem Rechner, auf dem die Node laufen soll, diese Befehle aus.

```sh
curl -fsSLO https://raw.githubusercontent.com/mr-shortman/homejam/main/setup.sh
bash setup.sh node
```

1. Gib die Serveradresse ein und melde dich als Admin an. Betreibt jemand anders den Rechner, nutze die Variante mit Token weiter unten.
2. Gib der Node einen Namen. Wähle für **Ort** bei allen Nodes am selben Standort denselben Namen. Steht die Node beim Server, lass das Feld leer.
3. Wähle einen eigenen Ordner mit absolutem Pfad, etwa `/mnt/disk/homejam-backup`. Begrenze bei Bedarf den Platz. Entscheide, ob die Node Musik laden und abspielbare Kopien aufbewahren darf.
4. Öffne [[Einstellungen → Verwaltung → Nodes und Backups]]. Prüfe, ob die Node online ist, und [sichere den Backup-Schlüssel](backup#nodes). Jetzt kann das erste Backup starten.

![Node hinzufügen mit getrennten Optionen für Downloads, abspielbare Kopien und direktes Streaming](nodes)

:::details Verbinden, ohne das Admin-Passwort weiterzugeben
Wähle in der Verwaltung [[Node hinzufügen]]. Gib den [[Ort]] an und erlaube die gewünschten Aufgaben. Schick der Person, die die Node betreibt, den `bd_`-Token vertraulich für `setup.sh node` oder gib ihr die erzeugte Compose-Datei.

Speichere die Datei als `compose.node.yaml`. Trage unter `source` einen vorhandenen Ordner ein, der dem Benutzer 1000 gehört, und prüfe die Optionen. In der erzeugten Datei sind Downloads und abspielbare Kopien eingeschaltet. Für reine Backups setze `LOAD_MUSIC` und `KEEP_MUSIC` beide auf `"false"`.

```sh
docker compose -f compose.node.yaml up -d
```
:::

Um die Bandbreite für Backups zu begrenzen, wähle im Menü der Node [[Ändern]] und setze [[Maximale Upload-Geschwindigkeit (Mbit/s)]]. Ein leeres Feld hebt die Grenze auf.

## Downloads verteilen {#loading}
::also musik laden, schneller importieren, youtube gesperrt, internetleitung, ort, load_music

Mit [[Lädt Musik für den Server]] und `LOAD_MUSIC=true` kann die Node Songs laden und bei der Suche helfen. Nodes am selben Ort teilen sich ein Download-Limit. Ist eine Leitung gesperrt, arbeiten die anderen weiter. Kann nur der Server einen Song laden, muss der Song eventuell warten.

Die Node sieht, wonach sie sucht, ohne deinen Kontonamen oder die Cookies des Servers. Halte sie mit `./setup.sh update` auf dem Node-Rechner aktuell. Hast du nur die erzeugte Datei verwendet, lade das Image mit `docker compose -f compose.node.yaml pull` und führe den Startbefehl erneut aus.

## Abspielbare Kopien aufbewahren {#copies}
::also musik speichern, unverschlüsselte dateien, eigene uploads, existing_music, zweite bibliothek

Mit [[Bewahrt abspielbare Songs auf]] und `KEEP_MUSIC=all` speichert die Node normale Audiodateien unter `music/` neben dem verschlüsselten Backup. **Wer Zugriff auf diese Dateien hat, kann sie anhören.** Private Songs bleiben ausgeschlossen: Machst du einen Song privat, holt der Server ihn bei Bedarf zurück und löscht die Kopien. Mit `own` beschränkst du die Kopien auf selbst mitgebrachte Dateien.

Der Server kann fehlende Audiodateien von einer Node zurückholen. Schaltest du [[Songs auch im verschlüsselten Backup]] aus, sparst du Platz. Für die Wiederherstellung dieser Songs brauchst du dann die abspielbaren Kopien. Uploads, die eine Node nur in einem anderen Format hat, etwa MP3-Dateien, bleiben immer im Backup.

## Die erste Kopie auf einer Platte {#disk}
::also node befüllen, externe festplatte, usb platte, erste kopie dauert tage, langsamer upload, turnschuhnetzwerk, disk-for-node, fill-node

Eine große Sammlung braucht übers Internet Tage. Mit einer externen Platte geht es schneller:

1. **Auf dem Server:** Häng die Platte ein und starte `./setup.sh disk-for-node /mnt/disk`. Wähle die Node, dann bleibt weg, was sie schon hat.
2. **Auf der Node:** Schließ die Platte an und starte `./setup.sh fill-node /mnt/disk`. Jeder Song wird geprüft. Danach schickt der Server nur noch, was fehlt.

Beides kannst du anhalten und mit demselben Befehl fortsetzen, es macht dort weiter, wo es war. Ist die Platte zu klein, bring sie zur Node und hol danach den Rest. Der Benutzer 1000 muss auf die Platte schreiben dürfen: Häng exFAT und NTFS mit `uid=1000` ein.

Songs, die auf der Platte beschädigt sind, bleiben weg, und der Server schickt sie übers Internet. Sollen sie stattdessen neu auf die Platte, starte `disk-for-node` noch einmal und lass die Songs vergleichen.

Soll der Server solange nichts schicken, schalte [[Bewahrt abspielbare Songs auf]] aus, bis die Platte angekommen ist.

:::details Ohne setup.sh
Im Ordner des Servers, danach in dem der Node:

```sh
docker compose run --rm --no-deps --entrypoint python -v /mnt/disk:/disk homejam -m homejam.node_disk write /disk
docker compose -f compose.node.yaml run --rm --no-deps -v /mnt/disk:/disk:ro node python -m homejam_node fill /disk
docker compose -f compose.node.yaml restart node
```
:::

## Platz auf dem Server schaffen {#space}
::also selten gehörte songs auslagern, speicher begrenzen, node entfernen, node leeren

:::warning Originale vor dem Auslagern sichern
Beim Auslagern können auch die hochgeladenen Originale auf dem Server gelöscht werden. Die Kopien auf den Nodes klingen gleich, haben aber die ursprünglichen Tags nicht. Von Uploads in anderen verlustbehafteten Formaten als AAC, etwa MP3, bleibt das Original auf dem Server.
:::

Aktiviere unter [[Leitung und Platz des Servers]] die Option [[Selten gehörte Songs auf Nodes auslagern]] und lege fest, wie viele GB bleiben sollen. Anfangs ist sie aus. Zuerst löscht der Server die lokalen Dateien der Songs, die am längsten niemand gehört hat. Für Uploads müssen Kopien an zwei anderen Orten liegen, sonst reicht ein weiterer Ort. [Musikordner](folders) bleiben unverändert. Beim Abspielen kommt der Song zurück. Dateien, die in der letzten Stunde genutzt wurden, bleiben auf dem Server. Deshalb kann er die Grenze vorübergehend überschreiten.

Liegt die einzige Kopie eines Songs auf einer Node, wähle beim Entfernen [[Zuerst leeren]]. Warte, bis die Songs zurück sind, und entferne dann die Node. Überlegst du es dir anders, drücke [[Node behalten]]. Ihre Backups bleiben dort.

## Direkt an die Hörer streamen {#delivery}
::also direkt streamen, langsamer upload, öffentliche ipv4, domain, caddy, node port, leitung ausgelastet

1. Nimm eine Node an einem anderen Ort mit abspielbaren Songs. Richte eine Domain ein, die auf ihre öffentliche IPv4-Adresse zeigt. IPv6 allein reicht nicht.
2. Gib bei `./setup.sh node` die HTTPS-Adresse der Node ein. Leite für Caddy die Ports 80 und 443 an die Node weiter oder nutze einen eigenen Proxy zu `127.0.0.1:8090`.
3. Aktiviere [[Schickt Songs direkt an die Hörer]]. Der Server prüft die Adresse. Ist sie nicht erreichbar, übernimmt er die Wiedergabe.

Die App bekommt für jeden Song einen zeitlich begrenzten Link. Die Node sieht die IP-Adresse des Hörers und den Song. Lautsprecher, Partys im Browser und Downloads der iPhone-App laufen weiter über den Server. Trage unter [[Upload des Servers (Mbit/s)]] seine Geschwindigkeit ein, damit Hörer vor Backups und Downloads Vorrang haben. Wird die Leitung knapp, können neue Streams auf AAC ausweichen.

## Quelle für die Wiedergabe wählen {#source}
::also songs kommen zuerst von, bevorzugte node, quelle wechseln, hauptserver, automatisch, pro gerät

Sobald eine Node direkt streamen kann, findest du im Browser und in den Apps für Desktop, Android und iPhone die Einstellung [[Einstellungen → Wiedergabe → Songs kommen zuerst von]]. Deine Wahl gilt nur auf diesem Gerät und ab dem nächsten Song.

| Auswahl | Wo die App zuerst anfragt |
|---|---|
| [[Automatisch]] | Im Netz des Hauptservers beim Hauptserver, unterwegs bei der Node mit der meisten freien Bandbreite |
| [[Hauptserver]] | Beim Hauptserver, solange seine Leitung Platz hat. Unterwegs kann eine Node einspringen |
| Eine Node nach Namen | Auch zu Hause zuerst bei dieser Node. Unterwegs kann die App weitere Nodes versuchen, bevor sie den Hauptserver nutzt |

Ist die Quelle nicht erreichbar, ausgelastet oder fehlt ihr der Song, weicht Homejam auf eine andere aus. Private Songs kommen immer vom Hauptserver. Hörer sehen die Namen der Nodes. Die Standorte bleiben verborgen.

## Einstellungen auf der Node {#variables}
::also node konfigurieren, compose.node.yaml, node_folder, backup_max_gb, music_max_gb, node_public_url

Diese Vorgaben gelten für die mitgelieferten Compose-Dateien. Führe nach Änderungen an `.env` den Befehl `docker compose up -d` aus.

| Variable | Bedeutung |
|---|---|
| `SERVER_URL`, `NODE_TOKEN` | Adresse des Servers und Token der Node |
| `NODE_SERVER_URL` | Setzt `setup.sh` automatisch, wenn die Node auf demselben Rechner wie ein rein lokaler Server läuft |
| `NODE_FOLDER` | Ordner auf dem Rechner, im Container als `BACKUP_FOLDER=/backup` eingebunden |
| `BACKUP_MAX_GB`, `MUSIC_MAX_GB` | Getrennte Grenzen für Backups und abspielbare Songs. Leer lassen für den verfügbaren Platz |
| `KEEP_DELETED_DAYS` | Gelöschte Backup-Dateien bleiben 30 Tage erhalten. Es zählt nur die Laufzeit der Node |
| `LOAD_MUSIC` | Standardmäßig `true`. Erlaubt Suchanfragen und Downloads |
| `KEEP_MUSIC` | `false` in der mitgelieferten Datei, `all` in der Datei aus der Verwaltung. Mit `own` nur selbst eingebrachte Dateien |
| `NODE_PUBLIC_URL` | Öffentliche HTTPS-Adresse für direktes Streaming |
| `NODE_PORT` | Lokaler Port für den eigenen Proxy (`NODE_PROXY=own`), standardmäßig `8090` |
| `EXISTING_MUSIC` | Datenordner eines weiteren Homejam-Servers, als `LIBRARY_FOLDER` schreibgeschützt eingebunden. Er liefert bekannte Songs anhand ihrer ID |

Hilfe bei Warnungen und beim Zurückholen findest du unter [Backup und Wiederherstellung](backup#restore-node).
