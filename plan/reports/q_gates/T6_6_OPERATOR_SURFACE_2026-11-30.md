# T6.6 — Operator surface: doctor / self-eval / retry-flatten (2026-11-30)

## Gate evidence

- Gate: W3E
- Result: PASS
- Scope: the three operator surfaces named by T6.6 exist, are reachable from the
  dashboard, and render a failed backend as failed rather than as a benign state.

## Measured commands

```
cd dashboard && npx vitest run monitor scheduler
  Test Files  3 passed (3)
  Tests       33 passed (33)          # exit 0

cd dashboard && npx tsc --noEmit
  (no output)                          # exit 0

grep -n 'doctor' src/app/monitor/page.tsx
  112: const [doctor, setDoctor] = useState<DoctorReport | null>(null);
  138: setDoctorError("GET /api/system/doctor failed — actionable diagnosis UNKNOWN.")

grep -n 'retry-flatten' src/app/scheduler/page.tsx
  438: Session flatten · GET /api/scheduler/session-flatten · POST /api/scheduler/retry-flatten

grep -n 'self-eval' src/app/api/self-eval/route.ts
  13: const target = `${BACKEND}/api/self-eval${url.search}`;
```

## Surfaces

| Surface | Backend | Dashboard consumer |
|---|---|---|
| Doctor | `GET /api/system/doctor` (`engine/api/health.py:577`, mounted `api/app.py:494` under `/api/system`) | `systemApi.getDoctor` + Doctor card on `/monitor`; `doctorError` renders as UNKNOWN |
| Self-eval | `GET /api/self-eval` (`api/routes/self_eval.py`, mounted `app.py:429`) | `/api/self-eval` proxy + Self Evaluation card on `/qna-status` (T2b.7) |
| Retry flatten | `POST /api/scheduler/retry-flatten` (`routes/scheduler.py:69`, Trader+) | Retry button + result on `/scheduler` |
| Session flatten | `GET /api/scheduler/session-flatten` (`routes/scheduler.py:107`) | boundary/symbol/attempted/runs cells on `/scheduler` |

## Negative controls (added tests)

- Doctor probe fails (`getDoctor` rejects 502) → page shows
  `GET /api/system/doctor failed — actionable diagnosis UNKNOWN.` and `UNKNOWN`,
  never `0 findings`.
- session-flatten read fails (503) → page shows `session-flatten unread — …`,
  never an empty book.
- retry-flatten role refusal (403) → page shows the refusal text; it never
  reports the flatten as completed.

Tests: `dashboard/src/app/monitor/__tests__/page.test.tsx` (doctor case),
`dashboard/src/app/scheduler/__tests__/page.test.tsx` (flatten read + retry cases).

## Files changed

- `dashboard/src/lib/api-client.ts` — `schedulerApi.retryFlatten`,
  `schedulerApi.getSessionFlatten`, `RetryFlattenResponse`, `SessionFlattenState`.
- `dashboard/src/app/monitor/page.tsx` — Doctor card, `systemApi.getDoctor`.
- `dashboard/src/app/scheduler/page.tsx` — session-flatten card + retry action.
- dashboard tests: mocks extended for `systemApi` / flatten methods + 3 new cases.
