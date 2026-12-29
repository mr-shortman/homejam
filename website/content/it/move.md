---
title: Passare a un altro disco o computer
description: Database sull’SSD, musica sul disco più capiente o tutto su un nuovo server.
also: migrare, nuovo server, cambiare computer, spostare, trasferire server
source: 2a03c1012ab2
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
| **Database and covers** (database e copertine, `HOMEJAM_DATA`), meglio su SSD | Database, copertine, istantanee del database, modelli, `cookies.txt` |
| **Music** (musica, `HOMEJAM_MEDIA`), sul disco più capiente | Originali in `music/`, copie per l’ascolto in `audio/`, `uploads/` |

- Durante la copia della musica il server resta attivo. Si ferma solo un attimo alla fine.
- In caso di errore il server continua a usare le vecchie cartelle. Ripeti il comando per riprendere da dove si era interrotto.
- Le vecchie copie restano finché non le elimini.
- Scegli una **cartella** sul disco, non l’intero disco. Nessuna delle due cartelle può trovarsi dentro l’altra.
- Per spostare solo il database indica la cartella attuale per la musica.

Se il disco della musica è scollegato, il server non si avvia. È voluto, altrimenti il server penserebbe di aver perso tutti i brani.

## Passare a un altro computer {#computer}
::also nuovo server, da raspberry pi a pc, spostare installazione, rsync

**Se la libreria è piccola**, esegui `./setup.sh backup now` sul vecchio computer e `./setup.sh restore FILE` su [quello nuovo](backup#restore).

**Se hai molta musica**, segui questi passaggi.

1. Sul nuovo computer metti in una cartella `setup.sh`, i file Compose e il file `.env` del vecchio computer. Mantieni `SESSION_SECRET` e modifica `PUBLIC_URL` se cambia l’indirizzo.
2. Mentre il vecchio server è ancora attivo, copia con `rsync -a` la cartella dei dati e quella della musica, se presente. È il passaggio più lungo.
3. Ferma il vecchio server con `./setup.sh stop`, ripeti la copia con `rsync -a --delete` e avvia quello nuovo con `./setup.sh start`.
4. È cambiato l’indirizzo? Esegui di nuovo `./setup.sh bridge` e `./setup.sh analyzer` sui computer dove girano. Nelle app vai su [[Settings → Account → Change server]] (cambia server).
5. Conserva i vecchi dati finché non hai ripristinato almeno una volta un backup del nuovo server.

:::warning Prima ferma il server, poi copia
Non fare mai la copia finale del database con il server in esecuzione. La copia potrebbe risultare danneggiata.
:::

## Riunire due server {#merge}
::also combinare server

Per questa operazione segui la guida [Unire due server](merge-servers).
