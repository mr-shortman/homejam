---
title: Choose the address
description: Tailscale, an own domain, or the proxy that you have already.
also: access, reach from outside, https, remote access, on the go
---
`./setup.sh server` sets all of this up. This page explains what happens and what can go wrong. A new address means that everybody logs in again and enters it in their apps under [[Settings → Account → Change server]].

## Tailscale {#tailscale}
::also vpn, tailnet, magicdns, ts.net, without open ports, private network

Only devices in your tailnet reach the server. Nothing is open to the internet.

1. Create an account at [tailscale.com](https://tailscale.com) and switch on **MagicDNS** and **HTTPS Certificates** in the [settings of the tailnet](https://login.tailscale.com/admin/dns).
2. Run `./setup.sh server` and choose **With Tailscale**. The script installs Tailscale if it is missing, logs in and finds out the address, like `https://homeserver.tail1234.ts.net`.
3. Install the Tailscale app on every phone and computer, and log in to the same tailnet.

:::note Guests of a party
Somebody without Tailscale cannot open the link of a [party](party#guests). If you want that, take a domain.
:::

:::details By hand
Set `COMPOSE_FILE=compose.yaml:compose.postgres.yaml` and `PUBLIC_URL=https://<host>.<tailnet>.ts.net` in `.env`, then:

```sh
docker compose up -d
sudo tailscale serve --bg 8000
```
:::

## Own domain {#domain}
::also caddy, dns record, port forwarding, router, certificate, lets encrypt, public

Everybody with an account or a party link reaches the server. The certificate comes by itself and renews itself.

1. **Point the domain to your server.** Create a DNS record: `A` with your public IPv4 address, and `AAAA` if you have IPv6. Give Homejam its own name, like `music.example.com`.
2. **Open two ports.** Forward TCP 80 and 443 in the router to the server, and allow them in its firewall. UDP 443 is optional and makes it a little faster (HTTP/3). Keep port 8000 closed.
3. **Run** `./setup.sh server` and choose **With an own domain on the internet**.

Does your address at home change? Then use a dynamic DNS service, many routers have one built in. If your provider gives you no public IPv4 address, use IPv6 or Tailscale.

Before you open the server to the internet, read [Security](security).

## A Traefik that runs already {#traefik}
::also existing traefik, labels, certresolver, entrypoint, docker network

Run `./setup.sh server` and choose the way with your own domain and **the Traefik that runs here already**. The script reads network, entry point and certificate resolver from Traefik, shows them and connects Homejam with labels. If your Traefik does not read labels, the script shows the route for its configuration file.

:::details By hand
Use a Docker network that both share and give Traefik a fixed address in it.

```sh title=".env"
COMPOSE_FILE=compose.yaml:compose.postgres.yaml:compose.proxy.yaml:compose.traefik-labels.yaml
PROXY_NETWORK=music-proxy
TRUSTED_PROXIES=172.30.251.2
TRAEFIK_HOST=music.example.com
TRAEFIK_ENTRYPOINT=websecure
TRAEFIK_CERTRESOLVER=letsencrypt
```

Leave out the last part of `COMPOSE_FILE` and the `TRAEFIK_` lines when Traefik takes its routes from a file, and send the host to `http://homejam:8000`. [docker/traefik.yaml](https://github.com/mr-shortman/homejam/blob/main/docker/traefik.yaml) is a complete example.
:::

If you use [nodes](nodes), allow enough time for large uploads. The bundled Traefik already sets `--entryPoints.websecure.transport.respondingTimeouts.readTimeout=1h`.

## Another proxy {#proxy}
::also nginx, caddy, apache, reverse proxy, nginx proxy manager, x-forwarded-proto, websocket, buffering, 502

Choose **With my own proxy in Docker** or **without Docker**. The script says where the proxy has to send the requests:

| Proxy runs | Send to | Trust |
|---|---|---|
| in Docker | `http://homejam:8000`, in a shared network (`PROXY_NETWORK`) | the address of the proxy in this network |
| on the same computer | `http://127.0.0.1:8000` | the address the app sees, usually the gateway of the Docker bridge |

Put the last one into `TRUSTED_PROXIES`. The proxy has to do this:

- **Keep `Host`**, set `X-Forwarded-Proto: https`, and replace `X-Forwarded-For` with the address of the visitor.
- **Not buffer** `/api/events`, `/api/bridge/events` and `/api/node/events`. They are open connections that bring every change at once.
- **Pass on range requests**, otherwise nobody can jump in a song.
- **Allow large uploads:** 1 GiB per audio file, 2 GiB for the models of the analyzer.
- **Cache nothing** in common for all users, and leave query strings, invites and party links out of its logs.

An example for nginx:

```nginx title="nginx"
server {
    listen 443 ssl;
    http2 on;
    server_name music.example.com;
    # ssl_certificate and ssl_certificate_key go here

    client_max_body_size 2g;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto https;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_buffering off;
        proxy_request_buffering off;
        proxy_read_timeout 1h;
    }
}
```

## Bundled Traefik instead of Caddy {#bundled-traefik}
::also traefik network prefix, compose.traefik.yaml

Both do the same for you. With **The same with Traefik** the app has no open port on the host at all, and every address gets limits against floods of requests. The two containers use the network `172.30.250.0/29`. If something else uses it already, set `TRAEFIK_NETWORK_PREFIX` to the first three numbers of a free private network.
