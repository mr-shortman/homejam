---
title: Snapcast
description: La stessa musica in più stanze, perfettamente a tempo.
also: multiroom, audio multistanza, snapserver, snapclient, più stanze, tutta la casa
source: c7580a33eb17
---
[Snapcast](https://github.com/badaix/snapcast) trasforma computer economici dotati di una cassa in un impianto per tutta la casa. Homejam usa l’impianto che hai già.

## Collegare Snapcast {#connect}
::also indirizzo snapserver, snapserver.conf, porta di controllo 1705

`./setup.sh bridge` chiede l’indirizzo di `snapserver`, per esempio `192.168.178.20` o `localhost` se gira sullo stesso computer. Non devi modificare nulla in `snapserver.conf`. Ogni `snapclient` collegato compare come cassa.

## Ascoltare in più stanze {#rooms}
::also raggruppare casse, riprodurre su più casse, spuntare casse, musica diversa nelle stanze

Spunta più casse nell’elenco dei [dispositivi](devices). Suonano solo quelle, indipendentemente dai gruppi di Snapweb. Alla fine tornano i gruppi di prima. Ogni persona che avvia la musica ha un flusso dedicato, quindi in stanze diverse si può ascoltare musica diversa contemporaneamente.

## Ridurre il ritardo {#buffer}
::also ritardo snapcast, un secondo di ritardo, buffer 1000, latenza snapcast, interruzioni

Per impostazione predefinita Snapcast riproduce tutto con un secondo di ritardo. Per una risposta più rapida imposta questo valore in `/etc/snapserver.conf`, riavvia `snapserver` e assegna lo stesso valore a `SNAPSERVER_BUFFER` nel bridge.

```ini title="/etc/snapserver.conf"
[stream]
buffer = 150
```

150 basta se `snapclient` gira sullo stesso computer. Per le casse Wi-Fi servono da 300 a 500, altrimenti la musica va a scatti.

## Snapcast in Docker {#docker}
::also container snapserver, casse visibili ma niente audio, fifo, network_mode host, snapcast niente audio docker

Le casse compaiono ma non si sente nulla? Il container di `snapserver` non riesce a raggiungere il bridge. Prova una di queste soluzioni.

1. **Imposta `network_mode: host` per il container.** È la soluzione più semplice.
2. **Usa l’indirizzo LAN** per `SNAPSERVER` al posto di `localhost`, perché per il container quest’ultimo indica solo il container stesso. Il firewall deve anche consentire il traffico dalla rete del container.

   ```sh
   docker network inspect <network> --format '{{range .IPAM.Config}}{{.Subnet}} {{end}}'
   sudo ufw allow from 172.18.0.0/16   # Usa il risultato del primo comando
   ```

3. **Passa l’audio tramite una cartella** se entrambi girano sullo stesso computer. Monta una cartella nel container di `snapserver`, per esempio `/srv/snapfifo:/srv/snapfifo`, e indicala quando `./setup.sh bridge` te lo chiede. La porta di controllo 1705 serve comunque.
