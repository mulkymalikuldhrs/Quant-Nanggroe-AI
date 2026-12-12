# Configurable LLM provider + doctor repairs — 2026-12-03

Wave W26. Scope: make the LLM endpoint (custom base URL, API key, model) a
server-side setting edited from the dashboard and CLI, consumed by every agent
call path, and give `doctor` bounded auto-repair.

## What changed

| Path | Change |
|---|---|
| `quant_nanggroe/llm/provider_settings.py` | New settings source. Atomic write of `config/llm_providers.json` (mode 0600 on POSIX), env override, masked public view, `resolve()`, `probe()`. |
| `quant_nanggroe/engine/llm_router.py` | `LLMRouter.from_settings()`; `get_llm_router()` seeds from settings and stays empty (fail-closed) when no key exists. |
| `quant_nanggroe/api/routes/llm_providers.py` | `GET` masked, `PUT` role-guarded, `POST /test` calls `GET /models`. Mounted in `api/app.py`. |
| `dashboard/src/app/settings/page.tsx` | "LLM Provider" card: provider, model, base URL, key (write-only field), timeout, Save/Test/Clear. |
| `dashboard/src/lib/api-client.ts` | `llmProvidersApi` + types. |
| `qna.py` | `qna.py llm show\|set\|test`; `qna.py doctor [--fix] [--json] [--strict]`. |
| `scripts/self_eval_council.py` | `run_agent` posts to the configured OpenAI-compatible `/chat/completions` instead of spawning Hermes. Unparseable output → `insufficient_data`. |
| `quant_nanggroe/agents/graph.py` | `get_trading_graph` prefers `provider_settings.resolve()` over env defaults. |
| `quant_nanggroe/engine/api/health.py` | `SAFE_FIXES` extended (data/config dirs, key-file permissions, allowlisted package installs); dependency check; Doctor fixes require ADMIN; provider-settings key counts as configured. |
| `.gitignore`, `.env.example` | `config/llm_providers.json` ignored; `QNA_LLM_*` overrides documented. |

## Security invariants (asserted)

- `public_view()` never contains `api_key`; only `api_key_set` and `…last4`.
- Saving without a key preserves the stored key; clearing needs
  `clear_api_key`.
- `base_url` must be `http(s)`.
- `resolve()` raises when no key is configured.
- Environment wins over the file and is not persisted.
- `POST /api/system/doctor/fix` requires `UserRole.ADMIN`; unknown fix ids
  apply nothing.
- Install fixes are a closed map (`install_openai`…); no caller-supplied
  package or command reaches `pip`.

## Verification

```
.venv/Scripts/python.exe -m pytest tests/test_llm_provider_settings.py \
  tests/test_doctor_endpoint.py tests/test_self_eval_council.py \
  tests/test_api_boots.py -q
46 passed, 1 skipped
```

The route package guard (`tests/test_api_boots.py`) caught `llm_providers`
missing from `routes.__all__`; it is now declared and imported, and the file
passes 9/9. `probe()` runs via `asyncio.to_thread` so a slow endpoint cannot
block the API event loop.

```
.venv/Scripts/python.exe qna.py llm show      # exit 0, api_key_set=false
.venv/Scripts/python.exe qna.py doctor        # exit 0, findings listed
cd dashboard && npx tsc --noEmit              # exit 0
```

CLI write/read round-trip against a temp `QNA_LLM_CONFIG` produced
`api_key_set: true`, `api_key_hint: "…9876"`, with no key in stdout.

## Residual risk / limits

- Provider writes (`PUT`) and probes (`POST /test`) require `UserRole.ADMIN`.
  `/test` never pairs a caller-supplied `base_url` with the stored key: an
  explicit URL override must come with an explicit `api_key`, and `probe()`
  does not follow redirects. Changing `base_url` through `save()` also
  requires an explicit key or `clear_api_key`, so an endpoint edit cannot
  silently redirect a stored or environment key.
- `POST /test` remains an SSRF-capable surface for an ADMIN supplying an
  explicit key; private/local targets are intentionally allowed for local
  models.
- Package-install repairs are unpinned (`pip install <pkg>`) and need network.
  They are opt-in via `qna.py doctor --fix` or an explicit ADMIN API call.
- The council remains evidence-blocked: no provider in this environment has
  returned parseable JSON. T10.4 stays `blocked`; capital stays **NO-GO**.
- Dashboard was typechecked and opened on `/settings` against the live API;
  the LLM Provider card rendered with provider/model/timeout fields and the
  key badge. That browser session had no operator API key, so the page showed
  `401 Unauthorized` and no save-through-UI round trip was performed; the
  server-side write path is covered by the CLI round-trip above and the API
  tests. Screenshot:
  `plan/reports/visual/dashboard_settings_llm_2026-12-03/settings.png`.
