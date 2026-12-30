---
title: Installazione manuale
description: Con Docker Compose e il tuo editor al posto di setup.sh.
also: docker compose, installazione manuale, senza script, file compose, portainer
source: a69f87f8202f
---
Puoi configurare Homejam con Docker Compose 2.24 o successivo. I passaggi seguenti usano il database PostgreSQL incluso.

## Procedura {#steps}
::also git clone, file env, session secret, codice di configurazione

1. Scarica i file, crea una cartella privata per i dati e copia il file di configurazione di esempio.

   ```sh
   git clone https://github.com/mr-shortman/homejam && cd homejam
   sudo install -d -o 1000 -g 1000 -m 700 data
   cp .env.example .env && chmod 600 .env
   openssl rand -hex 32   # Incolla il risultato in SESSION_SECRET
   openssl rand -hex 32   # Incolla questo secondo valore in POSTGRES_PASSWORD
   ```

2. In `.env` imposta `PUBLIC_URL` sull’indirizzo esatto che apriranno gli utenti e `COMPOSE_FILE` sui componenti che vuoi usare (vedi sotto). Usa due valori distinti per le due chiavi. Per usare [PostgreSQL esterno](database#external) ometti `:compose.postgres.yaml` e imposta `DATABASE_URL`.

3. Avvia Homejam e apri il link che trovi nel log. Contiene il codice per creare il primo account, così nessuno può batterti sul tempo.

   ```sh
   docker compose up -d
   docker compose logs homejam | grep "Setup code"
   ```

Il container gira con ID utente e gruppo 1000. La cartella dei dati deve quindi appartenere a quell’utente e a quel gruppo.

## I componenti {#parts}
::also compose_file, file compose, overlay, compose.yaml

In `COMPOSE_FILE` elenca i componenti da eseguire su questo computer, separati da `:`. Così ogni comando `docker compose` li riconosce senza altre opzioni. Parti da una voce del primo gruppo e aggiungi tutte quelle che vuoi dal secondo.

| Per iniziare | A cosa serve |
|---|---|
| `compose.yaml:compose.postgres.yaml` | Tailscale, un proxy su questo computer o `http://localhost` |
| `compose.yaml:compose.postgres.yaml:compose.caddy.yaml` | Dominio tuo con Caddy |
| `compose.yaml:compose.postgres.yaml:compose.traefik.yaml` | Dominio tuo con Traefik |
| `compose.yaml:compose.postgres.yaml:compose.proxy.yaml` | Proxy tuo in Docker |

| Aggiunte facoltative | A cosa servono |
|---|---|
| `compose.traefik-labels.yaml` | Il tuo Traefik se legge le etichette |
| `compose.folders.yaml` | [Cartelle di musica](folders) in sola lettura |
| `compose.media.yaml` | Musica su [un altro disco](move#two-disks) |
| `compose.library.yaml` | Salva i [brani con nomi leggibili](quality#names) in un’altra cartella |
| `compose.music.yaml` | [Cartella di arrivo](folders#inbox) per l’importazione automatica |
| `compose.bridge.yaml`, `compose.bridge-sound.yaml`, `compose.bridge-fifo.yaml` | [Casse](speakers), scheda audio, [Snapcast tramite una cartella](snapcast#docker) |
| `compose.analyzer.yaml`, `compose.analyzer-gpu.yaml` | [Analizzatore](analyzer), anche con scheda grafica |
| `compose.node.yaml` | [Nodo](nodes) autonomo su un altro computer. Aggiungi `compose.node-caddy.yaml` o `compose.node-port.yaml` per lo streaming diretto e `compose.node-library.yaml` per leggere una libreria esistente |

## Le tue modifiche {#own-changes}
::also compose personalizzato, override, estendere

Non modificare i file di Homejam, perché gli aggiornamenti li sostituiscono. Scrivi le modifiche in un nuovo file, per esempio `compose.mine.yaml`, e aggiungilo alla fine di `COMPOSE_FILE`.

## Senza Docker {#without-docker}
::also nativo, python, uv, bare metal, dai sorgenti

Servono Python 3.12 con [uv](https://docs.astral.sh/uv/), [PostgreSQL](database#external), Node 24 con pnpm, ffmpeg e Deno. Installa anche restic per i backup sui nodi. In [Come contribuire](contribute#run) trovi la procedura per avviare Homejam dai sorgenti. Imposta `DATABASE_URL`, `DATA_DIR`, `PUBLIC_URL`, `SESSION_SECRET` e `FRONTEND_DIST` e usa un proxy HTTPS.
