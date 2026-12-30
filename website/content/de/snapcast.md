---
title: Snapcast
description: Dieselbe Musik in mehreren Räumen, genau im Takt.
also: multiroom, mehrere räume, snapserver, snapclient, ganzes haus
source: c7580a33eb17
---
[Snapcast](https://github.com/badaix/snapcast) macht aus billigen Rechnern mit Lautsprecher eine Anlage für alle Räume. Homejam benutzt das, das du hast.

## Verbinden {#connect}
::also snapserver adresse, snapserver.conf, steuerport 1705

`./setup.sh bridge` fragt nach der Adresse von `snapserver`, etwa `192.168.178.20`, oder `localhost`, wenn er auf demselben Rechner läuft. In `snapserver.conf` musst du nichts ändern. Jeder verbundene `snapclient` erscheint als Lautsprecher.

## In mehreren Räumen spielen {#rooms}
::also lautsprecher gruppieren, auf mehreren lautsprechern spielen, lautsprecher anhaken, verschiedene musik in räumen

Hake in der Liste der [Geräte](devices) mehrere Lautsprecher an. Genau die spielen, egal welche Gruppen es in Snapweb gibt, und danach sind die alten Gruppen wieder da. Jeder, der etwas spielt, bekommt einen eigenen Stream. Verschiedene Räume können also gleichzeitig Verschiedenes hören.

## Schneller reagieren {#buffer}
::also snapcast verzögerung, eine sekunde zu spät, buffer 1000, latenz snapcast, aussetzer

Snapcast spielt von Haus aus alles eine Sekunde später. Für eine schnellere Reaktion setze das in `/etc/snapserver.conf`, starte `snapserver` neu und gib der Bridge dieselbe Zahl als `SNAPSERVER_BUFFER`:

```ini title="/etc/snapserver.conf"
[stream]
buffer = 150
```

150 genügt, wenn `snapclient` auf demselben Rechner läuft. Lautsprecher im WLAN brauchen 300 bis 500, sonst setzt die Musik aus.

## Snapcast in Docker {#docker}
::also snapserver container, lautsprecher erscheinen aber kein ton, fifo, network_mode host, kein ton snapcast

Die Lautsprecher erscheinen, aber nichts spielt? Dann erreicht der Container von `snapserver` die Bridge nicht. Eins davon hilft:

1. **Gib dem Container `network_mode: host`.** Das ist der einfachste Weg.
2. **Nimm die LAN-Adresse** als `SNAPSERVER` statt `localhost`, denn das ist für den Container nur er selbst. Außerdem muss die Firewall das Netz des Containers durchlassen:

   ```sh
   docker network inspect <netzwerk> --format '{{range .IPAM.Config}}{{.Subnet}} {{end}}'
   sudo ufw allow from 172.18.0.0/16   # was der erste Befehl sagt
   ```

3. **Übergib den Ton in einem Ordner,** wenn beide auf demselben Rechner laufen. Binde einen in den Container von `snapserver` ein, etwa `/srv/snapfifo:/srv/snapfifo`, und nenne ihn, wenn `./setup.sh bridge` fragt. Der Steuerport 1705 wird trotzdem gebraucht.
