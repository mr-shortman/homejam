---
title: Etwas funktioniert nicht
description: Von „nichts spielt“ bis „der Server startet nicht“, mit dem, was hilft.
also: problem, hilfe, kaputt, geht nicht, bug, fehler
source: 8468c542379a
---
Gibt es eine Meldung? Tippe ihre Wörter oben in die Suche, oder sieh unter [Fehlermeldungen](errors) nach.

## Der Server startet nicht {#not-starting}
::also homejam cannot start, container startet neu, unhealthy, absturz

```sh
./setup.sh logs homejam
```

Such eine Zeile mit „Homejam cannot start“. Sie sagt, was zu tun ist. Die üblichen Gründe:

- `PUBLIC_URL` ist keine HTTPS-Adresse, oder `SESSION_SECRET` ist zu kurz. `./setup.sh server` repariert beides.
- Die Platte mit der Musik ist nicht verbunden. Verbinde sie und starte neu.
- Der Datenordner gehört nicht dem Benutzer 1000: `sudo chown -R 1000:1000 data`

Steht im Log etwas zu `DATABASE_URL`, einer leeren Datenbank oder zwei Bibliotheken, prüfe den [Start von PostgreSQL](database#startup). Behalte die Dateien, bis klar ist, welche Datenbank du verwenden willst.

## Die Adresse öffnet sich nicht {#address}
::also seite lädt nicht, verbindung abgelehnt, zeitüberschreitung, website nicht erreichbar, 502 bad gateway, von außen nicht erreichbar

| Mit | Prüfe |
|---|---|
| Tailscale | Ist Tailscale an, auf diesem Gerät und auf dem Server? Sind MagicDNS und HTTPS-Zertifikate [eingeschaltet](access#tailscale)? |
| Eigener Domain | Zeigt `getent hosts music.example.com` deine öffentliche Adresse? Erreichen die Ports 80 und 443 den Server von außen? |
| Eigenem Proxy | „502“ heißt, dass der Proxy Homejam nicht erreicht. Sieh nach, [was er tun muss](access#proxy) |

Draußen geht es, aber zu Hause nicht? Dann führt dein Router seine eigene Adresse nicht zurück nach innen. Der Schalter heißt oft „NAT-Loopback“ oder „Hairpin“, bei einer FRITZ!Box trägst du die Domain beim „DNS-Rebind-Schutz“ ein. Oder du hinterlegst sie im DNS des Routers mit der lokalen Adresse.

## Kein Zertifikat {#certificate}
::also zertifikatsfehler, nicht sicher, ssl fehler, keine sichere verbindung, acme, lets encrypt scheitert

Die Domain muss zu deiner öffentlichen Adresse führen, und die Ports 80 und 443 müssen offen sein. Dann:

```sh
docker compose logs caddy
```

Nach einer Änderung am DNS-Eintrag kann es ein paar Stunden dauern, bis alle ihn kennen.

## „Expected the public HTTPS address“ {#wrong-address}
::also request blockiert falsche herkunft, falsche herkunft, bad_origin, x-forwarded-proto, falsche adresse

Du hast eine andere Adresse geöffnet als die aus der Einrichtung, etwa die IP-Adresse. Nimm genau `PUBLIC_URL`, oder ändere sie mit `./setup.sh server`. Bei einem eigenen Proxy schickt der vielleicht kein `X-Forwarded-Proto: https`.

## Ich kann mich nicht anmelden {#login}
::also falsches passwort, zu viele versuche, anmeldung scheitert, abgemeldet, werde ständig abgemeldet, cookies blockiert

- **„Zu viele Versuche“:** Warte eine Minute. Nach 20 falschen Versuchen ist das Konto 15 Minuten lang für neue Anmeldungen zu.
- **Passwort vergessen:** [was möglich ist](accounts#forgot).
- **Alle wurden abgemeldet:** `SESSION_SECRET` oder die Adresse hat sich geändert, oder 90 Tage waren um.

## Downloads scheitern {#downloads}
::also kann nicht herunterladen, youtube fehler, alle downloads schlagen fehl, bot-prüfung, http 403, download fehler

1. `./setup.sh update`. Meist hat YouTube etwas geändert, und es gibt schon eine neue Version.
2. „Bot-Prüfung“ oder Altersbeschränkung: Lade eine [cookies.txt](admin#cookies) hoch.
3. „YouTube begrenzt gerade“: Warte. Es geht [von selbst](downloads#pace) weiter.
4. Nur ein einzelner Song: Wähle [eine andere Quelle](edit-songs#source).

## Es kommt kein Ton {#no-sound}
::also kein sound, stumm, nichts zu hören, spielt aber stumm, kein audio

- Sieh auf den Player: Spielt die Musik auf **einem anderen Gerät**? Der Knopf mit seinem Namen holt sie her.
- Steht die Lautstärke in Homejam, im Browser-Tab oder am Rechner auf null?
- [[Tippe, um hier abzuspielen]] ist zu sehen? Klick einmal darauf.
- Auf einem Lautsprecher: [ist da, bleibt aber stumm](speakers#silent), oder [Snapcast in Docker](snapcast#docker).

## Die Musik hört auf {#stops}
::also musik pausiert von selbst, wiedergabe stoppt, stoppt nach einem song, stoppt im hintergrund, akku optimierung, puffern, ruckelt, stockt

- Ein einzelner [Online-Suchtreffer](search#song) spielt für sich allein. Starte ein Album oder einen [Mix](explore#play), wenn es danach weitergehen soll.
- **Nach einem Song:** Drei Songs in Folge ließen sich nicht abspielen, oder im Offlinemodus ist der Rest nicht auf dem Gerät.
- **Auf Android im Hintergrund:** Manche Handys halten Apps an, um Strom zu sparen. Nimm Homejam in den Systemeinstellungen aus der Akku-Optimierung.
- **Wenn jemand anderes abspielt:** Ihr teilt euch [ein Konto](devices#one-account).
- **Unterwegs stockt es:** Verlustfreie Songs brauchen eine gute Verbindung. [Lade sie herunter](offline), Downloads sind kleiner.

## Änderungen kommen auf anderen Geräten nicht an {#live}
::also aktualisiert sich nicht, live updates, muss neu laden, synchronisierung kaputt, events, nicht synchron

Homejam braucht eine Verbindung, die offen bleibt. Ein Proxy, der `/api/events` puffert, macht das kaputt: [Einstellungen für einen Proxy](access#proxy). Betrifft es nur ein Gerät, schließ die App und öffne sie neu.

## Die Platte ist voll {#disk-full}
::also kein platz mehr, speicher voll, platz schaffen, server kein platz, alte dateien löschen

- [[Einstellungen → Verwaltung → Speicher]] zeigt, was wie viel braucht.
- [Verschiebe die Musik](move#two-disks) auf eine größere Platte.
- Wenn du schon Kopien an anderen Orten hast, [lagere selten gehörte Songs auf Nodes aus](nodes#space).
- Entferne alte Docker-Images: `docker image prune`
- Nach `./setup.sh move` oder einem Zurückholen liegen im früheren Ordner vielleicht noch alte Kopien.

## Es ist langsam {#slow}
::also ruckelig, langsamer server, raspberry pi langsam, hohe cpu last, suche langsam

- **Downloads** sind [mit Absicht](downloads#pace) langsam.
- Die erste [Umwandlung in AAC](folders#aac) bei einem verlustfreien Song kann ein paar Sekunden dauern. Das gilt auch für Uploads und CDs.
- **Die erste Suche nach Klang** lädt ein großes Modell. Schalte sie auf einem kleinen Rechner [aus](configuration#search).
- **Nach dem Hinzufügen eines Musikordners** ist der Server bei einer großen Sammlung stundenlang beschäftigt. Die Musik spielt weiter.

## Immer noch ratlos? {#ask}
::also fehler melden, github issue, kontakt, hilfe bekommen, support

Eröffne ein [Issue auf GitHub](https://github.com/mr-shortman/homejam/issues) mit dem, was du getan hast, was du erwartet hast, und den Zeilen aus `./setup.sh logs`. Lies sie vorher durch: Lass Adressen und Namen weg, die privat bleiben sollen.
