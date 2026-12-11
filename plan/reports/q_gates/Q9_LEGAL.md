# Q9_LEGAL.md — COUNSEL INTAKE PACKET, NOT LEGAL ADVICE

> **STATUS: NOT EXECUTED — qualified counsel required (O7).** This is a list of
> questions and facts for a lawyer, not an opinion, conclusion, or clearance.
> No attorney reviewed it. It must not be used as `done_evidence` for Q9.2.

This is a draft engagement packet, not legal advice or a legal opinion.

Generated: 2026-11-25

## Facts to give counsel

- Software and research platform; **no capital managed, no client funds, no live
  trading** (capital NO-GO, all strategies unadmitted).
- Potential users: the operator, researchers, risk reviewers. No customer
  contracts, no subscriptions, no payment flow implemented.
- MT5/broker integration exists as an adapter; no broker contacted in this audit.
- Market data files carry provenance in `Q3_LINEAGE.md`; licensing terms for
  redistribution were not verified.
- Third-party code and model dependencies exist; licence inventory is in
  `Q1_DEPENDENCY_MAP.md`, not a legal clearance.
- Repository contains agent/LLM components; no external personal data processing
  was verified.

## Questions requiring counsel

1. **Entity and activity**: does providing research software or decision support
   require registration as an investment adviser or equivalent in the intended
   jurisdiction? Does a demo-only deployment change that?
2. **Marketing**: what claims are permissible about backtests, Sharpe, or
   "validated" strategies without constituting a performance claim?
3. **Data**: may the cached OHLCV data be used, stored, or redistributed? What
   attribution is required?
4. **Broker terms**: does the MT5 integration violate broker/platform terms,
   especially automated order submission or redistribution?
5. **IP**: ownership of strategies, agent outputs, and third-party code; what
   licence obligations attach to the dependency set?
6. **Privacy**: what consent/retention applies to pilot interviews and logs?
7. **Cross-border**: tax, sanctions, and data-transfer constraints for the
   intended users.
8. **Disclaimers**: required wording for "not investment advice", "no capital
   managed", "past performance".

## Evidence required to close Q9.2

- Written opinion or engagement letter from qualified counsel, scoped to the
  actual deployment and jurisdiction.
- A decision record accepting or remediating each material risk.
- No agent may substitute this packet for that opinion.

## Current blockers

- O7: professional legal counsel not engaged.
- Jurisdiction, entity, and intended customer type are founder decisions.
