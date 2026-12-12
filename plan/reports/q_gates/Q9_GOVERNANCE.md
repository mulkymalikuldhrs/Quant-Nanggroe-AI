# Q9_GOVERNANCE.md — GOVERNANCE DECISION PACKET, NOT AUTHORIZATION

> **STATUS: NOT EXECUTED — founder/governance approval required (O8).** Nothing
> in this file grants capital authority, changes the permission ledger, or
> authorizes third-party activity. It must not be used as `done_evidence` for
> Q9.3.

This is a draft engagement packet, not a validated governance framework or an authorization.

Generated: 2026-11-25

## Current verified state

- Capital: **NO-GO**.
- `data/trading_permission.json`: 0 admitted strategies.
- Kill-switch state file absent in this checkout; no persisted halt.
- Live-trading environment variables absent; no funded account or broker was
  contacted.
- Research agents can propose; they cannot approve strategies, widen risk, clear
  a Level 3 halt, or move capital.

## Separation-of-duties model required

| Role | May | May not |
|------|-----|---------|
| Research/agent | propose hypotheses, run experiments, write evidence | admit strategies, edit permission ledger, change risk limits |
| Risk authority | veto, halt, require remediation | originate strategies it alone approves |
| Independent reviewer (O10) | validate evidence, reject | implement the change under review |
| Founder/owner | capital and policy decisions | delegate them to an agent implicitly |
| Operations | execute approved runbooks | self-approve an incident reset |

## Decisions the founder must record

1. Who holds strategy-admission authority, and what quorum is required?
2. Who may clear a Level 2/3 halt, with what evidence and cooling-off period?
3. What is the capital-separation boundary (firm vs personal vs third-party)?
4. What conflicts of interest must be disclosed, and to whom?
5. What audit trail is retained, for how long, and who can read it?
6. What third-party oversight (auditor, administrator, counsel) is required
   before any external capital discussion?
7. What is the rollback/containment authority during an incident?

## Evidence required to close Q9.3

- Signed governance decision record covering the seven items above.
- Named owners and deputies for admission, risk, and incident response.
- Confirmation that no agent holds delegated capital authority.
- Independent review of the evidence chain (O10) before any admission.

## Current blockers

- O8: governance/capital/third-party authorization not granted.
- O10: independent review not available.
- No external capital is authorized or solicited.
