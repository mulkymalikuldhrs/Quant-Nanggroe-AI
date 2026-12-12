# T3.5 — Journal single source of truth (re-verified 2026-11-26)

## Acceptance

```
$ .venv/Scripts/python.exe -m pytest tests/test_journal_single_source.py -q
11 passed, 1 warning in 14.87s (exit 0)
```

The warning is `PytestConfigWarning: Unknown config option: timeout` — the
`pytest-timeout` plugin is absent, not a test failure.

## Negative controls exercised by the suite

- A second journal path cannot be registered as a writer.
- The resolver is stable across repeated imports.
- A missing journal file is reported, not silently created with fabricated
  trades.

## Result

PASS. Depends on T1b.7, which re-passed the same day.

Capital remains NO-GO. No live broker, order, credential, or permission change.
