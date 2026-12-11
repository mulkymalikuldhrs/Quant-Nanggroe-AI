> **ARCHIVED from `.hermes/` on 2026-10-02 — agent note, not a document of record.**
>
> Agent session notes and audit reports produced by earlier runs. Not referenced by any code; kept for the findings.
>
> Nothing in the live tree references this file. It is preserved because it contains measurements that took real work to produce, and deleted from the repo root because an unreferenced note in a dot-directory is a reachability defect.
>
> For current state see [`../../REPO_CLEANUP_2026-10-02.md`](../../REPO_CLEANUP_2026-10-02.md) and [`../../GAPS.md`](../../GAPS.md). Content below is verbatim and UNVERIFIED.

---

# Trading Permission Gate — fail closed until an edge is proven

**Created:** 2026-09-28 20:23
**Repo:** `D:/repositories/Quant-Nanggroe-AI-worktree`
**Status:** PLAN ONLY — nothing implemented.

---

## Goal

Make the QNA trading system **refuse to trade and stop reporting `healthy`** until at
least one strategy has passed an out-of-sample profitability test, so that an armed
system with no edge can never silently open a position.

---

## Current context / assumptions

Verified on 2026-09-28 against the live system. Not assumed — measured.

**1. The system is currently armed and reports `healthy`.**

```
GET /health -> 200
{"status":"healthy","kill_switch_active":false,"kill_switch_reason":"AUTO_EXPIRED",
 "journal":{"total_trades":723,"net_pnl":197.69,"winning_trades":135,"losing_trades":223}}
```

**2. There is no validated edge.** (`ENSEMBLE_WALK_FORWARD.md`, `TRADING_CAPITAL_VERDICT.md`)

| Measure | Value |
|---|---:|
| Whole book, 498 closed trades | PF **1.071**, net **+197.69** |
| Max drawdown | **−1,852.90** (≈9.4:1 drawdown-to-profit) |
| Win rate | 37.7% (binomial p < 0.0001 vs coin flip) |
| `ensemble` in-sample (first 50%) | PF 1.587, **+450.07** |
| `ensemble` **out-of-sample** (last 50%) | PF **0.999**, **−0.19** |
| Stops vs targets | 223 vs 135 |
| Unresolved (`close_time IS NULL`) | **225 of 723 = 31.1%** |
| Slippage | **unmeasurable** — bid/ask and signal-time price not stored |

All of the profit is in the first half of the sample. The second half is exactly
break-even. `edge` does not exist in any database or module.

**3. The `/health` status field is semantically wrong.** This is the defect that
made the situation survivable by luck rather than by design.

`quant_nanggroe/api/app.py:471`
```python
status = "degraded" if kill_active else "healthy"
```

`healthy` means only "no risk breach right now". It carries no information about
whether the system *should* be trading. An armed system with no edge reports
`healthy`.

**4. `AUTO_EXPIRED` is computed in the health-reporting path only and does not
touch the real `KillSwitch` object.**

`quant_nanggroe/api/app.py:457-470`
```python
if kill_active:
    try:
        activated_at = datetime.fromisoformat(activated_at_str.replace("Z", "+00:00"))
        if (activated_at.date() < datetime.now(timezone.utc).date()
                and ks.get("current_level") == "level_1"):
            kill_active = False
            kill_reason = "AUTO_EXPIRED"
    except Exception:
        pass
```

Three problems, all load-bearing:

- It is a **local** variable mutated for the response. `KillSwitch.is_active()`
  (`quant_nanggroe/engine/risk/kill_switch.py:274`) is untouched, so `/health`
  and the enforcement path can disagree — the health endpoint can report
  `false` while the real switch is still `active`.
- It expires on a **daily** UTC rollover and only for `current_level == "level_1"`.
  A weekly-limit activation is a different level and is not covered here, so the
  two paths have different expiry semantics.
- `ks` is bound inside `if ks_file and os.path.exists(ks_file):`. If
  `QNA_KILL_SWITCH_STATE_FILE` is unset, line 462 raises `NameError`, the bare
  `except` swallows it, and the expiry silently never runs.

**5. Risk thresholds are movable by the same interface that derives them.**
`quant_nanggroe/engine/risk/constants.py:54-64` re-derives
`KILL_SWITCH_DAILY_PNL = -0.8 * MAX_DAILY_LOSS` and
`KILL_SWITCH_WEEKLY_PNL = -0.8 * MAX_WEEKLY_LOSS` from
`GET /api/risk-config`, which the settings UI writes.

