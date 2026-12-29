---
title: Snapcast
description: The same music in several rooms, exactly in time.
also: multiroom, multi room audio, snapserver, snapclient, several rooms, whole house
---
[Snapcast](https://github.com/badaix/snapcast) turns cheap computers with a speaker into a system for all rooms. Homejam uses the one you have.

## Connect it {#connect}
::also snapserver address, snapserver.conf, control port 1705

`./setup.sh bridge` asks for the address of `snapserver`, for example `192.168.178.20`, or `localhost` when it runs on the same computer. Nothing has to be changed in `snapserver.conf`. Every connected `snapclient` appears as a speaker.

## Play in several rooms {#rooms}
::also group speakers, play on several speakers, tick speakers, different music in rooms

Tick several speakers in the list of [devices](devices). Exactly those play, whatever groups there are in Snapweb, and the old groups come back afterwards. Everybody who plays gets a stream of their own, so different rooms can hear different music at the same time.

## React faster {#buffer}
::also snapcast delay, one second late, buffer 1000, latency snapcast, drops out

Snapcast plays everything one second late by default. For a quicker answer set this in `/etc/snapserver.conf`, restart `snapserver`, and give the bridge the same number as `SNAPSERVER_BUFFER`:

```ini title="/etc/snapserver.conf"
[stream]
buffer = 150
```

150 is enough when `snapclient` runs on the same computer. Speakers on Wi-Fi need 300 to 500, otherwise the music drops out.

## Snapcast in Docker {#docker}
::also snapserver container, speakers appear but no sound, fifo, network_mode host, no sound snapcast

The speakers appear, but nothing plays? Then the container of `snapserver` cannot reach the bridge. One of these helps:

1. **Give the container `network_mode: host`.** This is the simplest way.
2. **Use the LAN address** as `SNAPSERVER` instead of `localhost`, because for the container that is only itself. The firewall also has to let the network of the container through:

   ```sh
   docker network inspect <network> --format '{{range .IPAM.Config}}{{.Subnet}} {{end}}'
   sudo ufw allow from 172.18.0.0/16   # what the first command says
   ```

3. **Hand the audio over in a folder** if both run on the same computer. Mount one into the container of `snapserver`, for example `/srv/snapfifo:/srv/snapfifo`, and name it when `./setup.sh bridge` asks. The control port 1705 is still needed.
