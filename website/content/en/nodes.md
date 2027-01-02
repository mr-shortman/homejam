---
title: Set up a node
description: Keep an encrypted backup elsewhere, share the work of loading music or stream from another connection.
also: nodes and backups, second computer, offsite, homejam-node, extra disk
---
A node is a program on another computer. It connects to your server, which still manages accounts, permissions and playlists. For backups, choose a computer in another building that can stay on. It needs space on disk and access to your server. It needs no incoming port unless you enable [direct streaming](#delivery).

## Connect the computer {#setup}
::also install a node, add node, node token, setup.sh node, docker compose, how do I set up a node, connect a node

On the computer that will run the node, run these commands.

```sh
curl -fsSLO https://raw.githubusercontent.com/mr-shortman/homejam/main/setup.sh
bash setup.sh node
```

1. Enter the server address and sign in as an admin. If someone else runs the computer, use the token option below.
2. Give the node a name. Under **Place** use the same name for all nodes at one location. Leave it empty at the server's location.
3. Choose a dedicated folder with an absolute path, for example `/mnt/disk/homejam-backup`. Set a space limit if needed. Decide whether to load music and keep playable copies.
4. Open [[Settings → Admin → Nodes and backups]]. Check that the node is online and [save the backup key](backup#nodes). The first backup can now start.

![Add node with separate choices for loading, storing and streaming music](nodes)

:::details Connect without sharing your admin password
Choose [[Add node]] in the admin area. Enter a [[Place]] and choose which tasks to allow. Send the person running the node the `bd_` token privately for use with `setup.sh node`, or give them the generated Compose file.

Save that file as `compose.node.yaml`, set `source` to an existing folder owned by user 1000 and check the options. The generated file enables loading and playable copies. For backups alone, set both `LOAD_MUSIC` and `KEEP_MUSIC` to `"false"`.

```sh
docker compose -f compose.node.yaml up -d
```
:::

To limit how much bandwidth a backup can use, choose [[Change]] in the menu of the node and set [[Highest upload speed (Mbit/s)]]. Leave it empty for no limit.

## Share downloads {#loading}
::also load music, faster imports, youtube blocked, internet connection, place, load_music

With [[Loads music for the server]] and `LOAD_MUSIC=true`, a node can fetch songs and help with searches. Nodes in the same place share a download limit. If one connection is blocked, the others keep working. If only the server can fetch a song, it may have to wait.

The node can see what it looks up, without your account name or the server's cookies. Keep it up to date with `./setup.sh update` on the node. If you used just the generated file, pull the image with `docker compose -f compose.node.yaml pull` and run the start command again.

## Keep playable copies {#copies}
::also keep music, plain files, own uploads, existing_music, second library

With [[Keeps songs that can be played]] and `KEEP_MUSIC=all`, the node saves ordinary audio files under `music/` next to the encrypted backup. **Anyone with access to those files can listen.** Private songs are excluded: when you make a song private, the server fetches it back if needed and deletes the copies. Use `own` for user-supplied files only.

The server can recover missing audio from a node. Turning off [[Songs also in the encrypted backup]] can save space, but restoring those songs then depends on the playable copies. Uploads that a node only has in another format, such as MP3 files, always stay in the backup.

## The first copy on a disk {#disk}
::also fill a node, external disk, usb disk, first copy takes days, slow upload, sneakernet, disk-for-node, fill-node

A large collection takes days over the internet. With an external disk it is faster:

1. **On the server:** mount the disk and run `./setup.sh disk-for-node /mnt/disk`. Choose the node, then songs it already has are left out.
2. **On the node:** connect the disk and run `./setup.sh fill-node /mnt/disk`. Every song is checked. Afterwards the server only sends what is missing.

You can stop both and run the same command again, it goes on where it was. When the disk is too small, take it to the node and come back for the rest. The user 1000 has to be allowed to write on the disk: mount exFAT and NTFS with `uid=1000`.

Songs that are damaged on the disk are left out, and the server sends them over the internet. To write them again instead, run `disk-for-node` once more and let it compare the songs.

If the server should not send anything meanwhile, turn off [[Keeps songs that can be played]] until the disk has arrived.

:::details Without setup.sh
In the folder of the server, then in the one of the node:

```sh
docker compose run --rm --no-deps --entrypoint python -v /mnt/disk:/disk homejam -m homejam.node_disk write /disk
docker compose -f compose.node.yaml run --rm --no-deps -v /mnt/disk:/disk:ro node python -m homejam_node fill /disk
docker compose -f compose.node.yaml restart node
```
:::

## Free up the server disk {#space}
::also move rarely played songs, offload, storage limit, remove node, empty a node

:::warning Protect the originals before moving songs
Moving songs can delete the original uploads on the server. The copies on the nodes have the same sound but lack the original tags. Uploads in lossy formats other than AAC, such as MP3, keep their original on the server.
:::

Under [[Line and space of the server]], enable [[Move rarely played songs to nodes]] and choose how many GB to keep. This is off by default. It deletes local files for the least played songs first, once copies exist in two other locations for uploads or one for other songs. It leaves [music folders](folders) untouched. Playing a song brings it back. Files used in the past hour stay on the server, so the limit can be exceeded temporarily.

When removing a node with the only copy of a song, choose [[Empty it first]]. Wait for the songs to return before removing it. If you change your mind, press [[Keep this node]]. Backups stay on the node.

## Stream directly to listeners {#delivery}
::also direct streaming, slow upload, public ipv4, domain, caddy, node port, line busy

1. Use a node in another place with playable songs. Point a domain at its public IPv4 address. IPv6 alone is insufficient.
2. Run `./setup.sh node` and enter its HTTPS address. Forward ports 80 and 443 to the node for Caddy, or use your own proxy to `127.0.0.1:8090`.
3. Enable [[Sends songs directly to listeners]]. The server checks the address. If it fails, playback falls back to the server.

The app gets a temporary link for each song. The node sees the listener's IP address and the song. Speakers, browser parties and iPhone app downloads still use the server. Set [[Upload of the server (Mbit/s)]] to prioritize playback over backups and downloads. When bandwidth runs low, new streams can switch to AAC.

## Choose a playback source {#source}
::also songs come first from, preferred node, switch source, main server, automatic, per device

When a node offers direct streaming, open [[Settings → Playback → Songs come first from]] in the browser or the desktop, Android or iPhone app. Your choice applies to this device from the next song on.

| Choice | Where the app looks first |
|---|---|
| [[Automatic]] | On the server’s network, the main server. Elsewhere, the node with the most spare bandwidth |
| [[Main server]] | The server while its connection has room. Away from home, a node can take over |
| A node by name | That node, even at home. Away from home the app can also try other nodes before falling back to the server |

If a source is unreachable, busy or missing the song, Homejam tries another. Private songs always come from the main server. Listeners see node names, but their locations are hidden.

## Settings on the node {#variables}
::also node configuration, compose.node.yaml, node_folder, backup_max_gb, music_max_gb, node_public_url

These defaults apply to the supplied Compose files. After editing `.env`, run `docker compose up -d`.

| Variable | Meaning |
|---|---|
| `SERVER_URL`, `NODE_TOKEN` | Server address and the node's token |
| `NODE_SERVER_URL` | Set automatically by `setup.sh` when the node shares a computer with a local-only server |
| `NODE_FOLDER` | Host folder mounted as `BACKUP_FOLDER=/backup` |
| `BACKUP_MAX_GB`, `MUSIC_MAX_GB` | Separate limits for backups and playable songs. Empty uses available space |
| `KEEP_DELETED_DAYS` | Keep deleted backup files for 30 days of node uptime |
| `LOAD_MUSIC` | `true` by default. Allows searches and downloads |
| `KEEP_MUSIC` | `false` in the bundled file, `all` in the file generated by the admin area. Use `own` for user-supplied files only |
| `NODE_PUBLIC_URL` | Public HTTPS address for direct streaming |
| `NODE_PORT` | Local port for your own proxy (`NODE_PROXY=own`), default `8090` |
| `EXISTING_MUSIC` | Another Homejam server's data folder, mounted read-only as `LIBRARY_FOLDER`. It supplies known songs by ID |

For backup warnings and recovery see [Backup and restore](backup#restore-node).
