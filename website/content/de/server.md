---
title: Den Server installieren
description: Zwei Befehle, ein paar Fragen, fertig.
also: installation, setup.sh, docker, wie installiere ich homejam
source: ee5c0002af67
---
## Zwei Befehle {#commands}
::also installationsbefehl, herunterladen, curl, skript

Auf dem Rechner, der der Server wird:

```sh
curl -fsSLO https://raw.githubusercontent.com/mr-shortman/homejam/main/setup.sh
bash setup.sh
```

Wähle **Den Server betreiben**. Das Skript installiert Docker, falls es fehlt, stellt seine Fragen und startet Homejam. Die Dateien liegen danach in `~/homejam`, wenn du keinen anderen Ordner nennst. Alles Spätere passiert dort mit `./setup.sh`.

:::note Ein Skript aus dem Internet, ist das sicher?
Lies es vorher, wenn du magst: `less setup.sh`. Es ändert nur seinen eigenen Ordner, installiert nur, was du erlaubst, und fragt vor jedem Schritt, der mehr Rechte braucht.
:::

Das Skript richtet [PostgreSQL](database#local) samt Passwort für dich ein. Läuft dein Server noch mit SQLite, folge der [Anleitung zum Umstieg](database#upgrade).

## Die Fragen {#questions}
::also fragen bei der einrichtung, was soll ich antworten, optionen beim setup

Mit [k:Enter] nimmst du den Vorschlag.

| Frage | Was sie bedeutet |
|---|---|
| **Wie willst du Homejam erreichen?** | Der Weg vom Handy zum Server. [Alle Wege im Vergleich](plan#address) |
| **Adresse** | Deine Domain, etwa `music.example.com`. Mit Tailscale findet das Skript sie selbst heraus |
| **Ordner für Datenbank und Cover** | Klein, mag eine schnelle Platte. Bei nur einer Platte passt der Vorschlag |
| **Ordner für die Musik** | Derselbe, oder einer auf einer [großen zweiten Platte](move#two-disks) |
| **Weitere Einstellungen?** | Bei der ersten Einrichtung kannst du eine [externe Datenbank](database#external) wählen. [Musikordner](folders), Downloadlimits und Klangsuche kannst du später ändern |
| **Das Admin-Konto gleich hier anlegen?** | Ja legt es sofort an. Nein gibt dir einen Link für den Browser |
| **Die Android-App von deinem Server verteilen?** | Ja: Handys finden die App in den Einstellungen und aktualisieren sich von dort |
| **Von diesem Rechner aus auf Lautsprechern spielen?** | Richtet gleich die [Bridge](speakers) ein. Kann warten |
| **Suche nach Klang: Die Songs auf diesem Rechner analysieren?** | Nur für einen starken PC. [Mehr](analyzer) |

Am Ende zeigt das Skript die Adresse. Öffne sie und melde dich an.

## Hat es geklappt? {#check}
::also testen, überprüfen, healthy, status

```sh
cd ~/homejam
./setup.sh status
```

Bei `homejam` sollte „healthy“ stehen. Spiel dann einen Song und spring darin herum. Wenn etwas nicht stimmt, hilft [Etwas funktioniert nicht](troubleshooting).

## Ohne Fragen {#unattended}
::also automatische installation, skript, umgebungsvariablen, ansible, --yes

Jede Antwort kann eine Umgebungsvariable sein, und `--yes` nimmt für den Rest den Vorschlag:

```sh
ACCESS=caddy PUBLIC_URL=music.example.com HOMEJAM_DATA=/srv/homejam ./setup.sh server --yes
```

`ACCESS` ist eins davon:

| Wert | Weg |
|---|---|
| `local` | nur dieser Rechner, zum Ausprobieren |
| `tailscale` | Tailscale |
| `caddy` | eigene Domain, mit dem mitgelieferten Caddy |
| `traefik` | eigene Domain, mit dem Traefik, der schon in Docker läuft, sonst mit einem mitgelieferten |
| `proxy` | eigener Proxy in Docker, mit `PROXY_NETWORK` und `TRUSTED_PROXIES` |
| `host` | eigener Proxy ohne Docker |

`ADMIN_USER` und `ADMIN_PASSWORD` legen das erste Konto an. Ein Passwort in einer Umgebungsvariable können andere Programme desselben Benutzers lesen, ändere es also danach. Alle Variablen stehen unter [Konfiguration](configuration).

## Erst ausprobieren {#try}
::also demo, testen, localhost, docker desktop, ohne domain

Wähle **Nur ausprobieren, auf diesem Rechner**. Homejam läuft dann unter `http://localhost:8000`, ohne Domain und ohne HTTPS. Handys erreichen es so nicht. Später macht `./setup.sh server` eine richtige Installation daraus, und deine Musik bleibt.

## Wieder loswerden {#remove}
::also deinstallieren, homejam löschen, container entfernen

```sh
./setup.sh remove
```

Das stoppt und entfernt die Container. Die Musik und die Einstellungen bleiben; das Skript nennt dir die Ordner. Lösche sie von Hand, wenn du sie nicht mehr brauchst.
