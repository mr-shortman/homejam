---
title: Come contribuire
description: Avvia Homejam dai sorgenti, modifica il codice e migliora questa guida.
also: sviluppo, sviluppatore, codice sorgente, compilare dai sorgenti, pull request, github
source: 9ffe27325f81
---
## Avviare Homejam dai sorgenti {#run}
::also server di sviluppo, sviluppo locale, uv sync, pnpm install

Ti servono [uv](https://docs.astral.sh/uv/), Node 24 con pnpm 11, ffmpeg e, per scaricare davvero da YouTube, Deno. Per PostgreSQL usa Docker come in questo esempio o un [database dedicato](database#external).

```sh
git clone https://github.com/mr-shortman/homejam && cd homejam
(cd backend && uv sync)
(cd frontend && pnpm install)
docker run -d --name homejam-db -e POSTGRES_PASSWORD=homejam -v homejam-db:/var/lib/postgresql -p 127.0.0.1:5432:5432 postgres:18-alpine
```

Attendi l’avvio di PostgreSQL. Avvia il backend in un terminale e il frontend in un altro. La password di esempio è solo per lo sviluppo locale.

```sh
export DATABASE_URL=postgresql://postgres:homejam@localhost:5432/postgres
cd backend && PUBLIC_URL=http://localhost:5173 DATA_DIR=./data uv run python -m homejam
```

```sh
cd frontend && pnpm dev
```

Apri `http://localhost:5173`. Trovi il codice per il primo account nell’output del server.

:::tip Un server pieno di musica inventata
`cd backend && uv run python ../ios/ci/demo_server.py /tmp/demo` avvia una demo con dati di prova. Accedi con `demo` e `demodemo`. Come i test del backend usa Docker o `TEST_DATABASE_URL` con il permesso di creare database. Usa una cartella dedicata alla demo perché viene sostituita a ogni avvio.
:::

## Verificare le modifiche {#check}
::also test, lint, scripts/check.sh, ci

```sh
scripts/check.sh            # Tutto
scripts/check.sh backend    # Oppure una parte sola: frontend, bridge, analyzer, node, desktop, android, setup, website
```

## Proporre le modifiche {#propose}
::also pull request, branch, develop, convenzioni

Crea un ramo a partire da `develop`. Scrivi codice, commenti e messaggi di commit in inglese, i testi dell’app in inglese **e** tedesco. In [AGENTS.md](https://github.com/mr-shortman/homejam/blob/main/AGENTS.md) trovi le convenzioni e i file da modificare insieme. In [development.md](https://github.com/mr-shortman/homejam/blob/main/docs/development.md) trovi altri dettagli sulle immagini e sui rilasci.

## Questo sito {#website}
::also modificare guida, sito documentazione, migliorare pagina, refuso nella guida, tradurre, traduzione, lingua mancante

Ogni pagina è un file Markdown in `website/content`, con una cartella per lingua. L’inglese è la base per tutte le traduzioni. Il link «Migliora questa pagina» in fondo a ogni pagina porta al file corrispondente. Per vedere il sito in locale esegui questo comando.

```sh
cd website && pnpm dev    # http://localhost:4321/docs/
```

Un test verifica i link, la presenza delle stesse sezioni in tutte le lingue e la corrispondenza dei nomi dei pulsanti con quelli dell’app. Per tradurre segui le istruzioni in [website/README.md](https://github.com/mr-shortman/homejam/blob/main/website/README.md).