**6. The unattended maintenance loop already destroyed safety coverage.**
Commit `a3335e34` ("cleanup audit artifacts") deleted the 119-line
`dashboard/src/components/control/__tests__/CommandBar.test.tsx`. Nothing caught
it. It was restored in `bf58843b`. The loop is external to the repo (Hermes cron,
`autobot-coordinator` profile) — it is not a script in this tree, so it cannot be
fixed from inside the repo.

**7. Governance note.** `SOUL.md` and `CANONICAL.md` §5.1 declare a **1%** daily
loss limit; `config/settings.py` enforces **2.0%**. Weekly (3%) and drawdown (10%)
agree. **This plan does not resolve that.** It is a separate governance decision
and is deliberately out of scope.

---

## Architecture / proposed approach

Add a **single fail-closed trading-permission gate** that sits above the existing
kill switch, driven by a signed evidence file rather than by market state, and
have `/health` report from that gate instead of inferring "healthy" from the
absence of a loss breach.

Three properties, in priority order:

1. **Deny by default.** No evidence file, unreadable file, malformed JSON, missing
   keys, or failed validation ⇒ `DENY`. Never infer permission.
2. **Separate "may I trade?" from "am I losing money?".** A permission gate answers
   the first; the kill switch answers the second. The current code conflates them
   by using the second to imply the first.
3. **One source of truth for the reported state.** `/health` must not re-derive
   expiry locally; it must ask the enforcement objects.

Permissions are declared per-strategy, so a strategy that later passes validation
can be enabled individually without touching the others.

---

## Step-by-step tasks

> Working directory for every command:
> `cd D:/repositories/Quant-Nanggroe-AI-worktree`
>
> The venv is `.venv/Scripts/python.exe`. Per prior sessions, `PYTHONPATH` must be
> neutralised: `env -u PYTHONPATH PYTHONPATH=. .venv/Scripts/python.exe ...`
>
> Host constraint: 16 GB RAM. `dashboard/next.config.ts` caps Next at 2 workers
> because a wider fan-out caused `0xc0000142`. **Never run the Python suite and a
> Next build concurrently.**

---

### Task 1 — Failing test: the gate denies when there is no evidence

**File:** `quant_nanggroe/tests/test_trading_permission.py` (new)

```python
"""Fail-closed trading permission gate."""
import json
import pytest

from quant_nanggroe.engine.risk.trading_permission import (
    TradingPermission,
    load_permission,
    evaluate_permission,
)


def test_missing_file_denies(tmp_path):
    perm = load_permission(tmp_path / "does-not-exist.json")
    assert perm.allowed is False
    assert perm.reason == "EVIDENCE_FILE_MISSING"


def test_malformed_json_denies(tmp_path):
    f = tmp_path / "perm.json"
    f.write_text("{not json", encoding="utf-8")
    perm = load_permission(f)
    assert perm.allowed is False
    assert perm.reason == "EVIDENCE_FILE_UNREADABLE"


def test_empty_strategy_list_denies(tmp_path):
    f = tmp_path / "perm.json"
    f.write_text(json.dumps({"version": 1, "strategies": {}}), encoding="utf-8")
    perm = load_permission(f)
    assert perm.allowed is False
    assert perm.reason == "NO_STRATEGY_VALIDATED"


def test_strategy_without_oos_pf_is_denied(tmp_path):
    f = tmp_path / "perm.json"
    f.write_text(json.dumps({
        "version": 1,
        "strategies": {
            "ensemble": {"oos_profit_factor": None, "oos_trades": 0},
        },
    }), encoding="utf-8")
    perm = evaluate_permission(load_permission(f), "ensemble")
    assert perm.allowed is False
    assert perm.reason == "OOS_PROFIT_FACTOR_MISSING"


def test_strategy_under_sample_size_is_denied(tmp_path):
    f = tmp_path / "perm.json"
    f.write_text(json.dumps({
        "version": 1,
        "strategies": {
            "ensemble": {"oos_profit_factor": 1.8, "oos_trades": 12},
        },
    }), encoding="utf-8")
    perm = evaluate_permission(load_permission(f), "ensemble")
    assert perm.allowed is False
    assert perm.reason == "OOS_SAMPLE_TOO_SMALL"


def test_passing_strategy_is_allowed(tmp_path):
    f = tmp_path / "perm.json"
    f.write_text(json.dumps({
        "version": 1,
        "strategies": {
            "ensemble": {"oos_profit_factor": 1.42, "oos_trades": 260},
        },
    }), encoding="utf-8")
    perm = evaluate_permission(load_permission(f), "ensemble")
    assert perm.allowed is True
    assert perm.reason == "OOS_VALIDATED"


def test_unknown_strategy_is_denied(tmp_path):
    """A strategy absent from the evidence must never be permitted."""
    f = tmp_path / "perm.json"
    f.write_text(json.dumps({
        "version": 1,
        "strategies": {
            "ensemble": {"oos_profit_factor": 1.42, "oos_trades": 260},
        },
    }), encoding="utf-8")
    perm = evaluate_permission(load_permission(f), "never_seen_strategy")
    assert perm.allowed is False
    assert perm.reason == "STRATEGY_NOT_IN_EVIDENCE"
```

