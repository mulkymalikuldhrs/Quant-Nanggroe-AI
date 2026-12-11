# False Positives — 2026-12-10

Claims raised by agents in this session and rejected against source by the
coordinator. Recording them prevents a later pass from "fixing" sound code.
Each entry names the evidence that settles it.

| Claim | Verdict | Evidence |
|---|---|---|
| JWT `alg=none` / token forgery accepted | false | `security/auth.py:355-393` verifies an HMAC signature; algorithm is not taken from the token header |
| SQL injection in API routes | false | routes use SQLAlchemy/parameterized calls; no request value is concatenated into SQL in the audited modules |
| DOM XSS in `dashboard/src` | false | no `dangerouslySetInnerHTML` with request-derived content; React escapes rendered strings |
| HTTP-reachable pickle RCE | false | no route deserializes a request body with `pickle`/`torch.load` |
| Colony `allow_live` bypass | false | `agents/.../builder.py:88-101` raises unless `QNA_LIVE_TRADING=1`; the flag is not caller-settable through the route |
| `GET /api/config` leaks environment variables | false | it returns the flat `SystemConfig` model, not `os.environ` |
| A provider key grants ADMIN | false | role comes from `request.state.user_role` set by JWT/API-key auth; a provider key is a model credential, not an auth credential |
| Proxy header injects an API key and escalates | false | the Next proxy is server-side and does not forward a user-supplied auth header as trusted identity |
| Credential masking / ACL is broken | false | masking is applied on read and the store is fail-closed; no plaintext value is returned by the masked endpoints |
| Path traversal through config file names | false | `config_files.py:48-50,73-75` rejects `/`, `\`, and `..` before the whitelist lookup |
| `psr_vs_sharpe` raises `NameError` on `skew`/`kurt` | false | `psr.py:288` computes `skew, kurt = _moments(returns)` before use |
| Every Rust `.pyd` is unloadable | false | the three PyO3 kernels import; the drawdown kernel is opt-in. The real gap is that `qna_reduction.pyd` is not built in CI (CI-REDUCTION-001), not that all are broken |
| Unauthenticated HTTP kill-switch activate/reset and L3 deactivation | false | `api/routes/agents.py:180,260` both `require_role(ADMIN)` → 403; `reset` on L3 → 409. **No HTTP `deactivate` route exists** |
| `scripts/build_rust_risk.py` targets `rust/qna-risk-core/target` | false | `artifact()` uses `MANIFEST.parent / "target" / profile`, the workspace `rust/target` |
| Light-mode `.glass` is unscoped dark | was true, now fixed | `.glass` dark rule used `!important`; the light override now also uses `!important` (`globals.css:296-298`) |
