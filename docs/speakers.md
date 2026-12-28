# Speakers at home (bridge)

Phones and computers control each other without any setup. To play on Chromecast, Sonos, DLNA, Snapcast or the sound
card of a Raspberry Pi, a small program runs in the home network: the bridge. It connects to the server, never the other way round.

It needs a **Linux** computer that is always on, in the same network as the speakers, with Docker. Docker Desktop on macOS or Windows does
not work: finding speakers needs the real network of the host (`network_mode: host`). It can be the computer of the server.

```sh
curl -fsSLO https://raw.githubusercontent.com/mr-shortman/homejam/main/setup.sh
bash setup.sh bridge
```

The script asks for the address of the server and for your login, connects the bridge to your account and starts it. With Tailscale this
computer has to be in the same tailnet. Afterwards everyone adds the speakers they want to their own account under Settings → Devices.
Run it again to change something.

## By hand

In the app open Settings → Devices and choose "Add bridge". The page shows a token and a finished compose file, both only once. Save it on
that computer as `compose.bridge.yaml` and run `docker compose -f compose.bridge.yaml up -d`.

With the files of this repository, put this into `.env` and run `docker compose up -d`:

```dotenv
COMPOSE_FILE=compose.bridge.yaml
SERVER_URL=https://music.example.com
BRIDGE_TOKEN=bb_...
```

On the computer of the server append `:compose.bridge.yaml` to the `COMPOSE_FILE` that is there.

| Variable | Default | Meaning |
|---|---|---|
| `SERVER_URL` | required | `PUBLIC_URL` of the server |
| `BRIDGE_TOKEN` | required | Token from the settings of the app |
| `LOCAL_OUTPUT` | unset | Sound device of this computer, usually `default` (`aplay -L` lists them). Also add `:compose.bridge-sound.yaml` to `COMPOSE_FILE` |
| `LOCAL_NAME` | name of the computer | What this speaker is called |
| `SNAPSERVER` | unset | Address of a Snapcast server |
| `SNAPSERVER_BUFFER` | `1000` | Its `buffer` in milliseconds |
| `SNAPSERVER_FIFO` | unset | Folder for the audio to the Snapcast server, as it sees it, instead of the network. Also add `:compose.bridge-fifo.yaml` to `COMPOSE_FILE` |
| `SNAPSERVER_FIFO_HOST` | `SNAPSERVER_FIFO` | The same folder on this computer, if it has another name there |
| `HTTP_PORT` | `8010` | Port that speakers load the audio from |
| `LAN_IP` | automatic | Address of this computer for the speakers, when it is in several networks |
| `LOG_LEVEL` | `INFO` | |

## Details

**Snapcast:** set `SNAPSERVER` to the address of the computer that runs `snapserver`, for example `192.168.178.20`
(`host:port` if the control port is not 1705), or `localhost` when it is the bridge computer. Nothing has to be configured
in `snapserver.conf`. Every connected `snapclient` appears as a speaker. Tick several of them in the list of devices to play on all of
them in sync. Exactly the ticked ones play, whatever groups there are in Snapweb; the groups come back afterwards. Everybody
who plays gets an own stream while it is needed (with `SNAPSERVER_FIFO` an own FIFO), so several people can play different music at the same time on
different speakers. `snapserver` fetches the audio from the bridge on a random TCP port. Tested with Snapcast 0.31.

**Several people, one speaker:** when somebody else is listening on a speaker, the app asks before it takes it. They keep their other speakers.

**Snapcast in Docker:** the speakers appear, but nothing plays, when the container cannot reach the bridge. One of these helps:

- Give the container of `snapserver` `network_mode: host`. This is the simplest way.
- Set `SNAPSERVER` to the LAN address of the computer, because `localhost` is only the container itself. A firewall also has to let the
  network of the container through, for example `sudo ufw allow from 172.18.0.0/16`
  (`docker network inspect <network> --format '{{range .IPAM.Config}}{{.Subnet}} {{end}}'` shows it).
- Hand the audio over in a folder (FIFO) instead of the network, if both run on the same computer. Mount a folder into the container of
  `snapserver`, for example `/srv/snapfifo:/srv/snapfifo`, and answer the question of `./setup.sh bridge`, or set `SNAPSERVER_FIFO=/srv/snapfifo` and
  append `:compose.bridge-fifo.yaml` to `COMPOSE_FILE`. The folder may already hold FIFOs of other programs. The bridge adds its streams
  itself, so `snapserver.conf` stays as it is. The control port (1705) is still needed.

Snapcast plays everything one second late by default. For a quicker response set `buffer = 150` in the section `[stream]`
of `/etc/snapserver.conf`, restart `snapserver`, and set `SNAPSERVER_BUFFER=150` for the bridge. 150 ms are enough when
`snapclient` runs on the same computer; speakers connected over Wi-Fi need more, about 300 to 500 ms, otherwise the music
drops out.

On the stereo and on Snapcast songs follow each other without a gap, or overlap when the crossfade is on (Settings →
Playback). Chromecast, Sonos and DLNA speakers load the next song themselves and cannot crossfade.

**Firewall:** a firewall on the bridge computer (`ufw`, `firewalld`) usually blocks both the search and the audio. Allow
devices of the home network to reach it, for example `sudo ufw allow from 192.168.178.0/24`. No speaker is found: the
answers to the search (UDP, mDNS port 5353 and SSDP) are blocked. A speaker is found but nothing plays: TCP port 8010
(`HTTP_PORT`), from which speakers load the audio, is blocked. With several networks on the host, `LAN_IP` sets the address the speakers use.
`./setup.sh logs bridge` shows what happens; `LOG_LEVEL=DEBUG` shows more.
