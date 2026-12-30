---
title: What is Homejam?
description: A music service like Spotify that runs at your home and belongs to you.
also: about, introduction, spotify alternative, how does it work, features
---
Homejam is a music service that you run yourself. A computer at home keeps the songs, and your phones, browsers and speakers play them. Everybody in your household or circle of friends gets an account.

[Start with your first song](quickstart) or [plan your installation](plan#planner).

![The home page of Homejam with the songs you heard last](home)

## What it can do {#features}
::also features, functions, possibilities

| | |
|---|---|
| **Fill it from anywhere** | [Search YouTube Music](search) for songs, albums and artists, import [Spotify playlists](spotify), upload [your own files](own-files), read audio CDs, or play a [collection you already have](folders) |
| **Listen everywhere** | Browser, Linux, Windows, Android and iPhone, also [offline](offline), and lossless where the source is |
| **Control everything from anywhere** | Every device [controls every other one](devices). With a small extra program also [Chromecast, Sonos, DLNA and Snapcast](speakers) |
| **Celebrate together** | In a [party](party) everybody shares one queue. Guests add songs with a link, without an account |
| **Discover** | [Explore](explore) daily picks, mixes and new releases, start a [radio](radio) or [search by mood](sound-search) |
| **Keep things to yourself** | [Private songs](private) are visible only to you, not even to the admin |

## The parts and how they fit {#parts}
::also architecture, components, structure, server bridge analyzer

::diagram

- **The server** downloads, stores and streams the music. Setup includes the [PostgreSQL database](database) that holds accounts, playlists and song details.
- **The apps** connect to your server. They can also stream songs directly from a node.
- **The bridge** is optional. It runs at home and lets the server play on [speakers](speakers).
- **The analyzer** is optional. It runs on a stronger computer and listens to every song once, for the [search by sound](analyzer).
- **A [node](nodes)** on another computer can store encrypted [backups](backup#nodes), help with downloads and serve songs.

## What it does not do {#not}
::also lyrics, video, podcasts, statistics, subsonic, missing features, limitations, macos app, alexa

- No **video**, no **lyrics**, no yearly statistics.
- No desktop app for macOS. The [web app](apps#browser) works there.
- No interface for Subsonic apps. Homejam has its own ones.
- No AirPlay and no Alexa through the [bridge](speakers#compare).

## What it costs {#cost}
::also price, free, subscription, open source, license

Nothing. Homejam is open source under the MIT license, without ads, subscription or a cloud in the background. You need a computer that is always on, and that uses a little electricity.

One part has a license of its own: the model MuQ-MuLan for the search by sound may only be used non-commercially.

## Is this allowed? {#legal}
::also legal, illegal, copyright, terms of service, youtube

:::warning For private use only
Downloading from YouTube violates YouTube's terms of service and can matter under copyright law. Run Homejam only for yourself and a closed circle, and give accounts only to people you know.
:::

This is why nobody gets in without an invite, and why audio is only sent to people who are logged in. Your own files, CDs and music folders do not touch YouTube at all.
