# Owner Decisions Required

No immediate input is required to continue evidence gathering or safe remediation. The following product/governance decisions must be explicit before implementation changes that alter system behavior:

1. **Paper trading:** Is a fully isolated paper broker required, or should QNA remain REAL-ONLY and reject paper configuration? Any paper adapter must be incapable of reaching a real account.
2. **Account context:** Should the selected account persist globally across all account-aware pages? Server-side account identity remains authoritative regardless of this choice.
3. **Colony consolidation:** Confirm that Colony is a sub-view under Agents and `/colony` becomes a compatibility redirect. Current OMP work is implementing this direction; preserve the old route until the merge is verified.
4. **Live trading readiness:** The current evidence is NO-GO. No UI or code change should convert this to GO without strategy admission, account-bound execution, broker-native price, risk, permission, and guardian verification.
5. **Canonical UI density:** Confirm whether the primary console should prioritize market/research panels or operations/agent orchestration. Until then, preserve both as workspace groups rather than deleting functionality.
