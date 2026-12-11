# Q1_DEPENDENCY_MAP.md — Runtime Dependency and Supply-Chain Inventory

Generated: 2026-11-25 (read-only Q1 audit)

## Python environment

| Fact | Measured value |
|------|----------------|
| Interpreter | `.venv/Scripts/python.exe` — Python 3.11.15 |
| Project metadata | `pyproject.toml` — `quant-nanggroe-ai` 8.2.0, `requires-python >=3.11`, MIT |
| Declared runtime dependencies | 35 |
| Optional dependency groups | 10 (`ml` 2, `alpaca` 1, `polygon` 1, `data` 3, `memory` 1, `quant` 6, `rl` 2, `agentic` 2, `all` 1, `dev` 6) |
| Installed distributions | 149 (`python -m pip list --format=freeze \| wc -l`) |
| `requirements*.txt` | **none found** at depth ≤2 |
| Import-name gate | `python scripts/check_imports.py` → exit 0, clean |
| Phantom gate | `python scripts/phantom_gate.py` → exit 0; 101 baseline phantom names, 0 new, 300 orphans, 1306 files |

## Dependency families (`pyproject.toml`)

- Agent/LLM: `langgraph`, `langchain`, `langchain-openai`, `langchain-anthropic`, `langchain-google-genai`, `langchain-core`.
- Data/compute: `pydantic`, `pandas`, `numpy`, `scipy`.
- Market/data sources: `yfinance`, `ccxt`; optional `alpaca`, `polygon`, `data`.
- Storage/API: `sqlalchemy`, `alembic`, `redis`, `fastapi`, `uvicorn`.
- HTTP/async: `httpx`, `aiohttp`.

## Non-Python runtimes

| Surface | Fact |
|---------|------|
| Node | v26.4.0; npm 11.17.0 |
| Dashboard | `dashboard/package.json`: 21 dependencies, 0 devDependencies |
| Lockfiles | **two competing dashboard lockfiles**: `dashboard/package-lock.json` and `dashboard/pnpm-lock.yaml` |
| Electron | `electron-app/package-lock.json` present |
| Rust | `rustc`, `cargo`, `rustup` all **ABSENT** (verified via `command -v`) |
| Code graph | `graphify-out/graph.json` absent; graph-dependent tooling cannot run |

## Supply-chain findings

1. Two lockfiles for one Node package allow different resolution trees; pin one and delete the other only after an owner decision.
2. Phantom baseline is non-zero (101 names) but frozen: the gate rejects new names, not existing debt.
3. A 149-distribution surface is not equivalent to a reviewed SBOM; no CycloneDX/SPDX artifact was found in this pass.
4. Rust is absent; all Q6/Q7 port tasks remain blocked on O9.

## Gate evidence
- Gate: Q1
- Generated: 2026-11-25
- Commands: `python scripts/check_imports.py`; `python scripts/phantom_gate.py`; `python -m pip list --format=freeze | wc -l`; `command -v rustc cargo rustup`
- Result: PASS