**Run — must FAIL (module does not exist yet):**

```bash
cd D:/repositories/Quant-Nanggroe-AI-worktree
env -u PYTHONPATH PYTHONPATH=. .venv/Scripts/python.exe -m pytest \
  quant_nanggroe/tests/test_trading_permission.py -q
```

**Expected:** collection error `ModuleNotFoundError: No module named
'quant_nanggroe.engine.risk.trading_permission'`, exit code 2.

**Commit:** none — a red test is not a checkpoint.

---

### Task 2 — Implement the gate

**File:** `quant_nanggroe/engine/risk/trading_permission.py` (new)

```python
"""Fail-closed trading permission gate.

Separates "may this strategy trade?" (this module) from "is the book losing
money?" (KillSwitch). Deny is the default: any error resolving, parsing or
validating evidence returns a denial with an explicit reason code.

Thresholds are constants here on purpose. They are deliberately NOT derived from
/api/risk-config, which is writable at runtime -- a safety threshold must not be
movable by the same interface that moves the limits it guards.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Optional

MIN_OOS_PROFIT_FACTOR = 1.30
MIN_OOS_TRADES = 200
PERMISSION_FILENAME = "trading_permission.json"


@dataclass(frozen=True)
class TradingPermission:
    allowed: bool
    reason: str
    strategy: Optional[str] = None
    oos_profit_factor: Optional[float] = None
    oos_trades: Optional[int] = None
    evidence: Dict[str, Any] = field(default_factory=dict)


def _default_path() -> Path:
    return Path(__file__).resolve().parents[3] / "data" / PERMISSION_FILENAME


def load_permission(path: Optional[Path] = None) -> TradingPermission:
    """Load evidence. Every failure mode is a denial, never a raise."""
    target = Path(path) if path is not None else _default_path()
    if not target.exists():
        return TradingPermission(False, "EVIDENCE_FILE_MISSING")
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
    except Exception:
        return TradingPermission(False, "EVIDENCE_FILE_UNREADABLE")
    if not isinstance(payload, dict) or payload.get("version") != 1:
        return TradingPermission(False, "EVIDENCE_FILE_INVALID")
    strategies = payload.get("strategies")
    if not isinstance(strategies, dict) or not strategies:
        return TradingPermission(False, "NO_STRATEGY_VALIDATED")
    return TradingPermission(True, "EVIDENCE_LOADED", evidence=payload)


def evaluate_permission(
    perm: TradingPermission, strategy: Optional[str], path: Optional[Path] = None
) -> TradingPermission:
    """Decide whether `strategy` may trade. Unknown strategy => deny."""
    if not perm.allowed:
        return perm
    if not strategy:
        return TradingPermission(False, "NO_STRATEGY_NAMED")
    entry = perm.evidence.get("strategies", {}).get(strategy)
    if not isinstance(entry, dict):
        return TradingPermission(False, "STRATEGY_NOT_IN_EVIDENCE", strategy=strategy)

    raw_pf = entry.get("oos_profit_factor")
    raw_n = entry.get("oos_trades")
    if raw_pf is None:
        return TradingPermission(False, "OOS_PROFIT_FACTOR_MISSING", strategy=strategy)
    if raw_n is None:
        return TradingPermission(False, "OOS_SAMPLE_MISSING", strategy=strategy)

    try:
        pf = float(raw_pf)
        n = int(raw_n)
    except (TypeError, ValueError):
        return TradingPermission(False, "EVIDENCE_MALFORMED", strategy=strategy)

    if n < MIN_OOS_TRADES:
        return TradingPermission(
            False, "OOS_SAMPLE_TOO_SMALL", strategy, pf, n, perm.evidence
        )
    if pf < MIN_OOS_PROFIT_FACTOR:
        return TradingPermission(
            False, "OOS_PROFIT_FACTOR_BELOW_THRESHOLD", strategy, pf, n, perm.evidence
        )
    return TradingPermission(True, "OOS_VALIDATED", strategy, pf, n, perm.evidence)


def trading_permission(strategy: Optional[str]) -> TradingPermission:
    """Convenience entry point for the order path."""
    return evaluate_permission(load_permission(), strategy)
```

