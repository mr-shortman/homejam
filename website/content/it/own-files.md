---
title: Caricare i tuoi file e CD
description: MP3, FLAC e altri formati dal computer o direttamente da un disco.
also: caricare musica, mp3, flac, la mia musica, file locali, bandcamp, itunes
source: 9cf9d7559726
---
::apps web, desktop

## Caricare file {#upload}
::also trascinare, drag and drop, formati supportati, mp3 flac ogg wav, caricare cartella, limite dimensione file

Trascina file o intere cartelle in un punto qualsiasi della finestra. Oppure scegli [[Downloads → Add → Upload own music]] (carica la tua musica).

- **Formati.** MP3, FLAC, M4A, AAC, ALAC, OGG, Opus, WAV, AIFF, WMA, APE e altri.
- **Dimensioni.** Fino a 1 GB per file.
- **Titolo, artista, album e copertina** provengono dai tag del file. Homejam riconosce più artisti se i tag li elencano singolarmente.

Dopo il caricamento i file aspettano la tua verifica nella pagina [[Own music]] per 7 giorni prima di scadere. Non sono ancora importati. Qui puoi correggere i dettagli, escludere brani e decidere se renderli [privati](private). Poi premi [[Import songs ({count})]].

Homejam conserva il file caricato senza modificarlo. Scopri [dove salva i brani](quality#names) e [quando crea una copia](folders#aac). Prima di [spostare i brani sui nodi](nodes#space), fai un backup degli originali.

:::tip Hai una raccolta grande sul server?
Evita di caricarla. Lascia che Homejam [riproduca i brani dalla cartella in cui si trovano](folders).
:::

## Brani che hai già {#existing}
::also già nella libreria, sovrascrivere, sostituire, caricamento duplicato, tenere entrambi

Se il file è identico, Homejam lo salta. Se si tratta dello stesso brano da un’altra fonte, scegli tu.

| Scelta | Cosa succede |
|---|---|
| [[Overwrite]] | Il tuo file sostituisce l’audio. «Mi piace», playlist, dettagli e copertina restano. L’audio cambia per tutti |
| [[Keep as my private version]] | Il tuo file si affianca all’altro come versione privata, solo per te |
| [[Skip]] | Non cambia nulla |

Un file privato non sostituisce mai un brano che ascoltano gli altri.

## CD audio {#cd}
::also leggere un cd, estrarre tracce, importare cd, lettore cd, disco, cdparanoia, unità ottica

::apps desktop

L’app desktop **per Linux** legge i CD dal lettore del computer alla massima qualità.

1. Inserisci il CD e apri [[Downloads → Add → Import a CD]].
2. Il server chiede a MusicBrainz di identificare il disco e scarica la copertina. Controlla i nomi e scegli l’edizione.
3. Spunta i brani e avvia l’importazione. Puoi ascoltare ogni brano mentre il lettore legge il successivo.

I brani che hai già migliorano di qualità, a meno che non siano già lossless. Prima di iniziare puoi decidere per ogni brano. Se una traccia dà un errore di lettura, pulisci il disco e riprova con quella traccia.

:::details Il lettore non viene trovato o non si riesce a leggere il CD
- All’app servono i programmi `cd-paranoia` e `flac`. Il pacchetto pacman li installa e l’AppImage li include.
- Se il tuo utente non ha il permesso di leggere il lettore CD, aggiungilo al gruppo di `/dev/sr0`, di solito con `sudo usermod -aG optical $USER` (o `cdrom`), e accedi di nuovo.
- I CD che iniziano con una traccia dati non sono supportati.
:::
