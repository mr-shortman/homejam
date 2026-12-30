---
title: Qualità audio
description: Cosa significa lossless, come migliorare l’audio e dove trovare i file originali.
also: qualità del suono, lossless, streaming flac, bitrate, audio migliore, hifi
source: 73bfa3c12455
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

Se al server resta poca banda in uscita, un nuovo ascolto può partire in AAC. Un [nodo](nodes#delivery) può gestire parte degli ascolti. Puoi [scegliere la sorgente preferita](nodes#source) su ogni dispositivo.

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
::also dove sono i brani, nomi leggibili, data/music, esportare musica, cartella della libreria, un file per brano

Homejam salva i brani condivisi scaricati, caricati o importati da CD in `music/` nella cartella dei dati o sotto `HOMEJAM_MEDIA`. Anche altri programmi possono leggere file come `Artista/Album/01 - Titolo.flac`. Homejam aggiunge titolo, artista, album e copertina ai download. I file Opus restano senza copertina. I file caricati rimangono intatti.

:::warning Potrebbe essere l’unica copia
Modifica i brani in Homejam. Il programma rinomina i file per te. Per gestirli personalmente usa una [cartella di musica](folders) in sola lettura.
:::

I brani privati, le registrazioni integrali dei brani tagliati e le copie per l’ascolto rimangono in `audio/`. Qui si trovano anche i vecchi caricamenti di cui rimane solo la copia per l’ascolto.

Per usare un altro disco aggiungi `:compose.library.yaml` a `COMPOSE_FILE` e imposta `LIBRARY_FOLDER` su una cartella dedicata di proprietà dell’utente 1000. Tienila separata dalle cartelle di musica in sola lettura. Tutti e tre i [metodi di backup](backup#contents) la includono.

Homejam può trasmettere direttamente l’originale dei file FLAC e AAC compatibili, omettendo tag e copertina. Scopri [quando crea una copia](folders#aac) e [cosa succede ai vecchi file durante un aggiornamento](updates#storage).
