# Deprecated / unused API surface

Register for backend routes marked `DEPRECATED (v8.1.0 triage)` in source. A
route listed here is still mounted and still answers — it is **not deleted** —
but no dashboard page or shipped client calls it, and no plan task depends on
it. This document exists so the annotation in source points at a real record.

Status as of 2026-12-06, branch `reconstruct_rust`.

## Options (`quant_nanggroe/api/routes/options.py`)

Six route operations, all under the options router prefix:

| Method | Path | Source line | Dashboard callers |
|---|---|---|---|
| GET | `/chain/{symbol}` | 59 | none |
| GET | `/positions` | 74 | none |
| POST | `/analyze` | 88 | none |
| POST | `/vol-surface` | 160 | none |
| POST | `/strategy` | 193 | none |
| POST | `/strategy/named` | 253 | none |

## Reinforcement learning (`quant_nanggroe/api/routes/rl.py`)

Three route operations:

| Method | Path | Source line | Dashboard callers |
|---|---|---|---|
| POST | `/train` | 30 | none |
| POST | `/inference` | 92 | none |
| GET | `/agents` | 125 | none |

## Deliberately not listed

- `GET /api/colony/status` (`colony.py:130`) — **live**. It is consumed by
  `dashboard/src/app/colony/page.tsx` through `colonyApi.status()`. The
  `DEPRECATED` annotation that used to sit above it was stale and has been
  replaced with a live-consumer annotation.

## Why these are not deleted yet

Removal requires tracing dynamic imports, registries, configuration references,
and external callers (AGENTS.md §5). None of those traces is complete for these
routers, and deleting a mounted route is not required to finish the dashboard
wiring. They remain visible in OpenAPI and fail closed through their existing
handlers.

Adding a caller is allowed; if one is added, remove the route from this register
and change the source annotation to name the consumer.
