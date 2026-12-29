---
title: Lautsprecher zu Hause
description: Chromecast, Sonos, DLNA, Snapcast und die Soundkarte, über ein kleines Programm namens Bridge.
also: bridge, auf lautsprecher spielen, chromecast, sonos, dlna, smarte lautsprecher, fernseher, anlage, hifi
source: b1182213c1c3
---
Der Server erreicht deine Lautsprecher nicht, und Lautsprecher kennen keine Anmeldung. Die Bridge läuft bei dir zu Hause, verbindet sich mit dem Server und reicht die Musik weiter. Handys und Rechner brauchen keine Bridge, sie [steuern sich gegenseitig](devices) auch so.

## Die Bridge einrichten {#setup}
::also bridge installieren, raspberry pi lautsprecher, lautsprecher verbinden

Du brauchst einen **Linux**-Rechner, der immer an ist, im selben Netz wie die Lautsprecher. Das darf der Server selbst sein. Docker Desktop auf macOS oder Windows geht nicht, weil es das Netz nicht sieht.

```sh
curl -fsSLO https://raw.githubusercontent.com/mr-shortman/homejam/main/setup.sh
bash setup.sh bridge
```

Auf dem Rechner des Servers genügt `./setup.sh bridge`. Das Skript fragt nach der Adresse des Servers und deiner Anmeldung, ob eine Anlage angeschlossen ist und ob es einen [Snapcast-Server](snapcast) gibt. Mit Tailscale muss dieser Rechner im Tailnet sein.

## Deine Lautsprecher hinzufügen {#add}
::also lautsprecher nicht in der liste, lautsprecher wählen, koppeln, lautsprecher für andere nutzer

Jeder fügt seinem eigenen Konto die Lautsprecher hinzu, die er möchte: [[Einstellungen → Geräte → Lautsprecher]], dann [[Hinzufügen]]. Von da an stehen sie in der Liste der [Geräte](devices).

Der Schalter [[Andere Nutzer dürfen diese Lautsprecher hinzufügen]] bei der Bridge entscheidet, ob auch andere auf diesem Server sie benutzen dürfen.

## Was auf welchem Lautsprecher geht {#compare}
::also unterschiede der lautsprecher, überblenden auf sonos, gruppen, airplay, alexa, bluetooth lautsprecher, homepod

| | Soundkarte, Snapcast | Chromecast, Sonos, DLNA |
|---|---|---|
| Songs ohne Lücke | ✓ | je nach Gerät |
| [Überblenden](player#crossfade) | ✓ | – |
| Angeglichene Lautstärke | ✓ | – |
| Mehrere gleichzeitig, im Takt | Snapcast | als Gruppe aus ihrer eigenen App |
| Genau in einer [Party](party) | meistens | weniger |

AirPlay und Alexa kann die Bridge nicht. Ein **Bluetooth-Lautsprecher** braucht das alles nicht: Verbinde ihn mit Handy oder Rechner und spiel dort.

## Zwei Leute, ein Lautsprecher {#take}
::also lautsprecher übernehmen, jemand anderes hört, lautsprecher belegt

Hört jemand anderes auf einem Lautsprecher, fragt die App, bevor sie ihn nimmt. Die andere Person behält ihre übrigen.

## Kein Lautsprecher wird gefunden {#not-found}
::also lautsprecher nicht gefunden, firewall, ufw, firewalld, mdns, port 5353, chromecast nicht gefunden, sonos nicht gefunden

Meist blockiert die Firewall des Rechners mit der Bridge die Antworten auf die Suche (UDP, mDNS auf Port 5353 und SSDP). Erlaube deinem Heimnetz, ihn zu erreichen:

```sh
sudo ufw allow from 192.168.178.0/24   # hier dein eigenes Netz
```

Hilft das nicht: Sind die Lautsprecher im selben Netz und nicht im Gäste-WLAN? `./setup.sh logs bridge` zeigt, was passiert.

## Ein Lautsprecher ist da, bleibt aber stumm {#silent}
::also kein ton, kein sound, lautsprecher stumm, port 8010, http_port, lan_ip, spielt aber nichts zu hören

Lautsprecher holen die Musik an TCP-Port **8010** der Bridge ab. Die Firewall muss das durchlassen. Ist der Rechner in mehreren Netzen, setze `LAN_IP` auf die Adresse, die die Lautsprecher erreichen.

## Alle Einstellungen {#variables}
::also bridge variablen, server_url, bridge_token, local_output, local_name, http_port, lan_ip

Sie stehen in der `.env` neben den Compose-Dateien. `./setup.sh bridge` ändert sie.

| Variable | Vorgabe | Bedeutung |
|---|---|---|
| `SERVER_URL` | nötig | Adresse des Servers |
| `BRIDGE_TOKEN` | nötig | Token aus [[Einstellungen → Geräte → Bridge hinzufügen]] |
| `LOCAL_OUTPUT` | leer | Tonausgabe dieses Rechners, meist `default`. `aplay -L` listet sie. Braucht `:compose.bridge-sound.yaml` |
| `LOCAL_NAME` | Name des Rechners | Wie dieser Lautsprecher heißt |
| `SNAPSERVER` | leer | Adresse eines [Snapcast](snapcast)-Servers |
| `SNAPSERVER_BUFFER` | `1000` | Dessen `buffer` in Millisekunden |
| `SNAPSERVER_FIFO` | leer | Ordner für den Ton an Snapcast statt des Netzwerks. Braucht `:compose.bridge-fifo.yaml` |
| `SNAPSERVER_FIFO_HOST` | wie oben | Derselbe Ordner auf diesem Rechner, wenn er dort anders heißt |
| `HTTP_PORT` | `8010` | Port, von dem Lautsprecher den Ton laden |
| `LAN_IP` | automatisch | Adresse dieses Rechners für die Lautsprecher |
| `LOG_LEVEL` | `INFO` | `DEBUG` zeigt mehr |

:::details Von Hand
[[Einstellungen → Geräte → Bridge hinzufügen]] zeigt ein Token und eine fertige Compose-Datei, beides nur einmal. Speichere sie als `compose.bridge.yaml` in einem eigenen Ordner und starte `docker compose -f compose.bridge.yaml up -d`.
:::
