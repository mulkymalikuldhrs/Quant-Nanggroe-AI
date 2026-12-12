# Council Weekly — 2026-12-04

**Status: NO COUNCIL VERDICT.** The six-role council ran, but no role produced a
parseable independent verdict. T10.4 remains `blocked`; this file is the
decision log, not a review result.

## Configuration

- Provider: OpenAI-compatible endpoint from `config/llm_providers.json`
  (API key read from the environment; never printed).
- Model: configured dashboard/CLI model.
- Runner: `scripts/self_eval_council.py --live`
- Raw output: `data/council/2026-12-04/self_eval/self_eval_council.json`
  (runtime artifact, not admission evidence).

## Result

| Role | Verdict | Confidence | Error |
|---|---|---:|---|
| Risk Officer | insufficient_data | 0.0 | provider HTTP 404 |
| Performance Analyst | insufficient_data | 0.0 | provider HTTP 404 |
| Regime Specialist | insufficient_data | 0.0 | provider HTTP 404 |
| Execution Auditor | insufficient_data | 0.0 | provider HTTP 404 |
| Data Integrity Guard | insufficient_data | 0.0 | provider HTTP 404 |
| Governance Reviewer | insufficient_data | 0.0 | provider HTTP 404 |

- Overall: `INSUFFICIENT_DATA`
- Average confidence: `0.0`
- Mode: `LIVE` (not simulated)
- Pre-flight `qna.py llm test`: `GET /models` returned HTTP 200 with
  `models_count=0`; `POST /chat/completions` returned HTTP 404. A models probe
  alone is not a usable completion endpoint.

## Decision log

1. **No admission, no parameter change, no permission change.** Capital remains
   **NO-GO**.
2. A missing role verdict is a block. OMP did not author or substitute the six
   independent verdicts.
3. T10.4 stays `blocked`; T10.5 stays blocked behind T10.4.
4. No monthly wave reports were produced.

## Open tickets

- [ ] Re-run `scripts/self_eval_council.py --live` against a completion-capable,
      independently operated provider; record all six verdicts and reasoning.
- [ ] Confirm the provider model id exists before retrying; the `/models` list
      was empty.
- [ ] Keep the self-eval count discrepancy (6 vs 71 rows) open; unknown is not
      zero.

## Reproduction

```powershell
.venv\Scripts\python.exe qna.py llm test
.venv\Scripts\python.exe scripts\self_eval_council.py --live
```
