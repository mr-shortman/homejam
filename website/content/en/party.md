---
title: Parties
description: Everybody shares one queue, and every device can be a speaker.
also: listen together, group session, jam, guests, friends, multiroom, shared queue
---
Start a party from the list of devices: the device button at the player, then [[Start a party]]. It begins with your queue. When it ends, your own queue is back unchanged.

![A party with its queue and people](party)

## Who can join? {#who}
::also invite friends, internal, public party, host

- **[[Only invited people]]:** you choose users of this server under [[Invite people]]. They see the invitation in their app.
- **[[Also guests with the link]]:** everybody with the link or QR code, without an account. You can change this later.

Members with an account can invite other users, add songs, skip and rearrange the queue. Only the host removes people, opens the party to guests and ends it. If the host leaves, the longest-standing member takes over.

## Add a song from the web {#online}
::also party online search, youtube, soundcloud, play now, loading, song skipped, party queue

Tap a [search result](search#song) or a song in [Explore](explore) to add just that song, even from an album. It appears in the queue right away. While it loads, the next ready song can go first. If the download fails, the song leaves the queue and whoever added it sees why. The party queue holds up to 1000 upcoming songs.

To change the music now, use the play button beside an online result or [[Play now for everybody]] in a song's menu. The current song plays until the new one is ready. Skipping in the meantime cancels that request.

New songs are on loan to the party for about **48 hours** and stay while queued. A like, [[Keep]] or adding one to a playlist makes it a **shared** library song even if you normally import privately. A separate private import gives you your own copy.

## Guests without an account {#guests}
::also qr code, party link, guest page, five songs, restrict guests, library only

Open [[Show link and QR code]]. Up to **100 guests** can join. Each sees what's playing, can have **5 songs waiting** and can remove their own requests. The guest page has no audio or playback controls.

By default guests can search the shared library, YouTube Music, YouTube and SoundCloud. They can pick online results up to **15 minutes** long. The server may prepare the first result while nothing is playing. Turn off [[Guests can add any song]] in the party panel to limit guests to the shared library.

[[New link]] invalidates the old link. Guests must be able to reach your server. A [domain](access#domain) lets people outside your Tailscale network join.

## Where the music plays {#speakers}
::also party speakers, several phones at once, synchronous playback, play on all devices

Under [[Speakers]] switch on one device or several: phones, computers and [speakers at home](speakers) of everybody in the party. They all play in time. Without a speaker the music pauses.

## A device is out of time {#sync}
::also echo, delay, bluetooth delay, synchronize, sound delay, latency, match by ear

Bluetooth adds a delay that no program can measure. Correct it once per device:

1. Put the devices next to each other and press [[Match by ear]]. All tick at the same time.
2. If you hear a double tick, move [[Sound delay of this device]] on the one that is late until it sounds like one. With Bluetooth it is usually 100 to 300 ms.
3. Press [[Done]]. The music goes on.

Speakers of the bridge and the iPhone app do not tick, use the slider for them while the music plays. Chromecast, Sonos and DLNA are less exact than phones and computers.

## Good to know {#rules}
::also private songs in party, shuffle in party, party ends, smart shuffle

- Tapping a song adds it to the queue and never replaces it.
- Shuffle, repeat and crossfade belong to the party, your own settings stay.
- Your [private imports](private#limits) stay out of the starting queue. Songs borrowed from a search or radio can come along. If you explicitly add a private YouTube or SoundCloud song, Homejam makes a shared party copy. Private uploads stay out.
- A song counts as heard for everybody in the party who has an account.
- There is no radio and no Smart Shuffle in a party.
- It ends after 12 hours without music, and it survives a restart of the server.
