---
title: Words in this documentation
description: Short explanations for everything technical.
also: glossary, terms, meaning, definition, dictionary
---
Nobody has to know these words to listen to music. They only appear where somebody sets up or runs a server.

## Homejam {#homejam-terms}
::also bridge meaning, analyzer meaning, what is a bridge

| Word | Meaning |
|---|---|
| **Server** | The program with your music library, and also the computer it runs on |
| **Admin** | An account that may invite and remove others and see the server settings. The first account is one |
| **Bridge** | A small program at home that plays on [speakers](speakers) |
| **Analyzer** | A program that listens to every song once, for the [search by sound](analyzer) |
| **Node** | An optional [program on another computer](nodes) for backups, downloads and streaming |
| **Import** | Bringing music into the library, no matter from where |
| **Download** | Two things: what the server loads from YouTube, and what your phone keeps for [offline](offline) |
| **Original** | The file as you uploaded it. Homejam can [play some formats directly](quality#names) |

## Server and network {#network-terms}
::also what is docker, what is https, what is a domain, what is a reverse proxy, what is tailscale

| Word | Meaning |
|---|---|
| **Docker** | Runs programs in closed boxes (containers), so that they need nothing else from your computer. `setup.sh` installs it |
| **Compose** | The part of Docker that starts several containers from a file |
| **`.env`** | The file with the settings of your server, next to `setup.sh` |
| **HTTPS** | The encrypted connection. Phones demand it before a web page may act as an app |
| **Domain** | An address like `music.example.com` that you rent |
| **DNS record** | The entry that says to which computer a domain leads |
| **Reverse proxy** | A program that takes requests from the internet, encrypts them and passes them on. Caddy, Traefik and nginx are some |
| **Tailscale** | Connects your own devices to a private network, wherever they are. Nothing is open to the internet |
| **Port** | A numbered door of a computer. Web pages use 80 and 443 |

## Audio {#audio-terms}
::also what is flac, what is aac, what is lossless

| Word | Meaning |
|---|---|
| **Lossless, FLAC** | Compressed without leaving anything out, about 60 MB per song at the most |
| **AAC** | Compressed so that you hardly hear what is missing, about 4 MB per song. Every device can play it |
| **Crossfade** | The end of a song and the beginning of the next one sound together |
