---
title: Passare a un altro disco o computer
description: Database sull’SSD, musica sul disco più capiente o tutto su un nuovo server.
also: migrare, nuovo server, cambiare computer, spostare, trasferire server
source: d25d2f9915d4
---
## Due dischi {#two-disks}
::also ssd e hdd, spostare musica su un altro disco, disco pieno, homejam_media, separare database e musica, disco esterno

Il database occupa poco spazio e conviene tenerlo su un disco veloce. Per la musica conta lo spazio, la velocità è secondaria.

```sh
./setup.sh move
```

Lo script chiede una cartella per ciascuno.

| Cartella | Contenuto |
|---|---|
| **Database and covers** (database e copertine, `HOMEJAM_DATA`), meglio su SSD | PostgreSQL locale, copertine, istantanee del database, modelli, `cookies.txt`, `backup.key` |
| **Music** (musica, `HOMEJAM_MEDIA`), sul disco più capiente | `music/` brani con nomi leggibili, `audio/` brani privati, tagli e copie per l’ascolto, `uploads/` |

- Homejam copia la musica mentre ascolti. Per le ultime modifiche ferma il server e PostgreSQL locale. Il database esterno resta dov’è.
- In caso di errore il server continua a usare le vecchie cartelle. Ripeti il comando per riprendere da dove si era interrotto.
- Le vecchie copie restano finché non le elimini.
- Scegli una **cartella** sul disco, non l’intero disco. Nessuna delle due cartelle può trovarsi dentro l’altra.
- Per spostare solo il database indica la cartella attuale per la musica.

Se il disco della musica è scollegato, il server non si avvia. È voluto, altrimenti il server penserebbe di aver perso tutti i brani.

## Passare a un altro computer {#computer}
::also nuovo server, da raspberry pi a pc, spostare installazione, rsync

**Se la libreria è piccola**, esegui `./setup.sh backup now` sul vecchio computer e `./setup.sh restore FILE` su [quello nuovo](backup#restore).

**Se hai molta musica**, segui questi passaggi.

1. Copia `setup.sh`, i file Compose e `.env` sul nuovo computer. Usa la stessa versione e mantieni `SESSION_SECRET`. Adatta i percorsi, il proxy e `PUBLIC_URL`. Prepara un **[database](database) nuovo e vuoto**.
2. Mentre il vecchio server è attivo, copia il contenuto della cartella dei dati con `rsync -a --exclude=/postgres`. Copia anche le eventuali cartelle separate `HOMEJAM_MEDIA` o `LIBRARY_FOLDER`.
3. Sul vecchio computer ferma solo Homejam con `docker compose stop homejam`. Lascia attivo PostgreSQL. Crea l’ultima istantanea con `docker compose run --rm --no-deps --entrypoint python homejam -m homejam.backup`.
4. Ripeti le copie escludendo ancora `/postgres`. Usa `--delete` solo per cartelle di destinazione dedicate, dopo aver verificato i percorsi. Sul nuovo computer, nella cartella dei dati, copia `backups/latest.db` in `homejam.db` come utente 1000. Esegui `./setup.sh start`.
5. È cambiato l’indirizzo? Esegui di nuovo `./setup.sh bridge`, `./setup.sh analyzer` e `./setup.sh node` sui computer dove girano. Nelle app vai su [[Settings → Account → Change server]] (cambia server).
6. Conserva i vecchi dati finché non hai ripristinato almeno una volta un backup del nuovo server.

:::warning Lascia spento il vecchio server
Usa l’ultima istantanea per popolare il nuovo database. Copiare una cartella di PostgreSQL in uso può danneggiare la copia. Ricollega le cartelle di musica in sola lettura e verifica [cosa includono i backup](backup#contents).
:::

## Riunire due server {#merge}
::also combinare server

Per questa operazione segui la guida [Unire due server](merge-servers).
