# F-05b provenance audit — BTC-USD OOS cache — 2026-12-12

**Scope:** `C:/qna_main` (Python runtime). Read-only audit. `C:/qna_rust` not touched.
**Status legend:** `VERIFIED` = executed and observed in this session; `BLOCKED` = needs an owner decision only the owner can give.

**Bottom line.** Random/synthetic volume from `scripts/fetch_real_ohlcv.py` **cannot** reach the observed cache in the current code: the write path is isolated, the historical leak is fixed and pinned by tests, and `data/synthetic_ohlcv/` does not exist. The remaining blocker is **(a) the observed cache's interval/provenance**, not (b) a missing venue feed — a live yfinance pull reproduces the cached 1h prices and its exact 7 holes — and not (c) alone: O5 is a necessary upstream decision but is not sufficient, because the current files still fail the interval/identity gates. The OOS default input, `BTC-USD_1h.tradeable.csv`, is `CORRUPT` (7 feed-side holes, max 4d5h) and its volume is yfinance's sparse field (51.0% zeros; daily sums ~22% of the 1d file). The 730-row 1d file is `CLEAN` and volume-complete but has **no identity sidecar**, so the provenance gate refuses it outright.

**No data was re-ingested or replaced.** All three BTC-USD cache files are byte-identical to their pre-audit hashes; the 1d file still has no sidecar; `data/oos_evidence/` was not written; no `.env`, credential, or live-broker setting was touched; no code was edited; no commit or push was made.

---

## 1. The fetch script and its write path

`scripts/fetch_real_ohlcv.py` (279 lines, unmodified in the working tree; clean per `git diff --stat`).

| Line | Symbol | Evidence |
|---|---|---|
| 32–37 | `_CACHE_DIR`, `_SYNTHETIC_DIR` | `data/cached_ohlcv` vs `data/synthetic_ohlcv`; comment states synthetic bars "must never share a path with fetched bars" |
| 109–116 | missing-volume branch | refuses the symbol and returns `None`; explicitly says a random proxy "written into `cached_ohlcv/` would make synthetic volume indistinguishable from measured volume downstream" |
| 130–150 | `generate_garch_ohlcv` | line 145 `volume = rng.integers(10_000, 100_000, n)`; line 141 `close = 100 * np.exp(cumsum(returns))` — price anchored at 100 |
| 153–194 | `save_csv` | line 154 `target = _SYNTHETIC_DIR if synthetic else _CACHE_DIR`; sidecar written next to the target (161–191) |
| 197–205 | `csv_has_min_rows` | row count only (>= 100), no provenance check |
| 237 | skip check | `if not args.force and csv_has_min_rows(symbol)` — treats any >=100-row cache file as good |
| 246–251 | `--skip-coingecko` | calls `save_csv(symbol, df, synthetic=True)` |
| 254–263 | real / fallback | line 257 `save_csv(symbol, df)` (real, no flag → `_CACHE_DIR`); line 262 `save_csv(..., synthetic=True)` |

**Isolation is at the write, not the print.** Every synthetic path passes `synthetic=True` (249, 262); every real path omits it (257). `save_csv` maps that flag to a different directory (154) and a different sidecar body (161–191 vs 175–188). The observed sidecar carries `admission_eligible: False` and `venue_provenance: aggregator:coingecko` (175–188); the synthetic sidecar carries `source: synthetic` and "NOT market data" (161–169).

**Historical leak, fixed today.** Commit `01ef6254f` (2026-12-12 00:00:47 +0700) removed old lines 110–112 of this file:

```python
rng = np.random.default_rng(42)
print(f"  [WARN] No volume data for {symbol}, generating proxy")
df["volume"] = rng.integers(10_000_000, 100_000_000, len(df))
```

those rows were then written by `save_csv(symbol, df)` into the observed cache. The current code returns `None` instead (109–116). The test docstring in `tests/test_fetch_real_ohlcv_provenance.py` (lines 3–6) records the same defect: "used to write random volume into the observed `cached_ohlcv/` tree when CoinGecko returned no volume."

