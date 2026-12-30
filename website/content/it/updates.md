---
title: Aggiornare Homejam
description: Basta un comando. Eseguilo regolarmente, soprattutto quando i download non funzionano.
also: nuova versione, upgrade, aggiornare server, ultima versione, aggiornamento yt-dlp
source: 19f102b1631f
---
Prima di passare da SQLite o da una versione che usa file audio separati, crea un [backup completo](backup#now) e leggi [cosa cambia](#storage).

Se usi una cartella `LIBRARY_FOLDER` esterna, salvane una copia separata prima di aggiornare. I vecchi script di backup potevano escludere questa cartella.

```sh
cd ~/homejam
./setup.sh update
```

Il comando scarica i nuovi file e le nuove immagini e riavvia i componenti che sono cambiati. La musica si interrompe per un attimo e nessuno deve accedere di nuovo.

Esegui `./setup.sh update` anche su ogni [nodo](nodes#loading) configurato con lo script.

## Primo aggiornamento con PostgreSQL e la nuova organizzazione dei file {#storage}
::also primo aggiornamento, conversione database, migrazione sqlite, brani mancanti dopo downgrade, file duplicati, spazio libero

- Lo script configura [PostgreSQL e importa la libreria SQLite](database#upgrade). Il primo avvio può richiedere diversi minuti. Se entrambi i database contengono una libreria, [controlla prima i dati](database#startup).
- Homejam assegna [nomi leggibili](quality#names) ai vecchi download ed elimina i file ridondanti dopo averne confrontato l’audio. La musica continua a suonare. Con migliaia di brani su un Raspberry Pi può servire circa un’ora.

Conserva il backup precedente all’aggiornamento. Le vecchie versioni possono cercare i brani nel posto sbagliato anche se ripristini il vecchio database.

## Perché così spesso? {#why}
::also yt-dlp obsoleto, youtube cambia, ogni quanto aggiornare

YouTube cambia spesso e allora le vecchie versioni non riescono più a scaricare i brani. Esce una nuova immagine a ogni nuova versione di Homejam e anche a ogni aggiornamento di yt-dlp, il componente che legge YouTube. È buona abitudine aggiornare una volta al mese e farlo subito se i download smettono di funzionare all’improvviso.

## Aggiornare le app {#apps}
::also aggiornare app android, aggiornare app desktop, versione app

| App | Come si aggiorna |
|---|---|
| App web | Da sola |
| Android | Compare un avviso nella home. Con `./setup.sh update` porti la nuova versione sul server |
| Linux, pacman | Insieme al sistema |
| Linux, AppImage | Da sola alla chiusura o con [[Settings → Devices → Restart]] (riavvia) |
| Windows | Scarica e avvia di nuovo il programma di installazione |
| App per iPhone | [Via cavo](apps#iphone) |

Aggiorna prima il server, poi le app.

## Tornare a una vecchia versione {#rollback}
::also downgrade, rollback, homejam_version, fissare versione, aggiornamento non riuscito

1. Recupera un [backup](backup) precedente all’aggiornamento. Una versione vecchia non può leggere un database più recente.
2. In `.env` imposta `HOMEJAM_VERSION` su un tag precedente preso [dall’elenco](https://github.com/mr-shortman/homejam/pkgs/container/homejam).
3. Ripristina i file e il database corrispondenti con lo script di installazione e i file Compose di quella versione. Le versioni precedenti a PostgreSQL richiedono la vecchia configurazione e la libreria SQLite. [Istruzioni per tornare indietro](https://github.com/mr-shortman/homejam/blob/main/docs/server.md#updates)

## Aggiornamento manuale {#by-hand}
::also docker compose pull, git pull

Al primo aggiornamento da SQLite esegui `git pull` e [configura PostgreSQL](by-hand#steps) **prima** di avviare la nuova immagine. Per gli aggiornamenti successivi usa il comando seguente.

```sh
git pull && docker compose pull && docker compose up -d
```

:::details Da una versione chiamata betterspotify
Fino a dicembre 2026 Homejam si chiamava betterspotify. Al primo avvio il server rinomina i dati da solo. Rinomina il servizio anche nei tuoi file Compose e aggiungi `--remove-orphans` al primo `docker compose up`, altrimenti il vecchio container continua a occupare la porta. Per il sistema operativo le app per telefono hanno nomi nuovi. Reinstallale, accedi ed elimina quelle vecchie.
:::
