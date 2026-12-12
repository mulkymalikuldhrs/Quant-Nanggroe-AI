> **ARCHIVED ORPHAN_AND_PHANTOM_FINDINGS.md — do not act on this file at the repo root.**
>
> Findings consumed by scripts/phantom_gate.py, which is the enforcing mechanism. Kept as the narrative behind that gate.
>
> Moved by the 2026-10-02 repo classification. It was reachable from
> nothing: no doc linked to it, no code named it, no script read it.
> Content is preserved verbatim below. Original path: `ORPHAN_AND_PHANTOM_FINDINGS.md`.

---

# ORPHAN AND PHANTOM FINDINGS — 2026-09-28

Evidence-backed dead code found by the Layer 0 import sweep
(`scripts/forensic_layer0.py`). Nothing here is speculative: every line
reference was opened and read in this session.

Import sweep progress this session: **64 failures → 5** (739 ok → 799 ok).

---

## F1 — `engine/trading_loop.py` is a 34-line sketch that has NEVER EXECUTED

**Severity: MAJOR. Status: NOT FIXED — it is an execution path, so removing or
rewiring it belongs at the live-money risk gate, not in an autonomous commit.**

The file is titled `"""QNA Trading Loop — Main execution loop."""` and is wired
to an API route. It is broken in **four independent ways**, any one of which
would raise before a single decision could be made:

| # | Line | Defect | Evidence |
|---|------|--------|----------|
| 1 | 3 | imports `AutonomousAgent` — **not defined anywhere** | `grep -E "^class Autonomous"` → only `AutonomousPipeline` at `engine/agentic/autonomous.py:208` |
| 2 | 16 | `self.decision = FinalDecider()` — `FinalDecider` is **not in `engine/decision.py`** | `grep -c "class FinalDecider" engine/decision.py` → 0 |
| 3 | 25 | calls `self.decider.make_decision(...)` — but line 16 assigns **`self.decision`**, not `self.decider` | read directly; the attribute is never created |
| 4 | 34 | `self.autonomous.execute_order(decision)` — `AutonomousPipeline` has **no `execute_order` method** | `grep "def execute_order" engine/agentic/autonomous.py` → no match |

Defect 3 is the decisive one: it is not a missing dependency or a rename, it
is an attribute that the constructor never assigns. No amount of fixing the
import would make this file run. **It has never executed.**

**Someone already knew.** `api/routes/trading.py:467` carries:

```python
# ponytail: lazy import — trading_loop stub is broken (dead AutonomousAgent);
# defer failure to call time so routes package (incl. macro) can load
```

That workaround keeps the routes package importable by deferring the failure.
It does not make the endpoint work. Any UI control that presents this as a
trading capability is currently a **fake control** and must be labelled
accordingly until a real loop exists.

**Decision required (risk gate):** delete the stub and its route, or build a
real loop against `AutonomousPipeline`. Building one is a genuine P8/P9 task,
not a rename. Note the loop as written also routes `decision` straight to
`execute_order` with no permission gate in between, so it must NOT be "fixed"
by simply renaming the import — that would create a live unguarded order path.

---

## F2 — `agents/manus.py` imports a symbol that never existed

**Severity: LOW. Status: reported, not fixed.**

`agents/manus.py:14` — `from ..engine.event_engine import EventType`.
`EventType` is **not defined anywhere in the codebase**. `engine/event_engine.py`
does not exist; the neighbouring `engine/candle_events.py` is an unrelated
pub/sub queue with no such class.

It is **not** an unused import — `EventType` is used at `manus.py:212`. And
**nothing imports `manus`**. The module has therefore never been importable
since it was written, and no live path depends on it.

Not fixed deliberately: creating an `event_engine` module to revive an orphan
with zero callers would add public surface for nobody. The import sweep keeps
reporting it, which is the honest state.

---

## F3 — `hedge_fund/` depends on an uninstalled package (`mtf_framework`)

**Severity: LOW. Status: reported, not fixed.**

`hedge_fund.hedge_fund` and `hedge_fund.multipair` both fail on absent
`mtf_framework`. `hedge_fund/__init__.py:5` already marks this tree as excluded
legacy, and `multipair` is independently established as dead (it also needs an
absent `risk_module`; only `tools/risk_guard.py` exists). Its only importer is
itself unimportable.