**Tests that pin it** (`tests/test_fetch_real_ohlcv_provenance.py`, 3 passed):
- `test_missing_volume_refuses_observed_series` — no volume → `None`, no write.
- `test_observed_sidecar_records_hash_and_refuses_admission` — observed sidecar has `admission_eligible is False`, correct sha256.
- `test_synthetic_sidecar_stays_synthetic` — synthetic row lands in the synthetic tree with `source: synthetic`, no `admission_eligible`.

**No synthetic artifacts exist.** `data/synthetic_ohlcv/` does not exist (`ls` → No such file or directory), so this script has never produced a synthetic file in this checkout. `data/cached_ohlcv/` contains only the three BTC-USD files plus forex files, all with their own sidecars.

**One functional mismatch worth recording (not a leak):** the script writes `{SYMBOL}.csv` (e.g. `BTC.csv`, line 156) to both trees, while the OOS producer reads `data/cached_ohlcv/BTC-USD_1h.tradeable.csv` (`scripts/build_oos_evidence_v2.py:60`) and the observed cache uses that name. So `fetch_real_ohlcv.py` cannot populate or overwrite the observed OOS input at all — the filename namespace is different. This also means the old random-volume path could not have targeted `BTC-USD_1h.tradeable.csv`; it would have written `BTC.csv`.

**Latent guard gap (not a live leak):** line 237 trusts any >=100-row file in `_CACHE_DIR` without checking provenance or that it is not synthetic. Today synthetic never lands there, so nothing is skipped incorrectly; the gap would only matter if a synthetic file were placed in the cache by another tool.

---

## 2. The observed BTC-USD cache — inventory and measurements

All files under `data/cached_ohlcv/` (gitignored: `.gitignore:39` `/data/`).

| File | Rows | Range (UTC) | Sidecar | sha256 sidecar vs file | Authenticity | Verdict |
|---|---|---|---|---|---|---|
| `BTC-USD_1h.tradeable.csv` | 17,317 | 2024-11-26 00:00 → 2026-11-25 10:00 | yes, new schema `qna.ohlcv_provenance.v1`, stamped 2026-12-09T22:06:32Z | **match** (`9a2191f4…`) | **CORRUPT** — `interval_structure` FAIL: 7 holes, max 363,600 s | not admissible (`admission_eligible: false`, `venue_provenance: UNVERIFIED`, `synthetic_volume: UNKNOWN`) |
| `BTC-USD_1d.tradeable.csv` | 730 | 2024-11-25 → 2026-11-24 | **none** | n/a | **CLEAN** | gate refuses: "no provenance sidecar" |
| `BTC-USD_1d.tradeable.5y.csv` | 1,825 | 2021-12-04 → 2026-12-02 | yes, legacy yfinance schema (2026-12-04T01:28:15Z) | **match** (`bc0ae406…`) | **CLEAN** | sidecar has no `venue_provenance` / `admission_eligible` keys; note says 2026-12-03 absent from Yahoo response |

The 1h sidecar body is verbatim: `venue_provenance: "UNVERIFIED"`, `synthetic_volume: "UNKNOWN"`, `admission_eligible: false`, `rows: 17317`, `first_bar: 2024-11-26T00:00:00+00:00`, `last_bar: 2026-11-25T10:00:00+00:00`, `recorded_utc: 2026-12-09T22:06:32.688666+00:00`. Its sha matches the file, and its `recorded_utc` is 14 days after the file mtime (2026-11-25T17:56:30Z), i.e. the identity was stamped after the fact — it is a measurement sidecar, not an ingest record. That is consistent with `stamp_provenance` (`build_oos_evidence_v2.py:92–117`) being run on 2026-12-09: it writes `UNVERIFIED`/`UNKNOWN`/`False` by design.

### 2.1 The 1h volume is incomplete, and the 7 holes are feed-side

