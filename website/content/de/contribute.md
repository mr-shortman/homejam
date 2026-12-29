---
title: Mitmachen
description: Homejam aus dem Quellcode starten, ändern und diese Doku verbessern.
also: entwicklung, entwickler, quellcode, selbst bauen, pull request, github
source: ab611a28fd82
---
## Aus dem Quellcode starten {#run}
::also entwicklungsserver, lokal entwickeln, uv sync, pnpm install

Du brauchst [uv](https://docs.astral.sh/uv/), Node 24 mit pnpm 11, ffmpeg und Deno für echte Downloads von YouTube.

```sh
git clone https://github.com/mr-shortman/homejam && cd homejam
(cd backend && uv sync)
(cd frontend && pnpm install)
```

Dann in zwei Terminals:

```sh
cd backend && PUBLIC_URL=http://localhost:5173 DATA_DIR=./data uv run python -m homejam
cd frontend && pnpm dev
```

Öffne `http://localhost:5173`. Der Code für das erste Konto steht in der Ausgabe des Servers.

:::tip Ein Server voller erfundener Musik
`cd backend && uv run python ../ios/ci/demo_server.py /tmp/demo` braucht kein Netz. Benutzer `demo`, Passwort `demodemo`.
:::

## Deine Änderung prüfen {#check}
::also tests, lint, scripts/check.sh, ci

```sh
scripts/check.sh            # alles
scripts/check.sh backend    # oder ein Teil: frontend, bridge, analyzer, desktop, android, setup, website
```

## Vorschlagen {#propose}
::also pull request, branch, develop, konventionen

Zweige von `develop` ab. Code, Kommentare und Commits sind auf Englisch, Texte der App auf Englisch **und** Deutsch. [AGENTS.md](https://github.com/mr-shortman/homejam/blob/main/AGENTS.md) nennt die Konventionen und welche Dateien zusammengehören. [development.md](https://github.com/mr-shortman/homejam/blob/main/docs/development.md) erzählt mehr über Images und Releases.

## Diese Website {#website}
::also doku bearbeiten, dokumentation, seite verbessern, tippfehler in der doku, übersetzen, übersetzung, sprache fehlt

Jede Seite ist eine Markdown-Datei unter `website/content`, mit einem Ordner pro Sprache. Englisch ist die Quelle aller anderen. „Diese Seite verbessern“ am Ende jeder Seite führt zu ihrer Datei. So siehst du sie bei dir:

```sh
cd website && pnpm dev    # http://localhost:4321
```

Ein Test prüft die Links, ob alle Sprachen dieselben Abschnitte haben und ob jeder Knopf der App so heißt wie in der App. Wie man übersetzt: [website/README.md](https://github.com/mr-shortman/homejam/blob/main/website/README.md).
