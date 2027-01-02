# The server in detail

[README.md](../README.md) shows the quick way with `setup.sh`. Here is what it does, how to do it by hand, and everything that can be set.

## setup.sh

`./setup.sh` opens a menu, `./setup.sh help` lists the commands. What it decides is in `.env` next to the Compose files, and running a
command again changes it. Own lines in there stay. The most important one is `COMPOSE_FILE`: it names the parts that run on this computer,
so every plain `docker compose` command works, also without the script.

Every question can be answered beforehand with an environment variable of the same name as in the tables below, and `--yes` takes the
default for the rest. So a server sets itself up:

```sh
ACCESS=caddy PUBLIC_URL=music.example.com HOMEJAM_DATA=/srv/homejam ./setup.sh server --yes
```

`ACCESS` is `local`, `tailscale`, `caddy`, `traefik` (the one that runs already in Docker, or else the bundled one), `proxy` (own proxy in
Docker, with `PROXY_NETWORK` and `TRUSTED_PROXIES`) or `host` (own proxy without Docker). `ADMIN_USER` and `ADMIN_PASSWORD` create the first account. A password in an environment variable can be read
by other programs of the same user, so change it afterwards.

For changes to the Compose files of your own, write them into a file like `compose.mine.yaml` and append it to `COMPOSE_FILE`: an update
replaces the others.

## By hand

