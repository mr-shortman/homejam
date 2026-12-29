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

Everybody in the party can add songs, skip and change the queue. Only the host removes people, opens the party for guests and ends it. If the host leaves, whoever has been there longest takes over.

## Guests without an account {#guests}
::also qr code, party link, guest page, five songs, no account needed

[[Show link and QR code]] opens a code to scan. Guests get a small page: they see what plays, search the shared library and add up to **5 waiting songs**. They hear nothing on their phone, and they cannot change the songs of others.

[[New link]] makes the old one useless, for example when it went too far. Guests need to reach your server, so this works with an [own domain](access#domain), not with Tailscale.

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
- [Private songs](private) cannot be played, not even by their owner.
- A song counts as heard for everybody in the party who has an account.
- There is no radio and no Smart Shuffle in a party.
- It ends after 12 hours without music, and it survives a restart of the server.
