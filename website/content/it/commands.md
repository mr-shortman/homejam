---
title: Tutti i comandi
description: Tutto quello che puoi fare con ./setup.sh.
also: setup.sh, riga di comando, cli, terminale, comandi dello script
source: 5785f16701f7
---
Eseguili nella cartella di Homejam, di solito `~/homejam`. Senza comandi si apre un menu.

## Panoramica {#overview}
::also setup.sh help, elenco comandi

| Comando | Cosa fa |
|---|---|
| `./setup.sh` | Apre il menu |
| `./setup.sh server` | Configura o modifica il server, compresi indirizzo, HTTPS, cartelle e limiti |
| `./setup.sh bridge` | Configura le [casse di casa](speakers) |
| `./setup.sh analyzer` | Configura la [ricerca per suono](analyzer) |
| `./setup.sh apps` | Mostra le [app](apps) con un codice QR. Puoi anche usare `apps computer`, `apps android`, `apps iphone`, `apps invite` |
| `./setup.sh invite` | Crea un [invito](accounts#invite) per un altro account |
| `./setup.sh link` | Mostra il link per il [primo account](accounts#first) |
| `./setup.sh status` | Mostra cosa è in esecuzione, l’indirizzo e lo spazio libero |
| `./setup.sh logs` | Mostra i messaggi del server. Usa `logs bridge` per un singolo componente e [k:Ctrl+C] per uscire |
| `./setup.sh start` `stop` `restart` | Avvia, ferma o riavvia |
| `./setup.sh update` | Installa la [nuova versione](updates) |
| `./setup.sh move` | Sposta [database o musica](move#two-disks) su un altro disco |
| `./setup.sh backup` | Esegue un [backup](backup) una volta (`now`) o ogni notte (`nightly`) |
| `./setup.sh restore FILE` | [Ripristina un backup](backup#restore) |
| `./setup.sh remove` | Rimuove i container. La musica resta |

## Opzioni {#options}
::also --yes, --build, --lang, senza domande, script in tedesco

| Opzione | Cosa fa |
|---|---|
| `--yes` | Salta le domande e usa le risposte proposte e le variabili d’ambiente |
| `--build` | Crea le immagini in locale in un clone del repository invece di scaricarle |
| `--lang de` | Usa il tedesco, oppure `en` per l’inglese. Altrimenti segue la lingua del sistema |

## Comandi Docker diretti {#docker}
::also comandi docker compose, log docker, riavvio container

Lo script non ha segreti. Tutto è nel file `.env` accanto allo script e anche `docker compose` sa leggerlo.

```sh
docker compose ps
docker compose logs -f homejam
docker compose up -d
```
