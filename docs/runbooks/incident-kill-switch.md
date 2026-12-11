# INCIDENT KILL SWITCH RUNBOOK

## Symptom
- Uncontrolled losses / drawdown breach.
- Risk guard triggered the kill switch at `level_1`, `level_2`, or `level_3`.
- Dashboard shows `kill_switch_active: true`, `HALT`, or an UNKNOWN status.
- Positions did not flatten after activation.

## Checks (exact commands)

```bash
# 1. Shared state file (only if QNA_KILL_SWITCH_STATE_FILE is configured)
if [ -n "$QNA_KILL_SWITCH_STATE_FILE" ]; then
  cat "$QNA_KILL_SWITCH_STATE_FILE" | jq .
else
  echo "No shared state file configured; each process holds its own state."
fi

# 2. Kill-switch status through the API (requires Bearer or ApiKey auth)
curl -fsS http://localhost:8000/api/agents/kill-switch/status \
  -H "Authorization: Bearer $QNA_API_TOKEN" | jq .

# 3. In-process status. Reads the shared file when configured.
python - <<'PY'
import json
from quant_nanggroe.engine.risk.kill_switch import (
    KillSwitch,
    configure_kill_switch_file,
)

configure_kill_switch_file()
ks = KillSwitch()
print(json.dumps(ks.status(), indent=2, default=str))
PY

# 4. Recent activations in logs
grep -iE "kill.?switch|KillSwitch" logs/*.log | tail -20
```

`status()` fields that matter:

| Field | Meaning |
|-------|---------|
| `is_active` | `true` only when the switch is halted. |
| `current_level` | `none`, `level_1`, `level_2`, or `level_3`. |
| `activation_reason` | Why the switch last activated. |
| `flatten.status` | `not_attempted`, `flattened`, or `failed`. |
| `flatten.positions_open` | Integer only when measured; `null` means **UNKNOWN**, not zero. |
| `flatten.errors` | Broker/close refusals recorded during the attempt. |

An unreadable status is **UNKNOWN**. Do not treat it as "not halted".

## Decision matrix

| Level | Trigger | Action |
|-------|---------|--------|
| `level_1` | Daily loss. | Block new positions; auto-expires only at a new UTC day. |
| `level_2` | Weekly loss or drawdown. | Flatten the book; requires human review. |
| `level_3` | Max drawdown / systemic / unknown. | Full shutdown; requires approval and cooldown. |

## Flatten positions

`level_2` and `level_3` activation attempts a reduce-only market flatten through
the sanctioned `ExecutionManager`. The result is recorded in `flatten`.

```bash
# Re-attempt ONLY when the previous flatten failed or is unknown.
# TRADER or ADMIN role required. Submits real reduce-only market closes.
curl -fsS -X POST http://localhost:8000/api/scheduler/retry-flatten \
  -H "Authorization: Bearer $QNA_API_TOKEN" | jq .

# Read the scheduled end-of-session flatten state.
curl -fsS http://localhost:8000/api/scheduler/session-flatten \
  -H "Authorization: Bearer $QNA_API_TOKEN" | jq .
```

Rules:

- `positions_open: null` means the broker could not be read. It does **not**
  prove the book is flat; retry and verify.
- `flatten.status: failed` with `positions_open > 0` means positions remain.
- Never close positions with a raw `mt5.order_send` call. That bypasses the
  execution gateway, permission checks, journaling, and reconciliation.
- If the API and executor are unavailable, escalate to the founder/operator.
  Do not hand-send broker orders.

## Reset kill switch (after review)

```bash
# Requires the exact confirmation phrase. Level 3 additionally requires
# approve_level3_deactivation() and the cooldown; reset() returns
# APPROVAL_REQUIRED otherwise.
python scripts/reset_ks.py CONFIRM_RESET_AFTER_REVIEW
```

`reset_ks.py` prints `before`, `reset`, `after`, and the shared state file. A
result of `{"status": "APPROVAL_REQUIRED"}` is a refusal, not a reset.

## Rollback (if reset was premature)

```bash
python - <<'PY'
from quant_nanggroe.engine.risk.kill_switch import (
    KillSwitch,
    KillSwitchLevel,
    configure_kill_switch_file,
)

configure_kill_switch_file()
ks = KillSwitch()
ks.activate(KillSwitchLevel.LEVEL_3, reason="Rollback: premature reset")
print(ks.status())
PY
```

## Verification post-action

```bash
curl -fsS http://localhost:8000/api/agents/kill-switch/status \
  -H "Authorization: Bearer $QNA_API_TOKEN" | jq '.is_active, .current_level, .flatten'
```

Required outcome: `is_active` is not `null`; `current_level` is the intended
level; `flatten.positions_open` is `0` **only** when it was measured. Log the
timestamp, operator, level, reason, and flatten result in the incident record.