Needs Docker Compose 2.24 or newer ([`!reset`](https://docs.docker.com/reference/compose-file/merge/)).

1. Clone the repository, create a private folder for the data and copy the example of the settings:

   ```sh
   git clone https://github.com/mr-shortman/homejam && cd homejam
   sudo install -d -o 1000 -g 1000 -m 700 data
   cp .env.example .env && chmod 600 .env
   openssl rand -hex 32   # paste into SESSION_SECRET
   openssl rand -hex 32   # paste into POSTGRES_PASSWORD
   ```

   The image runs as UID/GID 1000. With user namespace mapping, use the corresponding ids of the host for `data/`.

2. In `.env` set `PUBLIC_URL` to the exact address that users open, such as `https://music.example.com`, and `COMPOSE_FILE` as described
   [below](#on-the-internet). Give the app its own hostname.
3. Start it and open the link in the log, `setup_link`. It contains the code for the first account, which is the admin, so that nobody else
   can be faster:

   ```sh
   docker compose up -d
   docker compose logs homejam | grep "Setup code"
   ```

Everybody else needs an invite link of an admin.

## Database

By default PostgreSQL 18 runs next to Homejam. It stores its files in `postgres/18` in the data folder and publishes no port.
`setup.sh` makes a separate password and keeps it in `.env`. PostgreSQL reads it when it creates the database. Changing
`POSTGRES_PASSWORD` afterwards would lock the server out. To open a SQL prompt:

```sh
docker compose exec postgres psql -U homejam -d homejam
```

**An external database** needs PostgreSQL 14 or newer. Give Homejam its own empty database, a user that owns it and room for up
to 300 connections. Connect directly or use a pooler in session mode. On a new installation choose "More settings" in
`./setup.sh server` or give it `DATABASE_URL` in the environment. By hand, leave `:compose.postgres.yaml` out of the examples
below and put this in `.env` with your own login:

```dotenv
DATABASE_URL=postgresql://homejam:password@db.example.com:5432/homejam?sslmode=require
```

Use `host.docker.internal` for a database on the Docker host. Encode special characters in the password, for example `@` as `%40`.
`?sslmode=require` requires TLS. Keep `.env` private.

**To change databases later**, stop Homejam and make a final snapshot while PostgreSQL still runs:

```sh
docker compose stop homejam
docker compose run --rm --no-deps --entrypoint python homejam -m homejam.backup
docker compose down
cp data/backups/latest.db data/homejam.db
```

Use your data folder in place of `data` and copy as user 1000. Keep the old database and a copy of `.env`. Set up the new,
empty database in `.env` as above and run `./setup.sh start`. For a new local database, move any old `data/postgres` aside
first, remove `DATABASE_URL` and add `:compose.postgres.yaml`. The setup script refuses to switch an existing server just
by changing a preset.

**A new major version of PostgreSQL** needs the same steps. Change both the image and the version in `PGDATA` in
`compose.postgres.yaml` so it starts with an empty folder. Keep the old files until you have checked the library.

## With Tailscale

Only devices in your tailnet reach the server. MagicDNS and HTTPS certificates have to be on in the
[settings of the tailnet](https://login.tailscale.com/admin/dns). Set `COMPOSE_FILE=compose.yaml:compose.postgres.yaml` and
`PUBLIC_URL=https://<host>.<tailnet>.ts.net`.

```sh
docker compose up -d
sudo tailscale serve --bg 8000
```

## On the internet

Point the DNS record of the domain (`A`, and `AAAA` if you have IPv6) to the proxy. Expose only TCP 80 and 443 and, for HTTP/3,
UDP 443. Keep port 8000 private. Only one proxy can bind port 443. If switching from Tailscale Serve, turn it off first
(`sudo tailscale serve --https=443 off`). Choose **one** of the following setups.

### Bundled Caddy

Set `COMPOSE_FILE=compose.yaml:compose.postgres.yaml:compose.caddy.yaml`. [Caddy](https://caddyserver.com) obtains and renews the certificate.

### Bundled Traefik

Set `COMPOSE_FILE=compose.yaml:compose.postgres.yaml:compose.traefik.yaml`. Traefik handles certificates and redirects to HTTPS. The app has no
published ports. The two containers use `172.30.250.0/29`, with Traefik at `.2` and the app at `.3`. If this overlaps an
existing network, set `TRAEFIK_NETWORK_PREFIX` to the first three octets of an unused private subnet.

### Existing Traefik in Docker

`./setup.sh server` finds a Traefik that runs in Docker on the ports 80 and 443 or in the network of the host. Choose "With an own domain
and the Traefik that runs here already". It reads the network, the entry point and the certificate resolver from the settings of Traefik,
shows them and connects Homejam with labels (`compose.traefik-labels.yaml`). If Traefik does not read labels (`providers.docker`), the
script shows the route to add to its dynamic configuration. Without a fixed IP of Traefik, all containers in the shared network may name
the address of a visitor: prefer a fixed one when you do not trust them.

By hand, use a dedicated Docker network shared with Traefik. Give Traefik a fixed IP on it. Put the **actual network name and
Traefik IP** in `.env`. For example, on a network named `music-proxy` with the proxy at `172.30.251.2`, use

```dotenv
COMPOSE_FILE=compose.yaml:compose.postgres.yaml:compose.proxy.yaml
PROXY_NETWORK=music-proxy
TRUSTED_PROXIES=172.30.251.2
```

For a Traefik that reads labels, append `:compose.traefik-labels.yaml` and set `TRAEFIK_HOST`, `TRAEFIK_ENTRYPOINT` and
`TRAEFIK_CERTRESOLVER`, see the comment in that file. Otherwise route the HTTPS host to `http://homejam:8000` in the existing proxy.
Configure TLS, redirects and limits in your proxy. [docker/traefik.yaml](../docker/traefik.yaml) shows the file-provider route,
per-address limits and TLS options. Adapt the hostname, entry point and certificate resolver to your installation.

### A proxy on the host

For a proxy running directly on the host use `COMPOSE_FILE=compose.yaml:compose.postgres.yaml`, forward to `127.0.0.1:8000` and set `TRUSTED_PROXIES` to
the proxy address as seen by the app, usually the Docker bridge gateway.

### Settings of an own proxy

For your own proxy, check the following settings.

- Preserve the public `Host`, set `X-Forwarded-Proto: https` and replace incoming `X-Forwarded-For` with the visitor's address.
  Leave Traefik's `forwardedHeaders.insecure` off. If there is a trusted load balancer in front, configure its exact IPs.
- Pass through range requests and stream `/api/events`, `/api/bridge/events` and `/api/node/events` without buffering. Allow up to 1 GiB per
  audio file and 2 GiB for analyzer models. Traefik's [read timeout](https://doc.traefik.io/traefik/reference/install-configuration/entrypoints/)
  covers the entire request. The bundled configuration allows one hour for HTTPS uploads. For [nodes](nodes.md) behind your own
  Traefik, use `--entryPoints.websecure.transport.respondingTimeouts.readTimeout=1h` on the server's HTTPS entry point.
- Keep shared caching off and exclude credentials, query strings, invitation URLs and party links from access logs.
  Keep the Docker socket and the Traefik dashboard off the public network.

### Check it

`docker compose ps` has to show the server as healthy, and with Traefik no port of the app on the host. Open the public address, play a song,
seek in it and check live updates in another tab. The health check only tests the app itself. The protections built into the app are in
[architecture.md](architecture.md#on-the-internet).

- Give accounts only to people you trust. Every user can edit shared songs and consume storage. Monitor free space and
  set a filesystem quota if needed. The free-space checks leave headroom for PostgreSQL but cannot reserve space atomically.
- A public party opens a page without a login (`/party/…`) for everybody who has its link, until the host closes it: guests can search the
  shared library and add songs, but not listen. Unless the host switches it off, they also search YouTube Music, YouTube and SoundCloud, and
  your server downloads what they choose: at most 5 waiting songs of 15 minutes per guest.
- Use a password that you use nowhere else, above all for the admin.
- Restrict access to logs, `.env`, the certificate volume and `data/`, including cookies and database backups. Keep an
  encrypted off-host copy and test restoring it. The daily database snapshot excludes audio.
- Update regularly (below), including the operating system and Docker.

## Updates

Before the first update from SQLite (every version up to 2026-12-29), make a [full backup](#backups). Keep a separate copy of any external
`LIBRARY_FOLDER` that your old backup script left out. The update changes both the database and [how audio files are stored](#files-with-readable-names).

`./setup.sh update` loads the new Compose files and images and restarts what has changed. For the first manual upgrade from SQLite,
run `git pull` and configure PostgreSQL as described below before starting the new image. For later manual updates, run

```sh
git pull && docker compose pull && docker compose up -d
```

**The first update from SQLite** with `setup.sh` adds `compose.postgres.yaml` and a password automatically. By hand, add both as shown
[above](#by-hand) before starting. The server takes over `data/homejam.db` into an empty PostgreSQL database. This can take
several minutes on a Raspberry Pi. On success it renames the original to `data/before-DATE.db`. On failure the original
stays in place. If both databases contain a library, the server stops. Check which one to keep before moving either aside.

The server also stops when the database is empty although the data folder belongs to a library: then `DATABASE_URL` or the folder of
PostgreSQL is wrong. To begin a new library on purpose, delete `.homejam-library` in the data folder.

To return to SQLite, run `docker compose down` and keep the current data and settings safe. Restore the earlier Compose files,
settings and `HOMEJAM_VERSION`. Use the original `before-DATE.db` as `homejam.db` if it was converted. If the upgrade also
reorganized the music, restore the matching audio files from the pre-upgrade backup. Otherwise the older version cannot find
them. Run `docker compose up -d`. Changes since the conversion will be missing.

The images are renewed when there is a new version of Homejam, and also when yt-dlp has one, because YouTube changes often. If downloads
suddenly fail, an update is the first thing to try. To go back, set `HOMEJAM_VERSION` to an older tag from
[the list](https://github.com/mr-shortman/homejam/pkgs/container/homejam) and restore the database from before: an older version cannot
read a newer one.

After upgrading from the old HTTPS cookies, sign in again in browsers, the desktop app and Android. Party guests need to
rejoin. Browser and native logins expire after at most 90 days. Keep the existing session secret to preserve API tokens.

From a version that was still called betterspotify: the service in the Compose file has a new name, so rename it in your own Compose files
as well and add `--remove-orphans` to the first `docker compose up`, otherwise the old container keeps the port. The server renames its
database and backups by itself at the first start; going back to the old version means renaming `data/homejam.db` back.
The Android and iOS apps have new ids: install them anew, log in and delete the old ones.

## Database and music on two disks

The database is small and wants a fast disk, the music is large. `./setup.sh server` asks for a folder for each:

| Folder | Contents |
|---|---|
| `HOMEJAM_DATA`, for example on an SSD | local PostgreSQL, covers, database backups, models, `cookies.txt`, `backup.key` |
| `HOMEJAM_MEDIA`, for example on an HDD | `music/` the songs as `Artist/Album/01 - Title.flac`, `audio/` what has no readable name and copies for playback, `uploads/`, unfinished files |

**With a library that is there already** run `./setup.sh move`, or without questions:

```sh
HOMEJAM_DATA=/srv/homejam HOMEJAM_MEDIA=/mnt/hdd/homejam ./setup.sh move --yes
```

- To move only the database, name the present folder for the music: nothing in it is copied.
- The music is copied while the server runs. Homejam and local PostgreSQL stop for the last changes and the database files.
  An external database stays in place. After an error the server goes on with the old folders, and the same command continues where it stopped.
- The old copies stay until you delete them. Both folders the same brings everything together again.
- Choose a folder on the disk instead of the whole disk. Neither folder may lie in the other one.
- When the disk with the music is not mounted, the server does not start instead of taking all songs for lost.

The library of [another server](#merging-two-servers) finds its place in both folders by itself, whatever it looks like there.

By hand: stop the server, move `audio`, `music` and `uploads`, append `:compose.media.yaml` to `COMPOSE_FILE` and set `HOMEJAM_MEDIA`.

## Backups

**One archive.** Run `./setup.sh backup now` to write the settings, a fresh database snapshot and locally stored music into a `.tar`
while playback continues. To restore on another computer, put `setup.sh` there and run `./setup.sh restore FILE`. Existing data moves to
a folder ending in `.before-DATE`. A fresh installation uses local PostgreSQL even if the old server used an external database.
An existing installation keeps its database settings. To replace an external library, run the command interactively without `--yes`
and confirm the replacement. The previous library goes to `data/before-DATE-external.db`.

All three methods include a portable SQLite snapshot of the library, even with an external PostgreSQL server. The live
`postgres/` folder is excluded, and so are the `before-YYYY-MM-DD-HHMMSS` folders that a restore sets aside in a separate
`LIBRARY_FOLDER`. Backups made before the switch to PostgreSQL can still be restored.

**Encrypted backups managed in the app.** Set up a [node](nodes.md) on another computer, store the backup key separately and
confirm it in **Settings → Admin → Nodes and backups**. See [recovery from a node](nodes.md#bringing-it-back) for both restore methods.

All three methods include the music stored in `HOMEJAM_DATA`, `HOMEJAM_MEDIA` and an external `LIBRARY_FOLDER`. The archive and
the systemd timer also cover `.env`. Back up read-only [music folders](#music-folders) separately or select them for node backups.
Node backups include the session secret. Keep your own copy of `.env`. If songs are stored only on nodes, keep those nodes available.

**Every night with a timer of your own, encrypted:**

The server writes a snapshot of its database to `data/backups/` every day and keeps the 7 newest. They do not help when the disk
breaks, and they leave out the music. `scripts/backup.sh` copies everything to another computer with [restic](https://restic.net),
encrypted and with older versions: it writes a fresh snapshot (`docker compose exec homejam python -m homejam.backup`, the file is
`data/backups/latest.db`), then it backs up the data folder, `.env` and the Compose files. The music plays on meanwhile.

`./setup.sh backup nightly` does the following three steps.

1. Install restic, and write a long random password to a file only root can read. **Keep a copy of it somewhere else:** without the
   password nobody can read the backup.
2. Create `/etc/homejam-backup.env` (`chmod 600`). For a [rest-server](https://github.com/restic/rest-server) in the home network:

   ```dotenv
   RESTIC_REPOSITORY=rest:http://backup-host:8020/homejam/
   RESTIC_REST_USERNAME=homejam
   RESTIC_REST_PASSWORD=...
   RESTIC_PASSWORD_FILE=/etc/homejam-backup.pass
   HOMEJAM_DATA=/opt/homejam/data
   # HOMEJAM_MEDIA=/mnt/hdd/homejam      with the music on another disk
   ```

   With `--append-only` on the rest-server somebody who takes over this server cannot delete the backups. Old versions are then
   deleted on the other computer, with `restic forget --prune`.
3. Create the repository once and let the timer run every night. The units assume the folder `/opt/homejam`; adapt the paths.

   ```sh
   sudo sh -c 'set -a; . /etc/homejam-backup.env; restic init'
   sudo cp docker/systemd/homejam-backup.* /etc/systemd/system/
   sudo systemctl daemon-reload
   sudo systemctl start homejam-backup.service          # the first backup, now
   sudo systemctl enable --now homejam-backup.timer
   ```

**Restore by hand.** Run `docker compose down` and move the old folders aside. Use `restic restore latest --target /restore`
to recover the folders with their full paths. Put the data, music and `.env` in place. Check the database settings first,
especially for a trial restore. Use an empty database of its own. Never point a trial at the production database or its speakers.
Copy `data/backups/latest.db` to `data/homejam.db` in the restored folder, with no old `homejam.db-wal` or `homejam.db-shm`
beside it. Give the data and music to 1000:1000 and run `./setup.sh start`.

## Merging two servers

Takes over the library of another Homejam into one that is in use already: accounts, songs, playlists, liked songs and history. Both
need a version that knows this, and the receiving one may not be older. The sending server has to reach the `PUBLIC_URL` of the
receiving one, not the other way round, so a server at home behind a router or Tailscale can send to a public one.

1. On the receiving server open **Settings → Admin → Music → Library of another server → Take over a library** and copy the code. It is valid
   for 24 hours. Whoever has it can send a library, but the merge begins only when an admin of the receiving server confirms it.
2. On the sending server paste the code in the same place.
3. The receiving server compares both libraries and shows what will happen: which account becomes which, how many songs are new, and
   what to do with songs that are here with another source and with playlists of the same name. Check it, then start.

Only files that are missing are copied. Both servers can be used meanwhile, a restart or a lost connection only delays it, and the library
changes at the very end, all at once. Before that the database is saved as `data/backups/before-transfer.db`. The sending server is not
changed. Repeat it later to bring over what was added there since: nothing appears twice.

When it stops, both sides show the reason, and the log has the details. The sending server tries again by itself when a disk is full or a
connection breaks, and continues in the middle of large files. After other errors, such as different versions, fix the reason and press
**Try again** on the sending server; the code stays valid. Songs that only lie on [nodes](nodes.md) are fetched from there, and the transfer waits while such a
node is away; remove the node on the sending server to go on without its songs. A proxy in front of the receiving server has to allow requests of 5 MB. Songs whose
file cannot be read stay behind and are named in the log of the sending server.

The merge leaves out logins, API tokens, speakers, bridges, analyzers, nodes, `cookies.txt`, the list of imports, queues and radios. New accounts keep
their password and are never admins.

## Moving to another server

The short way for a small library is `backup now` and `restore`. With much music:

1. Prepare the new server up to `docker compose pull`, with the same version, and copy `.env`: `SESSION_SECRET` keeps the tokens of
   bridges, analyzers and nodes valid. Adjust the address, proxy, paths and database settings. Use a fresh database on the new server.
2. Copy the data with `rsync -a --exclude=/postgres` while the old server runs. Copy `HOMEJAM_MEDIA` separately if there is one.
3. Stop the old server with `docker compose stop homejam`. Make a final snapshot with
   `docker compose run --rm --no-deps --entrypoint python homejam -m homejam.backup`. Repeat the copies with `--delete`,
   still excluding `/postgres` from the data. On the new server copy `data/backups/latest.db` to `data/homejam.db`
   as user 1000 and run `./setup.sh start`.
4. Update `SERVER_URL` on bridges, analyzers and nodes if the address changes. In the apps it is changed under Settings → Account. A new
   address means that everybody logs in again.
5. Keep the old data until the new server has a backup that you have restored once.

## Configuration

Environment variables of the server, in `.env`:

| Variable | Default | Meaning |
|---|---|---|
| `PUBLIC_URL` | required in Compose | Public HTTPS origin without a path. Only `http://localhost` works without HTTPS, to try it out |
| `TRUSTED_PROXIES` | loopback in Python, private networks in base Compose | IPs or CIDRs allowed to supply the client IP and scheme. Prefer a single IP. Bundled Traefik sets it automatically |
| `TRAEFIK_NETWORK_PREFIX` | `172.30.250` | Bundled Traefik only, first three octets of the Docker subnet |
| `PROXY_NETWORK` | unset | Name of the existing Docker network for `compose.proxy.yaml` |
| `TRAEFIK_HOST` | unset | For `compose.traefik-labels.yaml`: the host of `PUBLIC_URL`. `setup.sh` sets it |
| `TRAEFIK_ENTRYPOINT` | `websecure` | For `compose.traefik-labels.yaml`: name of the HTTPS entry point of the existing Traefik |
| `TRAEFIK_CERTRESOLVER` | unset | For `compose.traefik-labels.yaml`: its certificate resolver, empty if it has the certificate already |
| `SESSION_SECRET` | dev value | Key for the hashes of logins and tokens. With an https `PUBLIC_URL` the app refuses to start with less than 32 characters. A new value logs everybody out and makes all tokens invalid |
| `POSTGRES_PASSWORD` | generated by setup | Password for local PostgreSQL. By hand use a separate `openssl rand -hex 32` before the first start |
| `DATABASE_URL` | set by `compose.postgres.yaml` | Required without that file. Connection to an [external database](#database) |
| `HOMEJAM_DATA` | `./data` | Compose: folder on the host for database, audio, covers and backups. A relative path begins with `./` |
| `HOMEJAM_MEDIA` | the data folder | Host folder for `compose.media.yaml`: audio, originals and uploads, see [two disks](#database-and-music-on-two-disks) |
| `HOMEJAM_PORT` | `8000` | Compose: port on `127.0.0.1` for Tailscale or a proxy on the host |
| `HOMEJAM_VERSION` | `latest` | Compose: tag of the images. `local` with images built here |
| `DATA_DIR` | `./data` (image: `/data`) | The same folder as the server sees it. Leave it alone with Docker |
| `MEDIA_DIR` | unset (`/media` with `compose.media.yaml`) | The folder of the music as the server sees it |
| `MAX_PARALLEL_DOWNLOADS` | `2` | Downloads at the same time |
| `MAX_PARALLEL_UPLOADS` | `2` | Own music files converted at the same time, besides the downloads |
| `MUSIC_FOLDER`, `MUSIC_FOLDER_2` to `_5` | unset | Host folders for `compose.folders.yaml`, see [Music folders](#music-folders) |
| `MUSIC_FOLDERS` | unset | The same without Docker: absolute paths with `;` between them |
| `MUSIC_SCAN_MINUTES` | `15` | Time between two searches for changes in the music folders |
| `MUSIC_COPIES_GB` | `5` | AAC copies of lossless songs that stay for the next time. About 130 songs per GB |
| `LIBRARY_FOLDER` | `music` next to `audio` | Songs with readable names. With Compose, the host path for `compose.library.yaml` |
| `IMPORT_USER` | unset | Name of the account that owns the automatic imports. Required with `IMPORT_FOLDER` |
| `IMPORT_FOLDER` | unset | Absolute music directory outside the data directory. With Compose, the host path for `compose.music.yaml` |
| `IMPORT_PRIVATE` | `true` | Add automatic imports privately. Set to `false` for shared imports |
| `IMPORT_SCAN_SECONDS` | `60` | Delay after a scan until the next one, minimum 5 seconds |
| `MIN_FREE_SPACE_MB` | `512` | Free space in MiB to leave when accepting audio, models and downloads |
| `YTDLP_UPDATES` | `false` | Only for a writable installation outside Docker with uv and a supervisor. Enables daily and admin-triggered in-place upgrades |
| `DOWNLOAD_PAUSE_S` | `7` | Minimum seconds between two download starts on average (after a rest three start at once), `0` = no pause. Guards against YouTube's limit. While the server has to use the slower way to YouTube, the pause is half as long again. Every [node](nodes.md) in another place has a pace of its own, so more nodes load more songs |
| `SEARCH_PAUSE_S` | `3` | Minimum seconds between two searches of a Spotify import, `0` = no pause |
| `SOUND_SEARCH` | `true` | `false` switches off the search by a description of the sound. It needs up to 2 GB of memory while somebody uses it, too much for a Raspberry Pi with 2 GB. "Sounds similar" works without it |
| `SPOTIFY_PLAYLIST_QUERY_HASH`, `SPOTIFY_ARTIST_QUERY_HASH` | in `config.py` | Query hashes of Spotify's web player. Update them when Spotify imports fail with `spotify_unavailable` |
| `SPOTIFY_SEARCH_QUERY_HASH` | in `config.py` | The same for the songs and artists Spotify suggests next to YouTube Music. Update it when the log says "No suggestions from Spotify" for days. Empty: Spotify is only asked for imports |
| `FRONTEND_DIST` | unset (image: `/app/frontend`) | Built web app to serve |
| `LOG_LEVEL` | `INFO` | |

See the separate settings for the [bridge](speakers.md), [analyzer](sound-search.md) and [node](nodes.md#setting-one-up).

## Original audio and quality upgrades

Open **Downloads → Audio quality** in the web or desktop app. The list shows the source format measured at import,
with the songs you have listened to longest first. Expand a song for more detail and the AAC stream format. An unknown
original means Homejam has no measurements for it. A lossless format describes the file and cannot establish how it was
mastered. Re-encoding a low-quality source cannot recover missing detail.

1. Add your files under **Downloads → Own music** or configure an automatic input below. Existing files are left in place.
2. Compare possible replacements under **Audio quality**. Homejam uses MusicBrainz recording IDs when available and
   otherwise compares artist, title and duration. Check the edition before confirming. You can also restore a missing
   original by supplying the exact file of an older uncut upload, even if the song was renamed.
3. Replacing the audio keeps the track id, likes, playlists and history. It removes the previous audio and any cut once
   the new audio is ready. A private import offers to keep a separate copy of a shared song. Skipping a proposal discards
   only the staged copy.

**Find recording** sends the ISRC to [MusicBrainz](https://musicbrainz.org/doc/MusicBrainz_API), or the title and artist when
there is no ISRC or MusicBrainz does not know it.
Check the results and link the appropriate recording. You can remove a link later. The server reads embedded recording IDs
without a network request. Audio stays on the server during identification.

Homejam streams FLAC and compatible AAC in M4A or MP4 directly from the original, omitting tags and artwork. Other lossless formats
such as WAV and ALAC get a FLAC copy. MP3, Opus and similar formats get an AAC copy. Homejam normally makes AAC copies of lossless
songs on demand and keeps the most recently used ones (`MUSIC_COPIES_GB`). It checks that both files have the same audio before
deleting redundant copies from older versions.

Web, desktop, Android and iOS prefer FLAC for regular online playback when supported. Downloaded copies take priority.
Offline downloads, party playback and speakers continue to use the compatibility stream. The daily snapshots of the database do not
contain the audio, see [Backups](#backups).

## Audio CDs

The **desktop app for Linux** reads a CD in the drive of its computer: insert it and open **Downloads → Add → Import a CD**. The
server sends the ID of the disc to MusicBrainz and loads the cover from the Cover Art Archive. MusicBrainz knows many albums without
the ID of their disc: search for those by name, artist or barcode. Check the details, choose the
songs and start. Every finished song is uploaded as FLAC and can be heard while the next one is read. Songs that the library has are
replaced unless they are lossless already; that is decided per song before the start. A song with a read error is left out and can be
tried again.

The pacman package installs `cd-paranoia` and `flac`, the AppImage contains them. When the app says that the user may not read the
drive, add them to the group of `/dev/sr0`, usually `optical` or `cdrom`. CDs that begin with data are not supported.

## Music folders

Homejam can play a collection where it lies, without copying it. The folders are mounted read-only, so nothing in them can change.

`./setup.sh server` asks for up to five folders under "More settings". By hand, append `:compose.folders.yaml` to `COMPOSE_FILE` in `.env` and name them:

```dotenv
MUSIC_FOLDER=/data/music
MUSIC_FOLDER_2=/mnt/nas/flac
```

Run `docker compose up -d`, then open **Settings → Admin → Music** and choose who sees the songs: everybody, or only one account. The songs
appear as they are read. Homejam looks for changes every 15 minutes and when you press the button.

- The files have to be readable for the user 1000 of the container (`chmod -R o+rX`).
- Tags count first. What they do not say comes from the place of the file, `Artist/Album/01 - Title.flac`, also with `CD 1` in between or a year
  as in `Album (1999)`. `cover.jpg`, `folder.jpg` and the like are used when a file has no picture of its own.
- `data/` gets the cover of every song. MP3, Opus and the like also get an AAC copy, lossless formats other than FLAC a FLAC copy.
- FLAC and compatible AAC files play directly. Offline downloads, parties, speakers and devices without FLAC need AAC. Homejam converts a lossless song when
  somebody needs it for the first time, which takes about 2 seconds on a PC and 10 on a Raspberry Pi 4. The copies that were used last stay, about
  5 GB (`MUSIC_COPIES_GB`).
- **Settings → Admin → Music → Convert all songs in advance** prepares AAC for all lossless songs, including uploads and CDs.
  Allow about 2 MB per minute of lossless music. Turning it off deletes copies above the limit.
- Move, rename or retag files as you like. A song whose file is gone only plays while there is an AAC copy; the admin area shows how many there are.
- A song that the library already has from elsewhere waits under **Downloads → Audio quality**.
- "Stop using" removes the songs from the library, and from playlists and likes. The files stay.

Without Docker set `MUSIC_FOLDERS=/data/music;/mnt/nas/flac`.

## Files with readable names

Downloads, uploads and CDs lie in `data/music`, or in `HOMEJAM_MEDIA/music`, as `Artist/Album/01 - Title.flac`. Downloads carry title, artist, album and cover as
tags (Opus files without the cover), so other programs can use them as well. Files that you uploaded are not changed. Homejam moves a
file when you change its song. Do not change or delete files there yourself, most songs have no other one; use a music folder for your own collection.

Private songs, the whole recording of cut songs and copies for playback stay in `data/audio` under their ids, and so do files that you uploaded
before 2026-12-24: of those only a copy was kept.

After an update from a version before 2026-12-29 the server goes through all downloads once and gives them their names, which takes about an hour for
thousands of songs on a Raspberry Pi. The music plays on. **Make a backup before that update:** an older version does not find the songs afterwards.

For another place, append `:compose.library.yaml` to `COMPOSE_FILE` and set `LIBRARY_FOLDER=/srv/homejam-music`. It has to belong to the
user 1000 and must not be one of the music folders. The backups contain it as well.

## Automatic folder imports

This is an inbox: Homejam copies what it finds. To play a collection in place see [Music folders](#music-folders).

Automatic imports are off by default. `./setup.sh server` asks for them under "More settings". By hand, `IMPORT_USER` is the name of the
account that owns the songs. New songs are private by default. A possible replacement goes to
**Downloads → Audio quality** for review. The owner's quality page also shows the last scan.

Set `IMPORT_FOLDER` to a dedicated, readable directory on the server, outside `DATA_DIR`. Homejam checks
subdirectories, ignores hidden entries and symlinks, and copies stable files up to 1 GiB. Finish large transfers under a
temporary extension, then rename them into place. Removing a file from this folder leaves the library intact. Unchanged
files stay skipped across restarts, including after a deletion or a skipped proposal. Touch a file to scan it again.
Files without readable audio are named in the server log and skipped until they change.

For **Docker Compose**, append `:compose.music.yaml` to the current `COMPOSE_FILE` in `.env`. It mounts `IMPORT_FOLDER` read-only.
An example with the bundled Traefik proxy follows. Replace the owner, folder and proxy with your installation's values.

```dotenv
COMPOSE_FILE=compose.yaml:compose.postgres.yaml:compose.traefik.yaml:compose.music.yaml
IMPORT_USER=anna
IMPORT_FOLDER=/srv/music
IMPORT_PRIVATE=true
```

Run `docker compose up -d` after changes. For a native installation, restart the server.
