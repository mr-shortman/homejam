---
title: Install the server
description: Two commands, a few questions, done.
also: installation, setup.sh, docker, how to install homejam
---
## Two commands {#commands}
::also install command, download, curl, script

On the computer that will be the server:

```sh
curl -fsSLO https://raw.githubusercontent.com/mr-shortman/homejam/main/setup.sh
bash setup.sh
```

Choose **Run the server**. The script installs Docker if it is missing, asks its questions and starts Homejam. The files are then in `~/homejam`, unless you name another folder. Everything later happens there with `./setup.sh`.

:::note Is it safe to run a script from the internet?
Read it first if you like: `less setup.sh`. It only changes its own folder, installs what you agree to, and asks before every step that needs more rights.
:::

The script includes [PostgreSQL](database#local) and creates its password for you. If you already have a server with SQLite, follow the [upgrade instructions](database#upgrade).

## The questions {#questions}
::also setup questions, what should i answer, options during setup

Press [k:Enter] to take what is suggested.

| Question | What it means |
|---|---|
| **How do you want to reach Homejam?** | The way from your phone to the server. [All ways compared](plan#address) |
| **Address** | Your domain, like `music.example.com`. With Tailscale the script finds it out itself |
| **Folder for the database and the covers** | Small, wants a fast disk. The suggestion is fine for one disk |
| **Folder for the music** | The same folder, or one on a [large second disk](move#two-disks) |
| **More settings?** | On first setup you can choose an [external database](database#external). You can change [music folders](folders), download limits and search by sound later |
| **Create the admin account here?** | Yes creates it right away. No gives you a link for the browser |
| **Offer the Android app from your server?** | Yes: phones find the app in the settings and update themselves from there |
| **Play on speakers at home from this computer?** | Sets up the [bridge](speakers) right away. Can wait |
| **Search by sound: analyze the songs on this computer?** | Only for a strong PC. [More](analyzer) |

At the end the script shows the address. Open it and log in.

## Did it work? {#check}
::also test, verify, healthy, status

```sh
cd ~/homejam
./setup.sh status
```

`homejam` should be "healthy". Then play a song and jump around in it. If something is wrong, look at [Something does not work](troubleshooting).

## Without questions {#unattended}
::also automatic installation, unattended, script, environment variables, ansible, --yes

Every answer can be an environment variable, and `--yes` takes the suggestion for the rest:

```sh
ACCESS=caddy PUBLIC_URL=music.example.com HOMEJAM_DATA=/srv/homejam ./setup.sh server --yes
```

`ACCESS` is one of these:

| Value | Way |
|---|---|
| `local` | only this computer, to try it out |
| `tailscale` | Tailscale |
| `caddy` | own domain, with the bundled Caddy |
| `traefik` | own domain, with the Traefik that runs already in Docker, or else a bundled one |
| `proxy` | own proxy in Docker, with `PROXY_NETWORK` and `TRUSTED_PROXIES` |
| `host` | own proxy without Docker |

`ADMIN_USER` and `ADMIN_PASSWORD` create the first account. Other programs of the same user can read a password in an environment variable, so change it afterwards. All variables are under [Configuration](configuration).

## Try it first {#try}
::also demo, test, localhost, docker desktop, without domain

Choose **Only try it out, on this computer**. Homejam then runs at `http://localhost:8000`, without a domain and without HTTPS. Phones cannot reach it that way. Later `./setup.sh server` turns it into a real installation, and your music stays.

## Take it off again {#remove}
::also uninstall, delete homejam, remove containers

```sh
./setup.sh remove
```

This stops and removes the containers. The music and the settings stay; the script says in which folders they are. Delete those by hand when you do not need them any more.