- 8,827 of 17,317 bars have `volume == 0` (**50.98%**). Nonzero volume: min 73,728, median 614,095,000, max 52,444,200,000. Zero rate is ~50% in every UTC hour (0.36–0.56), so it is not a time-of-day schedule.
- 7 interval holes: 2025-01-02 15:00 (2 h), 2025-11-21 10:00 (**4 d 5 h**), 2025-11-29 19:00 (21 h), 2025-12-01 07:00 (1 d 12 h), 2026-05-06 00:00 (13 h), 2026-05-08 03:00 (2 h), 2026-07-14 00:00 (22 h).
- 1h daily volume sums vs the 1d file: median ratio **0.2164**, p10 0.0448, p90 0.4855; 659 of 725 days < 0.5. Correlation between the day's zero fraction and the ratio is **−0.7161**; median ratio by zero-quartile falls monotonically 0.4444 → 0.2619 → 0.1697 → 0.0555. The shortfall tracks missing hours, which is the signature of a partial volume series, not a constant unit/scope difference.
- **A fresh yfinance pull reproduces the cache almost exactly** (BTC-USD, 730d, 1h, `auto_adjust=True`): 17,326 rows, 2024-12-12 → 2026-12-11 19:00; 16,933 overlapping bars; **open exact on 16,933/16,933**; close exact on 16,932/16,933 (the single exception is the final bar 2026-11-25 10:00, +101.789); volume exact on **99.9705%**; both zero 8,634, cache-zero-only 0, yfinance-zero-only 2; max abs volume diff 1.27614e9. The fresh pull has **the same 7 holes with the same boundaries and lengths**. The cached file is therefore the yfinance 1h pull, including its gaps and its sparse volume.

### 2.2 The 1d file is clean but unidentifiable

730 rows, no zero volume (min 9.08e9, max 1.817e11), volume matches yfinance 1d on 99.8599% of overlapping bars, open exact on 713/714, authenticity `CLEAN` (`gap_continuity` rho 0.0047, `zero_gap_rate` 7.68%). It has no sidecar, so `verify_provenance` refuses it (`REFUSED: no provenance sidecar`). A copy stamped in scratch (not the observed file) verifies by sha but still returns `venue_provenance: UNVERIFIED`, `synthetic_volume: UNKNOWN`, `admission_eligible: false`, and `validate_evidence` reports: `data_source is not admission eligible (venue_provenance='UNVERIFIED', authenticity='CLEAN')`.

### 2.3 Other provenance/audit material inspected

- `logs/audit/file_census.csv` and `logs/qa/visibility_2026-12-05_final/files.csv` — inventory only (tracked/ignored/class); no provenance, and all three BTC files are `IGNORED`/gitignored.
- `data/oos_evidence/` — three v2 JSONs dated 2026-12-11 23:59 (before this audit) plus `_v1_superseded/`; my read-only producer run wrote nothing there (no new files, mtimes unchanged).
- `logs/backend/api/market/candles/btc-usd/` — 503 responses from the backend candle API (Dec 4–5), i.e. that route was unreliable; it is not the source of the cache (the cache matches yfinance).

---

## 3. What is isolated vs what is not

**Isolated (proven by code + tests + filesystem):**
- GARCH/random volume from `fetch_real_ohlcv.py` writes only to `data/synthetic_ohlcv/` (line 154), with a synthetic sidecar (161–169), and never to `data/cached_ohlcv/`.
- Missing CoinGecko volume now refuses the symbol instead of fabricating volume (109–116), closing the old lines 110–112 leak.
- The observed data path requires real volume and emits `admission_eligible: False` (175–188), so even a successful observed write cannot be admitted as OOS evidence.
- `data/synthetic_ohlcv/` does not exist, so no synthetic output exists in this checkout.
- The observed 1h volume is **not** the old random proxy: the old range was uniform integers in [10,000,000, 100,000,000) on every row, while the file has 51% exact zeros and nonzero values up to 5.24e10, matching yfinance 99.97%. It is also not the GARCH generator, whose prices are anchored at 100 (line 141) versus observed 55,699–126,149.

