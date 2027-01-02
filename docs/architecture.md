# Architecture and decisions

What the code does not say by itself: decisions that look like bugs but are not, how parts in different places work together, and
why. Names, fields and limits are in the code; when this document and the code disagree about them, the code is right.

## 1. Product decisions

- **For a closed circle.** Downloading from YouTube violates its terms of service, so nobody gets in without an invite and audio is only
  served to logged-in users. The server may be reachable without a VPN (decided 2026-12-23), behind a reverse proxy with HTTPS
  (`compose.caddy.yaml`, `compose.traefik.yaml` or the owner's own). A public party link lets guests search and queue songs (§5).
  They can request online songs if the host allows it. They cannot stream audio, see private tracks or save imports.
- **One shared library, plus private tracks.** Everybody sees every shared track and may edit its metadata or replace its source.
  Deleting is for the importer and admins. Playlists, likes, favorite albums, history, queue and settings are per user.
- **A private track exists only for its user,** also admins get "not found" (only totals like the used storage include it). Every
  import has a switch for it; the default is a setting of the user and also counts for the iPhone shortcut.
- **Private songs may be in shared playlists;** everybody else gets the playlist without them, also in counts and covers.
- **A private import uses a shared song that is ready** instead of a second copy. It never loads or changes a shared one, because
  others would notice; an own file is therefore kept next to it instead of overwriting it.
- **Sharing a private track always works; making a shared one private** only for the own import and only while nobody else has it in
  likes or playlists. When both sides have the same source, they become one track.
- **Deleting a user keeps their shared tracks** (`added_by` becomes null, from then on only admins delete them) and deletes the
  private ones. There is always at least one
  admin, and nobody registers without an invite.
- **Following a playlist is not copying:** it stays in sync with the owner. In collaborative playlists others add, reorder and remove
  what they added themselves. A track is in a playlist at most once; adding it again is skipped and counted.
- **Forking a playlist is copying:** a private playlist of one's own with cover and description that never follows the original again. Merging
  only adds and leaves the sources as they are. In both the tracks keep the dates they were added at, so that "newest first" still works.
- **Sorting a playlist is a view,** like in Spotify: the browser remembers it per playlist, what is played follows it, and the arranged
  order stays for everybody. Tracks can be moved only in that one.
- **A playlist was last heard when a song of it was counted while it was playing,** not when the song was heard elsewhere: otherwise every
  playlist with that song would move up. It follows from the context of the plays (section 4), so what the user queued in
  between and parties count for none. Only the listener sees it.
- **The search asks YouTube Music, or regular YouTube or SoundCloud when the user switches to it** for what YouTube Music does not
  have. Matches of Spotify imports come only from YouTube Music. From SoundCloud there are single songs, no sets or profiles. Many
  official songs are encrypted for its own player: the search leaves them out, a link to one says so. Mix lists (`list=RD…`) count as the
  single video, because they are endless and personal.
- **Cutting a track changes it for everybody**, like its metadata, but never loses anything: the whole audio stays on the server.
- **Everybody may change the cover of a song they see,** like its details, and it changes for all. The picture that came with the audio
  stays on the server, so it can always be taken back. An album has no cover of its own: it shows the one of its first song, and changing
  it changes all of its songs.
- **The search by sound needs a second computer, once per song.** The server is small, the models are not. An analyzer listens to the songs
  and brings what it found; searching works without it. Nobody else is involved: neither audio nor search texts leave the
  computers of the owner.
- **Private songs are analyzed only when their user allows it,** because the admin who runs the analyzer could notice them. Until then
  nobody learns that they exist, also not from the progress, which is only shown as totals.
- **Only admins add analyzers:** their results count for everybody.
- **Album and artist downloads create no playlist.** The tracks appear under artists and albums.
- **Spotify imports are reviewed before anything is downloaded.** They are playlists and artists without a later re-sync. Links end at 500
  tracks, CSV files have no limit.
- **Archiving, stopping and deleting an import never deletes a loaded song.** Only songs that never loaded go with it.
- **Listening and importing are separate choices.** Search, Explore, radios and parties can play online songs on loan. Keeping a song
  adds it to the library. Subscriptions to artists import releases automatically. YouTube Music and optionally Spotify supply
  suggestions for radios and Explore. Using other accounts' listening history would reveal what they hear.
- **An artist with a heart is a subscription** (`releases.py`, decided 2026-12-28; before that subscriptions were not wanted). The server looks
  for new releases once a day and imports them for that user, private or shared as the setting for imports says. It takes what came out since
  the heart, never older releases, and what the user deletes does not come back. The artist stays in the library of the user without any song.
- **The row "New releases" of the home page counts more artists:** also those of liked songs and favorite albums. Of these nothing is
  downloaded, a card opens the page of YouTube Music. It shows 60 days, and at most three releases of an artist.
- **Otherwise the home page suggests only what is in the library** (`suggestions.py`, 2026-12-25), and only from what this user hears and likes, never
  from what others do. The rows stay the same all day: plays count from the next day on, and chance follows from the day and the id.
  Otherwise the page would change under the finger, because it is loaded again after every play.
- **What was heard last is a place, not a song:** the playlist, album or radio the music came from (`home.py`). A song without one counts for
  its album; of loose songs at most three in a row are shown, so an evening with the shuffled library does not push out the rest. Plays from the
  page of an artist only show in the row of the artists.
- **Songs of a radio are borrowed.** They belong only to the listener, are in no list and disappear after 48 hours. A like, a playlist
  or "Keep" makes them normal songs, private or shared like an import. Nothing comes into the shared library by itself.
- **A search result plays at once** (`api/instant.py`, decided 2026-12-28). It is borrowed like a song of a radio, so trying something out
  leaves no trace in the library; "+" keeps it. Of a search only the song itself plays, nothing follows it, because more would be downloads
  nobody asked for. In a party the song joins the queue instead (§5).
- **The explore page is the place for what is not in the library** (`explore.py`, decided 2026-12-29). It has a page of its own, to which a card
  on the home page leads: about 30 songs and eight artists for today, new releases, and the moods and genres of YouTube Music. The
  home page itself still suggests only what is there. What somebody explores is only for them: friends do not see it.
- **It also has lists made for the user** (`explore_lists.py`, decided 2026-12-31): up to four mixes for the day, two thirds of them songs the user knows, and
  one list for the week with new songs only. The songs that are not in the library are on loan like all of this page, until somebody keeps them or the whole list
  as a playlist.
- **What somebody heard in other apps counts as well** (`heard.py`, decided 2026-12-31), also for songs that are not in the library. It comes from an imported history, only
  shapes what is suggested to this user, is loaded or searched for by nothing else, and can be deleted in the settings.
- **After a song of a list the others play** (`follow.py`): of the explore page, a mix, and an album of YouTube Music. Two are loaded in
  advance, not the whole list as for a radio, because most lists are left after some songs. With only one, whoever skips quickly would
  run out of them, and "next" at the end of the queue begins it anew. In a party a tap adds only the one song: the queue belongs to everybody.
- **What somebody skips in a radio is only for them,** also hidden from admins, and can be deleted in the settings.
- **Not wanted:** video, splitting mixes by chapters, Subsonic API.
- **Ideas for later:** crossfade on Chromecast, Sonos and DLNA, forking, merging and following playlists without a connection, desktop app for
  macOS, lyrics (LRCLIB), statistics per user.

## 2. Server

- **One process, on purpose.** Active device, presence, reports, topic versions, preview caches and rate limits are in memory, and the
  event bus is in-process. Several workers would break all of them. Blocking work (yt-dlp, ffmpeg) runs in threads.
- **Files are sent without a database connection** (`files.send_file`). A player reads a song as slowly as it plays, and
  would keep an open connection for that long.
- **The number of database connections has no limit** (`db.make_engine`). A request keeps the one of its login while it waits for the
  lock of the player, and whoever has the lock needs one too: with 15 connections, 15 waiting requests stopped the server for 30 s.
  `limit_concurrency` of the web server is the limit. Still nobody may wait for the lock with uncommitted writes, because of the next point.
- **PostgreSQL, but one writer at a time** (`db._one_writer`, decided 2026-12-29). Every transaction takes one advisory lock before its first
  change, or earlier with `begin_write`. The code comes from the time of SQLite and relies on it everywhere: it reads, decides and writes, and
  nothing changes in between. A household does not notice it, reading never waits, and there are no deadlocks.
- **The database behaves the same everywhere:** all texts have the collation "C" (`models.TEXT`), all integers have 64 bits, and there are no
  maximum lengths. So neither the order nor `lower` depends on who created the database. The character zero is dropped from texts.
- **The search splits words itself** (`catalog._words`), like the queries. PostgreSQL would take `AC/DC` for a file and `will.i.am` for a host.
- **SQLite is only a file format now** (`library_file.py`): for backups, for what one server sends another, and for libraries from before. `pg_dump`
  would have to fit the version of a PostgreSQL that we do not choose, and its files could not be read without one.
- **A `homejam.db` in the data folder is a library that waits** for an empty database. The start takes it over in one transaction and renames the
  file. This one way serves the switch from SQLite, a restore and a new PostgreSQL. It never replaces a library.
- **An empty database beside a known data folder is a mistake** and stops the start (`.homejam-library`): a wrong address or a disk that is not
  mounted must not look like a new server.
- **An id is never given twice,** also not after a restore: the files remember how far the ids were. Queues, apps and other servers know old ones.
- **Two histories of migrations:** `sqlite_migrations/` ends with 0035 and only brings old files up to there. `migrations/` begins with 0036, for
  PostgreSQL. A file of a later version is loaded into tables of its version and then migrated there, so new migrations need not know SQLite.
- **Jobs are in the database.** After a restart `downloading` and `processing` items are queued again.
- **A cover has an id of its own** (`Track.cover_id`, `track_covers.py`): the `youtube_id` for the picture that came with the audio, a
  hash of the content for an uploaded or loaded one. So a new picture is a new address, and no cache, download or player shows the old
  one. Tracks share a picture by having the same id; a file goes when no track shows it and none came with it. Apps from before 2026-12-24
  and the bridges ask with the `youtube_id` of the track and get what it shows now; `?original=true` asks for the picture with exactly
  this id.
- **Covers of YouTube Music are loaded by the server,** but only from the hosts of Google that keep them: the address comes from a client.
- **Originals stay on the server** (`originals.py`). The worker preserves the input under the whole source id with the
  `.original` extension. No client gets its tags, attachments or additional streams, because they may be private. `originals.locate`
  knows the three places where one can be: there, in the library folder, or in a music folder.
- **A song has one file where that is possible** (decided 2026-12-29; before, a download was there twice and an uploaded FLAC file three times).
  AAC in a simple MP4 file and FLAC are sent from the original. Everything before the audio is made anew while it is sent (`FileView`,
  `m4a.py`, `flac.py`), without tags and pictures. A second file is only made for other formats, for lossless songs that somebody needs as
  AAC, and for cuts.
- **New tags do not change what listeners get.** `m4a.view` takes exactly the bytes away that `m4a.write_tagged` added, which is checked with every
  file before the old one goes. So caches, half-loaded songs and nodes never notice that a song was renamed. The `ETag` comes from
  the audio, not from the file.
- **A download that is AAC has no `.original`:** `media.to_m4a` only copies its packets, so the file for listeners is all there is to keep. It lies under
  its id until `filing.py` writes tags into it. Those from before originals were kept are named as well. An upload from that time is not: its file is a copy that was made of the
  lost original, and must not be taken for it.
- **Going back to a version from before 2026-12-29 needs a backup:** it looks for the AAC file under the id.
  The server measures codec, sample rate, precision, channels and stream bitrate before conversion. If the bitrate is
  missing, FFmpeg counts the bytes of audio packets without artwork and tags. An old AAC
  copy is insufficient to infer any of those values. Database backups exclude all audio files.
- **Two playback formats.** `/stream` returns fast-start AAC/m4a for compatibility, offline files, parties and bridges.
  `/stream.flac` enforces the same visibility and range rules and checks the requested version. FLAC files are sent from the original,
  of other compatible integer samples FFmpeg makes a FLAC file. Cuts come
  from the whole FLAC. Local playback prefers downloads, then a supported FLAC stream with an AAC retry. A lost connection
  must not leave a song in AAC: web and iOS forget failed FLAC streams once it is back, Android only retries in AAC while the
  server can be reached. Stream caches distinguish formats, including when both come from the same source id.
- **Artists are merged by normalized name, albums by artist and normalized title.** That is why a single named like an album becomes
  `Title (Single)`.
- **A song has one artist and any number of guests** (`track_guests`, decided 2026-12-28). It stands on the pages of all of them, counts for
  each and is found by every name. The first artist alone (`Track.artist`) decides about the sorting, the album, the shuffle and the
  suggestions, so a song never stands twice in a list. Older apps only know him.
- **Guests come only from a source that lists them one by one:** YouTube Music, Spotify, yt-dlp, MusicBrainz and the tags of a file (`ARTISTS`,
  or `ARTIST` with `;`). A title is never read for them. A text stays a text: `A feat. B` as the name of an artist becomes the artist A and the
  title `… (feat. B)` (`metadata.split_guests`), `A & B` and `A x B` stay artists of their own, because nobody can tell them from the name of a duo.
- **Whose source did not say it is asked later** (`Track.needs_guests`, `guests.py`): the songs from before that date and plain videos. First what is
  here (Spotify imports, original files), then YouTube Music, one song every three seconds. Names of own files are never sent. The answer only
  counts when it names the artist of the track as well, so nothing overwrites what a user corrected.
- **Similar artists are only suggested, never merged by themselves** (`artist_duplicates.py`): one typo can also be the difference
  between two real names. "Not the same" counts for everybody, like the artists themselves.
- **`youtube_id` is the id of the audio, not always of a video:** own files get one made from their SHA-256 in the same form, because
  covers, bridges and apps expect it. Replacing a source changes it, so stream URLs carry `?v={youtube_id}`. Shared streams may be
  cached by a browser per login. Private streams and covers use `no-store`.
- **A cut track has an id of its own** (`cuts.py`), made from the id of the whole audio and the times, so every cache and every download on a
  device notices a new cut by itself. The whole audio stays under `source_id`: for other times, for taking the cut back, and for other
  tracks from the same long video. It is deleted with the last track that needs it (`catalog.own_files`).
- **The same source can exist once in the shared library and once per user.** A conflict would tell that somebody else has the song.
  These tracks use the same files, so files are deleted only through `catalog.own_files`. The second import downloads all the
  same, because being done at once would tell it too.
- **Remembered Spotify matches come only from shared tracks,** and renaming an artist to one that only others have in private joins
  both without a word.
- **A bridge gets private audio only of users who play on it.**
- **The full-text index is written only by `catalog.reindex_tracks` and `catalog.remove_from_index`.** Every path that creates, edits,
  merges or deletes tracks, artists or albums has to call them.

- **Access logs omit queries, party links, invites and session IDs.** Provider URLs can carry signatures, so the server removes
  URLs from log messages and exception text. The initial setup code is deliberately visible to the operator.

### Local imports and recording identification

- **Server-selected inputs** (`scanner.py`). One polling thread reads a folder for one account. File copies use directory
  descriptors and reject symlinks. `scan_entries` records a path hash and file signature. Restarting, discarding a proposal
  or deleting a song leaves that record in place. An unreadable file is recorded as well, otherwise it would be copied
  again on every scan. What a scan finds becomes one job for at most 100 songs.
- **The existing upload queue handles all files.** Scanner uploads carry the configured privacy choice in `auto_private`.
  Manual batch actions and expiry leave these proposals alone. New audio for an existing song needs a decision. A single
  review rechecks the incoming source, visible match and current audio id under a write lock. Playback files change only
  when processing succeeds. A matching original can restore a legacy upload without replacing its working AAC file.
- **Metadata only** (`musicbrainz.py`). The worker reads recording tags and ISRC locally. User-triggered searches send
  the ISRC, then title and artist if that finds nothing, and sort matches by duration. Known different recording IDs prevent a name-only match.
  Disc lookups require explicit server configuration. The server shares a bounded cache and a one-request-per-second
  limit for the [MusicBrainz API](https://musicbrainz.org/doc/MusicBrainz_API).
- **Audio CDs are read where the drive is** (decided 2026-12-25; the server did it for a day): only the desktop app for Linux can. The
  server knows discs, not drives (`api/cds.py`): it asks MusicBrainz for the [disc ID](https://musicbrainz.org/doc/Disc_ID_Calculation),
  loads the cover from the Cover Art Archive and compares the songs with the library like uploads. The songs then arrive as ordinary
  uploads with all their tags, so there is no second way into the library. `only` of the import keeps other waiting files out of it.
- **A disc that nobody has entered is searched by name or barcode** (2027-01-02). Only editions with a disc of as many songs are offered: titles
  of another edition would end up on the wrong songs without anybody noticing.
- **The decision about a known song comes before the reading.** When the library has another song in its place by the time the upload arrives, it waits
  under "Own music" instead of replacing something nobody was asked about.

### Music folders and readable names

Decided on 2026-12-28 for people who already have a collection as `Artist/Album/01 - Title.flac`.

- **Music folders are only read** (`folders.py`). The songs are played from there, nothing in them is ever written, moved or deleted, and
  they can be mounted read-only. The configuration names them, an admin puts them into use and decides for each whether everybody or
  one account sees the songs. A path never comes from a client. The older `IMPORT_FOLDER` is something else: an inbox that is copied.
- **A lossless song gets its AAC file when somebody needs it** (`copies.py`, decided 2026-12-29): the files for all songs took a quarter of
  the space of the collection, and most of them were never played. An admin can have them made in advance. Such a track is `ready` without
  the file, so whatever needs AAC goes through `Copies`, never to the path of the file. The import only measures and makes the cover.
  This is true for uploads and CDs as well.
- **An AAC file is finished before its first byte is sent.** Players ask for ranges and need the size. Waiting costs 2 seconds on a PC and
  10 on a Raspberry Pi 4, so parties and bridges have the next song made early. MP3, Opus and the like keep an AAC file, because every device needs it.
- **Only the files used last stay** (`MUSIC_COPIES_GB`), by the access time that `Copies` sets itself. None goes while its original cannot
  be read. The files of cuts stay as well.
- **Analyzers get a small AAC file that is deleted afterwards:** one channel, 24 kHz, 96 kbit/s. They hear the whole library once, and the upload of a home
  is what they wait for. The models hear nothing above that, but they notice coding noise: compared with the FLAC file, the fingerprints of MuQ-MuLan have a
  cosine of 0.99 with this file, 0.84 with 64 kbit/s and 0.82 with 160 kbit/s in stereo at 44.1 kHz (2026-12-30). In the network of the server they get an AAC file that is there as it is.
- **Tags count first, the place fills the gaps** (`uploads.read_path`): artist, album, year, disc and number, and `cover.jpg` when no picture is embedded.
- **A file is recognized by its content,** the audio alone when its tags changed, so a renamed folder keeps likes and playlists. When tags
  change, only the fields that differ from the last scan change the song: what somebody corrected in the app stays.
- **A file that is gone leaves its song,** which still plays while there is an AAC file. An empty or unreadable folder is taken for a drive that is not
  mounted and changes nothing. The admin removes songs without a file with one button. A song deleted in the app does not come back.
- **Songs from folders are compared with the rest of the library, not with each other:** a collection has a song on the album and on a
  sampler. One the library has from elsewhere waits under "Audio quality", like every new audio for a known song.
- **Originals get readable names in the library folder** (`filing.py`, `music` in the data folder by default). Imports know nothing of it: a loop
  compares the shared library with the files whenever it changed. So the originals from before moved by themselves, and a new title or
  a merged artist moves the file. Names are safe for Windows and network drives, and equal ones get a number.
- **Downloads get the tags and the cover of the library, files of users keep every byte.** The packets are copied and compared before the old
  file goes. Opus files get no picture, because ffmpeg cannot embed one there.
- **What is in the library folder is the song, not a copy.** When somebody deletes a download there, it is loaded again with the next play. When the whole
  folder is empty, its drive is taken for not mounted and nothing is loaded.
- **Private songs and the whole audio of cut songs stay under their id:** everybody with access to the folder could see the first, and
  the second is not the song. A song that becomes private or cut moves back.

### Database and music on two disks

- **One line between the two folders** (`config.media_root`): everything big and everything that becomes it is in the media folder, also
  unfinished files, uploads and what another server sends. So a finished song is only renamed, on one file system. The rest stays with the
  database, above all the covers, which are small and needed all the time. The names below both folders are the same as in one folder.
- **What crosses that line goes through `paths.move`:** a rename fails between two disks, and also between two mounts of one disk.
- **No audio although the library has songs means that the disk is not mounted.** The server then refuses to start: otherwise it would
  fill the disk below the mount point. The server leaves an empty `.homejam` there, because all songs may be in music folders without a file here.
- **The move is made by `relocate.py` in a container, not by the server.** It copies while the server runs, then once more without it,
  and with PostgreSQL stopped, whose files it copies. The old folders do not change, so every error leads back to them. A mark in the new
  folder allows to replace what is in there; without it nothing that exists is touched.

### Merging two servers

`transfer.py` compares and merges, `transfer_receiver.py` and `transfer_sender.py` are the two sides.

- **The sending server always calls,** because the old one often stands at home and the new one on the internet. It has no plan of its own:
  it asks how far the other one is and does the next step, so both can restart at any time.
- **The snapshot is a copy of the database** without logins, tokens and devices, but with the hashes of the passwords, therefore only over HTTPS.
  An older one goes through the migrations, in a schema that is never committed (`library_file.renew_file`); a newer one is refused. Paths are never taken from it, only ids that were checked, and
  the receiver takes only files it asked for.
- **Nothing is matched by row ids.** Songs are the same by their audio id, else by title, artist and length like own files, each one only once.
  Playlists are the same by the moment they were created, else by owner and name. That is what makes a second transfer bring only what is new.
- **The library of the other server lies in the data folder, not next to the audio,** which may be on a network drive where SQLite does
  not work. An error of the disk is never reported as a broken library (`storage_errors.py`): 507 means that the sender tries again.
- **Files over 4 MB come in parts,** and the receiver says where to go on. Proxies limit the size and the duration of a request, so with whole
  files a large one could begin again forever. The receiver announces it with `part_bytes`; older servers get and send whole files.
- **Only a code that is worth nothing is forgotten after a failure.** Everything else can be repeated with the same one.
- **A file that cannot be read stays behind, a missing audio folder stops the transfer:** without the disk every song would look deleted.
- **Songs that only nodes have come along** (`_on_nodes` in `transfer_sender.py`). They are fetched one by one for the way and not put into the library, which may
  have no room for them. While their nodes are away the transfer waits: without them the songs would be lost with the old server, and nobody would notice.
- **The library is compared again under the write lock.** Songs may come and go during hours of copying. When a file is missing then,
  copying goes on.
- **What is here wins:** titles, covers, playlists and settings stay. Only the audio of a shared song may be replaced, by a lossless one.
- **Nothing private gets out:** a private song never changes a shared one, a private playlist never joins one that others see, and the
  preview only counts private songs and playlists, because an admin reads it.

### Files for and from other apps

`exchange/`, decided 2026-12-31. Every user can take their own music and data along, to another Homejam or to another app; whole servers are
merged or backed up instead. In the web and the desktop app only.

- **All formats become one `Collection`** (`model.py`), so comparing and adding know nothing of formats, and a new format is only a reader and a
  writer. What a file is follows from its content: names say little, and Google translates names and columns.
- **The format of Homejam is open** ([homejam-format.md](homejam-format.md)): JSON in a ZIP archive. It is not a copy of the database, because it
  has to be readable by other versions and must not contain what belongs to others.
- **Only what players get gets out:** of a private song of somebody else nothing, and no tags, pictures or names of uploaded files. In exports for other programs the
  files have the tags of the library, because these programs know a song by them.
- **An export is made while it is sent** (`exporting.py`) and needs no space, whatever its size. The address of the download only stands for the
  choice, so a browser may ask twice. It can take hours, so it looks again before each song whether the user still sees it.
- **A file from a user is not trusted.** Audio in it is an own file like an upload, with the id of its content, never with the id that the file claims:
  otherwise somebody could put another song under a video for everybody. Only a failed download of the same user gets the audio. Links are loaded from their
  source, and the name of the file is only shown (`FILE_JOB_URL`).
- **An import writes in short parts** (`Importer._part`), because nobody else can write meanwhile. Each one looks again which songs the user sees, and an
  import that stops in the middle goes on when the file is imported again.
- **The preview names the playlist that gets the songs,** and the import takes that one, also when names changed meanwhile (`find_lists`). A list from another Homejam is recognized by the
  moment it was made, whatever it is called now.
- **Known songs are found, not doubled:** by the source, the ids of the recording, then title, artist and length as for uploads. So the same file can be imported
  again, for example when songs that were missing are there now, and only adds what is new.
- **What nobody knows is searched for and reviewed** like a Spotify import (`SpotifyImport.source` is `file`). All lists of a file share one review, because a song
  in five playlists should be checked once, and the same file again joins the review that is still open (`review.join`, by the
  content and not by the name). Songs that came another way meanwhile leave it. The rest is there at once; `SpotifyImport.plan` remembers where the others go, and `review.py`
  puts each one behind the song before it, also when the user changed the playlist meanwhile.
- **Plays of unknown songs do not get into the history of the user,** and are not searched for: there are thousands of songs that somebody heard once.
  They are only remembered for the suggestions (§6, `heard.py`).
- **Hearts of artists count from the import on.** They are subscriptions (§1), and an old date would load the releases of years.
- **Files arrive in pieces of 4 MB** and wait in the temporary folder, one per user. A restart forgets them, which costs an upload and nothing else.

### Setup

`setup.sh` is for people who do not want to know Compose, and has no state of its own: it only writes `.env`.

- **PostgreSQL comes with the default setup** (`compose.postgres.yaml`). Its files sit under the data folder and belong to user 1000.
  A database snapshot travels with the rest of the library, including when the operator chooses an external database.
- **One Compose project per computer.** `COMPOSE_FILE` in `.env` names the parts (database, proxy, import folder, bridge, analyzer, node), and what needs
  an own block, like a sound card, is a small overlay instead of lines to uncomment. So an update can replace all Compose files, and every
  plain `docker compose` command does the same as the script.
- **It creates bridges, analyzers and nodes through the API** with a login that it ends again. Node operators can also use a token issued by an admin.
- **It speaks to a fresh server through the port on loopback,** as the proxy would: a new domain may take hours until it works.
- **Files of the data folder are touched only in a container,** as root or as user 1000. That needs no sudo and is right for rootless
  Docker, too.
- **The link for the first account has its code behind the `#`,** which browsers send to nobody.
- **The Android app comes from GitHub to the server** and from there to the phones, which keep their one place for updates.
- **It has to run with the bash 3.2 of macOS,** and `scripts/test-setup.sh` tests it with stand-ins for `docker` and `curl`.

### Logins and tokens

| Prefix | Opens | Origin check |
|---|---|---|
| Cookie `__Host-bs_session` | everything of the user | yes, writes require the exact public origin |
| Cookie `__Host-bs_party` | a guest's public party | yes, including joining |
| `ba_` (native apps) | everything of the user, as `Authorization: Bearer` | no: a foreign page cannot send the header; cookies are ignored then |
| `bs_` (iOS shortcut) | only `POST /api/shortcut/import` | no |
| `bb_` (bridge) | only `/api/bridge/` | no |
| `bn_` (analyzer) | only `/api/analyzer/`, as long as its owner is an admin | no |
| `bd_` (node) | only `/api/node/`; backups are encrypted there, songs and searches it loads for the server are not | no |

The database stores HMACs of login and API tokens. A party stores a hash of each guest token. HTTPS cookies are Secure,
HttpOnly and SameSite=Lax, scoped to the host with path `/`. Local HTTP development drops the `__Host-` prefix and Secure flag.
The routes that create a browser login always check the origin, even when an Authorization header is present.

Login sessions expire after 30 days of inactivity or 90 days from creation. Changing a password ends other logins and
replaces the current browser cookie. Native apps keep the current bearer because their protocol returns no replacement.
Promotion to admin requires a fresh login. Demotion revokes open invites created by that admin. The server closes affected
event streams. The final checks and writes for setup, logins, password changes, invites and role changes are serialized
by `begin_write`. Password hashing happens before taking the write lock.

### On the internet

- **The first account needs a code from the log** (`setup_code.py`), because on an empty server whoever comes first becomes the admin.
- **Two limits for logins.** Setup, registration and logins share five attempts per minute per address (IPv6 per /64).
  Login and password checks share 20 failures per account in 15 minutes. A check takes a slot until it succeeds or expires.
  Someone who knows a name can temporarily block new logins for that account. Existing sessions keep working.
- **Only the proxy may name the address of a visitor and the scheme** (`TRUSTED_PROXIES`). Docker requires an HTTPS origin,
  except for `http://localhost`: its port is only open on the own computer, and browsers trust that address.
  The server compares the scheme and Host on every request except the local Docker health check. The bundled
  Traefik and `compose.proxy.yaml` remove the app's host port and trust the proxy's fixed address. An existing Traefik without one gets the subnet of the shared network,
  because its address changes with a restart. The base Compose file accepts private proxy addresses for Caddy and
  host forwarding. A standalone Python process defaults to loopback.
- **Only two passwords are checked at the same time,** the others wait briefly and are then refused: each check takes 64 MB.
- **FastAPI reads the body before it checks the login.** The default is 512 KiB, with 8 KiB for login, guest and password
  requests. Larger limits require `LoginFirstRoute` or a handler that streams the body after checking credentials. The app
  allows 60 seconds between chunks and 30 seconds in total to send a login or party guest request body. This leaves long
  uploads, conversion and event streams usable.
- **`test_every_other_endpoint_needs_a_login` lists what is public.** A new public endpoint has to be added there on purpose.
- **The page loads scripts only from the server itself** (`middleware.py`). Inline scripts, `eval` and foreign hosts are blocked, in the
  browser only: tests do not notice it.
- **Media input is restricted.** ffmpeg reads local files in known containers, limits stream and pixel counts and drops
  metadata from streamed audio. Media paths stay in the audio, cover and upload directories. yt-dlp uses the YouTube and
  SoundCloud extractors and a 1 GiB audio limit. Short links of SoundCloud are asked for their target, which is not opened but
  checked like a pasted link. The Spotify and YouTube Music clients use fixed endpoints, refuse redirects
  and cap catalog responses at 16 MiB.
- **Six incoming audio or model uploads can run at once.** They check the free-space threshold during transfer and validate
  credentials again before storage. Downloads also check space. Conversions, concurrent writers and backups still need room.
- **Bundled Traefik reads a file and has no Docker socket.** Each client address or IPv6 /64 gets 100 requests per second,
  a burst of 300 and 96 simultaneous requests. Loading a library needs many covers, and streams stay open. The app limits
  total concurrency to 256. The single server process and its limits suit small installations.
- **The app container runs unprivileged with a read-only root filesystem.** The data mount and temporary storage are writable.
  Only the build uses uv. Code and installed packages belong to root. New database and backup files are private to the app user.

## 3. Sources that can break

All of these are unofficial and change without notice.

- **yt-dlp** ships with the matching Deno solver from `yt-dlp[default]` in the lockfile. A provider change can require a
  prompt lockfile update and image rebuild. Runtime installation of new code is disabled by default. Only writable installs
  outside Docker can opt into `YTDLP_UPDATES`. In that mode the worker finishes active items before a supervisor restarts it.
- **The images on GitHub have a newer yt-dlp than the lockfile** (`images.yml`): a daily build replaces it when there is a new one that is
  two days old and passes the tests. Nothing is committed for that, so `main` still only gets merges. Who builds from the source has
  the version of the lockfile.
- **YouTube is asked as an Apple Vision Pro first** (the `visionos` client of yt-dlp). Its answers work without the JavaScript challenge,
  which takes Deno five to seven seconds per song on a Raspberry Pi, while the audio takes less than one. YouTube may close this way at
  any time, as it did with `android_vr`. So the default clients load what fails there, and after three such songs in a row they load
  everything for six hours. Blocks, private videos and network errors are the same for every client, so there is no second try.
- **Download pace:** YouTube allows guests about 300 videos or 1000 requests per hour, therefore the pause between download starts. The
  fast client needs two requests per song, the default clients three, so with them the pause is half as long again. After a rest
  three start at once, and the pauses are made up for afterwards: a radio needs its first songs soon. Single songs go before
  playlists, albums and artists. Only network and unknown errors are retried.
- **A song that somebody waits for goes first** (`Worker.hurry`): it has a slot of its own and passes the pauses, up to ten in a row, which
  the other downloads make up for. It is not streamed from YouTube while it loads: of the seconds until it plays, the audio itself takes 0.2.
  What takes long is the question to YouTube (2 s on a Raspberry Pi 4) and the work afterwards. So that runs side by side, and the loudness
  is measured before the song begins. Otherwise the volume would jump in the middle of it. YouTube answers a shorter question, without the
  page of the video, with a bot check.
- **When YouTube blocks the server, all its downloads wait** (`Brake` in `worker.py`): 15 minutes, then 30, then an hour each time. Then a
  single download shows whether it is over. Every request during a block could make it longer. SoundCloud and own files go on, new
  cookies end the wait. A song that is blocked five times fails, because it may be this video alone.
- **The YouTube search** goes through yt-dlp as well (`ytsearch`).
- **YouTube Music** is read like by its anonymous web client. All users share the IP of the server, so all requests share one limit.
  After a block nothing is requested for minutes instead of retrying: retries make the block longer.
- **An artist who renamed has one channel with the new name,** while old releases keep the old one. The search adds the searched name
  ("RAF Camora (RAF 3.0)"), otherwise the artist seems to be missing.
- **Album pages link the music video** of a song when there is one. The tracks are therefore read from the album's playlist
  (`OLAK5uy_…`), which has the album recordings.
- **What of an artist is already imported** (`ytmusic_library.py`) needs the songs of every release, which the list of an artist does not
  contain. The server remembers the songs of releases it reads anyway. For older imports it reads in the background only the releases of
  which the library seems to have something, so the page may complete itself a few seconds later. A song of a single also counts when an
  album has it, as in an import.
- **New releases** (`releases.py`): the list of an artist only names years, but has the newest first. So the server reads from the top until a
  release is too old, asks for the date of its songs, and remembers it. After the first day that is one request per artist. An album is
  as new as the newer one of its first and last song, because it may begin with a single from months ago. A song of the library finds the right
  one of several artists with the same name.
- **Spotify** is read with the anonymous token of its embed page and persisted queries of the web player. When imports answer
  `spotify_unavailable`, a new query hash in the environment repairs it without a release. The official API is no option: since February
  2026 it returns playlist items only to their owner, with Premium. Private playlists come in as CSV.
  An account would not help the suggestions either: the recommendations of the API are closed to new apps, and it could be blocked.
- **Similar artists** stand on the page of an artist of YouTube Music. They are those its page names, together with those of Spotify; those
  both name come first. If the two have nobody in common, Spotify probably means somebody else with this name, and only YouTube Music
  counts. They are a request of their own, and the page is complete without an answer.

## 4. Playback on several devices

One session per user, one device that makes the sound, all others control it, like Spotify Connect.

- **The server holds the only valid session** (`player.py`). A client applies an action at once and sends the change; the server accepts
  it only for the current `revision`. After a conflict the client loads the session and repeats the user's action once. "Track ended" is
  dropped when the position was moved meanwhile, otherwise repeated, because nobody else would start the next track.
- **Four counters, four questions:** `revision`: is this *change* based on the current state? `seq` within an `epoch` (one server run): which
  *state* is newer? `queue_revision`: must I load the queue again? `position_revision`: was the position set on purpose? The active
  device jumps only when the last one changes, and a late report cannot undo a seek.
- **Playback never starts by itself** after opening or reloading an app.
- **Lost** (closed, or silent for 45 s): pause at the last position, no active device. **Released** (10 minutes of pause): the same
  without a notice, so play on the phone does not start the PC at home.
- **Asleep is not gone.** The system stops a phone soon after nobody looks at it. It then gives paused music up (`leave` with `sleeping`,
  or 45 s of silence), but stays in the list of devices for 10 minutes; only closing the app removes it at once. Nothing can wake it, so
  moving the music there answers `device_asleep`. An app that iOS already stopped cannot say that it is closed.
- **A transfer to another app needs its confirmation;** until then the music stays where it is.
- **Volume belongs to the device** and does not move with the music. iOS reports `null`, because a page cannot set it.
- **After an offline phase** the most recent user action wins. A paused device takes the state of the server, unless it changed something
  and nobody else did.
- **The queue logic exists four times** (web app, server, Android, iOS), because the apps have to work offline. The shared cases keep them
  equal.
- **What the user queues and the context (playlist, album, …) are two parts of one list.** `queued` marks the tracks of the user. They
  play right after the current track, before the context goes on, and stay when another context starts. Shuffle leaves them alone, and
  repeat does not play them again. It is one list in playing order so that speakers, which only know "next", play it
  correctly. A client that goes round and only sends the index gets it with an extra revision, in which the server dropped what was queued.
- **Shuffle is a switch that stays on** until the user switches it off, also when another context starts, and it works before anything
  plays. "Play" of a list then begins with any of its tracks; a tapped track begins and all others of the list follow mixed. Only a radio
  switches it off, because it begins with its own song and the server continues it in order.
- **The apps shuffle by pure chance, and the server puts the order right** (`shuffle.py`, since 2026-12-25): what was heard in the last 14 days
  tends to come later, and an artist does not follow itself if that can be avoided. So the music starts at once and without a
  connection, and there is one copy of these rules instead of four. The new order comes as a second revision. The next track stays
  unless it is of the same artist, because the app may have loaded it. Similar sound was left out on purpose: it would put alike songs in blocks.
- **The smart shuffle is the third mode of the button** (`smart_shuffle.py`): the server adds a song of the library after every few of the list,
  three unless the user sets another number (`smart_shuffle_every`). Only in playlists and the liked songs, because an album or
  an artist is complete as it is; there the button has two modes. Nothing comes from outside, that is what the radio is for.
  Some songs of the list are asked what goes with them (`mood.fitting`). Without an analyzer only the order is better.
- **A suggestion has no mark of its own:** it is what is neither queued nor in `original_queue`. So it is gone when shuffle is switched off, except
  while it plays. Whoever adds it to the list puts it into `original_queue` as well (`acceptSuggestion`, only in the apps).
- **Suggestions come after the answer to the app,** because finding them takes a moment and must not hold the lock of the sessions.
- **A play is counted once**, by the side that makes the sound; for speakers by the server.
- **A play remembers its context** (`PlayHistory.context_type`), except for what the user queued. The app sends it, because a play without a
  connection arrives when something else is playing. For older apps the server looks at the session. Plays of a party have none.
- **No gaps between tracks.** A browser needs up to 100 ms from `play()` to the first sound, and `ended` comes after the last one. So the
  web app starts the next track that much earlier in its second element and learns the time from every start (`player/gapless.ts`). Media3 and
  the `AVQueuePlayer` do it by themselves. Speakers of a bridge get the next track in advance (§7). The PWA on an iPhone (one element) still has a gap.
- **A skip is heard at once, because the beginning of the next track is loaded** (since 2026-12-29) as soon as the current one has its reserve, so it
  never takes the connection away from what is heard. Only one track, and only about ten seconds of it: whoever skips a lot should not
  pay with whole songs. Android uses the preloading of Media3, iOS the second player that the crossfade has anyway. A browser cannot be told
  how much to load: it takes only the start (`preload="metadata"`) when it says that the connection costs by the amount, otherwise what it likes.
- **An error of the beginning is old when its track is skipped to.** It must not count as a broken song: the apps load it again first.
- **A crossfade needs two players,** also in the native apps. When it begins the two change places and the session is at the next track already, so
  the end of a track that fades out belongs to nobody any more.

### Live data

- One event stream per app, normal requests for everything else. `sync` is the complete state, everything after it a change. No event is
  lost silently: a full queue ends the stream, and the next `sync` repairs the rest.
- **The ping is an event, not an SSE comment,** because `EventSource` hides comments and dead connections. The answer to it
  (`/api/events/alive`) proves that the app runs. An open connection proves nothing. Answering events also works in background tabs, whose
  timers browsers slow down.
- Requests have time limits: on a connection that died silently they would never end and would block all others.
- `likes`, `history`, `me` and the player never reach other users, not even admins.

### iOS (in the browser)

- Only one `<audio>` element and no preload: iOS allows `play()` without a tap only on an element that was started by a tap. So there is no
  crossfade either.
- An element also plays without a tap when `load()` was called on it in one (`primeSound`). A search result needs that, because it plays
  only seconds after the tap.
- `audio.volume` is read-only, so no normalization. Web Audio is not used, because it can break playback in the background.
- ±10 s handlers of the media session are left out: they would replace previous/next on the lock screen.
- A web app has no share target there, hence the shortcut with its own token.
- The area behind the status bar is always dark, because iOS draws white text there.

### Offline

- A download is a live copy of a playlist, an album, a single song or the liked songs and belongs to the device, not to the account.
  Logging out keeps it, another user logging in deletes it. The sync runs only while the app is open; only the Android and the iOS app go on
  when they are closed. A song stays as long as one download wants it.
- The service worker skips automatic caching of private covers. An explicit offline download keeps its cover on the device.
  Clearing downloads on an account change also clears the cover cache. The PWA has a separate cache for selected offline API
  answers, cleared on login and logout. It never includes invites, token creation or the list of sessions.
- **The user may choose a folder for the songs** (`offline/places.ts`, `SongPlace.kt`, `SongFolders.swift`), for example on another drive.
  Covers and lists stay in the app, and the choice belongs to the device. The app makes a folder of its own, "Homejam", in what was picked,
  and a second one when there already is one: whatever is in it may be deleted, and two apps in one folder would delete each other's songs.
- **In that folder the songs are for other programs too** (decided 2026-12-30, for DJ software and USB sticks): a folder for each playlist and
  album, in it `Artist - Title`, with tags and a cover. A song in two playlists lies there twice, because players without a library only show
  folders. In the app itself a song still lies once, as AAC under its YouTube id. The names come from the plan of the device alone
  (`names.ts`, `DownloadNames.kt`, `DownloadNames.swift`), so an older song keeps its name when another one of the same name comes.
- **The format is chosen per device:** AAC, FLAC for the songs that have it, or MP3. The ending is part of the wanted path, so another
  format, name or playlist is nothing special: paths that are missing are filled, and a file goes when its song is complete without it.
  Until then the old file plays. A new title loads the song again, because its tags are new as well; a new album or cover alone does not.
- **The server makes these files** (`api/song_files.py`), for each request anew and only with the tags of the library. The nodes have none
  with tags, so such downloads always come from the server. `has_song_files` in `/api/auth/me` tells newer apps whether it can; without it
  a folder is filled as before, with ids as names.
- **Changing the folder moves the downloads song by song.** New songs go to the current place at once, earlier places stay readable until
  they are empty, so a move may be interrupted, and loses nothing when the new place is full. From folder to folder and back into the app it
  needs no network, except for songs that are not AAC on the way back. From the app into a folder everything is loaded again: files in the app have no tags.
- **Which song a file is** the app remembers by its path: the browser next to the handles of the folders, Android in `names.json`, iOS in the hidden
  `.homejam.json` in the folder, because the address of a folder can change there.
- **After an update no file gets a new name before the new service worker runs** (`workerKnowsNames`): the old one would not find it, and the browser
  puts its update off while music plays, so the page asks for it.
- **A folder that cannot be reached is waited for:** no downloads elsewhere, and nothing is given up. Only on iOS a download that ends
  while the folder is closed goes to the app first and moves later.
- **The browser** can only do it with the File System Access API: Chromium, not Firefox or Safari. The service worker reads the folder
  (`downloadFolder` in `pwaCaching.ts`), so the address of a song is the same everywhere. After a restart Chromium may want a click
  before it opens the folder; the desktop app does not, because `main.ts` answers the check of the permission.
- **The offline mode is a switch per device, not per account** (`offline/mode.ts`). `online` is false in it, so it is the same as having no
  connection, except that nothing asks whether the server is back. Everything that makes requests by itself is stopped at its source:
  `lib/api.ts`, the probe, the event stream, the service worker, in the Android app `Api.kt` and in the iOS app `NetworkGate`. Whoever adds a
  `fetch` elsewhere has to ask `offlineMode`. The only thing left is the browser itself, which looks for a new `sw.js` when the page loads.
- **Switching it on says goodbye first** (`PlayerSync.part`): other devices see at once that this one is gone, and what is heard until it is
  switched off counts as the successor of that state. It also leaves a party.
- **The Android and the iOS app download only over Wi-Fi** unless the user allows more, because one playlist can use up a data plan.
  What counts is whether the network has a data limit, so a hotspot waits as well. The web app cannot do it: Safari does not tell the kind of
  the network.
- **The phone apps cache up to 1 GB each** (`StreamCache.kt`, `RecentSongs.swift`). The system may delete the cache, and offline mode
  uses explicit downloads. Private songs can enter this app-only cache despite their `no-store` header. Logging out empties it.
- **Android caches streamed audio. On iOS,** `AVPlayer` cannot hand back the bytes it streams. The app can fetch the next AAC song
  as a file in the second half of the current one and play it from the cache. The ten seconds buffered for a skip may travel twice.
  FLAC streams use the native player directly. Reading along with a resource loader would put every start of a song at risk.
- **Without a connection the downloads answer the requests of the pages** (`offline/answers.ts`, `OfflineLibrary.swift`, `OfflineLibrary.kt`), so pages need no
  second way to load. Lists contain only what is here; playlists and albums stay complete, with the missing songs grayed out. One failed request
  is not enough for that: the server must really be gone.
- **Likes and changes of playlists wait on the device as well** (`offline/sendChanges.ts`, `ChangeOutbox` in Swift and Kotlin): adding, removing and
  moving songs, making, renaming and deleting playlists. The last word about a like, a song in a playlist or an order counts, the rest is dropped.
  Later they are sent in their order. What the server refuses then is left out with a message, because it would block everything after it.
- **Pages know nothing of what waits.** It is worked into the JSON of every answer (`offline/changes.ts`, `Changes.swift`, `Changes.kt`), no matter whether
  the server or the downloads gave it. What the server said is stored without it, otherwise it would count twice.
- **A playlist made without a connection has a negative id** until the server gives it one; open pages and later changes find the new one. The player
  remembers no context for it, because the server would refuse the play. The request to make it has a key, so that a lost answer does
  not make two.
- **An order made without a connection does not undo what others did meanwhile:** songs they removed stay away, songs they added stay at the end.
- **Plays without a connection wait on the device** (`playOutbox.ts`, `PlayOutbox.kt`, `PlayOutbox.swift`) and arrive with the time they
  were heard at. The server knows a play by user, song and time, so sending it again after a lost answer does not count twice.

## 5. Parties

Several users share one queue, and any of their devices can play it at the same time. `party.py` holds the party, `frontend/src/party/`
shows it.

- **A party is not a session of a user.** Joining pauses the own session, which is there again unchanged after leaving. `PlayerHub` is
  keyed by user throughout, so `PartyHub` stands next to it and shares its lock. A user is in one party at most.
- **The server is the clock.** It says at which moment position 0 of the track is heard (`start_at_ms`), and changes the tracks. No
  device is in charge: any phone may go to sleep or leave. Without a speaker the music pauses.
- **Speakers follow, they never report.** A page measures the clock of the server (`clock.ts`) and corrects itself with small changes of
  the speed or, further away, a jump (`follower.ts`, `PartyPlayer.kt`, `PartySound.swift`). Speakers of a bridge only jump from 0.7 s on, so
  they are less exact. A hidden page keeps to tiny changes of the speed: it may be put to sleep in the middle of one, and the music would run
  away until somebody looks at it again. The delay behind the browser (Bluetooth) cannot be measured, hence the slider per device. A delay that is the same for
  all would not help: it moves everybody and leaves the difference.
- **Matching by ear:** the music waits and every page that is a speaker ticks, each with its own slider. The ticks are an AAC file on the
  timeline of the party (`scripts/tick.sh`), not a generated beep: only what takes the way of the music also fits the music. The
  Android app plays the same file (`res/raw/tick.m4a`). Speakers of a bridge do not tick.
- **`currentTime` of Firefox moves in steps of about 30 ms,** so the upper end of many samples counts, not their average. In a test
  with two browsers on one computer the sound was usually less than 20 ms apart, and up to 65 ms right after a start.
- **In the web app the player store shows the party** (`role: "party"`), so every part of the player works unchanged. The actions of the
  store become commands. They name the entry they mean: two people who skip at once skip one song, and nobody overwrites the queue
  of the others.
- **Tapping a song adds it** behind what others added and before the queue the host started with. It never replaces the queue.
- **Shuffle, repeat and crossfade belong to the party** and begin as the host had them; the own settings stay. There is no smart shuffle, and
  what the host heard lately does not count in the order, only the artists. Shuffle and repeat follow the
  rules of the own queue: what people added keeps its order and is not repeated. Only when nothing else is left it is, otherwise the
  buttons would do nothing in a party that began with an empty queue.
- **The server plans every change of tracks in advance** (`PartyHub._plan`: next entry and overlap), because a speaker that hears of it
  afterwards can neither fade nor go on without a gap. Speakers change by themselves at that moment and ignore the old track the server
  may still name. Speakers of a bridge whose sound the bridge makes itself fade as well. The others cut to the next track, and when there
  are only such ones the party does not overlap at all.
- **Everybody may do everything with the queue and the playback.** Only the host removes people, opens the party for guests and ends it.
  When the host leaves, whoever has been there longest takes over. After 12 hours without music the party ends.
- **Internal or public.** Only invited users see a party; everybody in it may invite. The host can add a link with a QR code. Whoever has it
  gets a small page without an account, also without a name, to search and add songs: at most 5 waiting ones, only the own ones can be removed.
- **A party plays every song that can be found** (`party_songs.py`, decided 2026-12-29), not only those of the library. The song is in the queue
  at once and loads while others play. As long as it loads it is never the next one: the next that is ready plays before it, and it stays the first
  in line. So there is no silence, and nobody waits while music plays. One that cannot be loaded leaves the queue, and who added it reads why.
- **"Play now" is an action of its own,** because a tap only adds the song. The current song goes on until the new one is there. Whoever
  skips meanwhile takes the wish back.
- **These songs are borrowed like those of a radio, but by everybody:** a shared track with `temporary_until`, which all can play and which is
  in no library. It goes 48 hours after it was added, but never while a party or a queue has it. A like, a playlist or an import makes it a normal
  shared song, also for users who import in private, because everybody in the party has it already. Only a private import gets an own copy.
- **The best result of a search is loaded in advance while nothing plays,** the only time somebody would wait: 4 to 5 seconds on a Raspberry Pi.
  All parties together do that 30 times an hour at most, because YouTube counts these requests as well.
- **Private songs from YouTube or SoundCloud get a copy for the party** when their owner adds them, with the same files and without loading. The
  private one stays private. Files the user uploaded cannot be in a party. When a party starts, the borrowed songs of the host's queue come along,
  and what the host imported in private does not: nobody chose it for the others.
- **Guests only name what the server found for them** (`FoundSongs`). With links or titles of their own anybody with the address could load and
  show anything. Their songs last 15 minutes at most, their searches and downloads have a limit per guest and per party, and the host can
  switch the search online off.
- **A play counts for all users in the party,** also when their own device is silent; the server counts.
- **A party survives a restart of the server.** Pages play on meanwhile and stay speakers when they come back within 45 s.
- **The iOS app follows with its own port** (`PartySync.swift`, `PartySound.swift`, see [ios-app.md](ios-app.md)). It does not tick when speakers are
  matched by ear: it is silent meanwhile, and only has the slider.

## 6. Radio (`radio.py`, `radio_rules.py`, `mood.py`)

- **The app plays the song, the server adds the rest.** A browser only starts the sound inside the tap, so the app plays the song at
  once with the context `radio` (its id is the track) and asks for the radio in a second request. The server only touches the queue
  while the session has this context. Whoever plays something else thereby ends the radio, but its songs are still loaded.
- **A user has up to ten radios, but only the one that plays goes on.** They stand among the playlists until the user hides them; a
  switch in the settings (`show_radios`) takes all of them away. A hidden one plays on, comes back when it is started again,
  and is the first to go when there are too many. Starting a radio again replaces the one of the same song.
- **A radio always begins with its song:** on its page, and in the queue when somebody goes on with it. That song is not one of the
  entries, and it is not deleted while the radio exists, even if another radio had only borrowed it. What the user queued plays right
  after it, before the songs of the radio.
- **An app that goes on with a radio puts only what is `ready` into the queue,** and what the user picked (`radio/actions.ts`, `Radio` in
  `Models.kt` and `Models.swift`). Songs of the library that still wait would otherwise play before the new ones. The server notices what
  the app put there (`_take_from_queue`), and the entries are kept in the order they play.
- **Songs go to the end of the context, not to what the user queued,** which stays first. Only the server applies this rule
  (`queue_rules.extend_context`), so the apps have no copy and `queue-cases.json` no case of it. It also drops what played long ago.
- **All songs of the list are loaded at once** (decided 2026-12-28, before it were three in advance), also while the radio is paused or
  something else plays. That costs downloads nobody hears. Songs that were deleted after 48 hours only come back when somebody listens
  to the radio again, otherwise they would be loaded forever.
- **The next songs do not wait for the others.** The first three of a radio that plays go before everything like single songs, the
  others after the single songs of all users. The radios of a user load one after the other: the one that plays, then the last one started.
- **Only three songs stand in the queue in advance, and those that are there may overtake.** With more of them, skipping could not move
  the later songs any more. While songs are loading, one that is there always follows the current one, even if it was suggested later.
  If the queue ends all the same, the music goes on by itself when the next song arrives.
- **An own file has no id that YouTube knows,** so its song is searched first, with the rules of the Spotify matches. Without a good
  match only the songs of the library that go with it are asked for, and without those there is no radio: one for another song would be
  worse. Private files are never searched, because their titles would leave the server.
- **YouTube is asked for several songs, not only for the first one** (since 2026-12-25). About a little known remix it knows nothing: the radio of
  a sad techno edit was full of party remixes. So it is also asked for the radios of three songs of the library that go with the
  first one, and of the last two that the user heard in this radio. What several of them suggest comes first. The first song counts most,
  but little if it has no album (then YouTube Music hardly knows it) or if the user chose another mood.
- **Spotify is one more source, never a condition** (`spotify_suggestions.py`, since 2026-12-28). Its radios are asked for the first song, the
  song of the library that goes with it best, and the one heard last. What YouTube Music suggests as well only gets a better place, because
  the names are compared without a request. Of the others the best ten per page are searched for on YouTube Music, where all songs come from.
- **A song only counts as the same with the same version** (`radio_rules.is_same_recording`): the first hit for the techno remix of a piano
  piece is the piano piece, and its radio would be classical music. Without a sure match Spotify is left out.
- **When Spotify does not answer, nobody notices.** After an error it is not asked for ten minutes, then for twice as long each time, so
  a radio never waits for it again and again. Only the log says so. Nothing in the apps names it as the source.
- **Sound alone is not enough for that.** The fingerprints of MuQ-MuLan hear the genre: next to sad techno they put party techno, too. Two
  directions among the same fingerprints, happy to sad and calm to hard, tell the mood apart. They are made of texts once
  (`scripts/mood-axes.py`) and are part of the code, so the server loads no model for them. The genre stays first, because with more
  weight on the mood sad techno became dark rap. The vectors of the descriptions did not help: next to the sad song they put a party song.
- **Radio songs are not analyzed before they play.** That would need a computer that always runs (decided 2026-12-25). So their mood is only as
  good as the songs YouTube was asked for. Songs of the library are known, and what sounds like something else is left out.
- **Skipping works through where a song came from,** because nobody has listened to it: songs of the same artist and of the same source
  move back, and after a song that was heard forward. After three skipped songs in a row, and after another mood was chosen,
  all that is not in the queue is replaced. What is in the queue already leaves it only when the first new song is there, so there is no silence.
- **A mood can only be chosen when an analyzer knows the first song** and at least 30 others. Otherwise the apps do not show the choice.
- **What users uploaded to YouTube is left out:** there the uploader stands in the place of the artist.
- **The same title counts as the same song,** also by another artist: a cover cannot be told from another song with this name.
- **The same hits come back in every second radio,** hence everything that was heard or skipped in one stays away for 14 days, not only
  what was skipped.
- **When YouTube blocks,** songs that sound alike play instead, or else songs of the artist and liked ones. The page says so.
- **A song counts as skipped when the user goes on before it counts as heard.** Pauses, errors, another device and another playlist say
  nothing. It is remembered by the id of the video, because the track is usually deleted soon.
- **Jobs load the songs like imports,** so they share the pace, the retries and the recovery after a restart. No list shows these jobs,
  and they are deleted when they are done.
- **By itself a radio gets 125 songs long, then it ends** (decided 2026-12-28, before it went on up to 300). Songs that replace others after
  skipping count, too. Only "More songs" and another mood go beyond the limit. What was deleted after 48 hours is not in the list any more
  and makes room.
- **"More songs" adds one more round to the list,** as often as the user likes and also while the radio does not play. It looks through more
  pages than the radio does by itself and does not wait for the pause after an error.
- **"Keep all" and "Make a playlist" mean the whole list,** also what was skipped and what is only suggested (decided 2026-12-24). The missing
  songs become one normal import, visible among the downloads, and the entries of the radio point to its tracks: the radio plays
  them as they arrive and loads none twice. The worker takes these imports before albums and playlists, otherwise a radio that plays
  would fall silent behind a large one. The playlist is a copy; the radio stays.
- **A song that is kept while the library has the same one stays private.** Joining the two would exchange the track that is playing.
- **In lists `in_library` instead of `visible_to`:** a borrowed song may be played, liked and opened, but nobody has it.
- **All apps begin a radio the same way** (`startRadio` in `store.ts`, `QueueRules.kt` and `QueueRules.swift`, cases in
  `queue-cases.json`): the song goes on when it plays already, and what the user queued stays. The server has no copy of this rule.

### Explore page and lists (`explore.py`, `follow.py`)

- **YouTube Music is asked for the radios of six songs the user heard or liked lately,** one of each artist, others every day, and Spotify for
  three of them. Of each radio one song is taken in turn. As one list by rank, as in a radio, the page was full of the greatest hits, because
  songs of different kinds have only those in common.
- **The page stays the same for a day** (UTC) and is stored, because making it takes 25 to 30 requests and some seconds. It is made when somebody
  opens it, and prepared by the hourly tick for those who did in the last two weeks. For all others nothing is asked. Songs and artists
  come back only when nothing else is left, those from the longest ago first.
- **What the user likes is one number per song** (`taste.py`): plays and likes here, and what an imported history says. A play counts half after six months, but
  never less than 0.15 of a new one, otherwise the history of years would mean nothing. The root of it keeps a song that ran a hundred times from
  standing for all others.
- **A history is kept by months, not by plays** (`HeardSong.months`). That is enough for the taste and says less about somebody. The larger number of a month counts, so files that
  overlap and the same file again change nothing. A song that is in the library is in there as well and in `PlayHistory`: `taste.py` takes the larger number here, too.
- **Own files and songs heard elsewhere are searched for once on YouTube Music,** to ask for what goes with them. Private files never, because their titles would leave the server.
- **The mixes follow from the radios of 16 songs of the user:** songs whose radios name the same artists belong together. That needs no genres, no analyzer
  and no request besides the ones for the new songs. Groups that have nothing in common never become one mix, even if there are more than four; then the ones
  the user hears most tend to have their turn. The numbers in `explore_lists.py` were measured with 20 artists of five genres.
- **The lists are made after the page,** which nobody should wait for. Trouble with them only means that they are missing for a while.
- **An import of a history throws away what was made today,** and what is being made right now (`renew`): the user looks at the page to see the difference.
- **A song of the library plays at once,** the app only tells the server what follows it (`/api/instant/then`). `then` names songs of the library by their ids, because own files
  have no video.
- **The apps hear with the topic `radio` that it is there.** A topic of its own would be unknown to older apps. In case it gets lost they
  ask every five seconds.
- **A mix is the radio of a playlist, not the playlist** (`YtMusicClient.mix`). Without an account the playlists for moods and genres contain
  the music videos, with intros and without albums; their radio has the recordings of the albums. It brings others every time, so the
  answer is kept for twelve hours. Playlists that users of YouTube Music made are left out.
- **The server puts the next songs into the queue,** so that it works on every device and speaker, also when the app sleeps. The app plays the tapped song
  with the context `explore` and the id of its track, and sends the rest of the list with the request for it (`then`). As long as the
  session has this context and plays, the server goes on. While the shuffle is on, it draws from the rest.
- **Clearing the queue ends the list.** The server only sees that all songs it had added are gone without having played. A single one that is taken
  out does not end it, as long as another one is there.
- **The lists are only in memory.** After a restart of the server the music ends with what is in the queue.
- **Apps can be newer than the server:** without `can_explore` in `/api/auth/me` they play a song of an album alone, and without `explore_covers`
  in the answer for the home page they show no card.

## 7. Bridge (`bridge/`)

The server cannot reach the speakers, and the speakers know neither the login nor a VPN. The bridge runs at home, connects
**outwards** and passes the audio on under secret, expiring addresses.

- Every `load` has a new `play_id`; reports with an old one are ignored, so a late "ended" cannot skip a track. For some seconds after a
  command contradicting reports are ignored as well.
- The active speaker and its `play_id` are in the database: music on a speaker survives a restart of the server.
- **The server names the next track in advance** (`next`, `OutputHub._offer_next`), with a `play_id` of its own, and names another one when the queue
  changes. The speaker goes on by itself, and the first report with the new `play_id` tells the server that the session is there now.
  When the user did something in the same moment, the session is right: the speaker gets the track it should play. A speaker that does not go
  on reports "ended" as before. Bridges say which outputs can do it (`follows`, `fades`), so old and new ones fit together.
- **Only `local` and `snapcast` can crossfade,** because there the bridge makes the sound (`mixer.py`): it decodes both tracks and sends one
  continuous stream. The end of a track is only known once it is decoded, therefore it decodes 20 s ahead. It also cuts off the silence with
  which AAC fills its last frame. Without a crossfade there is no gap at all.
- **Chromecast, Sonos and DLNA load the next track themselves** (a queue of two, `SetNextAVTransportURI`). How short the gap gets depends on the device.
- **Speakers may be in several accounts, and one that plays for somebody else is only taken after a question** (`take` of a transfer,
  `speaker_in_use`). The other one loses only this speaker and goes on with the rest of a group. Apps from before 2026-12-28 do not ask
  and take it as before. Paused music needs no question.
- **Several speakers at once only exist with Snapcast** (`groups`, `group_key`), because snapserver keeps them in sync; everything else
  would be heard as an echo in the same room. One of them is the active target and gets all commands, the others are named in `members`. When it
  leaves the group, the next one loads the track at the same place, which makes a short pause. Parties use the same groups.
- **Exactly the chosen speakers play:** the bridge takes a speaker out of a group of snapserver and puts the groups back afterwards, with their
  stream and name, unless somebody changed them meanwhile. Servers that name no `members` still play in whole groups. Groups of
  Chromecast, Sonos and DLNA are the ones made in the speaker's own app.
- Volume normalization only for `local` and `snapcast`: elsewhere it would move the real volume of the speaker with every track.
- Audio addresses end in `.m4a` with `audio/mp4`, because some speakers judge by the ending. DLNA devices that do not list it get MP3.
- **Snapcast:** every playing speaker gets its own stream, so different people hear different music. ffmpeg decodes and the bridge sets the
  pace, because snapserver reads far ahead when it can. The position is what is heard, so a change of tracks is reported later than it is sent.
- **A FIFO instead of TCP is only an option** (`SNAPSERVER_FIFO`): it needs the same computer and a shared folder, but no way through Docker
  networks and firewalls. Streams are added and removed as with TCP, so everyone still hears different music without fixed entries in
  `snapserver.conf`. `snapserver` makes the file, so the bridge notices a folder that is not shared.

## 8. Desktop app (`desktop/`)

An Electron window around the web app of the server, which knows nothing about it except `window.homejamDesktop`. That interface exists
only on pages of the server, and the main process checks the sender of every message. Closing the window only hides it, so the computer stays
a device; quitting gives the device up at once. When Windows shuts down there may be no time for that, and the server notices the closed
stream instead.

**Updates for Linux** come from the latest release on GitHub, not from the own server like the Android app: pacman cannot log in, and
Android checks a signature, while the updater of the AppImage only checks a hash from the same place. Whoever controls the account on GitHub
can therefore change the AppImage, but not the pacman package, whose key is only on the computer that publishes. Most changes need no update,
because the window shows the web app of the server.

- **The pacman package never updates itself.** It would have to ask for the password and go around the signatures of pacman.
- **The AppImage replaces its file only when it quits,** so no music stops, and keeps its name, so autostart still finds it.

**CDs** (`cd.ts`, Linux only) are read with `cd-paranoia` and packed with `flac`, as programs of their own. The page asks for one song after the other,
gives the tags and the cover along and uploads the file (`cd/ripper.ts`), so the main process needs no login. It
never takes a path or a device from the page.

- **`cd-paranoia -X` gives up at a skipped sector,** and the length of the file has to fit the table of contents. A song is right or missing.
- **pacman installs the programs for its package, the AppImage brings its own,** built static from pinned sources (`tools/Dockerfile`):
  those of a distribution may need a newer processor or C library.
- **`HOMEJAM_CD=/path/disc.cue`** reads the image of a CD instead of a drive, to try everything without one.

## 9. Android app (`android/`)

Native: Kotlin, Compose and Media3 (decided 2026-12-23; before, it was a WebView around the web app). What is needed every day is in the app.
The review of Spotify imports, uploads, cutting, the admin area, invites and the pairing of speakers stay in the web app, and the app opens
the browser for them.

- **`App` lives as long as the process, `Account` as long as the login, the window only shows them.** So there is one session with the server
  (`PlayerSync`), no matter whether the window is open; nothing is handed over.
- **The player has the whole queue** (`PlayerCore`), so that Media3 changes tracks without a gap and also while the phone sleeps.
  `PlayerEngine` keeps it and the session the same: a change of the session is played, and "the track is over" becomes an action of the session.
  Which track comes next is decided only by `QueueRules`. When that is another one than Media3 took, the player follows.
- **Songs are asked for in pieces of 256 KB** (`PieceDataSource`). The player stops reading when it has enough, but the rest of an open answer comes in
  anyway, with HTTP/2 up to 16 MB. Every skipped song cost all of its data that way. In a test with five songs it was 28.6 MB before and 9.1 MB after.
- **The buttons of the notification and of headphones are actions of the session,** so they also work in a party. What the system does (a
  call, another app, unplugged headphones) is told apart from them: after a call the music goes on by itself.
- **In a party** the player also has the whole queue and changes tracks by itself; `PartyPlayer` compares its position with the clock of the server
  ten times a second. Below 250 ms it plays 2 % faster or slower for a while, above that it jumps. It learns how long this phone needs from "play" to the
  sound. In the emulator it was mostly less than 15 ms off.
- **Paused in the background** the app stays a device for ten minutes, like the notification. Then it closes the
  stream and says goodbye. When it only showed another device it does so after 8 s, but `sleeping`, so that it is in the list for
  ten minutes as well. Swiping the paused app away removes it at once.
- **The volume** is one of the app, multiplied with the one of the phone, so that other devices can set it. While another device plays, the
  buttons of the phone set the volume of that one.
- **The colors change only while drawing.** Every cover fades the whole app for 700 ms; if the interface read the colors while composing, it would be
  composed again for every frame. So text, icons and grounds come from `ui/Components.kt`, not from Material.
- **Gestures** (`ui/Gestures.kt`): a swipe begins only when the finger clearly moves that way, so lists scroll without swiping their rows. A node with a
  gesture must not disappear while it is touched: Compose then also ends the touches of everything in it.
- The downloads have the format that the web app wrote for the old shell (`state.json`).
- The login is a token of its own (`ba_…`) in the private storage of the app, which is in no backup. It goes only to the own server, and no
  redirects are followed.

- **Updates come from the own server** (`update/AppUpdate.kt`, `api/apps.py`): the app talks to nobody else, and server and app fit together. The
  system installs only what has the package and the key of the installed app, so a wrong file on the server does no harm. The app asks for
  the newest version again right before it loads: the file may have changed since the hint appeared. From Android 12 on the system
  usually installs without a question, but not always, so its question has to work as well.

### Ringtone

- **A ringtone is a file of its own** in `Ringtones/Homejam` of the phone (`ringtone/Ringtones.kt`), so it rings without the server and
  can also be picked for a single contact. The app never deletes one, because it cannot know who still uses it.
- **Only from Android 10 on:** before that an app needs access to all files of the user to put one there. Changing the ringtone needs a
  permission that only a page of the system settings gives; the app goes on by itself when the user comes back from there.
- The part is cut on the phone by copying the packets of the audio, so it also works with a download and without a connection.

### Changing the server

Settings → Account in every app. Android and iOS delete their downloads and the last session once another server is connected, because ids
of users, tracks and playlists mean something else there. The web app belongs to its server, so there it only opens the address of the other
one: it cannot check it first (the page may talk only to its own server), and an installed PWA keeps starting with the old one.

## 10. Search by sound (`sound.py`, `analyzer/`)

- **Two models, because they are good at different things** (compared on 2026-12-23 with 200 songs and 20 texts in German and English):
  MuQ-MuLan hears genre and instruments; MOSS-Music writes a card about the song with mood, lyrics and fitting situations, and
  Qwen3-Embedding compares the card with the search text. Alone the cards are worse at genres, and alone MuQ-MuLan is weak
  at texts like "driving alone at night in the rain". Without a graphics card there is only the first one.
- **Not taken:** CLaMP 3 (understands German less well), `larger_clap_music` (its published weights give every text the same vector), and
  larger embedding models that were not clearly better. MUUNE looked best on paper, but has no published weights.
- **MuQ-MuLan is only licensed for non-commercial use** (CC-BY-NC 4.0). MOSS-Music and Qwen3-Embedding are under Apache 2.0.
- **A fingerprint belongs to the audio (`youtube_id`), not to the track.** So a cut or a new source is analyzed again by itself, and the same
  song in private and shared is analyzed once.
- **The analyzer always calls.** It reserves some songs for ten minutes. Reservations are only in memory, and it gets its own ones
  back: killing either side costs at most the song it was at. A result that comes twice or late replaces the first.
- **The next songs load while the model listens** (`ahead.py`), also from one request for work to the next: the analyzer asks again while two songs
  are left, and gets them back together with new ones.
- **New songs first, and the quick model before the slow one,** so that a new song is found within a minute while the cards of an old library
  take a night. A full graphics card only delays; it is not a failure of the song.
- **The server compares by standard scores among the songs the user sees.** The cosines of the two models have different ranges, so they cannot be
  added directly; and a score that knew the private songs of others would tell something about them.
- **The halves for search texts come from the analyzer** as ONNX files with 8 bits, because making them needs PyTorch and many GB. They
  run in a process of their own (`text_worker.py`) that ends after ten minutes without a search. That gives the memory back (1.7 GB), keeps
  the computing behind the music, and a processor that cannot run them takes down only the search. They need no AVX2 (tried in an emulated
  Ivy Bridge).
- **onnxruntime reports to Microsoft by default.** `ORT_DISABLE_TELEMETRY` has to be in the environment before it is loaded; its own function
  comes too late. Whoever starts it somewhere else has to do the same.
- **A model is a key with a version.** After a change the old fingerprints stay in use until the new model knows the same songs and has its text
  half. Vectors of different models are never compared.
- **Everybody who sees a song can read its description and write another one** ("Edit" → "Analysis", `descriptions.py`), because the one of the
  analyzer is sometimes wrong. A text of a user counts until it is taken back, also after a new analysis. It belongs to the track and not to
  the audio like a fingerprint: somebody else may have the same audio in private.
- **The server turns the text of a user into a vector itself,** in the background after the change, with the half for search texts. While that is
  missing the text waits, and the next search by sound tries again. The descriptions only count once an analyzer has described a song.
- The description of the analyzer is kept because it takes hours to make: another text model could use it again.
- The code of MOSS-Music is copied into the analyzer from its repository. The copy next to its weights computes something else.

## 11. Nodes (`nodes.py`, `node_backup.py`, `node/`)

Decided on 2026-12-28: backups in several places that belong to other people as well. Next step: [folders of nodes](plans/nodes.md).

- **The node always calls,** like bridges and analyzers. The server sends requests through the event stream, and the node fetches the body or
  brings the answer with a request of its own (`NodeHub`). One more round trip does not matter with packs of 16 MB, and plain HTTP goes
  through every proxy.
- **restic, and not a format of our own:** encryption, versions, checks, and everybody can read a backup without Homejam. It runs next to the server and
  talks to `node_repository.py`, which speaks its REST protocol on a socket only the user of the server can open.
- **Each node holds an independent restic repository.** One node and the key can restore everything in its snapshots. Operators
  choose which music folders to include. Offloaded songs and excluded copies still depend on the nodes that hold the audio.
- **The node does not trust the server.** It never replaces a file, compares every file with its name, which is its hash, and keeps deleted ones for 30 days.
  It cannot know whether a deletion is right, because it cannot read anything. Only locks are deleted at once. The days count while the node runs
  (`Store._grow_older`), because a Raspberry Pi has no clock of its own.
- **The server does not trust the node.** Names from a node are checked before restic sees them, and restic notices every changed byte. Only key files are
  read before anybody can tell who wrote them, and they say how much memory they need: `node_repository.is_harmless_key` refuses the greedy ones.
- **A pause ends restic.** `repair index` finds what was uploaded, so a pause, a lost line and a restart are the same thing and may last for days.
  Stopping the process instead (`SIGSTOP`) would keep its memory, a lock and open requests.
- **What an admin wants is in the database** (`wanted`, `paused_at`, `skip_until`, `ending`), and `_claim` chooses the next backup in one transaction with
  it. In memory a pause could come a moment too late, and a restart forgot what was waiting.
- **The event loop never waits for the database.** It sends the music, and only one writes at a time: everything of the backups that writes runs in threads.
- **An incomplete backup is no copy.** It has a tag in restic, and nothing older goes until there is a complete one. A chosen music folder that is
  not there, or has no song any more, makes a backup incomplete: Docker shows an empty folder for a disk that is not mounted. Then the backup gets
  the tag from the beginning. Bringing it back puts the newest one together with older ones, back to the last complete one.
- **The limit is ours and not the one of restic,** so it can change while a backup runs.
- **An empty folder is no new beginning** when there was a backup before: more likely the disk is not mounted.
- **The backups begin when the admin has confirmed the key,** and the database keeps its fingerprint: a key that is gone is asked for and never replaced
  in silence. It lies in the data folder, in clear text like everything else there: it protects
  against whoever has the node, not against whoever has the server.
- **One backup at a time,** with two processor cores and a small heap: 130 MB of memory for 30 GB of music instead of 425 MB, and still faster than any line.
- **Slow means slower than usual,** by the median of three values against the last two weeks. A fixed limit would always warn about a Raspberry Pi
  behind DSL. During a backup nothing is measured.
- **A restore is prepared next to the data and then moved into place** (`restore.py`). What was there is only renamed, and every step can be repeated.
- **Warnings are only for admins and only in the web app,** decided by the user: no mail, no push.

### Loading music through nodes (`sources.py`, `node_loading.py`, `loading.py` in `node/`)

Decided on 2026-12-29: a family of twelve people should not wait for one internet line, which YouTube allows about 300 songs per hour.

- **Limits belong to a line, and a line to a place** (`Line`): pace, pause after a block, and the count of catalog requests. The place is what
  the admin wrote, because nothing else tells it for sure: a node in the VPN may stand anywhere. Nodes without a place share the line of
  the server. They allow no song more, but take work off it.
- **A song goes to whoever has it soonest** (`Sources._best`): the wait for the pace plus how long songs took there lately. Nobody has to weigh
  nodes by hand, and a slow line gets less by itself.
- **The node loads and measures, the server decides.** The node runs yt-dlp and measures the loudness, the slowest step on a Raspberry Pi. What an
  error means, which client is asked and how a catalog page is read stays on the server, so a change of YouTube Music needs no new nodes.
  An old yt-dlp on a node does: after three songs that only the server could load it gets none for six hours, and admins are told.
- **A node never costs a song.** What it cannot do the server does. While the server is blocked, such a song waits for the end of the block
  (`ServerBlocked`), and only what the server itself tried counts as an attempt: a line of a node may come and go every minute. The word of a node is
  enough only for `CERTAIN_CODES`, and for a radio, which takes another song instead.
  The worker stops (`Brake` in `worker.py`) only when every line is blocked, and goes on as soon as one is free, also that of the server.
- **After a block of its line the server is asked first,** and not a node beside it. YouTube may block only the node, which would then block the line
  again and again. After three times in which the server could load and the node could not, the node gets no songs for six hours.
- **Everything a node does has an end** (`SONG_S`, `QUESTION_S`), because it also says that it is still at it when yt-dlp hangs.
- **YouTube Music and Spotify are asked by the server first,** because its way is the shortest. With more than about 20 requests in some minutes all
  lines get the same. The next page of a list comes over the line of the first one: its visitor id was made there. Spotify stays
  with one line for longer, because its token was made there.
- **No tunnel for the server.** A general proxy on the node would be less code, but whoever takes over the server would be in the network of everybody
  who runs a node. The node only knows addresses of songs, four hosts and six headers, and it follows no redirect.
- **The cookies of the server never go to a node:** YouTube counts guests by them as well, and those of an account would be in strange hands. Every node keeps a guest of its own next to the backups.
- **A node can send a wrong song,** and nobody notices. It cannot send more than that: names of files are made by the server, sizes are limited, and
  ffmpeg opens them like uploads. It sees what is loaded and searched, but not for whom. So both sides have a switch, `LOAD_MUSIC` on the node
  and the one in the admin area.
- **Songs above 100 MB are loaded by the server,** because on the node they lie in memory until they are sent.

### Songs on nodes (`node_music.py`, `uplink.py`, `music.py` and `delivery.py` in `node/`)

Decided on 2026-12-29: friends share disks and lines, and the server stays the only one who decides. Its upload is 13 Mbit/s, enough for eleven lossless
listeners. Moving the server to a faster line was no option.

- **Playable copies are separate from encrypted backups.** A player cannot read restic packs. An admin can let the node keep the stream
  files separately and exclude songs with such copies from the encrypted backup to save space.
- **Not encrypted.** A node should be easy to use with another server, and the files without Homejam. So private songs never go there, and whoever runs a
  node decides what it takes. The id is in the name of the file: the folder needs no index that could be lost.
- **Byte by byte what the server sends,** without tags. A player may get one part of a song from a node and the next one from the server.
- **Copies count by place,** and only of nodes that were there in the last seven days. A copy only makes room for a more important one
  (`node_music.plan`), so files do not wander with every play. A list of songs that is empty deletes nothing: that is a server set up anew.
- **No side deletes the last copy.** A node only gives up a file that must make room or became private while the server has it (`_has`: AAC alone is not enough
  for a lossless song), and the server only one that enough nodes have. Both hold `DELETING` meanwhile. So `make_private` fetches the song before, and
  `_withdraw` asks for it once more.
- **The first copy may travel on a disk** (`node_disk.py`, `fill.py` in `node/`, decided 2026-12-31): 600 GB take a week over the line of a home. It needs no
  protocol. The disk has the files a node keeps, and a node says what it has with every new connection. So a disk can also become the folder of a node.
  The checksums in `homejam-songs.jsonl` are compared while copying, because nobody notices a damaged song later. For the server these files are like
  those of another server: it uses them, but does not delete them when it no longer has the song. Songs that became private go at the next connection.
  The disk may have been in strange hands: nothing follows a link on it, and `fill.py` never replaces a song that the node has. Every line of the list
  names the server that wrote it (`disk_server`), because songs that became private or were deleted leave the disk, and files of others must not.
  The node goes on while `fill.py` copies: both write into the folder under one lock and note every song in `.arrived`, where the other one looks first.
- **A disk that is away is no empty disk.** The node then answers with an error instead of an empty list, and the server keeps what it knows about the
  songs there for as long as those of a node that is away.
- **Moving songs away from the server is opt-in** (`Copies.make_room`). Uploads need copies in two other places, other songs in one.
  This can delete server-managed originals as well as streams, but only where a node has the same audio, without the tags. Of an uploaded MP3 or Opus file it
  has only an AAC copy, so that original stays and only the AAC file goes. Private tracks, cuts and files in read-only music folders stay in place.
  "Convert all songs in advance" leaves out what was moved, otherwise every round would fetch it again.
- **Use `Copies.audio` for listeners and `Copies.path` for ffmpeg.** The server can read an existing AAC track, make it on demand,
  recover it from a node or download it again. The view sent to listeners omits private tags and pictures.
- **The way to a node is a redirect with a signed address** (`direct=1`), and the players come back to the server when it breaks. The address is the
  same for six hours, so that a browser may keep what it has. The key for it is made by the server and lives in both databases and nowhere else.
- **The login never reaches a node.** Browsers and OkHttp leave it out at another host. Nobody could tell for the player of iOS, so that app
  asks for the address before (`/direct`) and opens it without the login. Background downloads of iOS follow redirects by themselves, so they do not ask for one.
- **The server itself tests the address of a node,** over IPv4 and only at public addresses: whoever runs the node chose it, and it must not lead
  into the network of the server.
- **Listeners reserve, everything else waits** (`Uplink`). Measuring would not work: a player takes a whole song in seconds and is quiet afterwards.
  A lossless song that finds no room is refused, which all players answer by asking for AAC. That rule was there before.
- **At home nothing counts.** Whoever has a private address does not use the line.
- **Every device chooses its first source for itself** (`prefer`, decided on 2026-12-29): which line is good depends on where a device is, and not on the user. It
  is a wish and no rule, `_way_to_node` in `api/tracks.py` lets the others step in. At home only a node that was asked for by name counts. The iOS app
  lets a tapped song wait for the way only when a node was chosen, because the question costs a moment; otherwise the first song comes from the server.
- **`/api/auth/me` says whether there is a node that delivers** (`direct_songs`). Without one no player asks for it, and nothing is different.
- **The page names the nodes that songs may come from** in its Content-Security-Policy, and not all addresses, because that would also open a way out for
  whatever gets into the page. So the service worker takes pages from the server first and its own only after three seconds or without a connection
  (`pwaCaching.ts`). A page that does not allow a node notices it at the first song and asks for none until it is loaded again (`direct.ts`).
- **A browser does not say who refused a song,** the server or a node. So the web app tries AAC over the same way before it blames the node.

## 12. Not yet tried on real devices

- Explore page: on an iPhone, on a real Android phone, and how long it takes to make on the Raspberry Pi.
- Lists of the explore page: the iOS views were never compiled, and nobody has looked at them in the Android app. The history of a real Spotify account.
- Search results that play at once: in Safari on an iPhone as the very first sound after opening the app, and in the iOS app.
- iPhone: controlling with the screen locked, commands in the background, transfer to an iPhone, waking up after 5 minutes of lock.
- Chromecast, Sonos and DLNA: play, seek, volume, groups, takeover by the speaker's own app, and whether they go on to the next track by
  themselves. Snapcast and the local output were measured with a real snapserver and mpv, not on a Raspberry Pi.
- Offline mode: Android and iOS, especially switching it on while a song that is not downloaded plays.
- Nodes that send songs: a real node behind a router with its own domain, over mobile data, and iOS with its player.
- Android phone: everything beyond the emulator, especially how the gestures and their vibration feel, Bluetooth, crossfade, and switching
  between Wi-Fi and mobile data.
- Several Snapcast speakers at once and the question before taking one, on phones. The bridge was tried with a real snapserver and three clients.
- Parties: two real devices in one room, Bluetooth, an iPhone as a speaker, a phone with the screen locked, speakers of a bridge.
- Search by sound: time and memory on the real server, a library of thousands of songs, the analyzer in Docker with a graphics card.
- Android: a song as the ringtone, also on phones whose maker changed the settings, and its preview while music plays.
- Radio: two hours without a break on the real server, also with a locked phone, and whether YouTube puts up with it.
- Windows: the desktop app ran only in Wine. Tray, media keys, sound, shutdown and an update while the app runs are open.
- CDs: a real drive, scratched discs, and discs with data after the music. Tested with images only.
- Desktop app for Linux: the first real update from GitHub, with pacman and with the AppImage.
