---
title: Your first evening
description: From nothing to the first song on your phone.
also: getting started, begin, first steps, tutorial, beginner
---
This is the short way. Every step links to the page with the details.

1. **Install the server.** On a Linux computer that is always on:

   ```sh
   curl -fsSLO https://raw.githubusercontent.com/mr-shortman/homejam/main/setup.sh
   bash setup.sh
   ```

   Answer the questions. When you are unsure, take what is suggested. [More about the installation](server)

2. **Log in.** Open the address that the script shows at the end, with the account you just created. This first account is the admin.

3. **Play your first song.** Search for a title and tap it under [[On YouTube Music]]. Tap the **plus** next to it to keep it in your library. [More about searching](search)

4. **Bring your playlists.** Paste the link of a public Spotify playlist into the search. Homejam finds the songs, you check the matches. [More about Spotify](spotify)

5. **Put it on your phone.** `./setup.sh apps` shows a QR code. [More about the apps](apps)

6. **Invite somebody.** [[Settings → Admin → Users and invites → Create invite]] makes a link for exactly one account. [More about accounts](accounts)

:::tip Do this in the first week
Set up a [backup](backup) on another disk or computer. The daily database snapshots in the data folder leave out the music.
:::

## Seven things that are easy to miss {#tips}
::also tips, tricks, hidden features, good to know

- **Paste a link anywhere** in the web app, outside of a text field, and the import opens with it.
- **Drop music files** onto the window to upload them.
- **Swipe a song to the right** on the phone to put it into the queue.
- **Press shuffle twice** in a playlist, and [songs that go with it](player#smart-shuffle) are mixed in.
- **Like an artist**, and their [new releases](home#subscribe) download by themselves.
- **Right-click** a song or a playlist on the computer for its menu.
- **Describe a feeling** instead of a name: the switch [[By sound]] on the search page finds "calm guitar at a campfire".
