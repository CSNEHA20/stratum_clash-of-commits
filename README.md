# STRATUM — Economic Intelligence for Critical Software Infrastructure

**Problem Statement:** PS-BLK-03 · Transaction Archaeology

This repository hosts the shared workspace for **STRATUM**.

## Repository Layout

- `evidence/` — **Member 1 (Evidence & Data Engine):** immutable raw snapshots (`snapshots.py`), source connectors (`grants.py`, `blockchain.py`, `deps_dev.py`, `github_data.py`), independent verification (`transaction_verification.py`, `wallet_verification.py`, `funding_verification.py`, `provenance.py`), flow-conserving attribution (`attribution.py`), trace lookup (`trace.py`), canonical exporter (`export.py`), and CLI (`cli.py`).
- `schemas/v1/` — Shared Draft 2020-12 JSON Schema contracts (`v1.0.0`) across Members 1–4.
- `seed/` — Verified Optimism Retro Funding Season 8 DevTooling seed registry (`registry.json`) and pinned source manifest (`source_manifest.json`).
- `data/snapshots/demo-v1/` & `data/processed/demo-v1/` — Frozen real-data snapshot (`127` raw captures) and deterministic consumer bundle (`bundle.json`, `member2_risk_inputs.json`, `member4_explorer_payload.json`, `reconciliation_audit.json`, `demo_trace.md`).
- `data/snapshots/real-v2/` & `data/processed/real-v2/` — Freshly fetched, conservative real-data export. Its grant-to-payment links require explicit payout references; unresolved funding stays null. See `docs/real_v2_validation.md`.
- `docs/` — Member 1 sources, methodology, validation, blockers, and handoff documentation (`docs/member1_*.md`).
- `risk/` — *(Reserved for Member 2: Economic Risk & Graph Engine)*
- `simulation/` — *(Reserved for Member 3: Maintainer Loss Simulator & Capital Allocation Engine)*
- `api/` & `web/` — *(Reserved for Member 4: FastAPI Backend, Reports & Next.js Interface)*

## Quick Start (Offline Replay & Test Suite — No Credentials Required)

```powershell
# 1. Create Python 3.12 virtual environment and install dependencies
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -e ".[dev]"

# 2. Validate frozen raw snapshot hashes and rebuild offline
.\.venv\Scripts\python.exe -m evidence.cli validate-snapshot --snapshot-id real-v2
.\.venv\Scripts\python.exe -m evidence.cli build --snapshot-id real-v2 --offline
.\.venv\Scripts\python.exe -m evidence.cli validate-release --snapshot-id real-v2

# 3. Query a real grant trace and raw evidence pointer
.\.venv\Scripts\python.exe -m evidence.cli trace --snapshot-id real-v2 --grant-id grant:optimism-retro-funding:s8-m11:openzeppelin-contracts-939241af

# 4. Run the merged Member 1 and Member 2 suites
.\.venv\Scripts\python.exe -m pytest evidence/tests risk/tests app/tests -v
```

To replay the historical `demo-v1` with its original attribution rules, set
`STRATUM_METHOD_VERSION=evidence-v1.0.0` for that command. The `real-v2` export
is the current consumer input; its `UNKNOWN` funding values must stay null.

## Local integrated preview

Run `.\.venv\Scripts\python.exe -m app.server --port 8000` and open
[http://127.0.0.1:8000/](http://127.0.0.1:8000/). Startup validates the frozen
`real-v2` evidence and runs Member 2's risk engine over its export. The preview
serves package, grant, transfer, graph, blast-radius, and evidence endpoints
under `/api/`. It refuses synthetic or mismatched data. See
`docs/integration_status.md` for the remaining teammate modules.
