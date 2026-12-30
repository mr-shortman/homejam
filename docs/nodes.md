# Nodes: backups in other places, and more lines for the music

A node is a small program on another computer: at your parents', with friends, or in the cellar. Every night it gets an encrypted
copy of everything, it [loads music](#loading-music) for the server, and it can [keep songs](#songs-that-can-be-played) and send them directly
to the listeners. The admin area shows whether it is well.

So friends can share what they have. The server stays the only one who knows accounts, playlists and who may hear what.

| Who has | gives |
|---|---|
| a disk with space | encrypted backups, and copies of songs |
| a fast internet line that can be reached from outside | songs for the listeners |
| any internet line | songs from YouTube: every line has a limit of its own |
| a good graphics card | the [search by sound](sound-search.md), with the analyzer instead of a node |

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
| `KEEP_MUSIC` | `false` | `all`, or `own` for only the files that users brought themselves: whether [songs](#songs-that-can-be-played) are kept |
| `MUSIC_MAX_GB` | what is free | never more songs than this |
| `NODE_PUBLIC_URL` | | where listeners reach the node, with HTTPS |
| `NODE_PORT` | `8090` | with `compose.node-port.yaml`: the port on this computer for a proxy of your own |
| `EXISTING_MUSIC` | | with `compose.node-library.yaml`: the data folder of another Homejam server. In a compose file of your own it is `LIBRARY_FOLDER` |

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

## Songs that can be played

The encrypted backup is one thing, songs another. With `KEEP_MUSIC=all` the node also gets the songs themselves, as ordinary files in the folder `music`
next to the backups: `Artist/Album/01 - Title [id].flac`. Whoever runs the node can listen to them, and because the id is in the name, any other
Homejam server can use the same folder.

- **What the server loses comes back.** When a file is missing there, it asks its nodes, and only then YouTube.
- **What comes first:** files of users that are in no other place, then what is played most, then everything else that fits. Copies count by place: two
  nodes in one home are one.
- **Nothing is lost by a mistake of the server.** Songs that are deleted there wait on the node for `KEEP_DELETED_DAYS`.
- **Private songs never get there.** They are only in the encrypted backup, and always come from the server. A song that becomes private is deleted
  on the nodes at once.
- **Space:** untick "Songs also in the encrypted backup" at a node, and its backups leave out what some node keeps anyway. After a restore the
  server gets those songs from the nodes.

**A small disk in the server:** switch on "Move rarely played songs to nodes" in the admin area and say how much music stays. It is off at first. Songs that nobody
has played for long are then deleted on the server and only lie on nodes: files of users when they are in two other places, everything else in one.
Playing one takes a moment longer, because it comes back first. [Music folders](server.md#music-folders) are never changed by this: what lies in them is
neither counted nor deleted.

**Another Homejam server as a node,** for example the one you had before: run a node next to it and give it the data folder of that server
(`EXISTING_MUSIC`). It is only read. The main server then finds songs there that it does not have, also when somebody imports them: that is faster
than YouTube and does not count there. The node only says something about songs the server asks for by their id, so private ones stay unknown.

### Directly to the listeners

The upload of a home is small. At 13 Mbit/s eleven people can listen lossless, and a download for offline slows down everybody. A node on a faster
line can take that over: the server checks who may hear a song and gives the player an address that works for some hours, and the song itself comes
from the node.

It needs an address with HTTPS that everybody can reach:

1. A **public IPv4 address**. Compare the address in the router with a page that shows yours: when they differ, for example with some fibre providers, it
   does not work. IPv6 alone is not enough, because not every phone has it.
2. A **domain** that leads there, such as `songs.example.com`, also from a DynDNS service.
3. The ports **80 and 443** passed on to the computer of the node. `setup.sh node` then starts Caddy, which gets the certificate. With a proxy of your
   own it opens port 8090 on this computer instead.

The server tests the address every ten minutes from its side, and the card of the node says what is wrong. When a node is gone or full, the song comes from the
server, also in the middle of it. A node at the same place as the server shares its line, so it does not deliver.

**What everybody should know:** the node sees the addresses of the listeners and which songs go out, but not who they are. The web app, Android and iOS use
nodes; downloads of the iOS app, parties in the browser and speakers get their songs from the server.

**Everybody can choose per device where songs come from first:** Settings → Playback → "Songs come first from", in the web app, on the desktop, Android and
iOS. It appears as soon as a node delivers.

| Choice | |
|---|---|
| Automatic | The node with the most room, and the server for whoever is in its network |
| Main server | The server while its line has room, then a node |
| A node | This node, also in the network of the server. Then the others, and the server in the end |

So a phone near a friend's node can use that one while the computer at home stays with the server. Everybody sees the names of the nodes for that, but not their places.
Songs that are only on nodes take the way through the server when it was chosen, and begin a moment later.

**Tell the server how fast its line is,** in the same place of the admin area. Then listeners come first: downloads for offline, backups, copies for nodes and
the analyzer take what is left, and when it gets tight new songs come as AAC instead of lossless.

### Taking a node away

"Remove" refuses while songs are only on this node and offers to empty it first: then they come back to the server. A node that is away for more than
seven days no longer counts, and its songs are copied to others.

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

Both ask for the key. What was on the new server goes to a folder `before-…` and is not deleted, the database as `library.db`. After an error the same command goes on where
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
| Listeners cannot reach it | Test the address in the browser of a phone without Wi-Fi: a page that is not found means that it works. Otherwise look at the ports of the router and the DNS entry |
| Damaged data | The disk of the node is probably failing. Look at it with `smartctl`, and take a new folder on another disk |