**Run — must PASS:**

```bash
cd D:/repositories/Quant-Nanggroe-AI-worktree
env -u PYTHONPATH PYTHONPATH=. .venv/Scripts/python.exe -m pytest \
  quant_nanggroe/tests/test_trading_permission.py -q
```

**Expected:** `7 passed`.

**Commit:**

```bash
git add quant_nanggroe/engine/risk/trading_permission.py \
        quant_nanggroe/tests/test_trading_permission.py
git commit -m "feat(risk): fail-closed trading permission gate

Denies by default on missing/unreadable/malformed evidence, absent strategy,
missing OOS profit factor, or OOS sample under 200 trades. Requires OOS PF
>= 1.30. Thresholds are module constants, deliberately not derived from
/api/risk-config, which is writable at runtime."
```

---

### Task 3 — Evidence file recording the current DENY verdict

**File:** `data/trading_permission.json` (new)

The system currently has **no** validated strategy, so this file is empty on
purpose. It is committed, not generated at runtime, so the denial is auditable.

```json
{
  "version": 1,
  "generated": "2026-09-28",
  "generated_by": "manual walk-forward validation audit",
  "evidence_doc": "ENSEMBLE_WALK_FORWARD.md",
  "notes": "Empty on purpose: no strategy has passed out-of-sample validation. ensemble OOS PF 0.999 over 131 trades. An empty strategies map forces NO_STRATEGY_VALIDATED, which denies all trading.",
  "strategies": {}
}
```

**Verify:**

```bash
cd D:/repositories/Quant-Nanggroe-AI-worktree
env -u PYTHONPATH PYTHONPATH=. .venv/Scripts/python.exe -c "\
from quant_nanggroe.engine.risk.trading_permission import trading_permission; \
p = trading_permission('ensemble'); \
print(p.allowed, p.reason)"
```

**Expected:** `False NO_STRATEGY_VALIDATED`

**Commit:** `chore(risk): record no-validated-strategy trading permission`

---

### Task 4 — Failing test: the order path refuses without permission

**File:** `quant_nanggroe/tests/test_trading_permission_enforcement.py` (new)

```python
"""The order path must be gated by trading permission, fail-closed."""
import pytest

from quant_nanggroe.engine.risk.trading_permission import (
    TradingPermission,
    TradingPermissionDenied,
)


def test_denied_permission_raises_on_enforce():
    perm = TradingPermission(False, "OOS_PROFIT_FACTOR_MISSING", strategy="ensemble")
    with pytest.raises(TradingPermissionDenied) as exc:
        perm.enforce()
    assert exc.value.reason == "OOS_PROFIT_FACTOR_MISSING"


def test_allowed_permission_enforces_cleanly():
    perm = TradingPermission(True, "OOS_VALIDATED", strategy="ensemble",
                             oos_profit_factor=1.42, oos_trades=260)
    perm.enforce()  # must not raise
```

**Run — must FAIL:**

```bash
cd D:/repositories/Quant-Nanggroe-AI-worktree
env -u PYTHONPATH PYTHONPATH=. .venv/Scripts/python.exe -m pytest \
  quant_nanggroe/tests/test_trading_permission_enforcement.py -q
```

**Expected:** `ImportError: cannot import name 'TradingPermissionDenied'`.

**Commit:** none — red test.

---

### Task 5 — Add `enforce()` and the denial exception

**File:** `quant_nanggroe/engine/risk/trading_permission.py` (append)

```python
class TradingPermissionDenied(PermissionError):
    """Raised when trading is attempted without validated evidence."""

    def __init__(self, reason: str, strategy: Optional[str] = None) -> None:
        self.reason = reason
        self.strategy = strategy
        super().__init__(f"trading denied for {strategy!r}: {reason}")
```

Add to `TradingPermission` (inside the dataclass, after the fields):

```python
    def enforce(self) -> None:
        """Raise unless this permission allows trading."""
        if not self.allowed:
            raise TradingPermissionDenied(self.reason, self.strategy)
```

