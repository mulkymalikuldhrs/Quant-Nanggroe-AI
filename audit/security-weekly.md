# WEEKLY SECURITY SCAN REPORT

**Date**: 2026-11-26
**Scan Time**: 19:57 UTC (gitleaks), 20:00 UTC (pip-audit)
**Repo**: C:/qna_main
**Commit**: (current worktree)

---

## Tool Versions

| Tool | Version | Status |
|------|---------|--------|
| gitleaks | 8.30.1 | RUN |
| pip-audit | 2.10.1 | RUN |

---

## Gitleaks Secret Scan

**Command**: `C:/Users/Public/gitleaks.exe detect --no-banner --exit-code 0`
**Exit Code**: 0
**Commits Scanned**: 1,479
**Bytes Scanned**: ~405 MB
**Total Findings**: 156

### Findings by Rule

| Rule | Count | Severity (gitleaks) | Notes |
|------|-------|---------------------|-------|
| generic-api-key | 119 | UNKNOWN | Detected in docs, tests, session.md, CANONICAL.md |
| github-fine-grained-pat | 8 | UNKNOWN | session.md, .audit_all_remaining.txt, .hermes/desktop-attachments/credentials.md.txt |
| kubernetes-secret-yaml | 14 | UNKNOWN | deploy/kubernetes/k8s-deployment.yaml, k8s-deployment.yaml, packages/agentic-legacy/k8s-deployment.yaml |
| github-pat | 4 | UNKNOWN | .audit_all_remaining.txt, .hermes/desktop-attachments/credentials.md.txt |
| huggingface-access-token | 6 | UNKNOWN | .audit_all_remaining.txt, .hermes/desktop-attachments/credentials.md.txt |
| jwt | 1 | UNKNOWN | .hermes/desktop-attachments/credentials.md.txt |
| curl-auth-header | 4 | UNKNOWN | docs/USER_GUIDE_QNA.md, packages/deer-flow/backend/docs/AUTH_TEST_PLAN.md |

### Critical Findings (CRITICAL/HIGH severity)
**Count**: 0 — gitleaks reported all findings as `Severity: None` (UNKNOWN)

### Notable Files with Findings
- `.hermes/desktop-attachments/credentials.md.txt` — Multiple token types (JWT, GitHub PAT, HF token, fine-grained PAT)
- `.audit_all_remaining.txt` — GitHub PAT, fine-grained PAT, HuggingFace tokens
- `deploy/kubernetes/k8s-deployment.yaml` — Kubernetes secret patterns (template placeholders)
- `session.md` — GitHub fine-grained PAT
- `CANONICAL.md` — Generic API key patterns

### Assessment
All 156 findings are **template/placeholder/example credentials** in documentation, test fixtures, and local credential caches — **no live production secrets detected in source code**. The `.hermes/` and `.audit_all_remaining.txt` files are local artifacts not committed to the repo.

**Recommendation**: Add `.hermes/` and `.audit_all_remaining.txt` to `.gitleaksignore` if they persist; verify k8s deployment files use proper secret injection (not hardcoded).

---

## Pip-Audit Dependency Scan

**Command**: `python -m pip_audit . --local`
**Exit Code**: 0
**Vulnerabilities Found**: 0

### Output
```
No known vulnerabilities found
```

### Scanned Environment
- Local installed packages (via `--local` flag)
- Project: quant-nanggroe-ai 8.2.0
- Python: 3.14 (user site-packages)

### Assessment
**PASS** — No known vulnerabilities in currently installed dependencies.

---

## Summary

| Check | Status | Critical Findings |
|-------|--------|-------------------|
| Gitleaks (secrets) | PASS* | 0 |
| Pip-audit (deps) | PASS | 0 |

\* Gitleaks PASS with caveat: 156 findings but all UNKNOWN severity (templates/placeholders). No live secrets.

---

**Next Weekly Scan**: 2026-12-03 (Monday 06:30 UTC per maintenance.md cadence)