# T16.5 — Exness RSA signing + host discovery (mocked)

- **Task**: `plan/qna_plan.json` T16.5 (W16)
- **Branch**: `reconstruct_rust`, HEAD `9ecd84bd`, dirty worktree
- **Date (UTC)**: 2026-11-26T09:36Z
- **Files**: `quant_nanggroe/exchange/exness_broker.py` (new), `tests/test_exness_broker.py` (new)

## Implementation

- `ExnessBroker(ExchangeInterface)`; constructed with `ExchangeConfig` and an
  injectable `transport(method, url, headers, body) -> (status, headers, body)`.
  The default transport is stdlib `urllib`; tests never reach it.
- Env-gated: `EXNESS_API_KEY`, `EXNESS_API_SECRET` (PEM or base64 DER RSA
  private key), `EXNESS_API_HOST` (pin), `EXNESS_API_HOSTS` (candidates).
- `sign_request()` signs `METHOD\nPATH\nTIMESTAMP_MS\n + BODY` with RSA
  PKCS#1 v1.5 / SHA-256 and returns base64. `load_private_key()` accepts PEM
  and base64 DER; unusable key material raises `AuthenticationError` (never a
  `TypeError`).
- `_signed_headers()` sends `X-Exness-Key`, `X-Exness-Timestamp`,
  `X-Exness-Signature`. The secret is never placed in a header or an exception
  message.
- `discover_host()` probes `/api/v1/ping` over the candidate list, caches the
  first 200 in-process (`_host_cache`), and raises `ConnectionError` when none
  answer. A pinned `EXNESS_API_HOST` bypasses probing.
- HTTP mapping: 401/403 → `AuthenticationError` (negative control), 429 →
  `RateLimitError`, 402/insufficient → `InsufficientFundsError`, other ≥400 →
  `ExchangeError`, non-JSON → `ExchangeError`.
- Inert without BOTH credential halves: no network, `connect()` False,
  discovery `[]`. A half-configured pair raises `AuthenticationError`.

## Verification

```text
.venv\Scripts\python.exe -m pytest tests/test_exness_broker.py -q
9 passed

.venv\Scripts\python.exe -m pytest tests/test_exness_broker.py \
  tests/test_exness_discovery.py tests/test_exness_orders_negative.py -q
17 passed
```

Tests (mocked only, no sockets):

1. Signature deterministic, verifies against the public key, and changes with
   the body.
2. base64 DER secret loads.
3. **Negative control**: transport verifying against a different public key
   returns 401 → `AuthenticationError`.
4. Positive control: the matching key is accepted.
5. Key without secret → `AuthenticationError`, not `TypeError`.
6. Host discovery falls through a 503 candidate, selects the second, and a
   repeat call performs zero new probes (cache hit).
7. No credentials → `connect()` False, discovery `[]`, transport never called.
8. `connect()` issues the signed accounts request and reaches CONNECTED.
9. Streams are not implemented by this adapter (`subscribe_*` raise with a
   capability message) — no fake subscription.

`scripts/check_imports.py` → clean; `ruff check` on the new file → pass.

## Residual risk

- Real Exness responses are not validated here (CI has no credentials). Endpoint
  shapes follow the documented MT5 Web API and are asserted only against the
  mocked transport; a live smoke test remains gated on the owner provisioning
  a read-only key.
- Streaming is absent by design; callers poll REST.
- Capital remains NO-GO; T16.5 exposes no order path (T16.7 gates it).