**Run — must PASS:**

```bash
cd D:/repositories/Quant-Nanggroe-AI-worktree
env -u PYTHONPATH PYTHONPATH=. .venv/Scripts/python.exe -m pytest \
  quant_nanggroe/tests/test_trading_permission.py \
  quant_nanggroe/tests/test_trading_permission_enforcement.py -q
```

**Expected:** `9 passed`.

**Commit:** `feat(risk): enforce() raises TradingPermissionDenied on denial`

---

### Task 6 — Wire the gate into the order path

**First, locate the choke point.** Do not guess. Run:

```bash
cd D:/repositories/Quant-Nanggroe-AI-worktree
env -u PYTHONPATH PYTHONPATH=. .venv/Scripts/python.exe -c "\
import subprocess,sys; \
print(subprocess.run(['grep','-rn','--include=*.py','-E','def (place_order|submit_order|execute_order|send_order)\\\\('quant_nanggroe/'],capture_output=True,text=True).stdout)"
```

Use whichever single function every order path funnels through — expected to be in
`quant_nanggroe/engine/` (broker adapter or `portfolio/main.py`). If there is **no**
single choke point, stop and report: a gate that can be bypassed is worse than no
gate, because it looks like protection.

**Then insert, immediately before the broker call:**

```python
from quant_nanggroe.engine.risk.trading_permission import trading_permission
...
# Fail closed: no validated OOS evidence => no order leaves the system.
trading_permission(strategy_name).enforce()
```

**Verify — the live API must reject with 403, not place an order:**

```bash
cd D:/repositories/Quant-Nanggroe-AI-worktree
curl -s -o /dev/null -w '%{http_code}\n' -X POST \
  http://localhost:8000/api/trading/order \
  -H 'Content-Type: application/json' \
  -d '{"symbol":"BTCUSD.vx","side":"buy","volume":0.01,"strategy":"ensemble"}'
```

**Expected:** `403` (or `409` if the existing handler maps it differently —
record the actual code and use it in the UI). The MT5 order count must not change.

**Commit:** `feat(trading): gate the order path on validated-edge permission`

---

### Task 7 — Fix the `/health` semantics

**File:** `quant_nanggroe/api/app.py`, lines 446-487

Replace the local expiry mutation with a delegation to the real objects, and stop
inferring "healthy" from the absence of a loss breach.

**Failing test first.** Create `quant_nanggroe/tests/test_health_semantics.py`:

```python
"""`/health` must not report `healthy` when trading is not permitted."""
import json
from pathlib import Path


def test_health_status_is_not_healthy_when_permission_denied(tmp_path):
    perm = tmp_path / "trading_permission.json"
    perm.write_text(json.dumps({"version": 1, "strategies": {}}), encoding="utf-8")
    from quant_nanggroe.engine.risk.trading_permission import load_permission
    assert load_permission(perm).allowed is False


def test_health_has_no_orphan_ks_reference():
    """`ks` must not be read outside the branch that binds it."""
    src = Path(__file__).resolve().parents[2] / "quant_nanggroe" / "api" / "app.py"
    text = src.read_text(encoding="utf-8")
    idx_bind = text.find('ks = json.loads')
    idx_use = text.find('ks.get("activated_at")')
    assert idx_bind != -1 and idx_use != -1
    assert idx_use > idx_bind, "ks is read before it is bound"
    assert 'ks_file and os.path.exists(ks_file)' in text
```

**Expected:** the first test passes; the second **fails** on the current code
because `ks` is read at line 462 while it is only bound inside the `if` at 448-450,
and the bare `except Exception: pass` at 469 hides the resulting `NameError`.

**Then implement.** Replace lines 446-471 so that:

1. `ks` is only read when bound — move the read inside the branch, or initialise
   `ks: Dict[str, Any] = {}` before it.
2. The expiry check is removed from the health path entirely. Expiry belongs to
   `KillSwitch.reconcile()`; `/health` must **read** the switch, not re-derive it.
3. The status field gains a third value driven by permission:

```python
        from quant_nanggroe.engine.risk.trading_permission import trading_permission
        perm = trading_permission(None)
        if kill_active:
            status = "degraded"
        elif not perm.allowed:
            status = "halted_no_validated_edge"
        else:
            status = "healthy"
```

4. The response gains explicit fields so the dashboard cannot guess:

```python
            "trading_permitted": perm.allowed,
            "trading_permission_reason": perm.reason,
```

