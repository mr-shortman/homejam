# Nodes: backups in other places, and more lines to load music

A node is a small program on another computer: at your parents', with friends, or in the cellar. Every night it gets an encrypted
copy of everything, and it [loads music](#loading-music) for the server. The admin area shows whether it is well.

- **It cannot read the copy.** The server encrypts with [restic](https://restic.net) before anything leaves it.
- **It needs no open port and no VPN.** The node calls the server, never the other way round.
- **Every node has a complete copy.** Any single one is enough to bring everything back.
- **Nobody can destroy the copies through the server.** The node keeps what the server deletes for 30 days, and never replaces a good file. These
  are 30 days in which the node runs, so a wrong clock or a long time without power never deletes anything early.

## Setting one up

On the computer of the node, which needs Docker and should always be on:

```sh
curl -fsSLO https://raw.githubusercontent.com/mr-shortman/homejam/main/setup.sh
bash setup.sh node
```

The script asks for the address of the server, the login of an admin, [the place](#loading-music) and the folder for the backups. For somebody
who should not get your login: in the app open Settings → Admin → "Nodes and backups", choose "Add node" and send them the finished file.

**Then store the key** that the admin area shows, in a password manager or on paper. The backups begin after that. When the server is lost,
nothing else opens them, and nobody can make a new one.

**With a Traefik of your own** raise its [read timeout](https://doc.traefik.io/traefik/reference/install-configuration/entrypoints/) to an hour,
`--entryPoints.websecure.transport.respondingTimeouts.readTimeout=1h`. Its default of 60 seconds counts for the whole answer of a node, so it cuts off
songs over a slow line and the weekly check of a backup. The Caddy and the Traefik that come with Homejam need nothing.

The first backup sends the whole library: 30 GB need about two hours at 40 Mbit/s. After that only what is new.

| Variable of the node | Default | |
|---|---|---|
| `SERVER_URL`, `NODE_TOKEN` | | from the admin area |
| `NODE_FOLDER` | | folder on the host, has to belong to the user 1000. In a compose file of your own it is `BACKUP_FOLDER`, the folder in the container |
| `BACKUP_MAX_GB` | what is free | never more than this |
| `KEEP_DELETED_DAYS` | 30 | how many days deleted files stay |
| `LOAD_MUSIC` | `true` from `setup.sh` and the admin area, otherwise off | whether the server may load music over the line of this computer |

## Loading music

YouTube allows only so much per internet line, about 300 songs per hour. With one server that is what a whole family shares, and after a block
everybody waits. Every node in another place adds a line of its own:

- **Songs** go to whoever has them soonest, the server or a node. The node also measures their loudness, which keeps a Raspberry Pi busy
  the longest. An import with two nodes is about three times as fast.
- **Searches and lists** on YouTube Music, YouTube, SoundCloud and Spotify are asked by the server, and shared when there is a lot to do.
- **When YouTube blocks one line, the others go on.** A node that is gone or cannot load something costs some seconds: the server does it.
  While YouTube blocks the server, such a song waits until the block is over.

**Say where the node stands** (`setup.sh` asks for it, later: Settings → Admin → "Change node" → "Place"). Without a place it counts
as standing next to the server. Then both keep one common pace, because YouTube sees one line.

**What the owner of the node should know:** YouTube, SoundCloud and Spotify see the address of their line. The node sees which songs are loaded
and what is searched for, but not by whom. It can only be sent to these services, never into the home network. No login or cookie of the server
gets there. To switch it off, set `LOAD_MUSIC=false` in `.env` and start the node again, or let an admin untick "Loads music for the server".

**When YouTube blocks a node at once** ("not a bot"), it does not know the guest yet. The node keeps the cookies of its guest in `.cookies.txt` in the folder
for the backups. You can put a `cookies.txt` there that a browser on the same line exported after a visit of YouTube, without being logged in.

**Keep nodes up to date** with `./setup.sh update`, like the server: YouTube breaks an old yt-dlp sooner or later. The admin area says when a node
can no longer load what the server can.

## In the admin area

- **Now, pause, go on, cancel.** A pause keeps what is there and holds back all backups to this node until you go on, also for days and
  after a restart. "Cancel" only ends the one that runs or waits; the next night comes the next one. A lost connection or a restart of the server
  needs nothing: it goes on by itself.
- **What it does right now:** the step, how much is looked through, how much went over the line, the speed and the time left. Files are looked
  through faster than a slow line sends them, so "Sending the rest" can take a while at the end. The history has every backup with its steps,
  and what restic said about an error.
- **Speed:** response time, line in both directions and the disk, for up to 30 days. "Slower than usual" compares a node with its own last two weeks.
- **Limit:** "Highest upload speed" leaves room for the music on a slow line. A change counts at once, also for a backup that runs.
- **Warnings** are only for admins: a red dot at the settings and a notice on the home page of the web app.

A backup contains the database, all songs, covers and settings. Files in [music folders](server.md#music-folders) only when you tick that at the
folder, because a collection can be larger than all the rest; without them their songs come back as AAC.

Kept are the last 7 days, 5 weeks and 12 months. Once a week the server reads 200 MB back, chosen at random, and compares them.

When the server cannot read a file, or a ticked music folder has no songs any more because its disk is not mounted, the backup is marked as
incomplete: the admin area says so, it does not count as a copy, and nothing older is sorted out until there is a complete one again. Bringing it
back takes the missing files from the nights before, and warns when none of them was complete.

**When the server has lost the key** (`data/backup.key`), it makes no new one by itself but asks for the one you stored.

## Bringing it back

On the new computer set up an empty server first (`./setup.sh server`). Then one of these:

**From the folder,** when the disk of the node is here. This is the fastest way:

```sh
./setup.sh restore /mnt/disk/homejam-backup
```

**Over the net:** add a node in the admin area of the new server and give the old node the new address and token (`./setup.sh node` there, or
`SERVER_URL` and `NODE_TOKEN` in its file). When it is online:

```sh
./setup.sh restore node
```

Both ask for the key. What was on the new server goes to a folder `before-…` and is not deleted. After an error the same command goes on where
it stopped. Afterwards everything is as in the last backup, also the accounts, so the nodes need a new token once: the button with the key.

**Without Homejam** it is an ordinary repository of restic, with the key as its password: `restic -r /mnt/disk/homejam-backup snapshots`.

**After somebody deleted the backups through the server,** on the node:

```sh
docker compose stop node
docker compose run --rm node python -m homejam_node undelete
docker compose run --rm node restic -r /backup repair index
docker compose run --rm node restic -r /backup check --read-data
```

`undelete` compares every file with its name and never replaces a good one by a damaged one. When restic complains about a single file afterwards,
somebody has put it there on purpose; restic then prints the command that removes it.

## When something is wrong

| The app says | |
|---|---|
| Not reachable | For more than 15 minutes. `docker compose logs node` on the node says why |
| The folder is empty, although there were backups | Most likely the disk is not mounted. To begin anew on purpose, remove the node and add it again |
| The folder holds the backups of another server | Choose another folder, or bring that backup back first |
| The node sent something no honest node has | It handed out a file that would have taken all memory of the server. Do not use it any more |
| It could not load the last songs | Its yt-dlp is too old. `./setup.sh update` on the node |
| YouTube blocks its line | Nothing to do. It goes on by itself after 15 minutes to an hour |
| Damaged data | The disk of the node is probably failing. Look at it with `smartctl`, and take a new folder on another disk |
