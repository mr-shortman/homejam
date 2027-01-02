<img src="assets/icon.svg" width="64" height="64" alt="">

# Homejam

**[Documentation](https://mr-shortman.github.io/homejam/docs/)** in English, German and Italian, with a search that understands questions.

Self-hosted music streaming for a household or circle of friends, in the style of Spotify. Your server, your library, on every device.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="website/images/en/home-dark.webp">
  <img src="website/images/en/home.webp" alt="The Homejam web app with recently played music, Explore and new releases">
</picture>

- **Fill it from anywhere:** search YouTube Music for songs, albums and whole artists, YouTube and SoundCloud for the rest, import Spotify playlists, upload your files, read
  audio CDs, or play the collection you already have on the server. A tap on a search result plays it at once.
- **Listen everywhere:** browser, desktop (Linux, Windows), Android and iPhone, also offline. Lossless where the source is.
- **Play together:** every device controls every other one, speakers at home (Chromecast, Sonos, DLNA, Snapcast), and parties where guests add
  songs without an account.
- **Discover:** a page with new songs for you every day, similar artists, moods and genres, radios from a song, new releases of
  the artists you like, and a search by sound like "driving alone at night in the rain".
- **Private when you want it:** private songs are visible only to their owner.

> Private use in a closed circle only. Downloading from YouTube violates YouTube's terms of service.

## Quick start

You need a computer that is always on, for example a mini PC or a Raspberry Pi 4 or newer, with Linux. `setup.sh` installs the rest, also
Docker if it is missing.

```sh
curl -fsSLO https://raw.githubusercontent.com/mr-shortman/homejam/main/setup.sh
bash setup.sh
```

It asks a few questions, starts the server and [PostgreSQL](docs/server.md#database) and creates your account. The files are then in `~/homejam`; everything later happens there with
`./setup.sh`. Just looking? Choose "Only try it out": that needs neither a domain nor HTTPS and also works with Docker Desktop on a Mac.

| | |
|---|---|
| Processor | 64 bit, PC or ARM |
| Memory | 2 GB, with the [search by sound](docs/sound-search.md) 4 GB |
| Disk | 2 GB for the image. A song has about 4 MB, a lossless one up to 60 MB |

### How do you want to reach it?

This is the most important question of the script. Phones need HTTPS, and each of these ways brings it.

| Way | Good for | You need |
|---|---|---|
| **Tailscale** | your own devices and a few friends. Nothing is open to the internet | a free [Tailscale](https://tailscale.com) account, and its app on every device |
| **Own domain** | everybody with a link, also party guests | a domain that leads to your server, and the ports 80 and 443 open in the router. The certificate comes by itself |
| **Own proxy** | when Traefik, Caddy or nginx runs already | nothing more for a Traefik in Docker, the script finds and uses it. For others [these settings](docs/server.md#on-the-internet) |

You can change it at any time with `./setup.sh server`.

## Apps

`./setup.sh apps` guides you and shows a QR code for the phone. The first start asks for the address of the server and for your login.

| Device | App |
|---|---|
| Any browser | Open the address of your server. "Install app" in the settings makes it an app |
| Android | Settings → "Android app" on your own server, or [Homejam.apk](https://github.com/mr-shortman/homejam/releases/download/android/Homejam.apk). It updates itself from your server |
| iPhone, iPad | Open the address in Safari, tap Share, then "Add to Home Screen". There is also a [native app](docs/ios-app.md) for people who do not mind a cable |
| Linux | `./setup.sh apps computer`, or the [AppImage](https://github.com/mr-shortman/homejam/releases/latest/download/Homejam-x86_64.AppImage), which updates itself |
| Windows | [Homejam-Setup.exe](https://github.com/mr-shortman/homejam/releases/latest/download/Homejam-Setup.exe). It is not signed, so Windows warns: "More info" → "Run anyway" |

**Other people** need an invite: Settings → Admin → Users and invites → "Create invite", or `./setup.sh invite`. Each link creates one account.

More about the desktop app, for example the pacman repository by hand: [docs/desktop-app.md](docs/desktop-app.md).

## More

Each of these can run on the computer of the server or on another one. There, load `setup.sh` as above.

- **Speakers at home:** `./setup.sh bridge`. Finds Chromecast, Sonos, DLNA and Snapcast, and can use the sound card.
  [More](docs/speakers.md)
- **Search by sound:** `./setup.sh analyzer`, best on a PC with an NVIDIA card. It only has to be on for new songs.
  [More](docs/sound-search.md)
- **Your music collection:** `./setup.sh server` → "More settings". Homejam plays the files where they are, or imports what arrives in a folder.
  [More](docs/server.md#music-folders)
- **Backups in other places, and faster loading:** `./setup.sh node` on a computer at your parents' or with friends. It keeps an encrypted copy, and
  loads songs over its own internet line, so that many people do not wait for each other. It can also keep the songs themselves and send them
  directly to the listeners, when the line of the server is slow. [More](docs/nodes.md)
- **CDs:** with the desktop app for Linux. [More](docs/server.md#audio-cds)

## Every day

Before upgrading from SQLite or the older music layout, make a [full backup](docs/server.md#backups) and read the
[upgrade instructions](docs/server.md#updates). The first start imports the library into PostgreSQL and Homejam reorganizes the music files.

| | |
|---|---|
| `./setup.sh update` | New version. Do this regularly, and first of all when downloads fail |
| `./setup.sh backup` | Everything into one file now, or every night encrypted to another disk or computer |
| `./setup.sh move` | Move the database or the music to another disk, for example to an SSD and an HDD |
| `./setup.sh restore FILE` | Bring a backup back, also on a new computer. `restore node` takes it from a [node](docs/nodes.md) |
| `./setup.sh disk-for-node FOLDER` | Write the songs for a [node](docs/nodes.md#the-first-copy-on-a-disk) to an external disk. `fill-node FOLDER` takes them over there |
| `./setup.sh status` | What runs, address, free space |
| `./setup.sh logs` | What the server says, `logs bridge` for one part |
| `./setup.sh server` | Change the address, folders and limits |

The server saves the last seven daily database snapshots in the data folder. They exclude audio. Set up an off-site
[backup](docs/server.md#backups), for example on a [node](docs/nodes.md).

## Something does not work

| Problem | Solution |
|---|---|
| The server does not start | `./setup.sh logs homejam`. A line with "Homejam cannot start" says what to do |
| "Expected the public HTTPS address" | You opened another address than the one from the setup, or your own proxy does not send `X-Forwarded-Proto: https`. Change the address with `./setup.sh server` |
| No certificate with an own domain | The domain has to lead to your public address (`getent hosts music.example.com`), and the ports 80 and 443 have to reach the server from outside. Then `docker compose logs caddy` |
| Tailscale address does not open | Switch on MagicDNS and HTTPS certificates in the [settings of the tailnet](https://login.tailscale.com/admin/dns), and Tailscale on the device |
| Lost the link for the first account | `./setup.sh link` |
| Downloads fail | `./setup.sh update`. If YouTube asks whether you are a robot, or for songs with an age limit, upload a `cookies.txt` of a YouTube account that you can do without: Settings → Admin → Downloads |
| Downloads are slow | On purpose: a pause between them keeps YouTube from blocking the server |
| No speaker is found | Usually the firewall of the computer with the bridge. [More](docs/speakers.md#details) |

## Everything else

- [docs/server.md](docs/server.md): installation by hand, proxies, all settings, backups, moving, audio quality
- [docs/development.md](docs/development.md): run it from the source, checks, images, releases
- [docs/architecture.md](docs/architecture.md): how it works and why · [docs/design.md](docs/design.md): look

## License

[MIT](LICENSE). Not part of it, with licenses of their own: the code of MOSS-Music in the analyzer
([Apache 2.0](analyzer/src/homejam_analyzer/moss_music/LICENSE)), the font Instrument Sans
([OFL 1.1](android/app/src/main/assets/InstrumentSans-OFL.txt)), and the packages, programs and models that Homejam downloads or its images
and apps contain. The model MuQ-MuLan of the [search by sound](docs/sound-search.md) is for non-commercial use only.

> Legal note: downloading YouTube content violates YouTube's terms of service and can be relevant under copyright law.
> Run Homejam exclusively for private use in a closed circle, and give accounts only to people you know.
