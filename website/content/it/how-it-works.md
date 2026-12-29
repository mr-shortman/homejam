---
title: Come funziona dietro le quinte
description: Per chi ha la curiosità di sapere cosa succede tra un tocco e la prima nota.
also: tecnologia, architettura, funzionamento interno, stack, dietro le quinte
source: 06bf186d26f7
---
Per usare Homejam non devi sapere nulla di tutto questo. Trovi la spiegazione completa e tutte le scelte progettuali in [architecture.md](https://github.com/mr-shortman/homejam/blob/main/docs/architecture.md).

## Il percorso di un brano {#song}
::also fasi del download, formati, conversione aac flac, cosa succede quando importo

::songway

1. **yt-dlp** scarica l’audio oppure arriva il file che hai caricato.
2. Homejam conserva **l’originale** intatto.
3. **ffmpeg** crea una copia AAC riproducibile su tutti i dispositivi e un flusso FLAC se la fonte è lossless. Misura anche il volume percepito.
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
::also python, fastapi, sqlite, react, electron, swift, kotlin, linguaggio di programmazione

| Componente | Tecnologie |
|---|---|
| Server, bridge, analizzatore | Python, FastAPI, SQLite, ffmpeg, yt-dlp |
| App web | React, TypeScript, Vite |
| App desktop | App web racchiusa in Electron |
| App Android | Kotlin, Compose, Media3 |
| App per iPhone | Swift, SwiftUI |

Sul server tutto gira in un unico processo per scelta. Va bene per una famiglia o una cerchia di amici, ma non per migliaia di utenti.

## La cartella dei dati {#data}
::also struttura delle cartelle, homejam.db, cosa contiene data, file del database

| Percorso | Contenuto |
|---|---|
| `homejam.db` | Il database con account, brani, playlist e cronologia |
| `music/` | Originali con nomi leggibili |
| `audio/` | Copie per l’ascolto, brani privati e tagliati |
| `covers/` | Immagini |
| `backups/` | Le ultime 7 istantanee del database |
| `models/` | Componente testuale della ricerca per suono |
| `apps/` | L’app Android distribuita dal server |
| `cookies.txt` | Eventuali cookie per YouTube |
