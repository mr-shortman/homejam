# Development

How it works and why: [architecture.md](architecture.md). Look: [design.md](design.md). For coding agents: [AGENTS.md](../AGENTS.md).

Requirements: [uv](https://docs.astral.sh/uv/), Node 24 + pnpm 11, ffmpeg/ffprobe on `PATH`, Docker (for PostgreSQL), Deno (only for
real YouTube downloads).

```sh
(cd backend && uv sync)                 # Python 3.12 venv with all dependencies
(cd frontend && pnpm install)
```

For local development, create a database once. The container and volume persist until you remove them.

```sh
docker run -d --name homejam-db -e POSTGRES_PASSWORD=homejam -v homejam-db:/var/lib/postgresql -p 127.0.0.1:5432:5432 postgres:18-alpine
```

Once PostgreSQL is ready, run the API in one terminal from the repository root.

```sh
export DATABASE_URL=postgresql://postgres:homejam@localhost:5432/postgres
cd backend && PUBLIC_URL=http://localhost:5173 DATA_DIR=./data uv run python -m homejam
```

Start the web app from the repository root in another terminal.

```sh
cd frontend && pnpm dev
```

The code for the first account is in the output of the server. `PUBLIC_URL` must be the URL the browser uses (here the Vite dev server, which proxies `/api` to :8000), otherwise the
Origin check refuses requests.

Checks (must be green before a change is done):

```sh
scripts/check.sh            # backend, bridge, analyzer and node: ruff format check, ruff, mypy, pytest · frontend: tsc, vitest, build · desktop: tsc, vitest · website: tsc, tests, build · android: unit tests, lint, build (only with an Android SDK)
scripts/check.sh backend    # or only one part: backend, frontend, bridge, analyzer, node, desktop, android, setup, website
```

The backend tests start a PostgreSQL of their own in Docker and remove it at the end. `TEST_DATABASE_URL` names another one instead; its user has to
be allowed to create databases.

**A new migration:** change `models.py`, then in `backend/` with `DATABASE_URL` as above and the server started once:
`uv run alembic revision --autogenerate --rev-id 0037 -m "what changes"`. Read what it wrote. The server runs it at its next start.

## Repository layout

| Path | Content |
|---|---|
| `backend/` | FastAPI app (`src/homejam`), Alembic migrations, pytest tests |
| `frontend/` | React + Vite SPA, PWA |
| `desktop/` | Desktop app for Linux and Windows: Electron around the web app |
| `ios/` | Native iOS app (SwiftUI), built on GitHub, installed by cable ([docs/ios-app.md](ios-app.md)) |
| `bridge/` | Program for the home network that plays on speakers (own Python package and image) |
| `analyzer/` | Program for a stronger computer that listens to the songs, for the search by sound (own Python package and image) |
| `node/` | Program for encrypted backups, distributed downloads and direct streaming (own Python package and image). The backend tests start it, with `restic` when it is installed |
| `android/` | Native Android app (Compose, Media3) ([android/README.md](../android/README.md)) |
| `setup.sh` | Sets up and manages the server, bridge, analyzer, nodes and apps; tests: `scripts/test-setup.sh` |
| `website/` | Documentation for users, static pages in several languages ([website/README.md](../website/README.md)) |
| `docs/` | Guides, architecture with its decisions, design system |
| `tasks/` | Workflow for small local models: task files and scripts ([tasks/README.md](../tasks/README.md)) |
| `scripts/check.sh` | All checks |
| `scripts/icons.sh` | Renders the PNG icons from `assets/icon.svg` |
| `scripts/tick.sh` | Makes the sound for matching the speakers of a party |
| `.pi/` | pi commands of that workflow, and extra rules that only small models get |

## Images

The images on `ghcr.io/mr-shortman` (`homejam`, `homejam-bridge`, `homejam-analyzer`, `homejam-node`) are built on GitHub by
[images.yml](../.github/workflows/images.yml):

- **A push to `main`** checks and builds all of them, for PCs and ARM (the analyzer only for PCs), as `latest` and with a tag of the
  date and commit, which stays.
- **Every day** it looks for a newer yt-dlp that is at least two days old. When there is one, the server and the node are tested and built from
  `main` with it. The lockfile in the repository does not change. GitHub stops such timers after 60 days without a commit; a click on
  "Enable workflow" starts them again.
- **By hand** (Actions → Images → Run workflow) another branch gets images with its name as tag, for `HOMEJAM_VERSION`.

A package is private after its first build. Make it public once: GitHub → Packages → the package → Package settings → Change visibility.

To build here instead: `docker compose build`, or `./setup.sh --build`, which also makes sure that no finished image replaces yours. For
several processors:

```sh
docker buildx build --platform linux/amd64,linux/arm64 -f docker/Dockerfile -t <registry>/homejam:latest --push .
```

To put a newer yt-dlp into the lockfile, adjust `exclude-newer` in `backend/pyproject.toml` if needed, run
`uv lock --upgrade-package yt-dlp --upgrade-package yt-dlp-ejs` in `backend/`, review the changes and run `scripts/check.sh backend`. The same in `node/`.

## Website

Run `scripts/check.sh website` from the repository root. See [website/README.md](../website/README.md) for local development and translations.
Choose **GitHub Actions** under **Settings → Pages → Build and deployment → Source** once. The
[Website workflow](../.github/workflows/website.yml) publishes [the guide](https://mr-shortman.github.io/homejam/docs/)
when its inputs change on `main`. The project root and `/docs/` both open the localized overview.

## Releases of the apps

| App | Before | Command |
|---|---|---|
| Android | raise `versionCode` and `versionName` in `android/app/build.gradle.kts` | `scripts/release-android.sh pi:/srv/homejam/data` for one server, `scripts/release-android.sh github` for everybody: `setup.sh` brings it from there to the servers of others. More: [android/README.md](../android/README.md) |
| Desktop | raise `version` in `desktop/package.json`, commit, push | `scripts/release-desktop.sh` (`--dry-run` only builds and signs). Needs `wine` for the installer for Windows |
| iOS | | built with every push, see [ios-app.md](ios-app.md) |

Publishing needs `gh auth login` or `GH_TOKEN`. The release of the desktop app has to stay the *latest* one, its updater looks there.

The desktop release needs the secret key of `desktop/homejam.asc`. Keep a backup of that key
(`gpg --armor --export-secret-keys "Homejam packages"`): with another one every user has to trust the new one by hand. For development,
`pnpm start` in `desktop/` runs the app from the source, and these build it:

```sh
cd desktop && pnpm install
pnpm run package          # AppImage and pacman package in desktop/release/ (needs Docker for the programs that read CDs)
pnpm run package:win      # on Linux too (needs Wine): Homejam-Setup.exe
```
