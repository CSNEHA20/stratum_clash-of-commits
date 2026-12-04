# STRATUM — Economic Intelligence for Critical Software Infrastructure

**Problem Statement:** PS-BLK-03 · Transaction Archaeology

This repository hosts the shared workspace for **STRATUM**.

## Repository Layout

- `evidence/` — **Member 1 (Evidence & Data Engine):** raw snapshots, source connectors, entity resolution, independent transaction/ownership/funding verification, grant-level attribution ledger, and consumer exports.
- `schemas/` — Shared versioned JSON Schema contracts (`v1`) across Members 1–4.
- `seed/` — Documented public grant, wallet, repository, and npm package seed registry and source manifest.
- `docs/` — Member 1 sources, methodology, blockers, validation, and handoff documentation.
- `risk/` — *(Reserved for Member 2: Economic Risk & Graph Engine)*
- `simulation/` — *(Reserved for Member 3: Maintainer Loss Simulator & Capital Allocation Engine)*
- `api/` & `web/` — *(Reserved for Member 4: FastAPI Backend, Reports & Next.js Interface)*

## Quick Start (Member 1 — Module 0 & Module 1)

```powershell
# Create virtual environment and install dependencies
uv venv --python 3.12 .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"

# Export JSON Schemas and validate synthetic fixtures
.\.venv\Scripts\python.exe -m evidence.cli export-schemas --output-dir schemas/v1
.\.venv\Scripts\python.exe -m evidence.cli validate-fixtures

# Run Member 1 unit and contract tests
.\.venv\Scripts\python.exe -m pytest evidence/tests -q
```
