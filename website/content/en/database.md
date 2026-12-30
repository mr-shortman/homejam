---
title: PostgreSQL database
description: Use the included database, upgrade from SQLite or connect a database of your own.
also: database, postgres, postgresql, database server, storage, homejam.db
---
Homejam stores accounts, playlists, song details and listening history in PostgreSQL. The [audio files](quality#names) stay on disk. A [full backup](backup#contents) covers both.

## Use the included database {#local}
::also local postgres, postgres_password, compose.postgres.yaml, database password, where is the database

With `./setup.sh server` you can accept the defaults. The script starts PostgreSQL 18 alongside Homejam and generates a separate password in `.env`. The files are in `postgres/18` under `HOMEJAM_DATA`. The database has no public port.

If you [install by hand](by-hand#steps), include `compose.postgres.yaml` and set `POSTGRES_PASSWORD` before the first start. Keep this value. Changing it only in `.env` would lock Homejam out of the existing database.

Use `./setup.sh status` to see whether the database is local or external.

## Upgrade from SQLite {#upgrade}
::also migrate sqlite to postgres, first update, before-date.db, conversion, old library

1. Make a [backup](backup#now) **before** the update. Keep a separate copy of any external music folders. Older versions can also differ in how they store [the songs](updates#storage).
2. Run `./setup.sh update`. It adds the database and password automatically. With a manual installation, add both as described above before starting the new version.
3. Homejam imports `data/homejam.db` into an empty PostgreSQL database. This may take several minutes. Follow progress with `./setup.sh logs homejam`.
4. After success the old file becomes `data/before-DATE.db`. Keep it until you have checked your library and a new backup. If the import fails, the original stays in place.

## Use an external database {#external}
::also remote postgresql, external postgres, database_url, separate database, host.docker.internal

On a fresh installation, choose **More settings** in `./setup.sh server` and answer yes to **Use an external PostgreSQL database?**. Give Homejam its own empty PostgreSQL 14 or newer database, a user that owns it and room for up to 300 connections. Connect directly or use a pooler in session mode.

For a manual installation, remove `:compose.postgres.yaml` from `COMPOSE_FILE` and put your own connection string in `.env`. Keep the file private.

```sh title=".env"
DATABASE_URL=postgresql://homejam:password@db.example.com:5432/homejam?sslmode=require
```

Use `host.docker.internal` for a database on the Docker host. Encode special characters in the password, for example `@` as `%40`. The example requires TLS.

## Change databases later {#switch}
::also switch database, move database, change database server, new postgres version, final snapshot

Changing the address alone would leave the library behind. First make a [full backup](backup#now), save `.env` and prepare an empty destination database. Stop Homejam while the current database is still running and export a final snapshot.

```sh
docker compose stop homejam
docker compose run --rm --no-deps --entrypoint python homejam -m homejam.backup
docker compose down
```

Copy `backups/latest.db` to `homejam.db` inside your data folder as user 1000. Check first that no older file is waiting there. Configure the new database and run `./setup.sh start`. Keep the old database until you have verified the new one. See the [server guide](https://github.com/mr-shortman/homejam/blob/main/docs/server.md#database) for switching back to local PostgreSQL or changing major versions.

## Startup stops to protect the library {#startup}
::also database empty, database has a library already, cannot connect, .homejam-library, startup failed

- **Two libraries.** If `homejam.db` and PostgreSQL both contain a library, Homejam stops. To keep using PostgreSQL, first save the file elsewhere. To import the file, connect an empty database.
- **Unexpectedly empty database.** If the data folder has the `.homejam-library` marker, check `DATABASE_URL` and the disk containing PostgreSQL. Reconnect the original database or [restore a backup](backup#restore).
- **Connection failed.** Check the database host and credentials. For the included database, check `./setup.sh logs postgres` and verify the original password in `.env`.
