---
title: Wörter in dieser Doku
description: Kurze Erklärungen für alles Technische.
also: glossar, begriffe, bedeutung, definition, lexikon
source: c818d4f793bf
---
Zum Musikhören muss niemand diese Wörter kennen. Sie kommen nur vor, wo jemand einen Server einrichtet oder betreibt.

## Homejam {#homejam-terms}
::also bridge bedeutung, analyzer bedeutung, was ist eine bridge

| Wort | Bedeutung |
|---|---|
| **Server** | Das Programm mit deiner Musikbibliothek, und auch der Rechner, auf dem es läuft |
| **Admin** | Ein Konto, das andere einladen und entfernen darf und die Servereinstellungen sieht. Das erste Konto ist eins |
| **Bridge** | Ein kleines Programm zu Hause, das auf [Lautsprechern](speakers) spielt |
| **Analyzer** | Ein Programm, das sich jeden Song einmal anhört, für die [Suche nach Klang](analyzer) |
| **Node** | Ein zusätzliches [Programm auf einem anderen Rechner](nodes) für Backups, Downloads und Streaming |
| **Import** | Musik in die Bibliothek holen, egal woher |
| **Download** | Zweierlei: was der Server von YouTube lädt, und was dein Handy für [offline](offline) aufhebt |
| **Original** | Die Datei, wie du sie hochgeladen hast. Manche Formate kann Homejam [direkt abspielen](quality#names) |

## Server und Netzwerk {#network-terms}
::also was ist docker, was ist https, was ist eine domain, was ist ein reverse proxy, was ist tailscale

| Wort | Bedeutung |
|---|---|
| **Docker** | Lässt Programme in geschlossenen Kisten (Containern) laufen, damit sie sonst nichts von deinem Rechner brauchen. `setup.sh` installiert es |
| **Compose** | Der Teil von Docker, der mehrere Container aus einer Datei startet |
| **`.env`** | Die Datei mit den Einstellungen deines Servers, neben `setup.sh` |
| **HTTPS** | Die verschlüsselte Verbindung. Handys verlangen sie, bevor eine Webseite sich wie eine App verhalten darf |
| **Domain** | Eine Adresse wie `music.example.com`, die du mietest |
| **DNS-Eintrag** | Sagt, zu welchem Rechner eine Domain führt |
| **Reverse Proxy** | Ein Programm, das Anfragen aus dem Internet annimmt, verschlüsselt und weiterreicht, zum Beispiel Caddy, Traefik oder nginx |
| **Tailscale** | Verbindet deine eigenen Geräte zu einem privaten Netz, egal wo sie sind. Nichts ist zum Internet offen |
| **Port** | Eine nummerierte Tür eines Rechners. Webseiten benutzen 80 und 443 |

## Ton {#audio-terms}
::also was ist flac, was ist aac, was ist verlustfrei

| Wort | Bedeutung |
|---|---|
| **Verlustfrei, FLAC** | Komprimiert, ohne etwas wegzulassen, höchstens etwa 60 MB pro Song |
| **AAC** | So komprimiert, dass man kaum hört, was fehlt, etwa 4 MB pro Song. Jedes Gerät kann es abspielen |
| **Überblenden** | Das Ende eines Songs und der Anfang des nächsten klingen zusammen |
