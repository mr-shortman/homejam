---
title: Bring your Spotify playlists
description: Homejam finds the songs on YouTube Music, you check the matches.
also: spotify import, move from spotify, transfer playlist, switch from spotify, liked songs spotify, csv
---
Homejam does not take audio from Spotify. It reads the list of songs and looks for each one on YouTube Music.

For [radio](radio), [Explore](explore) and [similar artists](search#albums), the server can also ask Spotify for suggestions. No Spotify login or playlist import is required.

## With a link {#link}
::also public playlist, artist link, share link

1. In Spotify: Share → Copy link to playlist. The playlist has to be public.
2. Paste the link into the search of Homejam and import it.
3. Wait until all songs have been searched. That takes about three seconds per song, and you can close the page meanwhile.
4. Review the matches (below) and start the import.

A link brings at most **500 songs**. For longer or private playlists and for your Liked Songs use a CSV file.

## With a CSV file {#csv}
::also private playlist, liked songs, exportify, more than 500, export

1. Open [Exportify](https://exportify.net) in the browser, log in to Spotify and export the playlist. You get a `.csv` file.
2. In Homejam: [[Library → New → Import from another app]], then [[Choose a file]].

A file has no limit on songs, and the dates at which you added them stay. Every CSV with columns for title and artist works. Songs that are in the library already are in the playlist at once, the others after your review.

**Everything at once:** ask Spotify for [your data](https://www.spotify.com/account/privacy/). The ZIP archive that arrives some days later has all your playlists, liked songs and what you heard. [Import it](import-export#import) the same way.

## Review the matches {#review}
::also check matches, wrong song, score, no match, candidates, remix instead of original

[[Downloads → Review]] shows every song with the best match and a mark:

| Mark | Meaning |
|---|---|
| [[Good]] | Title, artist and length fit. Nothing to do |
| [[Check]] | Probably right. Listen or compare |
| [[Poor]] | Probably wrong, or nothing was found |
| [[Known match]] | Somebody on this server confirmed this one before |

The filter [[Needs attention]] shows only what you should look at. Open a song to choose another match, search with other words, or paste a YouTube link. [[Don't import this track]] leaves it out. Remixes, covers and live versions lose points when the name on Spotify does not mention them.

Then press the button with the number of songs. You get a playlist with the same name, and the songs load one after another.

:::note It is a copy
Changes on Spotify do not arrive later. Import the playlist again for that: songs that are there already are not loaded twice.
:::

## Not found or not readable {#problems}
::also spotify_unavailable, spotify does not work, cannot read playlist, private playlist error

- **"Spotify does not know this playlist or it is private."** Make it public in Spotify, or use a CSV file.
- **"Spotify could not be read."** Spotify changed something. Update the server, and take a CSV file until then. Whoever runs the server can also set [new query hashes](configuration#sources).