**Not isolated (real provenance gaps, but not this script's leak):**
- The 1h file's 7 interval holes and 51% zero volume are properties of the yfinance 1h feed, reproduced exactly by a fresh pull. They are an interval/integrity defect in the cached artifact, not synthetic injection.
- The 1d file has no identity sidecar, and the 1h sidecar is a post-hoc stamp with `UNVERIFIED`/`UNKNOWN`. These are provenance metadata gaps that predate and are independent of `fetch_real_ohlcv.py`.
- The 5y sidecar is a legacy schema that does not carry `venue_provenance`/`admission_eligible`, so the new gate can hash-match but cannot evaluate admission.

**Verdict on the specific question:** random/synthetic volume cannot reach the observed cache today, and the historical random-volume defect is not the provenance of any current BTC-USD file. The observed cache's problem is interval integrity (1h holes) and volume/identity provenance (1h `UNKNOWN`, 1d missing sidecar).

---

## 4. Gate command and exact output

Read-only. `.venv/Scripts/python.exe -m pytest tests/test_oos_provenance_gate.py -v --basetemp="C:/Users/Hi/.hermes/cache/scratch/pytest_f05b"`

```
tests/test_oos_provenance_gate.py::test_absent_sidecar_is_refused PASSED [ 33%]
tests/test_oos_provenance_gate.py::test_mismatched_sha_is_refused PASSED [ 66%]
tests/test_oos_provenance_gate.py::test_matching_sidecar_is_accepted_but_inadmissible PASSED [100%]
============================= 3 passed in 11.98s ==============================
```

Note: the first invocation without `--basetemp` aborted in pytest's session-finish tmp cleanup with `PermissionError: [WinError 5] Access is denied: C:\Users\Hi\AppData\Local\Temp\pytest-of-Hi\pytest-current`. That is a Windows pytest tmp-cleanup environment artifact, not a test failure; with `--basetemp` in scratch all three pass. The tests themselves assert exactly the behaviour quoted: absent sidecar refused, sha mismatch refused, matching sidecar accepted but `admission_eligible is False` and `venue_provenance == "UNVERIFIED"`.

Related read-only runs:
- `.venv/Scripts/python.exe -m pytest tests/test_fetch_real_ohlcv_provenance.py -v` → **3 passed** (refuses missing volume; observed sidecar hash + `admission_eligible False`; synthetic stays synthetic).
- `.venv/Scripts/python.exe -m pytest tests -k provenance -q` → **18 passed, 3650 deselected** (77.26s).

Producer, read-only (no `--write`; it printed and exited without persisting):

```
$ .venv/Scripts/python.exe scripts/build_oos_evidence_v2.py
[DATA] 17317 bars from BTC-USD_1h.tradeable.csv authenticity=CORRUPT
[REFUSED] authenticity audit returned CORRUPT; no OOS evidence may be built
          from this dataset. Re-ingest with provenance before measuring.
exit=2
```

`audit_ohlcv` detail for the 1h file: `time_axis PASS`, `interval_structure FAIL — 7 hole(s) in a 24/7 series (median 3600s, max 363600s) - an always-open market has no holes`, `gap_continuity SKIPPED — intraday_hour/continuous_247 has no measured real control`, `ohlc_invariants PASS`, `non_degenerate_levels PASS`, `volume PASS ('volume' varies (8437 distinct values))`. The 1d and 5y files are `CLEAN` on every executed check.

Identity experiment on a scratch copy (observed file untouched):

```
stamped copy: venue_provenance=UNVERIFIED synthetic_volume=UNKNOWN admission_eligible=False
verify_provenance: sha ok, rows 730, admission_eligible False
validate_evidence: ["data_source is not admission eligible (venue_provenance='UNVERIFIED', authenticity='CLEAN')", ...]
```

So identity can be restored mechanically, but admission cannot: the gate requires a venue provenance decision, not just a sidecar.

**Full-suite status:** the last fully green run was 2026-12-11 (3,646 passed, 13 skipped) per the task brief. I did not rerun the full suite and make no fresh full-suite claim; the targeted provenance suites above are what I executed.

---

## 5. Determination: (a), (b), or (c)

- **(a) The observed cache's interval/provenance — YES, this is the blocker.** The default OOS input is 1h and is `CORRUPT` by the repo's own interval rule (7 holes, max 4d5h), and its volume is an aggregator field that is 51% zero and sums to ~22% of the 1d file, with `synthetic_volume: UNKNOWN`. The 730-row 1d file is `CLEAN` and volume-complete but has no sidecar, so the identity gate refuses it. Even a stamped copy remains `admission_eligible: false`.
- **(b) A missing venue feed — NO, ruled out.** yfinance is reachable and reproduces the cached 1h opens exactly (16,933/16,933), closes exactly on 16,932/16,933 (final bar differs by 101.789), volume 99.9705%, and the identical 7 holes. The feed works; the cached interval and metadata are the problem. The backend candle API's 503s are a separate, unreliable route and are not the cache's source.
- **(c) The owner's O5 source choice — NECESSARY BUT NOT SUFFICIENT.** O5 decides whether an aggregator reference series (yfinance/CoinGecko) can ever be `admission_eligible`, or whether an exchange venue feed is required. But with the current files, resolving O5 in either direction still leaves the 1h `interval_structure` failure and the 1d missing identity. O5 is the upstream gate; (a) is the immediate blocker.

**Statement:** the remaining blocker is (a) — the observed cache's interval/provenance — with (c) as the decision that must precede any repair. (b) is excluded by the reproduction above.

---

## 6. Exact smallest safe next step

1. **Owner decision (O5):** is a yfinance/CoinGecko aggregator reference series acceptable as venue provenance for OOS, or is an exchange venue feed required? This is the only missing input; no code or data action is safe or useful before it.
2. **If O5 approves aggregators:** re-pull a continuous 1h BTC-USD series from yfinance into a **staging path outside `data/cached_ohlcv/`**, assert zero 24/7 holes and an explicit volume policy, diff it against the existing file (opens/closes/volume), then — only with owner approval — replace the 1h OOS input and stamp provenance with the real venue and `admission_eligible: true` if O5 permits. Do not stamp or replace in place as a side effect of any other run.
3. **If O5 requires a venue feed:** pull 1h klines from an exchange client (Bybit/OKX/KuCoin) into the same staging path with the same continuity/identity assertions.
4. **Until then:** do not build OOS evidence from the 1h file (the producer refuses it, exit 2), do not stamp or mutate `BTC-USD_1d.tradeable.csv`, and do not re-ingest the BTC-USD OOS cache. The scratch-copy stamp experiment already proves the gate path without touching observed data.

No code change is warranted: I found no current path that lets synthetic data into the observed cache, so per the task I did not edit code or add a test. The existing three tests already pin the isolation.

---

## 7. No re-ingestion / no replacement — evidence

- `data/cached_ohlcv/BTC-USD_1h.tradeable.csv` sha256 `9a2191f4b46655553560580fe33bb5b0defe39b66efd373e430dfff5a611bdbe`, mtime 2026-11-25T17:56:30Z — unchanged before/after.
- `data/cached_ohlcv/BTC-USD_1d.tradeable.csv` sha256 `999d7b2bfb6a7e7acd43f53fdf26d11d21995d706b0057fd69d1154ef3206d00`, mtime 2026-11-25T00:01:07Z — unchanged; **no sidecar created** (verified after all experiments).
- `data/cached_ohlcv/BTC-USD_1d.tradeable.5y.csv` sha256 `bc0ae406c1760b9d18b2cd7fcdb770ac63e2e0c4253a40edf263b6a704b8b065`, mtime 2026-12-04T08:28:15Z — unchanged.
- `data/oos_evidence/` unchanged (no new files; the three JSONs still dated 2026-12-11 23:59).
- Working tree: no edits by me; `git diff --stat -- scripts/fetch_real_ohlcv.py` empty; no commit, no push. `.env`, credentials, live broker settings, and `data/cached_ohlcv/` were not modified.
- Scratch-only artifacts (outside the repo): `C:/Users/Hi/.hermes/cache/scratch/BTC-USD_1d.copy.csv` (stamped copy), `pytest_f05b/` basetemp, `f05b_producer_run.txt`.

---

## 8. Files created

- `plan/reports/F05B_PROVENANCE_AUDIT_2026-12-12.md` (this report).
- Scratch: `C:/Users/Hi/.hermes/cache/scratch/BTC-USD_1d.copy.csv`, `C:/Users/Hi/.hermes/cache/scratch/pytest_f05b/`, `C:/Users/Hi/.hermes/cache/scratch/f05b_producer_run.txt`.

No repository file other than this report was created or modified.
