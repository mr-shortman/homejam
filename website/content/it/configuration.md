---
title: Tutte le impostazioni del server
description: Le variabili del file .env una per una.
also: variabili d’ambiente, .env, file env, riferimento, variabili
source: 5043e46d77e5
---
Il file `.env` si trova accanto a `setup.sh`. Puoi modificare quasi tutto rispondendo alle domande di `./setup.sh server`. Se lo modifichi a mano, esegui poi `docker compose up -d`. Le righe che hai aggiunto restano. Trovi le variabili del [bridge](speakers#variables), dell’[analizzatore](analyzer#daily) e del [nodo](nodes#variables) nelle rispettive pagine.

## Indirizzo e proxy {#address}
::also public_url, trusted_proxies, session_secret, homejam_port, proxy_network, database_url, postgres_password

| Variabile | Valore predefinito | Significato |
|---|---|---|
| `PUBLIC_URL` | Obbligatorio | L’indirizzo esatto che aprono gli utenti, con `https://` e senza percorso. Solo `http://localhost` funziona senza HTTPS |
| `SESSION_SECRET` | Obbligatorio | Chiave casuale di almeno 32 caratteri. Se la cambi, chiudi tutte le sessioni e invalidi tutti i token |
| `POSTGRES_PASSWORD` | Generata dallo script | Password per [PostgreSQL locale](database#local). Mantieni il valore originale dopo il primo avvio |
| `DATABASE_URL` | Impostato da `compose.postgres.yaml` | Per un [database esterno](database#external) ometti quel file e inserisci qui l’indirizzo di connessione |
| `HOMEJAM_PORT` | `8000` | Porta su questo computer per Tailscale o un proxy |
| `TRUSTED_PROXIES` | Reti private | Indirizzi autorizzati a indicare l’identità di un visitatore. Meglio uno solo |
| `PROXY_NETWORK` | Non impostato | Rete Docker condivisa con il tuo proxy |
| `TRAEFIK_HOST` | Non impostato | Host di `PUBLIC_URL`, per Traefik con etichette |
| `TRAEFIK_ENTRYPOINT` | `websecure` | Punto di ingresso HTTPS di Traefik |
| `TRAEFIK_CERTRESOLVER` | Non impostato | Resolver dei certificati di Traefik. Lascia vuoto se ha già il certificato |
| `TRAEFIK_NETWORK_PREFIX` | `172.30.250` | Rete del Traefik incluso |

## Cartelle {#folders}
::also homejam_data, homejam_media, cartella dati, dove sono salvati i dati, music_folder, library_folder, music_copies_gb

| Variabile | Valore predefinito | Significato |
|---|---|---|
| `HOMEJAM_DATA` | `./data` | Cartella per database, musica, copertine e istantanee |
| `HOMEJAM_MEDIA` | Cartella dei dati | Cartella per la musica su [un altro disco](move#two-disks) |
| `MUSIC_FOLDER`, da `MUSIC_FOLDER_2` a `_5` | Non impostato | [Cartelle di musica](folders) |
| `MUSIC_FOLDERS` | Non impostato | Come sopra, senza Docker, con `;` tra i percorsi |
| `MUSIC_SCAN_MINUTES` | `15` | Intervallo tra due controlli delle modifiche nelle cartelle |
| `MUSIC_COPIES_GB` | `5` | Spazio in GB per le [copie AAC](folders#aac) recenti dei brani lossless, compresi file caricati e CD |
| `LIBRARY_FOLDER` | `music` nella cartella dei media o dei dati | Dove Homejam salva i [brani con nomi leggibili](quality#names) |
| `MIN_FREE_SPACE_MB` | `512` | Spazio da lasciare libero sul disco |

## Download e importazioni {#downloads}
::also max_parallel_downloads, download_pause_s, import_folder, download più veloci, in parallelo

| Variabile | Valore predefinito | Significato |
|---|---|---|
| `MAX_PARALLEL_DOWNLOADS` | `2` | Download simultanei |
| `MAX_PARALLEL_UPLOADS` | `2` | File personali convertiti contemporaneamente |
| `DOWNLOAD_PAUSE_S` | `7` | Secondi in media tra due download. Ridurli aumenta il rischio di un [blocco da parte di YouTube](downloads#pace) |
| `SEARCH_PAUSE_S` | `3` | Secondi tra due ricerche durante un’importazione da Spotify |
| `IMPORT_FOLDER` | Non impostato | [Cartella di arrivo](folders#inbox) |
| `IMPORT_USER` | Non impostato | Account a cui appartengono i brani importati da lì |
| `IMPORT_PRIVATE` | `true` | Con `false` i brani vengono condivisi con tutti |
| `IMPORT_SCAN_SECONDS` | `60` | Pausa tra due controlli della cartella di arrivo, almeno 5 secondi |

## Ricerca per suono {#search}
::also sound_search, disattivare ricerca per suono, memoria

| Variabile | Valore predefinito | Significato |
|---|---|---|
| `SOUND_SEARCH` | `true` | Con `false` disattivi la ricerca per descrizione. Quando qualcuno la usa richiede fino a 2 GB di memoria |

## Fonti che cambiano {#sources}
::also spotify_playlist_query_hash, hash query spotify, ytdlp_updates, spotify_artist_query_hash, spotify_search_query_hash

| Variabile | Valore predefinito | Significato |
|---|---|---|
| `SPOTIFY_PLAYLIST_QUERY_HASH`, `SPOTIFY_ARTIST_QUERY_HASH` | Integrati | Identificativi usati dal lettore web di Spotify. Se le importazioni falliscono con `spotify_unavailable`, quelli nuovi risolvono il problema in attesa di un aggiornamento |
| `SPOTIFY_SEARCH_QUERY_HASH` | Integrato | Identificativo della ricerca Spotify per la radio, [Esplora](explore) e gli artisti simili. Lascia vuoto per disattivare i suggerimenti di Spotify. Le importazioni continuano a funzionare |
| `YTDLP_UPDATES` | `false` | Solo senza Docker. Aggiorna yt-dlp in automatico |

## Versione, log e altro {#other}
::also homejam_version, log_level, log di debug, compose_file, data_dir

| Variabile | Valore predefinito | Significato |
|---|---|---|
| `COMPOSE_FILE` | Impostato da `setup.sh` | I [componenti](by-hand#parts) in esecuzione qui |
| `HOMEJAM_VERSION` | `latest` | Tag delle immagini, per [tornare indietro](updates#rollback) |
| `LOG_LEVEL` | `INFO` | Con `DEBUG` vedi più dettagli |
| `DATA_DIR`, `MEDIA_DIR` | `/data`, `/media` | Le cartelle viste dal server. Con Docker non modificarle |
| `FRONTEND_DIST` | `/app/frontend` | L’app web compilata |
