---
title: Installazione manuale
description: Con Docker Compose e il tuo editor al posto di setup.sh.
also: docker compose, installazione manuale, senza script, file compose, portainer
source: fa2a2b213765
---
`setup.sh` si limita a scrivere un file chiamato `.env` e a eseguire `docker compose`. Puoi fare entrambe le cose a mano. Ti serve Docker Compose 2.24 o successivo.

## Procedura {#steps}
::also git clone, file env, session secret, codice di configurazione

1. Scarica i file, crea una cartella privata per i dati e copia il file di configurazione di esempio.

   ```sh
   git clone https://github.com/mr-shortman/homejam && cd homejam
   sudo install -d -o 1000 -g 1000 -m 700 data
   cp .env.example .env && chmod 600 .env
   openssl rand -hex 32   # Incolla il risultato in SESSION_SECRET
   ```

2. In `.env` imposta `PUBLIC_URL` sull’indirizzo esatto che apriranno gli utenti e `COMPOSE_FILE` sui componenti che vuoi usare (vedi sotto).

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
| `compose.yaml` | Tailscale, un proxy su questo computer o `http://localhost` |
| `compose.yaml:compose.caddy.yaml` | Dominio tuo con Caddy |
| `compose.yaml:compose.traefik.yaml` | Dominio tuo con Traefik |
| `compose.yaml:compose.proxy.yaml` | Proxy tuo in Docker |

| Aggiunte facoltative | A cosa servono |
|---|---|
| `compose.traefik-labels.yaml` | Il tuo Traefik se legge le etichette |
| `compose.folders.yaml` | [Cartelle di musica](folders) in sola lettura |
| `compose.media.yaml` | Musica su [un altro disco](move#two-disks) |
| `compose.library.yaml` | Originali in [un’altra cartella](quality#names) |
| `compose.music.yaml` | [Cartella di arrivo](folders#inbox) per l’importazione automatica |
| `compose.bridge.yaml`, `compose.bridge-sound.yaml`, `compose.bridge-fifo.yaml` | [Casse](speakers), scheda audio, [Snapcast tramite una cartella](snapcast#docker) |
| `compose.analyzer.yaml`, `compose.analyzer-gpu.yaml` | [Analizzatore](analyzer), anche con scheda grafica |

## Le tue modifiche {#own-changes}
::also compose personalizzato, override, estendere

Non modificare i file di Homejam, perché gli aggiornamenti li sostituiscono. Scrivi le modifiche in un nuovo file, per esempio `compose.mine.yaml`, e aggiungilo alla fine di `COMPOSE_FILE`.

## Senza Docker {#without-docker}
::also nativo, python, uv, bare metal, dai sorgenti

È possibile, ma devi occuparti di tutto tu. Servono Python 3.12 con [uv](https://docs.astral.sh/uv/), Node 24 con pnpm per compilare l’app web, ffmpeg e Deno per YouTube. In [Come contribuire](contribute#run) trovi le istruzioni per avviare Homejam dai sorgenti. Imposta `DATA_DIR`, `PUBLIC_URL`, `SESSION_SECRET` e `FRONTEND_DIST` e metti davanti al server un proxy con HTTPS.
