---
title: Backup e ripristino
description: Un singolo file quando vuoi o una copia cifrata altrove ogni notte.
also: salvare dati, emergenza, disco rotto, perdita dati, restic, istantanea, snapshot
source: d2ba480134c8
---
:::warning Il server non ti protegge se si rompe il disco
Il server conserva le ultime 7 istantanee giornaliere del database nella cartella dei dati. La musica è esclusa. Salva un backup completo su un altro disco o computer.
:::

## Backup automatici su un nodo {#nodes}
::also backup fuori casa, chiave backup nodo, backup giornaliero, restic, pausa, incompleto, conservazione, salvare la chiave di backup

[Configura un nodo](nodes#setup) e apri [[Settings → Admin → Nodes and backups]]. Conserva la chiave in un gestore di password o su carta, separata dal server. Conferma con [[I have stored it somewhere else]]. Senza la chiave un nuovo server non può leggere i backup. Ogni nodo riceve il proprio backup cifrato.

- Con [[Daily backup at]] scegli l’ora mostrata dal browser. [[Back up now]] avvia un backup aggiuntivo. Dopo il primo backup viaggiano solo le modifiche.
- [[Pause]] sospende anche i backup programmati per quel nodo finché non premi [[Go on]]. [[Cancel]] annulla solo il backup in corso.
- In [[Details]] trovi avanzamento, velocità, cronologia ed errori. Il server conserva 7 versioni giornaliere, 5 settimanali e 12 mensili e verifica ogni settimana un campione di 200 MB.

Un backup incompleto non conta come copia completa. Controlla nella cronologia se ci sono file illeggibili o un disco scollegato, ricollegalo e avvia un altro backup. Le vecchie versioni restano fino al prossimo backup completo. Se il server perde la chiave, inserisci quella che hai conservato. Una chiave nuova non apre i vecchi backup.

## Un backup singolo in un file {#now}
::also backup manuale, file tar, esportare tutto

```sh
./setup.sh backup now
```

Lo script salva database, impostazioni e musica presente sul server in un file `.tar` mentre continui ad ascoltare. Scegli **un altro disco** e custodisci il file con cura. Contiene password e musica privata.

## Backup notturni con un timer di systemd {#nightly}
::also backup automatico, restic, rest-server, sftp, backup programmato, timer systemd

```sh
./setup.sh backup nightly
```

Lo script installa [restic](https://restic.net) e ti chiede dove salvare il backup.

| Destinazione | Esempio |
|---|---|
| Un altro disco | `/mnt/backup/homejam` |
| Un altro computer con SSH | `sftp:user@host:/homejam` |
| Un rest-server | `rest:http://host:8000/homejam/` |

Il backup parte ogni notte verso le 3:30 e copia solo le novità. Le vecchie versioni restano.

:::warning Conserva la password altrove
Lo script te la mostra una sola volta, alla fine. Senza password **nessuno** può leggere il backup, nemmeno tu.
:::

Ogni tanto controlla che funzioni con `sudo systemctl status homejam-backup` e `sudo journalctl -u homejam-backup`.

## Ripristinare da un nodo {#restore-node}
::also recuperare da nodo, restore node, disco del nodo, restore-apply, file mancanti, cartella before

Configura prima un server vuoto con `./setup.sh server`. Tieni a portata di mano la **chiave originale del backup**. Sul nuovo server scegli uno dei due metodi.

- **Con il disco del nodo collegato**, esegui `./setup.sh restore /mnt/disk/homejam-backup` indicando la cartella effettiva del backup.
- **Via rete**, aggiungi un nodo sul nuovo server. Sul vecchio nodo usa `./setup.sh node` per impostare il nuovo indirizzo e il nuovo token mantenendo la cartella originale del backup. Quando il nodo è collegato, esegui `./setup.sh restore node` sul nuovo server.

Inserisci la chiave. Il server prepara il ripristino e, se necessario, cerca nei backup precedenti i file mancanti. Conferma quando è pronto. I dati attuali vengono spostati in `before-…`. Se il trasferimento si interrompe, ripeti lo stesso comando. Usa `./setup.sh restore-apply` solo se lo script te lo chiede dopo un errore nella fase finale. Nella cartella salvata trovi il database precedente come `library.db`. Se usi un database esterno, esegui il comando senza `--yes` e conferma la sostituzione.

Genera nuovi token per i nodi con l’icona della chiave. Rimetti al loro posto le cartelle musicali recuperate da `restore/folders` nella cartella dei file multimediali e controlla le impostazioni. Verifica libreria e riproduzione prima di cancellare qualsiasi cosa.

## Ripristinare un backup {#restore}
::also recuperare dati, ripristino backup, nuovo computer dopo un guasto

Puoi ripristinare il backup da un file, anche su un computer nuovo. Copia lì `setup.sh` ed esegui questo comando.

```sh
./setup.sh restore homejam-2026-12-28-120000.tar
```

Su una nuova installazione lo script ripristina la libreria in [PostgreSQL locale](database#local), anche se il backup proviene da un database esterno. Un’installazione esistente mantiene le impostazioni del database e aggiunge il suffisso `.before-DATE` al nome della vecchia cartella dei dati. Se l’indirizzo è cambiato, esegui poi `./setup.sh server`.

Per un database esterno esistente, esegui il comando senza `--yes`. Controlla l’host prima di confermare la sostituzione. Lo script salva la libreria precedente in `data/before-DATE-external.db`.

:::details Dal backup notturno
```sh
sudo sh -c 'set -a; . /etc/homejam-backup.env; restic restore latest --target /restore'
```

Ferma l’installazione con `docker compose down` e sposta le vecchie cartelle in un luogo sicuro. Ripristina i dati, la musica, l’eventuale cartella separata della libreria e `.env` nei percorsi previsti. Controlla le impostazioni di connessione e usa un **database separato e vuoto**. Nella cartella dei dati ripristinata copia `backups/latest.db` in `homejam.db`. Verifica che non siano rimasti vecchi file `homejam.db-wal` o `homejam.db-shm`. Assegna dati e musica all’utente e al gruppo 1000 ed esegui `./setup.sh start`.
:::

Fai una prova prima che ti serva davvero. Non tenere in funzione due server contemporaneamente con le stesse casse.

## Cosa contiene il backup? {#contents}
::also cosa viene salvato, dimensioni backup, cartelle di musica incluse, impostazioni, backup postgres, library_folder

Tutti e tre i metodi salvano la libreria in un file SQLite portatile, le copertine e la musica archiviata da Homejam, anche in una cartella `LIBRARY_FOLDER` separata. Questo vale sia per PostgreSQL locale sia per un database esterno. La cartella `postgres/` del database attivo è esclusa. Puoi anche ripristinare archivi creati prima del passaggio da SQLite.

- **Archivio e timer di systemd.** Entrambi includono `.env`. Salva a parte le [cartelle di musica](folders) in sola lettura.
- **Backup sui nodi.** Includono il segreto di sessione. Conserva una tua copia di `.env`. In [[Music folders]] attiva [[Also back up its files to the nodes]] per ogni cartella da includere. Senza gli originali puoi ascoltare solo le copie esistenti.
- **Per la musica che si trova solo sui nodi** servono ancora quei nodi. Prima di rimuoverne uno, verifica [quali copie riproducibili contiene](nodes#copies).
