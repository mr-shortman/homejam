---
title: Usare la raccolta di musica che hai già
description: Ascolta i brani dalle cartelle sul server o metti i file in una cartella di arrivo.
also: libreria esistente, nas, cartella di musica, mount, unità di rete, grande raccolta
source: abb869ec245c
---
Hai due possibilità che funzionano in modo opposto.

| | Cartella di musica | Cartella di arrivo |
|---|---|---|
| Ideale per | Una raccolta che tieni in ordine tu | File che vuoi affidare a Homejam |
| Cosa fa Homejam | Riproduce i file dove sono, senza modificare nulla | Li copia nella sua libreria |
| Se elimini un file | Puoi ascoltare il brano solo finché esiste una copia AAC | Non succede nulla |

## Cartelle di musica {#music-folders}
::also ascoltare senza copiare, sola lettura, nas, cinque cartelle, scansione, aggiungere cartella

1. Esegui `./setup.sh server` e rispondi sì a **More settings** (altre impostazioni). Indica fino a cinque cartelle.
2. Nell’app apri [[Settings → Admin → Music folders]] e premi [[Use folder]] (usa cartella). Scegli chi vede i brani, tutti o un solo account.
3. I brani compaiono man mano che Homejam li legge. Homejam cerca modifiche ogni 15 minuti o subito se premi [[Look for changes now]].

Le cartelle sono collegate **in sola lettura**, quindi Homejam non può modificarne o eliminarne il contenuto. I file devono essere leggibili dagli altri utenti. Usa `chmod -R o+rX /path/to/music`.

:::details Configurazione manuale
In `.env` aggiungi `:compose.folders.yaml` alla fine di `COMPOSE_FILE` e indica le cartelle come nell’esempio, poi esegui `docker compose up -d`.

```sh title=".env"
MUSIC_FOLDER=/data/music
MUSIC_FOLDER_2=/mnt/nas/flac
```

Senza Docker usa `MUSIC_FOLDERS=/data/music;/mnt/nas/flac`.
:::

## Quando viene creata una copia? {#aac}
::also convertire tutti i brani in anticipo, copie aac, music_copies_gb, spazio cache, primo ascolto lento

Homejam salva le copertine e riproduce direttamente i file FLAC e i file AAC compatibili in M4A o MP4. Crea una copia FLAC degli altri formati lossless come WAV e ALAC e conserva una copia AAC dei formati come MP3 e Opus.

Per i download offline, le feste, gli altoparlanti e i dispositivi senza supporto FLAC serve il formato AAC. Homejam di solito converte i brani lossless alla prima richiesta di AAC, anche per i caricamenti e i CD. Occorrono circa 2 secondi su un PC o 10 su un Raspberry Pi 4. Homejam conserva le copie usate di recente, fino a 5 GB per impostazione predefinita (`MUSIC_COPIES_GB`).

Per avviare subito ogni brano, attiva [[Settings → Admin → Music folders → Convert all songs in advance]] (converti tutti i brani in anticipo). Calcola circa 2 MB per minuto di musica lossless in tutta la libreria. Se disattivi l’opzione, Homejam elimina le copie in eccesso. Per proteggere gli originali, [includi la cartella di musica nei backup sui nodi](backup#contents).

## Da dove vengono i nomi {#names}
::also tag, struttura cartelle, nomi file, artista album titolo, cover.jpg, nomi sbagliati

I tag hanno la precedenza. Per i dati mancanti Homejam usa il percorso del file.

```sh
Artist/Album (1999)/01 - Title.flac
Artist/Album/CD 1/01 - Title.flac
```

Se il file non contiene un’immagine, Homejam usa `cover.jpg`, `folder.jpg`, `front.jpg` o `album.jpg` nella stessa cartella.

## Quando i file cambiano {#changes}
::also rinominare file, spostare file, cambiare tag, file mancante, disco scollegato, smettere di usare

- **File spostato, rinominato o con tag modificati.** Homejam riconosce il brano dal suono. Restano i «Mi piace», le playlist e le correzioni che hai fatto nell’app.
- **File eliminati.** Li trovi nel pannello di amministrazione, dove puoi rimuovere i brani mancanti. Puoi ancora ascoltare solo quelli con una copia AAC.
- **Disco scollegato.** Una cartella vuota non cambia nulla. Homejam aspetta che i file tornino disponibili.
- **Un brano già presente nella libreria da un’altra fonte** aspetta la tua decisione in [Qualità audio](quality).
- **[[Stop using]]** rimuove i brani dalla libreria, dalle playlist e dai «Mi piace». I file restano.

## Cartella di arrivo {#inbox}
::also importazione automatica, cartella monitorata, cartella di importazione, inbox, aggiungere file

Homejam importa in automatico tutto quello che metti in questa cartella. In **More settings** (altre impostazioni), `./setup.sh server` ti chiede la cartella e l’account a cui assegnare i brani. Sono privati a meno che tu non scelga diversamente.

- Homejam controlla una volta al minuto, anche nelle sottocartelle. Ignora i file nascosti e i collegamenti.
- Copia i file grandi con un’altra estensione e rinominali alla fine per evitare che Homejam legga file incompleti.
- Homejam non rilegge un file già letto, nemmeno se elimini il brano. Cambia la data del file (`touch`) per importarlo di nuovo.
- Se il brano esiste già, lo trovi in attesa in [[Downloads → Audio quality]].

:::details Configurazione manuale
```sh title=".env"
COMPOSE_FILE=compose.yaml:compose.postgres.yaml:compose.caddy.yaml:compose.music.yaml
IMPORT_USER=anna
IMPORT_FOLDER=/srv/music
IMPORT_PRIVATE=true
```
:::
