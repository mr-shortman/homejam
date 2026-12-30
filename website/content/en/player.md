---
title: Play, queue and shuffle
description: How the player thinks, and every button on it.
also: playback, player, play music, controls, buttons
---
![The player bar and the queue beside a playlist](queue)

## The queue {#queue}
::also play next, add to queue, up next, remove from queue, order of songs, clear queue

The queue has two parts:

1. **[[Next in queue]]:** what you put there yourself. It always plays first and stays when you start another playlist.
2. **[[Next from {name}]]:** the rest of the playlist, album or whatever you started.

| You want | Do this |
|---|---|
| Hear a song right after this one | Menu of the song → [[Play next]] |
| Add a song at the end of your part | Menu → [[Add to queue]], or on a phone swipe the song to the right |
| Change the order | Drag at the handle |
| Empty it | [[Clear queue]] |

After the last song the music stops, unless repeat is on.

## Shuffle {#shuffle}
::also random, shuffle stays on, same artist twice, why always the same songs

Shuffle is a switch that **stays on** until you switch it off, also for the next playlist. [[Play]] then begins with any song. Tap a certain song to begin with that one.

It is better than pure chance: what you heard in the last 14 days tends to come later, and an artist does not follow himself if that can be avoided. What you queued yourself keeps its order.

## Smart Shuffle {#smart-shuffle}
::also suggestions in playlist, press shuffle twice, sparkle, recommended songs

Press shuffle **twice** in a playlist or in your liked songs. After every few songs Homejam mixes in one from your library that goes with the list, marked with a sparkle. One tap adds it to the playlist.

You choose how often under [[Settings → Playback]]: after every song up to after every 10. It needs songs that were [analyzed](analyzer); without an analyzer only the order changes. Albums and artists only have the normal shuffle.

## Repeat {#repeat}
::also loop, repeat one, repeat all, repeat button

The button goes through three states: off, repeat all, and repeat this song (with a small 1). Songs you queued yourself are not repeated.

## Crossfade and gaps {#crossfade}
::also crossfade, gapless, pause between songs, fade, overlap, silence between songs

If you like them to overlap, switch on [[Settings → Playback → Crossfade songs]] and choose 1 to 12 seconds. Short songs overlap for a third of their length at most.

It has no effect in the browser of an iPhone or iPad and on Chromecast, Sonos and DLNA.

## Skipping ahead {#preload}
::also next song loads early, preload, mobile data, slow skip

Once playback has a buffer, the app starts loading the beginning of the next song so you can skip sooner. The phone apps aim for about ten seconds. Browsers decide how much to load. On iPhone and iPad the web app skips this step, so you may hear a short gap.

## Loudness {#loudness}
::also normalize volume, too loud, different volume, quiet songs, volume

[[Settings → Playback → Normalize volume]] turns loud songs down, so that all sound equally loud. The volume belongs to each device and does not move with the music. An iPhone only knows its own buttons.

## Keys on the computer {#keyboard}
::also keyboard shortcuts, hotkeys, space bar, skip 10 seconds, media keys

| Key | What it does |
|---|---|
| [k:Space] | Play and pause |
| [k:←] [k:→] | 10 seconds back or forward |
| [k:Shift+←] [k:Shift+→] | Previous or next song |
| [k:/] | Open the search |
| [k:Ctrl+V] | Import the copied link |

## Gestures on the phone {#gestures}
::also swipe, touch gestures, swipe left, swipe right

| Gesture | What it does |
|---|---|
| Swipe a song to the right | Queue it |
| Swipe a song to the left | Like it (apps). On iPhone also remove or keep, depending on the place |
| Swipe the cover or the small player | Next or previous song |
| Pull the large player down | Close it |
| Pull the large player up (Android) | Open the queue |

## When does a song count as heard? {#counted}
::also play count, history, recently played, scrobble, statistics

After 30 seconds, or after half of a shorter song. Jumping ahead does not count as listening. Without a connection the plays wait on the device and arrive later with the right time.
