---
title: Die Adresse wählen
description: Tailscale, eine eigene Domain oder der Proxy, den du schon hast.
also: zugang, von außen erreichen, https, fernzugriff, unterwegs
source: 465b67b882c1
---
`./setup.sh server` richtet all das ein. Diese Seite erklärt, was dabei passiert und was schiefgehen kann. Eine neue Adresse bedeutet, dass sich alle neu anmelden und sie in ihren Apps unter [[Einstellungen → Konto → Server wechseln]] eintragen.

## Tailscale {#tailscale}
::also vpn, tailnet, magicdns, ts.net, ohne offene ports, privates netz

Nur Geräte in deinem Tailnet erreichen den Server. Nichts ist zum Internet offen.

1. Leg ein Konto auf [tailscale.com](https://tailscale.com) an und schalte in den [Einstellungen des Tailnets](https://login.tailscale.com/admin/dns) **MagicDNS** und **HTTPS Certificates** ein.
2. Starte `./setup.sh server` und wähle **Mit Tailscale**. Das Skript installiert Tailscale, falls es fehlt, meldet sich an und findet die Adresse heraus, etwa `https://homeserver.tail1234.ts.net`.
3. Installiere die Tailscale-App auf jedem Handy und Rechner und melde dich im selben Tailnet an.

:::note Gäste einer Party
Wer kein Tailscale hat, kann den Link einer [Party](party#guests) nicht öffnen. Wenn du das möchtest, nimm eine Domain.
:::

:::details Von Hand
Setze in `.env` `COMPOSE_FILE=compose.yaml:compose.postgres.yaml` und `PUBLIC_URL=https://<rechner>.<tailnet>.ts.net`, dann:

```sh
docker compose up -d
sudo tailscale serve --bg 8000
```
:::

## Eigene Domain {#domain}
::also caddy, dns eintrag, portfreigabe, router, fritzbox, zertifikat, lets encrypt, öffentlich

Alle mit einem Konto oder einem Party-Link erreichen den Server. Das Zertifikat kommt und erneuert sich von selbst.

1. **Lass die Domain zu deinem Server führen.** Leg einen DNS-Eintrag an: `A` mit deiner öffentlichen IPv4-Adresse und `AAAA`, wenn du IPv6 hast. Gib Homejam einen eigenen Namen, etwa `music.example.com`.
2. **Öffne zwei Ports.** Leite im Router TCP 80 und 443 an den Server weiter und erlaube sie in dessen Firewall. UDP 443 ist freiwillig und macht es etwas schneller (HTTP/3). Port 8000 bleibt zu.
3. **Starte** `./setup.sh server` und wähle **Mit eigener Domain im Internet**.

Ändert sich deine Adresse zu Hause? Dann nimm einen Dienst für dynamisches DNS, viele Router haben einen eingebaut. Gibt dir dein Anbieter keine öffentliche IPv4-Adresse, nimm IPv6 oder Tailscale.

Bevor du den Server ins Internet stellst, lies [Sicherheit](security).

## Ein Traefik, der schon läuft {#traefik}
::also vorhandener traefik, labels, certresolver, entrypoint, docker netzwerk

Starte `./setup.sh server` und wähle den Weg mit eigener Domain und **dem Traefik, der hier schon läuft**. Das Skript liest Netzwerk, Entrypoint und Certificate Resolver aus Traefik, zeigt sie dir und verbindet Homejam über Labels. Liest dein Traefik keine Labels, zeigt das Skript die Route für dessen Konfigurationsdatei.

:::details Von Hand
Nimm ein Docker-Netzwerk, in dem beide sind, und gib Traefik darin eine feste Adresse.

```sh title=".env"
COMPOSE_FILE=compose.yaml:compose.postgres.yaml:compose.proxy.yaml:compose.traefik-labels.yaml
PROXY_NETWORK=music-proxy
TRUSTED_PROXIES=172.30.251.2
TRAEFIK_HOST=music.example.com
TRAEFIK_ENTRYPOINT=websecure
TRAEFIK_CERTRESOLVER=letsencrypt
```

Nimmt Traefik seine Routen aus einer Datei, lass den letzten Teil von `COMPOSE_FILE` und die `TRAEFIK_`-Zeilen weg und schick den Host an `http://homejam:8000`. [docker/traefik.yaml](https://github.com/mr-shortman/homejam/blob/main/docker/traefik.yaml) ist ein vollständiges Beispiel.
:::

Bei [Nodes](nodes) brauchen große Uploads ausreichend Zeit. Der mitgelieferte Traefik setzt dafür bereits `--entryPoints.websecure.transport.respondingTimeouts.readTimeout=1h`.

## Ein anderer Proxy {#proxy}
::also nginx, caddy, apache, reverse proxy, nginx proxy manager, x-forwarded-proto, websocket, puffern, 502

Wähle **Mit meinem eigenen Proxy in Docker** oder **ohne Docker**. Das Skript sagt, wohin der Proxy die Anfragen schicken muss:

| Proxy läuft | Schick an | Vertrauen |
|---|---|---|
| in Docker | `http://homejam:8000`, in einem gemeinsamen Netzwerk (`PROXY_NETWORK`) | der Adresse des Proxys in diesem Netzwerk |
| auf demselben Rechner | `http://127.0.0.1:8000` | der Adresse, die die App sieht, meist das Gateway der Docker-Bridge |

Letztere kommt in `TRUSTED_PROXIES`. Der Proxy muss Folgendes tun:

- **`Host` behalten**, `X-Forwarded-Proto: https` setzen und `X-Forwarded-For` durch die Adresse des Besuchers ersetzen.
- `/api/events`, `/api/bridge/events` und `/api/node/events` **nicht puffern**. Das sind offene Verbindungen, die jede Änderung sofort bringen.
- **Range-Anfragen durchlassen**, sonst kann niemand in einem Song springen.
- **Große Uploads erlauben:** 1 GiB pro Audiodatei, 2 GiB für die Modelle des Analyzers.
- **Nichts gemeinsam zwischenspeichern** und Query-Strings, Einladungen und Party-Links aus seinen Logs heraushalten.

Ein Beispiel für nginx:

```nginx title="nginx"
server {
    listen 443 ssl;
    http2 on;
    server_name music.example.com;
    # hier stehen ssl_certificate und ssl_certificate_key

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

## Mitgelieferter Traefik statt Caddy {#bundled-traefik}
::also traefik network prefix, compose.traefik.yaml

Beide tun für dich dasselbe. Mit **Dasselbe mit Traefik** hat die App gar keinen offenen Port auf dem Rechner, und jede Adresse bekommt Grenzen gegen Fluten von Anfragen. Die beiden Container benutzen das Netz `172.30.250.0/29`. Ist es schon vergeben, setze `TRAEFIK_NETWORK_PREFIX` auf die ersten drei Zahlen eines freien privaten Netzes.
