---
title: Something does not work
description: From "nothing plays" to "the server does not start", with what helps.
also: problem, help, broken, not working, bug, trouble
---
Is there a message? Type its words into the search on top, or look under [Error messages](errors).

## The server does not start {#not-starting}
::also homejam cannot start, container restarting, unhealthy, crash

```sh
./setup.sh logs homejam
```

Look for a line with "Homejam cannot start". It says what to do. The usual reasons:

- `PUBLIC_URL` is no HTTPS address, or `SESSION_SECRET` is too short. `./setup.sh server` repairs both.
- The disk with the music is not connected. Connect it and start again.
- The data folder does not belong to the user 1000: `sudo chown -R 1000:1000 data`

If the log mentions `DATABASE_URL`, an empty database or two libraries, check [PostgreSQL startup](database#startup). Keep the existing files until you know which database to use.

## The address does not open {#address}
::also page does not load, connection refused, timeout, site can't be reached, 502 bad gateway, not reachable from outside

| With | Check |
|---|---|
| Tailscale | Is Tailscale on, on this device and on the server? Are MagicDNS and HTTPS certificates [switched on](access#tailscale)? |
| Own domain | Does `getent hosts music.example.com` show your public address? Do the ports 80 and 443 reach the server from outside? |
| Own proxy | "502" means the proxy does not reach Homejam. See [what it has to do](access#proxy) |

It works outside but not at home? Then your router does not lead its own address back inside. Many call the switch "NAT loopback" or "hairpin", or you enter the domain with the local address in the DNS of the router.

## No certificate {#certificate}
::also certificate error, not secure, ssl error, your connection is not private, acme, lets encrypt fails

The domain has to lead to your public address, and the ports 80 and 443 have to be open. Then:

```sh
docker compose logs caddy
```

After a change of the DNS record it can take a few hours until everybody knows it.

## "Expected the public HTTPS address" {#wrong-address}
::also request blocked wrong origin, wrong origin, bad_origin, x-forwarded-proto, wrong address, mixed address

You opened another address than the one from the setup, for example the IP address. Use exactly `PUBLIC_URL`, or change it with `./setup.sh server`. With a proxy of your own it may forget to send `X-Forwarded-Proto: https`.

## I cannot log in {#login}
::also wrong password, too many attempts, login fails, logged out, keeps logging out, cookies blocked

- **"Too many attempts":** wait a minute. After 20 wrong tries the account is closed to new logins for 15 minutes.
- **Password forgotten:** [what is possible](accounts#forgot).
- **Everybody was logged out:** `SESSION_SECRET` or the address changed, or 90 days were over.

## Downloads fail {#downloads}
::also cannot download, youtube error, all downloads fail, bot check, http 403, download error

1. `./setup.sh update`. Most of the time YouTube changed something and there is a new version already.
2. "Bot check" or an age limit: upload a [cookies.txt](admin#cookies).
3. "YouTube is limiting": wait. It goes on [by itself](downloads#pace).
4. Only one song: choose [another source](edit-songs#source).

## There is no sound {#no-sound}
::also silent, nothing to hear, plays but silent, no audio, mute

- Look at the player: does the music play on **another device**? The button with its name moves it here.
- Is the volume in Homejam, in the tab of the browser or of the computer at zero?
- [[Tap to play here]] shows up? Click it once.
- On a speaker: [found but silent](speakers#silent), or [Snapcast in Docker](snapcast#docker).

## The music stops {#stops}
::also music pauses by itself, playback stops, stops after one song, stops in background, battery optimization, buffering, stutters

- A single online [search result](search#song) plays on its own. Start an album or a [mix](explore#play) to keep listening.
- **After a song:** three songs in a row could not be played, or in offline mode the rest is not on the device.
- **On Android in the background:** some phones stop apps to save energy. Take Homejam out of the battery optimization in the system settings.
- **When somebody else presses play:** you share [one account](devices#one-account).
- **It stutters on the go:** lossless songs need a good connection. [Download](offline) them, downloads are smaller.

## Changes do not arrive on other devices {#live}
::also not updating, live updates not working, must reload, sync broken, events, not in sync

Homejam needs one connection that stays open. A proxy that buffers `/api/events` breaks that: [settings for a proxy](access#proxy). If it only concerns one device, close the app and open it again.

## The disk is full {#disk-full}
::also no space left, storage full, free up space, server has no space, delete old files

- [[Settings → Admin → Storage]] shows what needs how much.
- [Move the music](move#two-disks) to a larger disk.
- If you already have copies elsewhere, [move rarely played songs to nodes](nodes#space).
- Remove old Docker images: `docker image prune`
- After `./setup.sh move` or a restore, old copies may still lie in the former folder.

## It is slow {#slow}
::also laggy, slow server, raspberry pi slow, high cpu, search slow

- **Downloads** are slow [on purpose](downloads#pace).
- The first [AAC conversion](folders#aac) of a lossless song can take a few seconds. This also applies to uploads and CDs.
- **The first search by sound** loads a large model. On a small computer switch it [off](configuration#search).
- **After adding a music folder** the server is busy for hours with a large collection. The music plays on.

## Still stuck? {#ask}
::also report a bug, github issue, contact, get help, support

Open an [issue on GitHub](https://github.com/mr-shortman/homejam/issues) with what you did, what you expected, and the lines from `./setup.sh logs`. Read them before you post: leave out addresses and names that should stay private.
