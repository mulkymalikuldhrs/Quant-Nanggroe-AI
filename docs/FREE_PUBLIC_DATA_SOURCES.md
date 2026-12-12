# Free / Public Data Sources for QNA (no API key required)

QNA prefers providers that work without paid keys. The providers below are
free or public and are already wired into the data layer (see
`quant_nanggroe/data/providers/`). Set the corresponding env var only when a
provider needs it; otherwise leave it empty and the provider stays inert
(fail-closed) or uses its public endpoint.

## Already wired (no key needed)

| Source | Module | What it provides | Key required? |
|---|---|---|---|
| Yahoo Finance | `data/providers/yahoo.py` | OHLCV equity/forex/crypto, fundamentals | No |
| CoinGecko | `data/providers/coingecko.py` | Crypto prices, market cap, metadata | No (free tier) |
| Binance public | `data/providers/crypto_provider.py` / `providers/crypto_provider.py` | Crypto OHLCV, order book, trades | No (public endpoints) |
| SEC EDGAR | `data/providers/sec_edgar.py` | Filings, financials, XBRL | No (User-Agent only) |
| Frankfurter (ECB) | macro provider | FX rates (ECB reference) | No |
| FRED | `data/providers/...` / macro | Macro series | Free key (optional) |

## Optional (free key available)

| Source | Env var | Notes |
|---|---|---|
| Alpha Vantage | `QNAI_ALPHA_VANTAGE_API_KEY` | Free tier 25 req/day |
| FRED | `QNAI_FRED_API_KEY` | Free, instant signup |
| CoinGecko Pro | `QNAI_COINGECKO_API_KEY` | Higher limits |

## Wiring status

- `DataManager` registers providers by `ProviderType` (crypto/equity/forex/macro/news).
- `failover_provider.py` chains providers by priority; a missing key makes a
  provider inert rather than crashing.
- `quant_nanggroe/data/provider_registry.py` exposes `market_data_registry`,
  `macro_data_registry`, `news_data_registry`, etc.

## How to enable a free source

1. Leave its API-key env var empty in `.env` (or omit it).
2. Ensure the provider is registered in `DataManager` / `provider_registry`.
3. Verify with `python scripts/quality_gate.py` (import check) and a manual
   `fetch_ohlcv` smoke test.

## Not yet wired (candidates)

- Open-Meteo (weather, free) — not relevant to trading.
- Wikipedia / Wikidata — reference data only.
- Public RSS news feeds — candidate for `news_data_registry`.
- ECB SDW (Statistical Data Warehouse) — candidate for macro.

These are left as future work; do not fabricate data. Unknown is not zero.
