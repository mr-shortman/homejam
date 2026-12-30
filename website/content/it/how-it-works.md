---
title: Come funziona dietro le quinte
description: Per chi ha la curiosità di sapere cosa succede tra un tocco e la prima nota.
also: tecnologia, architettura, funzionamento interno, stack, dietro le quinte
source: a39da4f1883c
---
Per usare Homejam non devi sapere nulla di tutto questo. Trovi la spiegazione completa e tutte le scelte progettuali in [architecture.md](https://github.com/mr-shortman/homejam/blob/main/docs/architecture.md).

## Il percorso di un brano {#song}
::also fasi del download, formati, conversione aac flac, cosa succede quando importo

::songway

1. **yt-dlp** scarica l’audio oppure arriva il file che hai caricato.
2. Homejam conserva **l’originale** dei file caricati. Lo [spostamento sui nodi](nodes#space) può in seguito eliminare i file locali, originale compreso.
3. **ffmpeg** misura il volume. Homejam trasmette direttamente i file FLAC e AAC compatibili. Per i brani lossless, di solito [crea una copia AAC](folders#aac) solo quando serve a un dispositivo.
4. Homejam salva la copertina e ne individua il colore dominante. È il colore che assume l’app.
5. Tutte le app ricevono subito la notifica tramite la connessione aperta.

## Una coda, tanti dispositivi {#sync}
::also sincronizzazione, eventi, sse, sessione, conflitto

Lo stato della riproduzione che fa fede è quello sul server. L’app esegue subito il comando che dai con un tocco e lo comunica al server. Se un altro dispositivo l’ha preceduta, l’app recupera il nuovo stato e ripete il comando una volta. Ogni app mantiene aperta una connessione (`/api/events`) da cui riceve le modifiche in un attimo. Per riprodurre un brano basta scaricare un file, anche partendo da un punto qualsiasi.

## Tutti a tempo alla festa {#party}
::also sincronizzazione festa, orologio, come restano sincronizzate le casse

Il server fa da orologio. Stabilisce quando inizia un brano e ogni cassa si confronta con lui più volte al secondo. Per recuperare i piccoli scarti, la riproduzione accelera o rallenta del 2% per un po’, senza che nessuno se ne accorga. Per quelli grandi fa un salto.

## Ricerca per suono {#sound}
::also mulan, moss-music, embedding, vettori, impronta, ia, intelligenza artificiale

L’analizzatore trasforma ogni brano in una lunga serie di numeri, un’impronta del suo suono. Il modello **MuQ-MuLan** fa lo stesso con i testi, così un testo e un brano che si corrispondono risultano vicini. Con una scheda grafica, **MOSS-Music** scrive anche una breve descrizione di ogni brano che coglie meglio l’atmosfera e le parole della canzone. Il server confronta entrambi i risultati.

## Le tecnologie usate {#stack}
::also python, fastapi, postgresql, sqlite, react, electron, swift, kotlin, linguaggio di programmazione

| Componente | Tecnologie |
|---|---|
| Server | Python, FastAPI, PostgreSQL, ffmpeg, yt-dlp |
| Istantanee del database e trasferimenti tra server | SQLite |
| Bridge e analizzatore | Python |
| Nodo e backup cifrati | Python, restic |
| App web | React, TypeScript, Vite |
| App desktop | App web racchiusa in Electron |
| App Android | Kotlin, Compose, Media3 |
| App per iPhone | Swift, SwiftUI |

Homejam gira in un unico processo, pensato per una famiglia e una cerchia di amici. PostgreSQL viene eseguito separatamente.

## La cartella dei dati {#data}
::also struttura delle cartelle, homejam.db, cosa contiene data, file del database

| Percorso | Contenuto |
|---|---|
| `postgres/18/` | Database PostgreSQL locale con account, dettagli dei brani, playlist e cronologia |
| `homejam.db` | File SQLite in attesa di [importazione in un database vuoto](database#upgrade) |
| `music/` | [Brani con nomi leggibili](quality#names) |
| `audio/` | Copie per l’ascolto, brani privati e tagliati |
| `covers/` | Immagini |
| `backups/` | Le ultime 7 istantanee del database |
| `backup.key` | Chiave dei [backup sui nodi](backup#nodes). Conservane una copia fuori dal server |
| `models/` | Componente testuale della ricerca per suono |
| `apps/` | L’app Android distribuita dal server |
| `cookies.txt` | Eventuali cookie per YouTube |