Note: `multipair` is the file carrying a **defensive** permission gate. That
gate is unreachable. It is not a control, and must never be counted as one.

---

## F4 — `PaperBroker` DISABLED is a guard, not a defect

**Severity: NONE. Status: must NOT be "fixed".**

`engine.execution.brokers.paper` fails to import with
`PaperBroker is DISABLED (REAL-ONLY mode)`. This is the REAL-ONLY mandate
working exactly as designed. It is listed here only so a future sweep does not
"repair" it. If this line ever stops appearing in the failures, the REAL-ONLY
guard has been removed and that is a **regression**.

---

## F5 — `ChartFactory` is defined twice

**Severity: MEDIUM. Status: flagged, deliberately not resolved.**

`engine/visualization/charts.py:9` and `engine/visualization/chart_factory.py:31`
both define `ChartFactory`. The package `__init__` exports the
`chart_factory.py` one. Which implementation is canonical, and whether the
other has callers, requires a call-site audit. Deleting either on a guess would
risk removing the live one. Not resolved here.

---

## F6 — `pattern_recorder` and `visualization.dashboard` were never implemented

**Severity: LOW. Status: documented in-file, not fixed.**

- `engine/pattern_recorder/` contains only `__init__.py` + `__pycache__`.
  `matrix_profile.py` never existed. Its one consumer is a lazy import at
  `hedge_fund/portfolio/main.py:760`.
- `engine/visualization/dashboard.py` never existed. `QNADashboard` and
  `DashboardMetrics` have zero callers repo-wide.

Both were specified and never built. The `__init__` files no longer pretend
otherwise, and the gaps stay visible instead of vanishing from the tree.

---

## What is NOT a finding

- `docs/_attic/` holds full duplicate codebases (including a misspelled
  `quant_naggroe` tree). It is now excluded from the sweep, which had been
  inflating every count.
- The earlier "1446 compile failures" was a Windows artifact of
  `cfile=os.devnull` (`nul` is a reserved device name), not a code defect. The
  sweep now uses `compile()` and reports **0**.


---

## F7 — P2 IS NOT A ONE-LINE FIX: the ExecutionManager singleton hides the real cause

**Severity: MAJOR. Added 2026-09-28 after the warroom lens (run directly, see
below) overturned my own proposed fix. Status: NOT FIXED — execution path.**

I had proposed deferring `hedge_fund/portfolio/main.py:55` to lazy
construction and asked for a GO. That proposal was **insufficient**, and here
is why.

**1. The global is not dead.** `grep -n "_execution_manager" main.py` returns
four hits, not one:

```
main.py:28   from ...builder import build_execution_manager
main.py:55   _execution_manager = build_execution_manager()      <- eager
main.py:85   ... _execution_manager.execute_order(order)
main.py:88   fill = loop.run_until_complete(_execution_manager.execute_order(order))
main.py:90   fill = asyncio.run(_execution_manager.execute_order(order))
```

It is a real order path, not a vestigial singleton.

**2. The builder is a SINGLETON, so the eager site is arbitrary.**

```python
def build_execution_manager(allow_live=None):
    global _em_singleton, _execution_backend_status
    if _em_singleton is not None:
        return _em_singleton
```

Whichever caller reaches this function first decides when MT5 is connected and
an execution manager becomes armed. Every consumer —
`agents/execution/tools.py:36`, `engine/agentic/autonomous.py:335`,
`engine_production_bridge.py:348`, `hedge_fund/portfolio/main.py:55` — calls
the *same* factory. Patching one caller to be lazy therefore does not stop the
connection; it only relocates the eager moment, and the "import no longer
connects" test would pass or fail depending on import order rather than on the
fix.

**3. Therefore the correct fix is in the factory, not the call site.** The
live-wiring block in `engine/execution/builder.py` (the `discover_accounts()`
+ `mt5.connect()` sequence, ~:75-160) must not run as a side effect of
constructing the manager at all. Options, in order of preference:

- make the singleton itself lazily-constructed and let live wiring happen on an
  explicit, named call rather than as a constructor side effect;
- or separate "build a manager" from "wire a live broker" so importing code can
  obtain a manager that is deliberately unarmed.

