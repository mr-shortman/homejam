---
title: Le casse di casa
description: Chromecast, Sonos, DLNA, Snapcast e scheda audio grazie a un piccolo programma chiamato bridge.
also: bridge, riprodurre sulle casse, chromecast, sonos, dlna, smart speaker, tv, stereo, hifi
source: b1182213c1c3
---
Il server non può raggiungere le casse e le casse non sanno accedere con un account. Il bridge gira a casa tua, si collega al server e inoltra la musica alle casse. Telefoni e computer [si controllano a vicenda](devices) anche senza bridge.

## Configurare il bridge {#setup}
::also installare bridge, bridge.sh, raspberry pi cassa, collegare casse

Ti serve un computer **Linux** sempre acceso sulla stessa rete delle casse. Può essere il server stesso. Docker Desktop su macOS o Windows non funziona perché non vede la rete.

```sh
curl -fsSLO https://raw.githubusercontent.com/mr-shortman/homejam/main/setup.sh
bash setup.sh bridge
```

Sul computer del server basta `./setup.sh bridge`. Lo script chiede l’indirizzo del server e le tue credenziali, se c’è uno stereo collegato e se hai un [server Snapcast](snapcast). Se usi Tailscale, questo computer deve far parte della tailnet.

## Aggiungere le casse {#add}
::also cassa non in elenco, scegliere cassa, abbinare casse, casse di altri utenti

Ognuno aggiunge le casse che vuole al proprio account da [[Settings → Devices → Speakers]], poi [[Add]] (aggiungi). Da quel momento compaiono nell’elenco dei [dispositivi](devices).

L’opzione [[Other users may add these speakers]] del bridge determina se anche gli altri utenti del server possono aggiungere e usare queste casse.

## Quali funzioni supportano le casse {#compare}
::also differenze tra casse, dissolvenza su sonos, gruppi, airplay, alexa, cassa bluetooth, homepod

| | Scheda audio, Snapcast | Chromecast, Sonos, DLNA |
|---|---|---|
| Brani senza pause | ✓ | Dipende dal dispositivo |
| [Dissolvenza incrociata](player#crossfade) | ✓ | – |
| Volume normalizzato | ✓ | – |
| Più casse insieme a tempo | Snapcast | Come gruppo creato nell’app delle casse |
| Precisione durante una [festa](party) | Generalmente buona | Inferiore |

Il bridge non supporta AirPlay né Alexa. Per una **cassa Bluetooth** non serve niente di tutto questo. Collegala al telefono o al computer e avvia la musica da lì.

## Due persone, una cassa {#take}
::also prendere controllo cassa, ascolta qualcun altro, cassa in uso

Se qualcuno sta già ascoltando musica da una cassa, l’app ti chiede conferma prima di passarti il controllo. L’altra persona mantiene il controllo delle altre casse.

## Nessuna cassa trovata {#not-found}
::also casse non trovate, firewall, ufw, firewalld, mdns, porta 5353, chromecast non trovato, sonos non trovato

Di solito il firewall del computer con il bridge blocca le risposte alla ricerca (UDP, mDNS sulla porta 5353 e SSDP). Consenti l’accesso dalla rete di casa.

```sh
sudo ufw allow from 192.168.178.0/24   # Inserisci qui la tua rete
```

Se non basta, verifica che le casse siano sulla stessa rete e non sul Wi-Fi degli ospiti. Con `./setup.sh logs bridge` vedi cosa succede.

## La cassa compare ma resta muta {#silent}
::also niente audio, cassa muta, porta 8010, http_port, lan_ip, riproduce ma non si sente

Le casse ricevono la musica dal bridge sulla porta TCP **8010**. Il firewall deve lasciar passare il traffico. Se il computer è collegato a più reti, imposta `LAN_IP` sull’indirizzo che le casse possono raggiungere.

## Tutte le impostazioni {#variables}
::also variabili bridge, server_url, bridge_token, local_output, local_name, http_port, lan_ip

Le trovi in `.env` accanto ai file Compose. Puoi modificarle con `./setup.sh bridge`.

| Variabile | Valore predefinito | Significato |
|---|---|---|
| `SERVER_URL` | Obbligatorio | Indirizzo del server |
| `BRIDGE_TOKEN` | Obbligatorio | Token ottenuto da [[Settings → Devices → Add bridge]] |
| `LOCAL_OUTPUT` | Non impostato | Dispositivo audio di questo computer, di solito `default`. Con `aplay -L` vedi l’elenco. Serve `:compose.bridge-sound.yaml` |
| `LOCAL_NAME` | Nome del computer | Nome di questa cassa |
| `SNAPSERVER` | Non impostato | Indirizzo di un server [Snapcast](snapcast) |
| `SNAPSERVER_BUFFER` | `1000` | Il suo `buffer` in millisecondi |
| `SNAPSERVER_FIFO` | Non impostato | Cartella per passare l’audio a Snapcast senza usare la rete. Serve `:compose.bridge-fifo.yaml` |
| `SNAPSERVER_FIFO_HOST` | Come sopra | La stessa cartella su questo computer, se qui ha un altro nome |
| `HTTP_PORT` | `8010` | Porta da cui le casse scaricano l’audio |
| `LAN_IP` | Automatico | Indirizzo di questo computer per le casse |
| `LOG_LEVEL` | `INFO` | Con `DEBUG` vedi più dettagli |

:::details Configurazione manuale
[[Settings → Devices → Add bridge]] mostra un token e un file Compose pronto all’uso, entrambi una sola volta. Salva il file come `compose.bridge.yaml` in una cartella dedicata ed esegui `docker compose -f compose.bridge.yaml up -d`.
:::
