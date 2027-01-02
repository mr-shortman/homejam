---
title: Den Analyzer einrichten
description: Ein stärkerer Rechner hört sich jeden Song einmal an. Danach kannst du nach Stimmung und Klang suchen.
also: klanganalyse, ki modell, mulan, moss, grafikkarte, suche nach klang einrichten
source: ca3bb23c5dbd
---
Der Analyzer macht die [Suche nach Klang](sound-search), „Klingt ähnlich“, [Smart Shuffle](player#smart-shuffle) und die [Stimmungen des Radios](radio#mood) möglich. Der Rechner muss nur für neue Songs an sein. Alles bleibt auf deinen eigenen Rechnern, weder Musik noch Suchtexte gehen woandershin.

## Prozessor oder Grafikkarte? {#compare}
::also voraussetzungen analyzer, nvidia, cuda, vram, wie lange dauert die analyse, cpu oder gpu

| | Prozessor | NVIDIA-Karte mit 12 GB |
|---|---|---|
| Findet | Genres, Instrumente, Energie | auch Stimmungen, Situationen und worum es im Text geht |
| Zeit pro Song | etwa 7 Sekunden auf einem schnellen PC | etwa 10 Sekunden, gefunden wird er schon nach der ersten |
| Arbeitsspeicher | 6 GB | 8 GB, dazu 10,3 GB auf der Karte |
| Download beim ersten Start | etwa 5 GB | etwa 23 GB |

Das Programm selbst braucht noch einmal 10 GB Platz. Für ARM gibt es kein fertiges Image, nimm also einen PC.

## Einrichten {#setup}
::also analyzer installieren, analyzer hinzufügen, nvidia container toolkit

Für eine Grafikkarte installiere zuerst das [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html). Dann auf dem starken Rechner:

```sh
curl -fsSLO https://raw.githubusercontent.com/mr-shortman/homejam/main/setup.sh
bash setup.sh analyzer
```

Das Skript fragt nach der Adresse des Servers und der Anmeldung eines **Admins** und findet heraus, ob die Karte nutzbar ist. Der erste Start lädt die Modelle. Danach zeigt [[Einstellungen → Verwaltung → Klanganalyse]] den Fortschritt.

Neue Songs kommen zuerst und sind nach einer Minute auffindbar, während die Beschreibungen einer großen alten Bibliothek eine Nacht brauchen.

## Im Alltag {#daily}
::also analyzer stoppen, analyzer langsam, spielen, gpu belegt, threads, niedrige priorität

Du kannst ihn jederzeit stoppen, er macht dort weiter, wo er war. Er läuft mit niedriger Priorität. Braucht ein Spiel die Karte, wartet er und versucht es alle fünf Minuten wieder.

| Variable | Vorgabe | Bedeutung |
|---|---|---|
| `DEVICE` | `cpu` | `cuda` für die Grafikkarte |
| `THREADS` | `4` | Wie viel vom Prozessor er benutzen darf |
| `DESCRIPTIONS` | an | `off` lässt das große Modell weg, das Beschreibungen schreibt |
| `SERVER_URL` | nötig | Adresse des Servers |
| `ANALYZER_TOKEN` | nötig | Token aus [[Einstellungen → Verwaltung → Klanganalyse → Analyzer hinzufügen]] |

`./setup.sh logs analyzer` zeigt den Fortschritt und die restliche Zeit.

## Auch der Server braucht Arbeitsspeicher {#server-memory}
::also sound_search false, wenig arbeitsspeicher, 2 gb raspberry

Während jemand nach einer Beschreibung sucht, braucht der Server einige Minuten lang bis zu 2 GB. Bei weniger als 4 GB schaltet `setup.sh` diese Suche aus. „Klingt ähnlich“, Smart Shuffle und die Stimmungen gehen trotzdem.

:::details Von Hand
[[Einstellungen → Verwaltung → Klanganalyse → Analyzer hinzufügen]] zeigt ein Token und eine fertige Compose-Datei, beides nur einmal. Oder mit den Dateien des Repositorys:

```sh title=".env"
COMPOSE_FILE=compose.analyzer.yaml:compose.analyzer-gpu.yaml   # ohne das zweite für den Prozessor
SERVER_URL=https://music.example.com
ANALYZER_TOKEN=bn_...
DEVICE=cuda
```
:::