**Not done.** This is `engine/execution/`, it decides when a live broker
connection is armed, and account identity is still unresolved. Held at the
live-money risk gate. Recorded because the gate message I originally sent
asked for approval of a change that would not have achieved the stated goal.

**Caveat on my own method:** the eager/lazy classification of the three other
call sites above came from a crude indentation heuristic and is NOT reliable.
The singleton behaviour in (2) is read directly from the source and is solid.


---

## F8 — P3 VERDICT: defence-in-depth is REAL but bounded by a hardcoded list

**Severity: MAJOR. Status: NOT FIXED — execution path, risk gate.**

The warroom's @devbot lens was dispatched to argue P3. It FAILED (Connection
error, 369s, zero tool calls - 22 of 22). Lens run directly.

### First, a false alarm I raised and then withdrew

Grepping `order_send` showed two sites with no `enforce_trading_permission`
nearby: `hedge_fund/portfolio/main.py:367,376` and
`engine/risk/cot_position_guard.py:213`. I flagged these as ungated opening
sinks. **That was wrong** - I grepped without reading semantics, the same
mistake as earlier today. Read properly:

- `main.py:367,376` — `TRADE_ACTION_SLTP`, a stop modification on an existing
  position. Guarded by `KillSwitch().can_trade()` and
  `RiskManager().can_modify_position()`, both fail-closed via
  `except ... -> continue`, and it only ever TIGHTENS
  (`ns > p.sl` for BUY, `ns < p.sl` for SELL).
- `cot_position_guard.py:213` — `TRADE_ACTION_DEAL` closing `pos.ticket`,
  `magic=999999`, comment `cot_guard_close`.

Both are risk-reducing and correctly ungated. Recorded because the retraction
is part of the evidence.

### The real finding: the gate tests cannot discover an unknown sink

`quant_nanggroe/tests/test_money_path_gating.py` does enforce the
classification - and better than I gave it credit for:

- `test_open_sites_call_the_gate` - open sites carry the gate
- `test_risk_reducing_files_are_not_blanket_gated` - risk-reducing files must
  NOT carry it (refusing to close would trap losing positions)
- `test_gate_precedes_every_order_send_in_gated_files` - ordering, not presence
- `test_no_gated_file_swallows_the_denial_silently`
- `test_closing_is_never_blocked_even_with_no_evidence`

But every one of them iterates a **hardcoded literal list**:

```python
OPEN_SITES = ["connectors/mt5_broker.py", "exchange/mt5_broker.py",
              "hedge_fund/multipair.py", "hedge_fund/execution/orders.py"]
RISK_REDUCING = ["exchange/mt5_broker.py", "hedge_fund/portfolio/main.py",
                 "engine/risk/cot_position_guard.py"]
```

**A new file containing `order_send` and no gate passes all of these tests.**
The suite therefore supplies the appearance of coverage while being structurally
blind to the exact failure mode the brief named: a future path bypasses the
gate simply by being new.

Two further weaknesses in the same list-driven design:
- `test_open_sites_call_the_gate` asserts `"enforce_trading_permission" in src`
  for the whole file. A gate call placed *after* the send still passes this
  test; only the separate ordering test constrains position, and that one also
  iterates the literal list.
- `exchange/mt5_broker.py` appears in BOTH lists, so the classification is
  per-site while the tests are per-file. That mismatch is latent.

### Conclusion

Defence-in-depth at sinks is currently correct and worth keeping - the kill
switch, RiskManager veto and SLTP-tightening checks are genuine. But it is
**defence in depth around an unenforced perimeter**. A single authoritative
submission boundary is required, because the property that actually matters -
"no opening order reaches the broker ungated" - is not a property the repo can
currently test.

Minimum sufficient change, in order:
1. Replace the literal lists with a test that DISCOVERS every `order_send` in
   the live tree (AST or grep over the package) and fails if any file
   containing one is absent from the classification. This is test-only, so it
   is ungated and can land immediately.
2. Only then, introduce the single submission boundary and migrate the sinks.

Step 1 gives the guarantee. Step 2 makes it cheap. Doing step 2 first would
produce a boundary with no test proving anything moved through it - the same
green-but-wrong pattern already found twice today.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
