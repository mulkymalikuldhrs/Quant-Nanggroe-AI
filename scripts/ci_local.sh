#!/usr/bin/env bash
# CI LOCAL — mirrors .github/workflows/ci.yml quality job locally
# Usage: bash scripts/ci_local.sh
# Requires: python 3.12, uv, node 20, docker (for image job)

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

echo "=== QNA CI LOCAL ==="
echo "Repo: $REPO_ROOT"

# The pinned interpreter, not whatever `python` PATH happens to resolve.
# A bare `python` here was Python 3.14 on this host while the project runs on
# .venv (3.11), so the "local CI mirror" would have graded a different
# interpreter than the one CI and developers actually use.
if [ -x "$REPO_ROOT/.venv/Scripts/python.exe" ]; then
    PY="$REPO_ROOT/.venv/Scripts/python.exe"
elif [ -x "$REPO_ROOT/.venv/bin/python" ]; then
    PY="$REPO_ROOT/.venv/bin/python"
else
    PY="python"
fi
echo "Python: $("$PY" --version)"
echo

# ---- Truth gate ----
echo ">>> Truth gate (verify_truth.py --check)"
"$PY" scripts/verify_truth.py --check

# ---- Import integrity ----
echo ">>> Import integrity (check_imports.py)"
"$PY" scripts/check_imports.py

# ---- Ruff ----
echo ">>> Ruff"
"$PY" -m ruff check .

# ---- Mypy ----
echo ">>> Mypy"
"$PY" -m mypy quant_nanggroe/ --ignore-missing-imports

# ---- Gitleaks (if available) ----
if command -v gitleaks >/dev/null 2>&1; then
    echo ">>> Gitleaks"
    gitleaks detect --source . --verbose
else
    echo ">>> Gitleaks SKIPPED (not installed)"
fi

# ---- Pytest (no coverage gate locally; -x for fast fail) ----
echo ">>> Pytest (fast fail)"
# The pytest base temp MUST live outside the repo: `$TEMP` on this host points
# at `<repo>/.tmp_pytest`, and pytest's intentionally-broken canary modules under
# the basetemp were being scanned as product source by the phantom/truth scans.
# `mktemp -t` honours $TEMP, so it is not safe here either. Fail closed if no
# external root exists rather than silently writing into the worktree.
if [ -n "$QNA_PYTEST_BASETEMP" ]; then
    BASE_ROOT="$QNA_PYTEST_BASETEMP"
elif [ -d /tmp ]; then
    BASE_ROOT="/tmp/qna-pytest-$$"
elif [ -n "$LOCALAPPDATA" ] && [ -d "$LOCALAPPDATA/Temp" ]; then
    BASE_ROOT="$LOCALAPPDATA/Temp/qna-pytest-$$"
else
    echo "ERROR: no temp directory outside the repository; set QNA_PYTEST_BASETEMP" >&2
    exit 1
fi
mkdir -p "$BASE_ROOT"
BASETEMP="$BASE_ROOT"
PYTHONPATH="" "$PY" -m pytest tests/ quant_nanggroe/tests/ -x -q --basetemp "$BASETEMP" -p no:cacheprovider

# ---- Dashboard (if node available) ----
if command -v node >/dev/null 2>&1 && command -v npm >/dev/null 2>&1; then
    echo ">>> Dashboard install"
    (cd dashboard && npm ci)

    echo ">>> Dashboard typecheck"
    (cd dashboard && npx tsc --noEmit --skipLibCheck)

    echo ">>> Dashboard unit tests"
    (cd dashboard && npm run test)
else
    echo ">>> Dashboard SKIPPED (node/npm not installed)"
fi

echo
echo "=== ALL LOCAL GATES PASSED ==="