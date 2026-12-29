# Plan: nodes

Decided on 2026-12-28 and 2026-12-29. Backups, loading music and songs on nodes are built (`docs/nodes.md`, section 11 of `docs/architecture.md`). This file
goes when the rest is done or dropped.

## Folders of nodes

A node offers a music collection of its own, like the music folders of the server. The folder of another Homejam server works already (`EXISTING_MUSIC`),
because its files are named by their id. A collection as `Artist/Album/01 - Title.flac` has no ids, so the node has to read it itself:

- It sends the list, the tags, the cover and the loudness of every song, so a scan does not move every FLAC file through the line.
- `MusicFolder` gets a `node_id`. The songs are then in `node_songs` like all others, and everything behind that works: links, `Copies.path`, copies in other places.
- The bytes have to be those of `flac.view`, without tags and pictures.

## Smaller things

- Downloads of the iOS app directly from a node: they need an address for every song that still works when iOS begins hours later.
- Taking over another server without copying what a node has (`transfer.py`). Until then "Move rarely played songs to nodes" clears the space afterwards.
