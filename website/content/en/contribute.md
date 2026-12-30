---
title: Contribute
description: Run Homejam from the source, change it, and improve this documentation.
also: development, developer, source code, build from source, pull request, github
---
## Run it from the source {#run}
::also dev server, local development, uv sync, pnpm install

You need [uv](https://docs.astral.sh/uv/), Node 24 with pnpm 11, ffmpeg, and Deno for real downloads from YouTube. For PostgreSQL use Docker as shown here or a [dedicated database](database#external).

```sh
git clone https://github.com/mr-shortman/homejam && cd homejam
(cd backend && uv sync)
(cd frontend && pnpm install)
docker run -d --name homejam-db -e POSTGRES_PASSWORD=homejam -v homejam-db:/var/lib/postgresql -p 127.0.0.1:5432:5432 postgres:18-alpine
```

Wait for PostgreSQL to start. Use these commands for the backend in one terminal and the frontend in another. The example password is for local development only.

```sh
export DATABASE_URL=postgresql://postgres:homejam@localhost:5432/postgres
cd backend && PUBLIC_URL=http://localhost:5173 DATA_DIR=./data uv run python -m homejam
```

```sh
cd frontend && pnpm dev
```

Open `http://localhost:5173`. The code for the first account is in the output of the server.

:::tip A server full of invented music
`cd backend && uv run python ../ios/ci/demo_server.py /tmp/demo` starts a demo with test data. Use `demo` and `demodemo`. Like the backend tests, it uses Docker or `TEST_DATABASE_URL` with permission to create databases. Use a dedicated demo folder because it gets replaced on each run.
:::

## Check your change {#check}
::also tests, lint, scripts/check.sh, ci

```sh
scripts/check.sh            # everything
scripts/check.sh backend    # or one part: frontend, bridge, analyzer, node, desktop, android, setup, website
```

## Propose it {#propose}
::also pull request, branch, develop, conventions

Branch off `develop`. The code, comments and commits are in English, texts of the app in English **and** German. [AGENTS.md](https://github.com/mr-shortman/homejam/blob/main/AGENTS.md) lists the conventions and which files belong together. [development.md](https://github.com/mr-shortman/homejam/blob/main/docs/development.md) tells more about images and releases.

## This website {#website}
::also edit docs, documentation website, improve page, typo in docs, translate, translation, language missing

Every page is a Markdown file under `website/content`, with one folder per language. English is the source of all others. "Improve this page" at the end of each page leads to its file. To see it here:

```sh
cd website && pnpm dev    # http://localhost:4321/docs/
```

A test checks links, that all languages have the same sections, and that every button of the app is called as in the app. How to translate: [website/README.md](https://github.com/mr-shortman/homejam/blob/main/website/README.md).
