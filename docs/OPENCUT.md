# OpenCut embedded editor (proof of concept)

OpenCut is MIT-licensed and is embedded in the Assemble workspace through a
`QWebEngineView`. No external window is reparented.

## Current setup

```text
external/opencut/       OpenCut classic checkout (not committed)
URL:                    http://127.0.0.1:3000/projects
App tab:                Assemble → OpenCut Editor
```

Docker provides PostgreSQL and Redis. The Next.js dev server runs on the host
with Bun.

## Run

```powershell
docker compose -f external/opencut/docker-compose.yml up -d db redis serverless-redis-http
cd external/opencut
bun install
bun dev:web
```

## Required local patches

OpenCut classic is archived and its build has two missing exports:

```text
apps/web/src/actions/keybinding.ts
  add isShortcutKey()

apps/web/src/actions/definitions.ts
  add isActionWithOptionalArgs()
```

The local checkout also disables Next build type-checking for this proof of
concept because the archived branch has stale types.

## Qt WebEngine flags

The embedded Chromium sandbox fails on this Windows setup. The app sets:

```text
QTWEBENGINE_DISABLE_SANDBOX=1
QTWEBENGINE_CHROMIUM_FLAGS=--no-sandbox --disable-gpu
```

This is acceptable only because the web view loads a local OpenCut server, not
arbitrary web content. Revisit before shipping.

## Verified

```text
OpenCut landing page loads inside Qt WebEngine
OpenCut Projects page loads inside Qt WebEngine
Server returns HTTP 200
```

## Not production-ready

```text
OpenCut classic is archived
dev server, not a packaged service
PostgreSQL + Redis + Bun required
project/media bridge to Anime AI Studio is not implemented
export reliability not yet tested
Qt WebEngine sandbox disabled
installer packaging not done
```

## Licence

OpenCut: MIT.

Include the OpenCut copyright/licence notice in the shipped application.
