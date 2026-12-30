---
title: Speakers at home
description: Chromecast, Sonos, DLNA, Snapcast and the sound card, through a small program called the bridge.
also: bridge, play on speaker, chromecast, sonos, dlna, smart speaker, tv, stereo, hifi
---
The server cannot reach your speakers, and speakers know no login. The bridge runs at home, connects to the server and passes the music on. Phones and computers need no bridge, they [control each other](devices) without it.

## Set up the bridge {#setup}
::also install bridge, bridge.sh, raspberry pi speaker, connect speakers

You need a **Linux** computer that is always on, in the same network as the speakers. It can be the server itself. Docker Desktop on macOS or Windows does not work, because it cannot see the network.

```sh
curl -fsSLO https://raw.githubusercontent.com/mr-shortman/homejam/main/setup.sh
bash setup.sh bridge
```

On the computer of the server `./setup.sh bridge` is enough. The script asks for the address of the server and your login, whether a stereo is connected, and whether there is a [Snapcast server](snapcast). With Tailscale this computer has to be in the tailnet.

## Add your speakers {#add}
::also speaker not in list, choose speaker, pair speakers, other users speakers

Everybody adds the speakers they want to their own account: [[Settings → Devices → Speakers]], then [[Add]]. From then on they stand in the list of [devices](devices).

The switch [[Other users may add these speakers]] at the bridge decides whether others on this server may use them, too.

## What works on which speaker {#compare}
::also differences between speakers, crossfade on sonos, groups, airplay, alexa, bluetooth speaker, homepod

| | Sound card, Snapcast | Chromecast, Sonos, DLNA |
|---|---|---|
| Songs without a gap | ✓ | depends on the device |
| [Crossfade](player#crossfade) | ✓ | – |
| Normalized volume | ✓ | – |
| Several at once, in time | Snapcast | as a group made in their own app |
| Exact in a [party](party) | mostly | less |

There is no AirPlay and no Alexa in the bridge. A **Bluetooth speaker** needs none of this: connect it to your phone or computer and play there.

## Two people, one speaker {#take}
::also take over speaker, someone else is listening, speaker in use

If somebody else is listening on a speaker, the app asks before it takes it. They keep their other speakers.

## No speaker is found {#not-found}
::also speakers not found, firewall, ufw, firewalld, mdns, port 5353, chromecast not found, sonos not found

Usually the firewall of the computer with the bridge blocks the answers to the search (UDP, mDNS on port 5353 and SSDP). Allow your home network to reach it:

```sh
sudo ufw allow from 192.168.178.0/24   # your own network here
```

If that does not help: are the speakers in the same network, and not in a guest Wi-Fi? `./setup.sh logs bridge` shows what happens.

## A speaker is found but stays silent {#silent}
::also no sound, speaker silent, port 8010, http_port, lan_ip, plays but nothing to hear

Speakers fetch the music from the bridge at TCP port **8010**. The firewall has to let that through. If the computer is in several networks, set `LAN_IP` to the address that the speakers can reach.

## All settings {#variables}
::also bridge variables, server_url, bridge_token, local_output, local_name, http_port, lan_ip

They are in the `.env` next to the Compose files. `./setup.sh bridge` changes them.

| Variable | Default | Meaning |
|---|---|---|
| `SERVER_URL` | required | Address of the server |
| `BRIDGE_TOKEN` | required | Token from [[Settings → Devices → Add bridge]] |
| `LOCAL_OUTPUT` | unset | Sound device of this computer, usually `default`. `aplay -L` lists them. Needs `:compose.bridge-sound.yaml` |
| `LOCAL_NAME` | name of the computer | What this speaker is called |
| `SNAPSERVER` | unset | Address of a [Snapcast](snapcast) server |
| `SNAPSERVER_BUFFER` | `1000` | Its `buffer` in milliseconds |
| `SNAPSERVER_FIFO` | unset | Folder for the audio to Snapcast instead of the network. Needs `:compose.bridge-fifo.yaml` |
| `SNAPSERVER_FIFO_HOST` | as above | The same folder on this computer, if it has another name there |
| `HTTP_PORT` | `8010` | Port from which speakers load the audio |
| `LAN_IP` | automatic | Address of this computer for the speakers |
| `LOG_LEVEL` | `INFO` | `DEBUG` shows more |

:::details By hand
[[Settings → Devices → Add bridge]] shows a token and a finished Compose file, both only once. Save it as `compose.bridge.yaml` in a folder of its own and run `docker compose -f compose.bridge.yaml up -d`.
:::
