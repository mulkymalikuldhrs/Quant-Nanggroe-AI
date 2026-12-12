# Archived: legacy "Agentic AI System" deployment configs — 2026-12-07

These files describe a different product, **Agentic AI System** (Flask,
`web_interface/`, `start_system.py`, `requirements.txt`, Firebase functions),
and reference paths that do not exist in this repository. They were reached by
no active build, CI job, container, or document consumer.

They were moved out of `deploy/` because keeping them there made a dead
deployment look supported. Nothing was deleted.

| Archived path | Original path | Why retired |
|---|---|---|
| `platform/firebase.json` | `deploy/platform/firebase.json` | Hosts `web_interface/static`; no `firebase/functions` or rules files exist |
| `platform/railway.json` | `deploy/platform/railway.json` | Starts missing `start_system.py`; installs missing `requirements.txt` |
| `platform/render.yaml` | `deploy/platform/render.yaml` | Points at `github.com/eemdeexyz/Agentic-AI-System`, not this repo |
| `platform/template.yaml` | `deploy/platform/template.yaml` | AWS SAM template for the Agentic app (`lambda_handler.app`) |
| `platform/vercel.json` | `deploy/platform/vercel.json` | Builds `web_interface/app.py` and templates; both absent |
| `platform/e2b.toml` | `deploy/platform/e2b.toml` | Quant-Nanggroe sandbox config with unverified ports, mounts, and keys |
| `platform/netlify.toml` | `deploy/platform/netlify.toml` | Was invalid TOML (`[functions]` plus `[[functions]]`) and targeted the removed Flask tree |
| `nginx/nginx.conf` | `deploy/nginx/nginx.conf` | Serves `/app/web_interface/static/`; no such tree exists |

Active deployment material stays at `deploy/docker/`, `deploy/kubernetes/`,
`deploy/cdk/`, `deploy/monitoring/`, and `deploy/deploy.sh`; `ci.yml` still
validates `deploy/docker/docker-compose.yml`.

If a platform config is wanted again, write it against `quant_nanggroe/` and
`dashboard/`, include the exact build command and health path, and test it in a
non-capital environment. Capital remains **NO-GO**.
