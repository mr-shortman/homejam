---
title: Alle Servereinstellungen
description: Jede Variable in der Datei .env.
also: umgebungsvariablen, .env, env datei, referenz, variablen
source: 5043e46d77e5
---
Die Datei `.env` liegt neben `setup.sh`. `./setup.sh server` ändert das meiste davon mit Fragen. Nach einer Änderung von Hand starte `docker compose up -d`. Eigene Zeilen bleiben. Die Variablen der [Bridge](speakers#variables), des [Analyzers](analyzer#daily) und der [Node](nodes#variables) stehen auf deren Seiten.

## Adresse und Proxy {#address}
::also public_url, trusted_proxies, session_secret, homejam_port, proxy_network, database_url, postgres_password

| Variable | Vorgabe | Bedeutung |
|---|---|---|
| `PUBLIC_URL` | nötig | Genau die Adresse, die alle öffnen, mit `https://` und ohne Pfad. Nur `http://localhost` geht ohne HTTPS |
| `SESSION_SECRET` | nötig | Zufälliger Schlüssel mit mindestens 32 Zeichen. Ein neuer meldet alle ab und macht alle Tokens ungültig |
| `POSTGRES_PASSWORD` | vom Skript erzeugt | Passwort für [lokales PostgreSQL](database#local). Nach dem ersten Start den ursprünglichen Wert beibehalten |
| `DATABASE_URL` | von `compose.postgres.yaml` gesetzt | Für eine [externe Datenbank](database#external) diese Datei weglassen und hier die Verbindungsadresse eintragen |
| `HOMEJAM_PORT` | `8000` | Port auf diesem Rechner für Tailscale oder einen Proxy |
| `TRUSTED_PROXIES` | private Netze | Adressen, die sagen dürfen, wer ein Besucher ist. Am besten eine einzelne |
| `PROXY_NETWORK` | leer | Docker-Netzwerk, das du mit deinem Proxy teilst |
| `TRAEFIK_HOST` | leer | Host von `PUBLIC_URL`, für einen Traefik mit Labels |
| `TRAEFIK_ENTRYPOINT` | `websecure` | Dessen Entrypoint für HTTPS |
| `TRAEFIK_CERTRESOLVER` | leer | Dessen Certificate Resolver, leer, wenn er das Zertifikat schon hat |
| `TRAEFIK_NETWORK_PREFIX` | `172.30.250` | Netz des mitgelieferten Traefik |

## Ordner {#folders}
::also homejam_data, homejam_media, datenordner, wo liegen die daten, music_folder, library_folder, music_copies_gb

| Variable | Vorgabe | Bedeutung |
|---|---|---|
| `HOMEJAM_DATA` | `./data` | Ordner für Datenbank, Musik, Cover und Kopien |
| `HOMEJAM_MEDIA` | der Datenordner | Ordner für die Musik auf [einer anderen Platte](move#two-disks) |
| `MUSIC_FOLDER`, `MUSIC_FOLDER_2` bis `_5` | leer | [Musikordner](folders) |
| `MUSIC_FOLDERS` | leer | Dasselbe ohne Docker, mit `;` zwischen den Pfaden |
| `MUSIC_SCAN_MINUTES` | `15` | Zeit zwischen zwei Suchen nach Änderungen darin |
| `MUSIC_COPIES_GB` | `5` | Platz in GB für die zuletzt genutzten [AAC-Kopien](folders#aac) verlustfreier Songs, einschließlich Uploads und CDs |
| `LIBRARY_FOLDER` | `music` im Medien- oder Datenordner | Hier speichert Homejam [Songs mit lesbaren Namen](quality#names) |
| `MIN_FREE_SPACE_MB` | `512` | Platz, der auf der Platte frei bleibt |

## Downloads und Importe {#downloads}
::also max_parallel_downloads, download_pause_s, import_folder, schnellere downloads, parallel

| Variable | Vorgabe | Bedeutung |
|---|---|---|
| `MAX_PARALLEL_DOWNLOADS` | `2` | Downloads gleichzeitig |
| `MAX_PARALLEL_UPLOADS` | `2` | Eigene Dateien, die gleichzeitig umgewandelt werden |
| `DOWNLOAD_PAUSE_S` | `7` | Sekunden zwischen zwei Downloads im Schnitt. Weniger macht eine [Sperre durch YouTube](downloads#pace) wahrscheinlicher |
| `SEARCH_PAUSE_S` | `3` | Sekunden zwischen zwei Suchen eines Spotify-Imports |
| `IMPORT_FOLDER` | leer | Der [Eingangsordner](folders#inbox) |
| `IMPORT_USER` | leer | Konto, dem gehört, was von dort kommt |
| `IMPORT_PRIVATE` | `true` | `false` teilt es mit allen |
| `IMPORT_SCAN_SECONDS` | `60` | Pause zwischen zwei Blicken in den Eingangsordner, mindestens 5 |

## Suche nach Klang {#search}
::also sound_search, klangsuche ausschalten, arbeitsspeicher

| Variable | Vorgabe | Bedeutung |
|---|---|---|
| `SOUND_SEARCH` | `true` | `false` schaltet die Suche nach einer Beschreibung aus. Sie braucht bis zu 2 GB Arbeitsspeicher, während jemand sie benutzt |

## Quellen, die sich ändern {#sources}
::also spotify_playlist_query_hash, spotify query hash, ytdlp_updates, spotify_artist_query_hash, spotify_search_query_hash

| Variable | Vorgabe | Bedeutung |
|---|---|---|
| `SPOTIFY_PLAYLIST_QUERY_HASH`, `SPOTIFY_ARTIST_QUERY_HASH` | eingebaut | Kennungen, die der Web-Player von Spotify benutzt. Neue reparieren Importe, die mit `spotify_unavailable` scheitern, bis es ein Update gibt |
| `SPOTIFY_SEARCH_QUERY_HASH` | eingebaut | Spotify-Abfrage für Radio, [Entdecken](explore) und ähnliche Künstler. Leer lassen, um Spotify-Vorschläge abzuschalten. Importe funktionieren weiter |
| `YTDLP_UPDATES` | `false` | Nur ohne Docker: aktualisiert yt-dlp von selbst |

## Version, Log und andere {#other}
::also homejam_version, log_level, debug log, compose_file, data_dir

| Variable | Vorgabe | Bedeutung |
|---|---|---|
| `COMPOSE_FILE` | setzt `setup.sh` | Die [Teile](by-hand#parts), die hier laufen |
| `HOMEJAM_VERSION` | `latest` | Tag der Images, um [zurückzugehen](updates#rollback) |
| `LOG_LEVEL` | `INFO` | `DEBUG` zeigt mehr |
| `DATA_DIR`, `MEDIA_DIR` | `/data`, `/media` | Die Ordner, wie der Server sie sieht. Mit Docker in Ruhe lassen |
| `FRONTEND_DIST` | `/app/frontend` | Die gebaute Web-App |
