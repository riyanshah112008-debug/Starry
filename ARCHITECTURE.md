# Starry — Target Architecture (In-Place Python Rewrite)

## Decision

The repository is being rewritten **in place**: the Python application is the
canonical Starry runtime, and the Node.js implementation is removed once its
Python replacement has passed parity gates. There is no second, parallel
application — one source tree, one runtime, one command registry.

Production safety (user-confirmed):

- Render keeps building the **Node image** from `main` until every parity gate
  passes. The rewrite lands on the migration branch; `main` (production) is
  untouched until the final switch.
- At the switch, `render.yaml` / `Dockerfile` point at the Python runtime in
  the same change. The Node image remains recoverable from Render's deploy
  history (documented rollback).
- Production MongoDB stays the source of truth throughout: same collections,
  same document shapes, same encryption formats, same OAuth refresh tokens.

## Package layout

The runtime package is `starry/` (top-level, importable as `starry.*`).
The former `starry_py/` tree has been dissolved into it.

```
starry/
  main.py            # ASGI entrypoint (uvicorn) — python -m starry.main
  app.py             # FastAPI application factory (routes + bot lifecycle)
  config.py          # Typed Settings parsed from environment variables
  api/               # HTTP layer: FastAPI routers (one per dashboard area)
  bot/               # Discord gateway runtime (client, cogs, lifecycle)
  services/          # Feature engines (business logic, one per Node module)
  policies/          # Pure decision/rule modules (no I/O, fully unit-tested)
  domain/            # Domain models and settings validation
  persistence/       # MongoDB repositories and connection management
  security/          # OAuth, sessions, encryption, Turnstile
```

Layering rules (enforced by review and by the pure-module test style):

- `policies/` and `domain/` import nothing from the app — pure functions and
  dataclasses only. This is where exact Node behaviour parity is pinned.
- `services/` may import `policies`, `domain`, `persistence`.
- `api/` and `bot/` may import `services`, `security`, `persistence`,
  `config`. They never contain business rules.
- `security/` is self-contained (no feature imports).

## Node → Python mapping

Each Node file is rewritten as its Python counterpart; the Node file is
deleted in the same pull request once the ported behaviour passes its parity
tests. The mapping is fixed so review is mechanical:

| Node source                     | Python replacement                  |
| ------------------------------- | ----------------------------------- |
| `src/index.js`                  | `starry/main.py` + `starry/bot/`    |
| `src/config.js`                 | `starry/config.py`                  |
| `src/modules/*.js` (engines)    | `starry/services/*.py`              |
| `src/modules/automod.js`, etc.  | `starry/policies/*.py` (rules) + service wiring |
| `src/commands/**`               | `starry/bot/cogs/**` (slash + prefix) |
| `src/models/*.js`               | `starry/persistence/` + `starry/domain/` |
| `src/utils/*.js`                | `starry/security/*.py` or the matching layer |
| `src/modules/dashboardServer.js`| `starry/app.py` + `starry/api/`     |

Already-ported behaviour (parity-tested): AutoMod content rules, giveaway
draws, leveling math, birthday scheduling, moderation action bounds and
hierarchy, security-log embed assembly, welcome/goodbye templating, auth
routes and session/OAuth security.

## Rewrite order (each step = one reviewed PR)

1. **Architecture redesign** (this PR): canonical `starry/` package, CI,
   Docker entrypoint, and this document.
2. **Gateway runtime**: real command registry (slash + prefix), event loader,
   reconnection and graceful shutdown in `starry/bot/` — replacing
   `src/index.js` / `commandHandler.js` behaviour.
3. **Feature cogs in dependency order**: moderation → automod/anti-abuse →
   leveling/birthdays/giveaways (logic already ported) → tickets/verification
   → music (Lavalink) → dashboard/API parity.
4. **Data-layer contract tests** proving MongoDB reads/writes produce the same
   documents the Node runtime produced.
5. **Node removal + production switch**: delete remaining `src/**` Node bot
   code and the Node test suites, flip `render.yaml`/`Dockerfile`, after every
   gate above is green.

## Test strategy

- `tests_python/` — pytest suite (parity + unit + API contract tests). It is
  merged into `tests/` at step 5 when the Node suites retire.
- Node suites keep running untouched until step 5: they are the regression
  safety net for behaviour not yet ported.
- Every ported module must have tests that pin the Node behaviour verbatim,
  including known quirks (documented in each module's docstring).
