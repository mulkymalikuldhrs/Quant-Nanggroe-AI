
## Resolution — diagnostic execution-path bypass (2026-11-29)

Evidence (current code):

- `scripts/broker_diagnostic.py:130-185` sends two 0.01-lot IOC/FOK market BUYs and one pending LIMIT to the attached terminal via raw `mt5.order_send`, outside all QNA risk/admission controls.
- `scripts/order_send_gate.py:30` allowlists that file with count 4; `tests/test_order_send_routing.py:52,61` asserts the same allowlist.
- Script header (:17-23) documents intent: standalone operator probe for broker retcodes; no engine/test/daemon caller exists (reference scan confirms).

Disposition: **OPEN — awaiting explicit founder disposition.** Removing the allowlist entry without replacing the probe's diagnostic value, or deleting the operator tool, is not executor-decidable. Two candidate dispositions:

- (a) Keep raw-send capability behind explicit operator invocation (e.g. `--allow-live-orders` flag, fail-closed default), with kill-switch and trade-mode checks hard-failing before any send, and the gate requiring flag presence in source as NC.
- (b) Replace live sends with `mt5.order_check()`-only probes (read-only broker validation, no market exposure), keeping retcode diagnosis for 10017/filling-mode issues without placing real orders.

Interim mitigation effective immediately (no code change required): `data/trading_permission.json` is `BLOCKED_ALL` (0 admitted), kill switch inactive, and no caller invokes the diagnostic — the script is operator-initiated only. Do not treat "no current exposure" as closure; the control gap remains until founder picks (a) or (b).

Track in `docs/GAPS.md` alongside the T19.2 residual entry.