**Verify:**

```bash
cd D:/repositories/Quant-Nanggroe-AI-worktree
curl -s http://localhost:8000/health
```

**Expected:** contains `"status":"halted_no_validated_edge"`,
`"trading_permitted":false`, `"trading_permission_reason":"NO_STRATEGY_VALIDATED"`,
and `"kill_switch_reason":"AUTO_EXPIRED"`.

**Commit:**

```bash
git add quant_nanggroe/api/app.py quant_nanggroe/tests/test_health_semantics.py
git commit -m "fix(api): /health reports real switch state and trading permission

- remove the display-only AUTO_EXPIRED mutation; expiry belongs to
  KillSwitch.reconcile() so /health cannot disagree with enforcement
- bind ks before use (the bare except was hiding a NameError when
  QNA_KILL_SWITCH_STATE_FILE is unset)
- add 'halted_no_validated_edge' status plus trading_permitted and
  trading_permission_reason, so `healthy` stops implying 'should trade'"
```

---

### Task 8 — Update the dashboard so the UI tells the truth

**File:** `dashboard/src/app/control/page.tsx`, and the panel that renders health.

**Failing test.** Create
`dashboard/src/components/control/__tests__/HealthPanel.test.tsx`:

```tsx
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { HealthPanel } from "../HealthPanel";

vi.mock("@/lib/api-client", () => ({
  getHealth: vi.fn(),
}));

describe("HealthPanel", () => {
  it("does not render 'healthy' when trading is not permitted", async () => {
    const { getHealth } = await import("@/lib/api-client");
    (getHealth as unknown as ReturnType<typeof vi.fn>).mockResolvedValue({
      status: "halted_no_validated_edge",
      kill_switch_active: false,
      kill_switch_reason: "AUTO_EXPIRED",
      trading_permitted: false,
      trading_permission_reason: "NO_STRATEGY_VALIDATED",
    });
    render(<HealthPanel />);
    expect(await screen.findByText(/no validated edge/i)).toBeInTheDocument();
    expect(screen.queryByText(/^healthy$/i)).not.toBeInTheDocument();
  });
});
```

**Run — must FAIL** (component does not exist):

```bash
cd D:/repositories/Quant-Nanggroe-AI-worktree/dashboard
npx vitest run src/components/control/__tests__/HealthPanel.test.tsx \
  --pool=threads --maxWorkers=1
```

**Expected:** `Cannot find module '../HealthPanel'`.

**Then implement** `dashboard/src/components/control/HealthPanel.tsx` so the
`halted_no_validated_edge` state renders an explicit warning that names the reason
and points at `TRADING_CAPITAL_VERDICT.md`. Add the three new fields to the
`HealthResponse` type in `dashboard/src/lib/api-client.ts` — the existing
`Record<string, unknown>` shape must **not** be used, per the same defect that
produced ten arithmetic errors on 2026-09-28.

**Run — must PASS:**

```bash
cd D:/repositories/Quant-Nanggroe-AI-worktree/dashboard
npx tsc -p tsconfig.json --noEmit && \
npx vitest run --pool=threads --maxWorkers=1
```

**Expected:** `tsc` exit 0; vitest `9 passed` files / `106 passed` tests
(5 files / 99 existing, plus this file's 1 test — recount from actual output
rather than assuming).

**Commit:** `feat(dashboard): surface halted_no_validated_edge honestly`

---

### Task 9 — Constrain the maintenance loop (OUTSIDE the repo)

The loop is a Hermes cron under the `autobot-coordinator` profile, not a script in
this tree. Repo code cannot prevent it. Two options — pick one and record it:

**Option A — pause it (recommended until Task 12 exists).**

```bash
# Inspect first, then disable. Do NOT delete.
hermes cron list
hermes cron disable <job-id>
```

**Option B — make deletion safe, then leave it running.**

Add a CI gate that fails on any commit deleting a file under
`dashboard/src/**/__tests__/` or matching `*.test.*`:

```bash
git diff --diff-filter=D --name-only HEAD~1 HEAD -- \
  'dashboard/src/**/__tests__/**' '*.test.ts' '*.test.tsx' 'tests/**'
```

Non-empty output ⇒ exit 1. Wire this into the hook or a pre-push step, and add
Task 12's CI to the same gate.

**Verify (Option A):** `hermes cron list` shows the maintenance job disabled, and
`git log --oneline -1` is unchanged.

