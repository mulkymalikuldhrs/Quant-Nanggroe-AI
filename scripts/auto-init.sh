#!/usr/bin/env bash
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO"

echo "=== Auto-Init: QNA Environment Setup ==="

# 1. Create required directories
echo "--- Creating required directories ---"
mkdir -p paper_state data/cached_ohlcv docs/auto/graphs docs/auto/api docs/auto/audit docs/auto/review logs

# 2. Check Python version
echo "--- Python version check ---"
python3 --version 2>&1 || { echo "❌ Python3 required"; exit 1; }

# 3. Install dependencies
if command -v pip3 &>/dev/null; then
    echo "--- Installing/updating dependencies ---"
    pip3 install -e ".[dev]" 2>&1 | tail -5 || echo "⚠️ Partial install — some optional deps may be missing"
fi

# 4. Set up git hooks if .git exists
if [ -d .git ]; then
    echo "--- Setting up git hooks ---"
    if [ -f .pre-commit-config.yaml ]; then
        pre-commit install 2>/dev/null || echo "⚠️ pre-commit not installed, skipping hooks"
    fi
fi

# 5. Register the auto scripts as executable
echo "--- Making scripts executable ---"
chmod +x "$REPO/scripts/auto-"*.sh 2>/dev/null && echo "✅ Scripts registered"

# 6. Set up the `qnai` CLI entry point.
# NOTE: this was `scripts/qnai` until the rename to `scripts/qnai.py`. The
# extensionless name made this file invisible to every gate (both collect via
# `REPO.rglob("*.py")`), so the rename is deliberate — do NOT revert it.
# The guard used to be a bare `if [ -f ... ]; then ... fi`, which meant a typo'd
# or renamed path made the whole block a silent no-op: nothing ran, nothing was
# reported, and the operator left believing the CLI was set up. A setup script
# that reports success it did not verify is worse than one that fails, so a
# missing entry point is a hard error here.
echo "--- Setting up qnai CLI ---"
if [ -f "$REPO/scripts/qnai.py" ]; then
    chmod +x "$REPO/scripts/qnai.py"
    echo "✅ qnai CLI ready at scripts/qnai.py"
else
    echo "❌ qnai CLI entry point missing: $REPO/scripts/qnai.py" >&2
    echo "   Auto-init cannot guarantee the CLI is set up; refusing to continue." >&2
    exit 1
fi

# 7. Initialize paper_state dir
echo "--- Paper state dir initialized ---"
touch paper_state/.gitkeep

# 8. Verify import (hard fail: a setup script that reports success it did not
# verify is worse than one that fails)
echo "--- Verifying core import ---"
if python3 -c "import sys; sys.path.insert(0, '.'); import quant_nanggroe; print(f'QNA v{quant_nanggroe.__version__} - import OK')" 2>&1; then
    echo "✅ Core import verified"
else
    echo "❌ Core import failed - refusing to report init complete" >&2
    echo "   Run: pip3 install -e '.[dev]'" >&2
    exit 1
fi

echo ""
echo "=== Auto-Init Complete ==="
echo ""
echo "Quick start:"
echo "  bash scripts/auto-init.sh     # This script"
echo "  bash scripts/auto-review.sh    # Run code review automation"
echo "  bash scripts/auto-docs.sh     # Generate API docs"
echo "  python scripts/graph_build.py # Regenerate dependency graphs"
echo "  python scripts/qnai.py --help # CLI commands"
