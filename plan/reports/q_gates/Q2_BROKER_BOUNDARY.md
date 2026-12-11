# Q2_BROKER_BOUNDARY.md — Broker/Account Boundary and Denied-Account Checks

Generated: 2026-11-25

## Policy code

`quant_nanggroe/engine/execution/account_policy.py`:

| Layer | Rule |
|-------|------|
| Invalid login | `UNKNOWN` — refused |
| Deny list (absolute) | `DEFAULT_DENY_LOGINS = {214157}` (`:97`) and `DEFAULT_DENY_SERVERS = {"fundedelite"}` (`:98`) → `ANALYSIS_ONLY` |
| Allowlist | `QNA_TRADABLE_ACCOUNTS`, when set, is exhaustive; it **cannot** lift a deny (`:208` reason is contractual) |
| Demo | A positively identified demo account is tradable only when no deny hit and no allowlist is configured |
| Default | No policy → `UNKNOWN`, fail-closed; nothing trades |

Server matching is substring and case-insensitive, so
`Fundedelite-Server-Demo` cannot evade a `fundedelite` deny by suffix. The
deny list is applied before demo auto-approval.

## Evidence

| Check | Result |
|-------|--------|
| `python -m pytest tests/test_account_policy.py tests/test_mt5_demo_account_scope.py tests/test_mt5_exchange_identity_gate.py -q` | **87 passed** in 13.92 s |
| `funded_account_is_refused_by_default` | pass |
| `funded_account_is_refused_even_if_added_to_the_allowlist` | pass |
| `funded_account_is_refused_by_server_under_a_different_login` | pass |
| `server_deny_is_substring_and_case_insensitive` | pass |
| `unknown_account_is_refused_when_no_policy_is_configured` | pass |
| `an_allowlist_is_exhaustive` | pass |
| `place_order_is_the_last_gate` | pass |
| `the_ledger_endpoint_discloses_the_policy_verdict` | pass |
| `the_real_ledger_funded_account_is_refused` | pass |

## Residual risks

1. Demo auto-approval means a connected demo terminal may trade demo capital
   without an allowlist. That is intentional paper/demo separation, but it must
   never be described as live readiness.
2. The policy trusts the broker's reported `account_type`. If a broker
   misreports a funded account as demo, the login/server deny list is the only
   protection. That is why both denies are hard-coded and non-overridable.
3. No MT5 terminal login was performed in this audit; the live account identity
   remains `UNRESOLVED` per `TRUTH.md`.

## Gate evidence
- Gate: Q2
- Generated: 2026-11-25
- Commands: `python -m pytest tests/test_account_policy.py tests/test_mt5_demo_account_scope.py tests/test_mt5_exchange_identity_gate.py -q`
- Result: PASS