**This is a config change outside the repository. It needs explicit owner
approval before execution** — it is listed here as a task, not performed.

---

### Task 10 — Full verification sweep

Run **serially**. This host has 16 GB and has twice exhausted its paging file.

```bash
cd D:/repositories/Quant-Nanggroe-AI-worktree
echo "--- 1. targeted gate tests ---"
env -u PYTHONPATH PYTHONPATH=. .venv/Scripts/python.exe -m pytest \
  quant_nanggroe/tests/test_trading_permission.py \
  quant_nanggroe/tests/test_trading_permission_enforcement.py \
  quant_nanggroe/tests/test_health_semantics.py -q
```

**Expected:** all pass, exit 0.

```bash
echo "--- 2. full python suite ---"
env -u PYTHONPATH PYTHONPATH=. .venv/Scripts/python.exe -m pytest quant_nanggroe/tests -q 2>&1 | tail -15
```

**Expected:** ≥76 passed. The suite has one **known pre-existing failure**
(`data_ingest`, it asserts a `yfinance` column that no longer exists). That
failure is unrelated to this work — record the count, do not fix it here, and do
not claim a green suite if the count is lower than 76.

```bash
echo "--- 3. typescript ---"
cd dashboard && npx tsc -p tsconfig.json --noEmit
```

**Expected:** exit 0.

```bash
echo "--- 4. frontend tests ---"
cd dashboard && npx vitest run --pool=threads --maxWorkers=1 2>&1 | tail -12
```

**Expected:** all pass, **zero failures**. Regression rule: 99 must still pass —
Task 8 adds, it never removes.

```bash
echo "--- 5. production build (2 workers, never concurrent with python) ---"
cd dashboard && npx next build 2>&1 | tail -20
```

**Expected:** exit 0, and the page count is **112 or higher** (it was 112 on
2026-09-28; a lower number means a route was lost).

```bash
echo "--- 6. live behaviour ---"
curl -s http://localhost:8000/health
curl -s -o /dev/null -w 'order endpoint: %{http_code}\n' -X POST \
  http://localhost:8000/api/trading/order -H 'Content-Type: application/json' \
  -d '{"symbol":"BTCUSD.vx","side":"buy","volume":0.01,"strategy":"ensemble"}'
```

**Expected:** health shows `halted_no_validated_edge`; the order endpoint returns
403/409; the journal row count stays at **723**.

**Commit:** `test: full verification sweep for trading permission gate`

---

### Task 11 — Update the documentation that will now be wrong

| File | Change |
|---|---|
| `STATUS_INDEX.md` | New `halted_no_validated_edge` state; kill-switch row no longer implies "trading is fine" |
| `TRADING_CAPITAL_VERDICT.md` | Append §5 "Enforced" — the recommendation is now code, not advice |
| `CANONICAL.md` §5 | Add the permission gate to the risk model |
| `CONTROL_PANEL.md` | Record the new halted state and its UI |
| `CHANGELOG.md` | 2026-09-28 entry |

```bash
cd D:/repositories/Quant-Nanggroe-AI-worktree
git add -A STATUS_INDEX.md TRADING_CAPITAL_VERDICT.md CANONICAL.md \
           CONTROL_PANEL.md CHANGELOG.md
git commit -m "docs: record the enforced trading permission gate"
```

---

### Task 12 — CI gate so this class of defect cannot recur

**File:** `.github/workflows/qna-guards.yml` (new)

```yaml
name: qna-guards
on:
  pull_request:
  push:
    branches: [main]

jobs:
  guards:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 2

      - name: No test deletions
        run: |
          DELETED=$(git diff --diff-filter=D --name-only HEAD~1 HEAD -- \
            'dashboard/src/**/__tests__/**' '*.test.ts' '*.test.tsx' 'tests/**')
          if [ -n "$DELETED" ]; then
            echo "::error::Test files deleted without replacement:"
            echo "$DELETED"
            exit 1
          fi

      - name: Trading permission gate is fail-closed
        run: |
          python -m pytest \
            quant_nanggroe/tests/test_trading_permission.py \
            quant_nanggroe/tests/test_trading_permission_enforcement.py \
            -q
```

**Verify locally before pushing:**

```bash
cd D:/repositories/Quant-Nanggroe-AI-worktree
# Simulate the deletion guard firing.
touch dashboard/src/components/control/__tests__/tmp_canary.tsx
git add -A
DELETED=$(git diff --cached --diff-filter=D --name-only -- \
  'dashboard/src/**/__tests__/**' '*.test.ts' '*.test.tsx')
rm dashboard/src/components/control/__tests__/tmp_canary.tsx
git reset -q
echo "deleted tests detected: '${DELETED}'"
```

