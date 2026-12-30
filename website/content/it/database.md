---
title: Database PostgreSQL
description: Usa il database incluso, passa da SQLite o collega un database esterno.
also: database, postgres, postgresql, server database, archivio, homejam.db
source: 46f26a5fe256
---
Homejam salva account, playlist, dettagli dei brani e cronologia degli ascolti in PostgreSQL. I [file audio](quality#names) restano sul disco. Un [backup completo](backup#contents) include entrambi.

## Usare il database incluso {#local}
::also postgres locale, postgres_password, compose.postgres.yaml, password database, dove si trova il database

Con `./setup.sh server` puoi accettare le impostazioni proposte. Lo script avvia PostgreSQL 18 insieme a Homejam e genera una password dedicata in `.env`. I file si trovano nella cartella `postgres/18` dentro `HOMEJAM_DATA`. Il database non espone porte pubbliche.

Se [installi a mano](by-hand#steps), includi `compose.postgres.yaml` e imposta `POSTGRES_PASSWORD` prima del primo avvio. Conserva questo valore. Se lo cambi solo in `.env`, Homejam perde l’accesso al database esistente.

`./setup.sh status` indica se il database è locale o esterno.

## Passare da SQLite {#upgrade}
::also migrare da sqlite a postgres, primo aggiornamento, before-date.db, conversione, vecchia libreria

1. Crea un [backup](backup#now) **prima** dell’aggiornamento. Salva a parte le cartelle di musica esterne. Le versioni precedenti possono anche [archiviare i brani in modo diverso](updates#storage).
2. Esegui `./setup.sh update`. Lo script aggiunge automaticamente il database e la password. Per un’installazione manuale, configura entrambi come descritto sopra prima di avviare la nuova versione.
3. Homejam importa `data/homejam.db` in un database PostgreSQL vuoto. Possono volerci alcuni minuti. Segui i progressi con `./setup.sh logs homejam`.
4. Se l’importazione riesce, il vecchio file viene rinominato `data/before-DATE.db`. Conservalo finché non hai verificato la libreria e un nuovo backup. Se l’importazione fallisce, il file originale resta al suo posto.

## Usare un database esterno {#external}
::also postgresql remoto, postgres esterno, database_url, database separato, host.docker.internal

Per una nuova installazione scegli **More settings** (altre impostazioni) in `./setup.sh server` e rispondi sì a **Use an external PostgreSQL database?** (usare un database PostgreSQL esterno?). A Homejam servono un database vuoto e dedicato con PostgreSQL 14 o successivo, un utente che ne sia proprietario e fino a 300 connessioni disponibili. Collegati direttamente o usa un pooler in modalità sessione.

Per un’installazione manuale togli `:compose.postgres.yaml` da `COMPOSE_FILE` e inserisci in `.env` l’indirizzo di connessione con le tue credenziali. Mantieni il file riservato.

```sh title=".env"
DATABASE_URL=postgresql://homejam:password@db.example.com:5432/homejam?sslmode=require
```

Per un database sul computer che ospita Docker usa `host.docker.internal`. Codifica i caratteri speciali nella password, per esempio `@` diventa `%40`. L’esempio richiede TLS.

## Cambiare database in seguito {#switch}
::also cambiare database, spostare database, altro server database, versione postgres, istantanea finale

Cambiando solo l’indirizzo lasceresti la libreria nel vecchio database. Prima crea un [backup completo](backup#now), salva `.env` e prepara un database di destinazione vuoto. Ferma Homejam lasciando attivo il database attuale ed esporta un’ultima istantanea.

```sh
docker compose stop homejam
docker compose run --rm --no-deps --entrypoint python homejam -m homejam.backup
docker compose down
```

Nella cartella dei dati copia `backups/latest.db` in `homejam.db` come utente 1000. Prima controlla che non ci sia già un file in attesa di importazione. Configura il nuovo database ed esegui `./setup.sh start`. Conserva il vecchio database finché non hai verificato quello nuovo. Per tornare a PostgreSQL locale o cambiare versione principale, vedi la [guida del server](https://github.com/mr-shortman/homejam/blob/main/docs/server.md#database).

## L’avvio si ferma per proteggere la libreria {#startup}
::also database vuoto, database contiene già una libreria, connessione fallita, .homejam-library, avvio fallito

- **Due librerie.** Se sia `homejam.db` sia PostgreSQL contengono una libreria, Homejam si ferma. Per continuare a usare PostgreSQL, sposta il file in un luogo sicuro. Per importare il file, collega un database vuoto.
- **Database vuoto imprevisto.** Se nella cartella dei dati trovi `.homejam-library`, controlla `DATABASE_URL` e il disco con PostgreSQL. Ricollega il database originale o [ripristina un backup](backup#restore).
- **Connessione fallita.** Verifica indirizzo e credenziali. Per il database incluso controlla `./setup.sh logs postgres` e verifica la password originale in `.env`.
