---
title: Aggiornare Homejam
description: Basta un comando. Eseguilo regolarmente, soprattutto quando i download non funzionano.
also: nuova versione, upgrade, aggiornare server, ultima versione, aggiornamento yt-dlp
source: 244c46dfce31
---
```sh
cd ~/homejam
./setup.sh update
```

Il comando scarica i nuovi file e le nuove immagini e riavvia i componenti che sono cambiati. La musica si interrompe per un attimo e nessuno deve accedere di nuovo.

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
3. Ripristina il backup e avvia il server con `./setup.sh restore FILE`.

## Aggiornamento manuale {#by-hand}
::also docker compose pull, git pull

```sh
git pull && docker compose pull && docker compose up -d
```

:::details Da una versione chiamata betterspotify
Fino a dicembre 2026 Homejam si chiamava betterspotify. Al primo avvio il server rinomina i dati da solo. Rinomina il servizio anche nei tuoi file Compose e aggiungi `--remove-orphans` al primo `docker compose up`, altrimenti il vecchio container continua a occupare la porta. Per il sistema operativo le app per telefono hanno nomi nuovi. Reinstallale, accedi ed elimina quelle vecchie.
:::
