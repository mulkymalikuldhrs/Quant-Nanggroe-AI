# DEPLOY RUNBOOK

## Symptom
Need to deploy the QNA container stack to a production host.

## Prerequisites
- Docker Engine + Docker Compose v2 on the target.
- `QNA_HERMES_PYTHON` set to the interpreter that runs QNA.
- MT5 terminal installed, running, and logged in on the target (only for a live
  adapter deployment; paper/shadow do not require it).
- Registry access for the image pull, or a locally built image.

## Checks (run on target)

```bash
# 1. Pull the image. A failed pull is a FAIL, not a warning.
docker compose -f deploy/docker/docker-compose.yml pull

# 2. Validate the compose file.
docker compose -f deploy/docker/docker-compose.yml config --quiet

# 3. Required environment.
test -n "$QNA_HERMES_PYTHON" || { echo "QNA_HERMES_PYTHON unset"; exit 1; }
test -n "$QNAI_JWT_SECRET" || { echo "QNAI_JWT_SECRET unset"; exit 1; }

# 4. Verify the sanctioned MT5 adapter imports under the target interpreter.
"$QNA_HERMES_PYTHON" - <<'PY'
try:
    from quant_nanggroe.exchange.mt5_broker import MT5Broker
except Exception as exc:
    raise SystemExit(f"MT5 adapter import failed: {exc}")
print("MT5 adapter import: OK")
PY
```

The adapter import proves the package is installed. It does **not** prove the
terminal is reachable, the account is the intended one, or trading is
permitted. Those are separate checks and must fail closed.

## Decision

| Check | Pass | Fail |
|-------|------|------|
| Image pull | Continue | Fix registry auth or build locally; do not deploy. |
| Compose config | Continue | Fix `deploy/docker/docker-compose.yml`; do not deploy. |
| Env vars | Continue | Export the missing secret; do not deploy. |
| MT5 import | Continue | Fix the image/interpreter; do not deploy. |
| Account identity / permission | Human-confirmed | Stop. Live execution is not authorized by this runbook. |

## Deploy command

```bash
docker compose -f deploy/docker/docker-compose.yml up -d
docker compose -f deploy/docker/docker-compose.yml ps
```

Deployment does not grant trading permission. `CANONICAL.md` keeps capital at
**NO-GO** until the owner changes that decision after independent evidence.

## Rollback

```bash
docker compose -f deploy/docker/docker-compose.yml down

# If the previous image tag is known:
docker tag <registry>/<repo>:<previous-sha> <registry>/<repo>:latest
docker compose -f deploy/docker/docker-compose.yml up -d
```

For a CI rollback, re-run the workflow with the previous SHA. Record the image
digest, compose file revision, environment, and operator.

## Verification post-deploy

```bash
# Liveness and readiness are different. /health returning 503 while no
# strategy is admitted is the correct fail-closed state, not a deploy failure.
curl -fsS http://localhost:8000/health | jq .

docker compose -f deploy/docker/docker-compose.yml logs -f --tail=50
```

If the orchestrator restarts the container because `/health` is 503, do not
weaken `/health` to make it green. Either admit no strategy and run the
container without a health-gated restart policy, or add a separate liveness
probe whose contract is "process alive", not "capital ready".

## Known deployment gaps (current checkout)

- Docker is not installed in the audit environment, so this runbook has not
  been executed end to end here.
- The Dockerfile's Poetry install targets a project with no `[tool.poetry]`
  table. A fallback install can hide that failure; verify the built image
  contains the declared dependencies rather than trusting a zero exit code.
- `HEALTHCHECK` currently targets `/health`; see the liveness/readiness caveat
  above.
