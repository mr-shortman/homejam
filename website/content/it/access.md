---
title: Scegliere l’indirizzo
description: Tailscale, un dominio tuo o il proxy che usi già.
also: accesso, raggiungere da fuori casa, https, accesso remoto, in viaggio
source: 465b67b882c1
---
A configurare tutto pensa `./setup.sh server`. Qui scopri cosa succede e cosa può andare storto. Se cambi indirizzo, tutti devono inserire quello nuovo nelle app in [[Settings → Account → Change server]] (cambia server) e accedere di nuovo.

## Tailscale {#tailscale}
::also vpn, tailnet, magicdns, ts.net, senza aprire porte, rete privata

Solo i dispositivi della tua tailnet possono raggiungere il server. Non esponi nulla a internet.

1. Crea un account su [tailscale.com](https://tailscale.com) e attiva **MagicDNS** e **HTTPS Certificates** (certificati HTTPS) nelle [impostazioni della tailnet](https://login.tailscale.com/admin/dns).
2. Esegui `./setup.sh server` e scegli **With Tailscale** (con Tailscale). Lo script installa Tailscale se manca, effettua l’accesso e trova l’indirizzo, per esempio `https://homeserver.tail1234.ts.net`.
3. Installa l’app Tailscale su ogni telefono e computer e accedi alla stessa tailnet.

:::note Ospiti di una festa
Chi non ha Tailscale non può aprire il link di una [festa](party#guests). Se vuoi che possa farlo, scegli un dominio.
:::

:::details Configurazione manuale
Imposta `COMPOSE_FILE=compose.yaml:compose.postgres.yaml` e `PUBLIC_URL=https://<host>.<tailnet>.ts.net` in `.env`, poi esegui questi comandi.

```sh
docker compose up -d
sudo tailscale serve --bg 8000
```
:::

## Un dominio tuo {#domain}
::also caddy, record dns, inoltro porte, port forwarding, router, certificato, lets encrypt, pubblico

Chiunque abbia un account o un link a una festa può raggiungere il server. Il certificato viene emesso e rinnovato in automatico.

1. **Fai puntare il dominio al server.** Crea un record DNS `A` con il tuo indirizzo IPv4 pubblico e un record `AAAA` se hai IPv6. Assegna a Homejam un nome dedicato, per esempio `music.example.com`.
2. **Apri due porte.** Sul router inoltra le porte TCP 80 e 443 al server e aprile nel firewall del server. La porta UDP 443 è facoltativa e rende la connessione un po’ più veloce (HTTP/3). Tieni chiusa la porta 8000.
3. **Esegui** `./setup.sh server` e scegli **With an own domain on the internet** (con un dominio tuo su internet).

L’indirizzo IP di casa cambia? Usa un servizio DNS dinamico. Molti router ne hanno uno integrato. Se il tuo operatore non ti assegna un indirizzo IPv4 pubblico, usa IPv6 o Tailscale.

Prima di esporre il server a internet, leggi la pagina sulla [sicurezza](security).

## Se usi già Traefik {#traefik}
::also traefik esistente, etichette, label, certresolver, entrypoint, rete docker

Esegui `./setup.sh server`, scegli l’opzione con un dominio tuo e poi **the Traefik that runs here already** (il Traefik già in esecuzione qui). Lo script legge da Traefik la rete, il punto di ingresso e il resolver dei certificati, te li mostra e collega Homejam tramite etichette. Se il tuo Traefik non legge le etichette, lo script mostra la regola di instradamento da inserire nel file di configurazione.

:::details Configurazione manuale
Usa una rete Docker condivisa da entrambi e assegna a Traefik un indirizzo fisso al suo interno.

```sh title=".env"
COMPOSE_FILE=compose.yaml:compose.postgres.yaml:compose.proxy.yaml:compose.traefik-labels.yaml
PROXY_NETWORK=music-proxy
TRUSTED_PROXIES=172.30.251.2
TRAEFIK_HOST=music.example.com
TRAEFIK_ENTRYPOINT=websecure
TRAEFIK_CERTRESOLVER=letsencrypt
```

Se Traefik legge le regole da un file, ometti l’ultima parte di `COMPOSE_FILE` e le righe `TRAEFIK_` e inoltra le richieste per l’host a `http://homejam:8000`. Trovi un esempio completo in [docker/traefik.yaml](https://github.com/mr-shortman/homejam/blob/main/docker/traefik.yaml).
:::

Se usi dei [nodi](nodes), lascia tempo sufficiente per i caricamenti di grandi dimensioni. Il Traefik incluso usa già `--entryPoints.websecure.transport.respondingTimeouts.readTimeout=1h`.

## Un altro proxy {#proxy}
::also nginx, caddy, apache, reverse proxy, nginx proxy manager, x-forwarded-proto, websocket, buffering, 502

Scegli **With my own proxy in Docker** (con il mio proxy in Docker) o **without Docker** (senza Docker). Lo script indica dove il proxy deve inoltrare le richieste.

| Dove gira il proxy | Destinazione | Indirizzo attendibile |
|---|---|---|
| In Docker | `http://homejam:8000`, in una rete condivisa (`PROXY_NETWORK`) | L’indirizzo del proxy in questa rete |
| Sullo stesso computer | `http://127.0.0.1:8000` | L’indirizzo che vede l’app, di solito il gateway del bridge Docker |

Inserisci l’indirizzo dell’ultima colonna in `TRUSTED_PROXIES`. Configura il proxy in modo che rispetti queste regole.

- **Mantieni `Host`**, imposta `X-Forwarded-Proto: https` e sostituisci `X-Forwarded-For` con l’indirizzo del visitatore.
- **Disattiva il buffering** per `/api/events`, `/api/bridge/events` e `/api/node/events`. Sono connessioni che restano aperte per trasmettere subito ogni modifica.
- **Inoltra le richieste Range**, altrimenti non si può saltare a un altro punto del brano.
- **Consenti caricamenti di grandi dimensioni**, fino a 1 GiB per file audio e 2 GiB per i modelli dell’analizzatore.
- **Non usare una cache condivisa** tra gli utenti ed escludi dai log le stringhe di query, gli inviti e i link alle feste.

Ecco un esempio per nginx.

```nginx title="nginx"
server {
    listen 443 ssl;
    http2 on;
    server_name music.example.com;
    # Inserisci qui ssl_certificate e ssl_certificate_key

    client_max_body_size 2g;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto https;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_buffering off;
        proxy_request_buffering off;
        proxy_read_timeout 1h;
    }
}
```

## Traefik incluso al posto di Caddy {#bundled-traefik}
::also prefisso rete traefik, compose.traefik.yaml

Entrambi svolgono lo stesso compito. Con **The same with Traefik** (la stessa cosa con Traefik) l’app non espone alcuna porta sull’host e per ogni indirizzo c’è un limite contro le raffiche di richieste. I due container usano la rete `172.30.250.0/29`. Se è già in uso, imposta `TRAEFIK_NETWORK_PREFIX` sulle prime tre cifre separate da punti di una rete privata libera.
