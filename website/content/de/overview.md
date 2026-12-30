---
title: Was ist Homejam?
description: Ein Musikdienst wie Spotify, der bei dir zu Hause läuft und dir gehört.
also: über, einführung, spotify alternative, wie funktioniert das, funktionen
source: eb6d9521b539
---
Homejam ist ein Musikdienst, den du selbst betreibst. Ein Rechner zu Hause bewahrt die Songs auf, und deine Handys, Browser und Lautsprecher spielen sie ab. Jeder in deinem Haushalt oder Freundeskreis bekommt ein Konto.

[In wenigen Schritten zum ersten Song](quickstart) oder [die Installation planen](plan#planner).

![Die Startseite von Homejam mit dem, was du zuletzt gehört hast](home)

## Was es kann {#features}
::also funktionen, features, möglichkeiten

| | |
|---|---|
| **Von überall füllen** | Durchsuche [YouTube Music](search) nach Songs, Alben und Künstlern, übernimm [Spotify-Playlists](spotify), lade [eigene Dateien](own-files) hoch, lies Audio-CDs ein oder spiel eine [Sammlung, die du schon hast](folders) |
| **Überall hören** | Browser, Linux, Windows, Android und iPhone, auch [offline](offline), und verlustfrei, wenn die Quelle es ist |
| **Alles von überall steuern** | Jedes Gerät [steuert jedes andere](devices). Mit einem kleinen Zusatzprogramm auch [Chromecast, Sonos, DLNA und Snapcast](speakers) |
| **Zusammen feiern** | In einer [Party](party) teilen sich alle eine Warteschlange. Gäste fügen über einen Link Songs hinzu, ohne Konto |
| **Neues finden** | In [Entdecken](explore) gibt es tägliche Empfehlungen, Mixe und Neuerscheinungen. Starte ein [Radio](radio) oder [suche nach Stimmung](sound-search) |
| **Für dich behalten** | [Private Songs](private) siehst nur du, nicht einmal der Admin |

## Die Teile und wie sie zusammenspielen {#parts}
::also architektur, komponenten, aufbau, server bridge analyzer

::diagram

- **Der Server** lädt, speichert und streamt die Musik. Die [PostgreSQL-Datenbank](database) für Konten, Playlists und Songdetails ist bei der Installation dabei.
- **Die Apps** verbinden sich mit deinem Server. Sie können Songs auch direkt von einer Node streamen.
- **Die Bridge** ist optional. Sie läuft bei dir zu Hause und lässt den Server auf [Lautsprechern](speakers) spielen.
- **Der Analyzer** ist optional. Er läuft auf einem stärkeren Rechner und hört sich jeden Song einmal an, für die [Suche nach Klang](analyzer).
- **Eine [Node](nodes)** auf einem anderen Rechner kann verschlüsselte [Backups](backup#nodes) speichern, bei Downloads helfen und Songs ausliefern.

## Was es nicht kann {#not}
::also lyrics, songtexte, video, podcasts, statistik, subsonic, fehlende funktionen, grenzen, macos app, alexa

- Keine **Videos**, keine **Songtexte**, keine Jahresstatistik.
- Keine Desktop-App für macOS. Die [Web-App](apps#browser) geht dort.
- Keine Schnittstelle für Subsonic-Apps. Homejam hat eigene.
- Kein AirPlay und kein Alexa über die [Bridge](speakers#compare).

## Was es kostet {#cost}
::also preis, kostenlos, abo, open source, lizenz

Nichts. Homejam ist Open Source unter der MIT-Lizenz, ohne Werbung, Abo oder Cloud im Hintergrund. Du brauchst einen Rechner, der immer an ist, und der braucht etwas Strom.

Ein Teil hat eine eigene Lizenz: Das Modell MuQ-MuLan für die Suche nach Klang darf nur nicht-kommerziell benutzt werden.

## Ist das erlaubt? {#legal}
::also legal, illegal, urheberrecht, nutzungsbedingungen, youtube

:::warning Nur für den privaten Gebrauch
Downloads von YouTube verstoßen gegen dessen Nutzungsbedingungen und können urheberrechtlich relevant sein. Betreibe Homejam nur für dich und einen geschlossenen Kreis, und gib Konten nur Leuten, die du kennst.
:::

Deshalb kommt niemand ohne Einladung hinein, und Musik bekommt nur, wer angemeldet ist. Eigene Dateien, CDs und Musikordner haben mit YouTube gar nichts zu tun.
