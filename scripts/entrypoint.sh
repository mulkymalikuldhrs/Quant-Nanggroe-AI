#!/bin/bash
# =============================================================
# Quant-Nanggroe-AI — Docker Entrypoint
# Runs Alembic migrations before starting the application.
# =============================================================
set -euo pipefail

# Fail before migrations if the API cannot boot anyway. Keep this identical to
# the check in quant_nanggroe/api/app.py (weak values are refused there too).
if [ -z "${QNAI_JWT_SECRET:-}" ]; then
    echo "ERROR: QNAI_JWT_SECRET is not set"
    exit 1
fi
case "${QNAI_JWT_SECRET}" in
    "__UNSET_QNAI_JWT_SECRET__"|"change-me-in-production"|"qna-local-jwt-secret-change-me")
        echo "ERROR: QNAI_JWT_SECRET holds a known placeholder"
        exit 1
        ;;
esac

echo "╔══════════════════════════════════════════════════════════╗"
echo "║   Quant-Nanggroe-AI — Container Starting               ║"
echo "╚══════════════════════════════════════════════════════════╝"

# ── Run Alembic Migrations ──────────────────────────────────
echo "📦 Running database migrations..."
# Run through the interpreter so relocated venvs (builder → runtime copy)
# still work: entry-point script shebangs keep the builder path.
# data/ is gitignored and therefore absent from the image; SQLite's default URL
# (sqlite:///data/agentic.db) cannot create the directory itself, and alembic
# failed in CI with "unable to open database file" before this line existed.
mkdir -p data
python -m alembic upgrade head

if [ $? -eq 0 ]; then
    echo "✅ Migrations completed successfully"
else
    echo "❌ Migration failed! Exiting."
    exit 1
fi

# ── Execute the container command ───────────────────────────
echo "🚀 Starting application: $*"
exec "$@"
