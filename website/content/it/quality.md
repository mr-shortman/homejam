---
title: Qualità audio
description: Cosa significa lossless, come migliorare l’audio e dove trovare i file originali.
also: qualità del suono, lossless, streaming flac, bitrate, audio migliore, hifi
source: a87c0cc90e14
---
::apps web, desktop

In [[Downloads → Audio quality]] trovi la libreria a partire dai brani che hai ascoltato più a lungo. Per ciascuno vedi la qualità della fonte.

## Cosa ascolti {#playback}
::also quale formato, aac o flac, qualità streaming, qualità offline, qualità casse

| Dove | Formato |
|---|---|
| Browser, desktop e telefoni online | FLAC se la fonte è lossless, altrimenti AAC |
| Download per l’ascolto offline, feste e casse | Sempre AAC, perché tutti i dispositivi possono riprodurlo |

L’audio di YouTube non è mai lossless, cioè senza perdita di qualità. Per averlo ti servono i tuoi file, CD o una cartella di musica. Convertire un MP3 in FLAC non recupera le informazioni perse.

## Sostituire un brano con un file migliore {#replace}
::also migliorare qualità, sostituire mp3 con flac, versione migliore, proposte, confrontare file

1. Trascina i file sulla pagina [[Audio quality]] o mettili nella [cartella di arrivo](folders#inbox).
2. Homejam li confronta con la libreria in base all’ID MusicBrainz o ad artista, titolo e durata.
3. Verifica che sia la stessa registrazione e non un’altra edizione, poi premi [[Replace audio]] (sostituisci audio).

«Mi piace», playlist e cronologia restano. La modifica vale per tutti e annulla eventuali [tagli](edit-songs#cut). Con [[Skip]] scarti solo il file proposto.

## Originale sconosciuto {#unknown}
::also qualità sconosciuta, ripristinare originale, misure mancanti, vecchi brani

«Unknown» significa che Homejam non ha misurazioni, di solito perché il brano è stato importato molto tempo fa e ne resta solo la copia AAC. Se hai ancora lo stesso identico file che avevi caricato, aggiungilo e usa [[Restore original]] per ripristinarlo.

Con [[Find recording]] nei dettagli del brano chiedi a MusicBrainz di identificare la registrazione. Dal server escono solo il codice ISRC o il titolo e l’artista, mai l’audio.

## I file sul disco {#names}
::also dove sono i miei brani, nomi file leggibili, data/music, esportare musica, usare file in altri programmi, cartella libreria

Gli originali si trovano in `music` nella cartella dei dati, con percorsi come `Artist/Album/01 - Title.flac`, così anche altri programmi possono usarli. I file scaricati hanno tag per titolo, artista, album e copertina. I file che hai caricato restano identici fino all’ultimo byte.

Quando modifichi un brano Homejam rinomina il file. Non intervenire direttamente in questa cartella. Per gestire i file di persona usa una [cartella di musica](folders). I brani privati e quelli tagliati si trovano invece in `audio`, identificati da un numero.

Per tenere gli originali altrove aggiungi `:compose.library.yaml` alla fine di `COMPOSE_FILE` e imposta `LIBRARY_FOLDER`. Quella cartella resterà esclusa dai backup di `setup.sh`.

:::note Quanto spazio serve?
Per i brani lossless possono esserci fino a tre file, l’originale, un FLAC per lo streaming e una copia AAC. Se l’originale è un FLAC, i primi due occupano più o meno lo stesso spazio.
:::