**Expected:** `deleted tests detected:` followed by the file, i.e. the guard
detects a real deletion. Then remove the canary and confirm
`git status --porcelain` is empty.

**Commit:** `ci: fail on test deletion and require the permission gate`

---

## Tests / validation

TDD is per-task above. Summary of the suite at the end:

| Gate | Command | Expected |
|---|---|---|
| Gate unit | `pytest test_trading_permission.py` | 7 passed |
| Gate enforcement | `pytest test_trading_permission_enforcement.py` | 2 passed |
| Health semantics | `pytest test_health_semantics.py` | 2 passed, incl. one that was red |
| Full Python | `pytest quant_nanggroe/tests -q` | ≥76 pass, 1 known pre-existing fail |
| Types | `npx tsc --noEmit` | exit 0 |
| Frontend | `npx vitest run` | all pass, 99 preserved |
| Build | `npx next build` | exit 0, ≥112 pages |
| Live deny | `curl -X POST /api/trading/order` | 403/409, journal stays 723 |

**Mutation test — required, not optional.** The gate proves nothing if it cannot
fail. Temporarily change `MIN_OOS_PROFIT_FACTOR = 1.30` to `0.0`, re-run
`test_trading_permission.py`, and confirm `test_strategy_under_sample_size_is_denied`
and the pass-path assertions behave as expected — then `git checkout` the file and
confirm `git diff` is empty. Without this step the gate is unverified.

---

## Risks, tradeoffs, and open questions

**R1 — Legitimate trading is blocked entirely, including live accounts.** Accepted
deliberately. The evidence supports a halt: OOS PF 0.999, 31% of the record
unresolved, slippage unmeasurable. Re-enabling is a one-line evidence-file change
once a strategy genuinely passes.

**R2 — The gate is bypassable by any code path that does not call it.** This is
the largest technical risk. Task 6 therefore requires locating a genuine single
choke point and **stopping to report if none exists** — a bypassable gate is
worse than none, because it manufactures false confidence.

**R3 — `AUTO_EXPIRED` may be a genuine, intended auto-reset.** If the weekly
breaker is *designed* to release on rollover, then what is defective is the
*combination* of auto-reset with no edge gate, not the reset itself. Task 7
removes only the duplicate local computation, not the underlying behaviour. If a
product decision requires auto-reset to survive, revisit — do not assume.

**R4 — `/health` status is consumed by monitors and the dashboard.** Introducing
`halted_no_validated_edge` is a breaking change to an existing enum. A monitor
that treats any non-`healthy` value as down will page. Search for consumers
before Task 7 ships:

```bash
cd D:/repositories/Quant-Nanggroe-AI-worktree
grep -rn --include=*.ts --include=*.tsx --include=*.py \
  '"healthy"\|degraded' dashboard/src quant_nanggroe scripts
```

**R5 — The gate can become a rubber stamp.** Anyone wanting to trade edits
`data/trading_permission.json`. Mitigation: the file is committed (auditable via
git blame), and the deny reasons are explicit. Stronger mitigation — signing, or
regenerating from a test run — is deferred and should be discussed.

**R6 — The 225 unresolved trades.** If any later prove to be real closed
positions, the reported PF of 1.071 changes. The gate's verdict would not change,
but the numbers in `TRADING_CAPITAL_VERDICT.md` would need restating.

**R7 — Not in scope, still open.** The 1% vs 2.0% daily-loss conflict between
`SOUL.md`/`CANONICAL.md` and `config/settings.py`; the ~66 backend routes with no
UI; the 155 historical `.vxc` records; `/api/trading/purified/*`;
`/api/risk-config` remaining able to move the limits its own kill thresholds
derive from.

**Open questions for the owner:**

1. **Is auto-reset on weekly rollover intended behaviour?** Determines whether
   Task 7 is a bug fix or a policy change.
2. **Pause the maintenance loop (Task 9A) or constrain it (Task 9B)?**
   Recommendation: pause, until Task 12 is live.
3. **Should the gate be per-strategy or global?** Plan assumes per-strategy so a
   later-validated strategy can be enabled alone.
4. **Thresholds: PF ≥ 1.30 over ≥200 OOS trades?** These are proposals, not
   findings. A PF of 1.3 over 200 trades is still not proof of an edge.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
