---
title: Set up the analyzer
description: A stronger computer listens to every song once. Then you can search by mood and sound.
also: sound analysis, ai model, mulan, moss, gpu, search by sound setup
---
The analyzer makes [search by sound](sound-search), "Sounds similar", [Smart Shuffle](player#smart-shuffle) and the [moods of the radio](radio#mood) possible. The computer only has to be on for new songs. Everything stays on your own computers, neither music nor search texts go anywhere else.

## Processor or graphics card? {#compare}
::also requirements analyzer, nvidia, cuda, vram, how long does analysis take, cpu or gpu

| | Processor | NVIDIA card with 12 GB |
|---|---|---|
| Finds | genres, instruments, energy | also moods, situations, what the lyrics are about |
| Time per song | about 7 seconds on a fast PC | about 10 seconds, found after the first one |
| Memory | 6 GB | 8 GB, and 10.3 GB on the card |
| Download at the first start | about 5 GB | about 23 GB |

The program itself needs another 10 GB of disk space. There is no finished image for ARM, so take a PC.

## Set it up {#setup}
::also install analyzer, add analyzer, nvidia container toolkit

For a graphics card install the [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html) first. Then, on the strong computer:

```sh
curl -fsSLO https://raw.githubusercontent.com/mr-shortman/homejam/main/setup.sh
bash setup.sh analyzer
```

The script asks for the address of the server and the login of an **admin**, and finds out whether the card can be used. The first start loads the models. After that [[Settings → Admin → Sound analysis]] shows the progress.

New songs come first, so they are found within a minute, while the descriptions of a large old library take a night.

## Every day {#daily}
::also stop analyzer, analyzer slow, gaming, gpu busy, threads, low priority

You can stop it at any time, it goes on where it was. It runs with low priority. When a game needs the card, it waits and tries again every five minutes.

| Variable | Default | Meaning |
|---|---|---|
| `DEVICE` | `cpu` | `cuda` for the graphics card |
| `THREADS` | `4` | How much of the processor it may use |
| `DESCRIPTIONS` | on | `off` leaves out the large model that writes descriptions |
| `SERVER_URL` | required | Address of the server |
| `ANALYZER_TOKEN` | required | Token from [[Settings → Admin → Sound analysis → Add analyzer]] |

`./setup.sh logs analyzer` shows the progress and the time left.

## The server needs memory, too {#server-memory}
::also sound_search false, little memory, 2 gb raspberry

While somebody searches by a description, the server needs up to 2 GB for some minutes. With less than 4 GB `setup.sh` switches this search off. "Sounds similar", Smart Shuffle and the moods work all the same.

:::details By hand
[[Settings → Admin → Sound analysis → Add analyzer]] shows a token and a finished Compose file, both only once. Or, with the files of the repository:

```sh title=".env"
COMPOSE_FILE=compose.analyzer.yaml:compose.analyzer-gpu.yaml   # without the second one for the processor
SERVER_URL=https://music.example.com
ANALYZER_TOKEN=bn_...
DEVICE=cuda
```
:::
