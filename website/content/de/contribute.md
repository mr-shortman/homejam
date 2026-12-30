---
title: Mitmachen
description: Homejam aus dem Quellcode starten, ändern und diese Doku verbessern.
also: entwicklung, entwickler, quellcode, selbst bauen, pull request, github
source: 9ffe27325f81
---
## Aus dem Quellcode starten {#run}
::also entwicklungsserver, lokal entwickeln, uv sync, pnpm install

Du brauchst [uv](https://docs.astral.sh/uv/), Node 24 mit pnpm 11, ffmpeg und Deno für echte Downloads von YouTube. Nutze für PostgreSQL wie hier gezeigt Docker oder eine [eigene Datenbank](database#external).

```sh
git clone https://github.com/mr-shortman/homejam && cd homejam
(cd backend && uv sync)
(cd frontend && pnpm install)
docker run -d --name homejam-db -e POSTGRES_PASSWORD=homejam -v homejam-db:/var/lib/postgresql -p 127.0.0.1:5432:5432 postgres:18-alpine
```

Warte, bis PostgreSQL gestartet ist. Starte das Backend in einem Terminal und das Frontend in einem zweiten. Das Beispielpasswort ist nur für die lokale Entwicklung gedacht.

```sh
export DATABASE_URL=postgresql://postgres:homejam@localhost:5432/postgres
cd backend && PUBLIC_URL=http://localhost:5173 DATA_DIR=./data uv run python -m homejam
```

```sh
cd frontend && pnpm dev
```

Öffne `http://localhost:5173`. Der Code für das erste Konto steht in der Ausgabe des Servers.

:::tip Ein Server voller erfundener Musik
`cd backend && uv run python ../ios/ci/demo_server.py /tmp/demo` startet eine Demo mit Testdaten. Melde dich mit `demo` und `demodemo` an. Wie die Backend-Tests nutzt sie Docker oder `TEST_DATABASE_URL` mit dem Recht, Datenbanken anzulegen. Nimm einen eigenen Demo-Ordner, da er bei jedem Start ersetzt wird.
:::

## Deine Änderung prüfen {#check}
::also tests, lint, scripts/check.sh, ci

```sh
scripts/check.sh            # alles
scripts/check.sh backend    # oder ein Teil: frontend, bridge, analyzer, node, desktop, android, setup, website
```

## Vorschlagen {#propose}
::also pull request, branch, develop, konventionen

Zweige von `develop` ab. Code, Kommentare und Commits sind auf Englisch, Texte der App auf Englisch **und** Deutsch. [AGENTS.md](https://github.com/mr-shortman/homejam/blob/main/AGENTS.md) nennt die Konventionen und welche Dateien zusammengehören. [development.md](https://github.com/mr-shortman/homejam/blob/main/docs/development.md) erzählt mehr über Images und Releases.

## Diese Website {#website}
::also doku bearbeiten, dokumentation, seite verbessern, tippfehler in der doku, übersetzen, übersetzung, sprache fehlt

Jede Seite ist eine Markdown-Datei unter `website/content`, mit einem Ordner pro Sprache. Englisch ist die Quelle aller anderen. „Diese Seite verbessern“ am Ende jeder Seite führt zu ihrer Datei. So siehst du sie bei dir:

```sh
cd website && pnpm dev    # http://localhost:4321/docs/
```

Ein Test prüft die Links, ob alle Sprachen dieselben Abschnitte haben und ob jeder Knopf der App so heißt wie in der App. Wie man übersetzt: [website/README.md](https://github.com/mr-shortman/homejam/blob/main/website/README.md).
