---
title: Search by sound
description: Describe a mood, a place or an instrument, and find songs that fit.
also: search by mood, describe music, ai search, similar sound, sounds similar, semantic search
---
::apps web, desktop, android, iphone

## Describe what you want to hear {#describe}
::also by sound, examples, mood search, search for a feeling

On the search page switch from [[By name]] to [[By sound]] and write a sentence, in English or German:

- [[Driving alone at night in the rain]]
- [[Angry street rap with a hard bass]]
- [[Calm acoustic guitar at a campfire]]

The songs of your library that fit best come first. It does not search YouTube.

## Songs that sound alike {#similar}
::also sounds similar, similar songs, more like this

[[Sounds similar]] in the menu of a song lists the closest ones of your library. This works even when the search by a description is switched off.

## Correct a description {#description}
::also analysis, edit description, wrong genre, wrong mood

::apps web, desktop

An analyzer with a graphics card writes a short text about every song: genre, mood, instruments, what it goes with. It is wrong now and then. [[Edit → Analysis]] in the menu of a song shows the text and lets you write a better one, which counts from then on for everybody. [[Restore]] brings the old one back.

## It does not work {#problems}
::also no song has been analyzed yet, switched off, not analyzed, sound search missing

| What you see | What it means |
|---|---|
| "No song has been analyzed yet" | An admin first has to set up an [analyzer](analyzer) |
| "The songs are being analyzed" | It starts by itself once the analyzer has sent the part that understands texts |
| "The search by sound is switched off" | The server has too little memory. [`SOUND_SEARCH`](configuration#search) switches it on |
| A new song is missing | It is analyzed the next time the computer with the analyzer is on |
| A private song is missing | Private songs are only analyzed when you [allow it](private#analyze) |

The first search after a while takes a few seconds, because the server has to load the model.
