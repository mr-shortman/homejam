# Plan: nodes

Decided on 2026-12-28. Steps 1 and 2 are built (`docs/nodes.md`, section 11 of `docs/architecture.md`). This file goes when step 3 is done.

1. ~~Node, connection and monitoring.~~
2. ~~Encrypted backups to nodes, with pause, progress and restore.~~
3. **Music from nodes:** a node offers folders like the music folders of the server.

## Step 3: music from nodes

- The node reads its folders itself (`MUSIC_FOLDER…`, read-only) and sends the list, the tags, the cover and an AAC file of every song. So a
  scan does not move every FLAC file through the line.
- The server keeps AAC and cover as for its own music folders. When the node is gone, songs play on, only not lossless.
- `/stream.flac` gets the file from the node when somebody plays it, through `NodeHub.request` with a range, and keeps it in a cache with a limit. When the
  node is slower than the bitrate, the answer is an error and the players take AAC as they do now.
- What expects a `Path` today: `originals.locate`, `originals.lossless`, `flac.view`, `cutting.py`, `guests.py`, `worker.py`, `transfer_sender.py`. Cuts and quality
  upgrades fetch the whole file first.
- `MusicFolder` gets a `node_id`; "Also back up" fetches the originals through the server.
- Monitoring then also warns when a line is too slow for FLAC.
