---
title: Backup e ripristino
description: Un singolo file quando vuoi o una copia cifrata altrove ogni notte.
also: salvare dati, emergenza, disco rotto, perdita dati, restic, istantanea, snapshot
source: c65c8f6d9825
---
:::warning Il server non ti protegge se si rompe il disco
Ogni giorno crea un’istantanea del database e conserva le ultime 7, ma sullo stesso disco e senza la musica.
:::

## Un backup singolo in un file {#now}
::also backup manuale, file tar, esportare tutto

```sh
./setup.sh backup now
```

Impostazioni, database e tutta la musica finiscono in un unico file `.tar` mentre continui ad ascoltare. Quando lo script te lo chiede, indica una cartella su **un altro disco**. Il file contiene password e brani privati, quindi conservalo al sicuro.

## Un backup cifrato ogni notte {#nightly}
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

## Ripristinare un backup {#restore}
::also recuperare dati, ripristino backup, nuovo computer dopo un guasto

Puoi ripristinare il backup da un file, anche su un computer nuovo. Copia lì `setup.sh` ed esegui questo comando.

```sh
./setup.sh restore homejam-2026-12-28-120000.tar
```

Lo script si limita a rinominare i dati già presenti senza eliminarli. Se l’indirizzo è cambiato, alla fine esegui `./setup.sh server`.

:::details Dal backup notturno
```sh
sudo sh -c 'set -a; . /etc/homejam-backup.env; restic restore latest --target /restore'
```

Le cartelle vengono ripristinate con i percorsi completi. Ferma il server e rimetti al loro posto la cartella dei dati, quella della musica se presente e `.env`. Copia `backups/latest.db` in `homejam.db`. Non devono restare vecchi file `homejam.db-wal` o `homejam.db-shm`. Assegna tutto a `1000:1000` e avvia il server.
:::

Fai una prova prima che ti serva davvero. Non tenere in funzione due server contemporaneamente con le stesse casse.

## Cosa contiene {#contents}
::also cosa viene salvato, dimensioni backup, cosa contiene il backup

Database (account, playlist, «Mi piace», cronologia), musica, copertine, `cookies.txt` e `.env`. Restano escluse le tue [cartelle di musica](folders) e un’eventuale `LIBRARY_FOLDER` esterna, perché si trovano fuori dalla cartella di Homejam.
