# STRATUM — Open-Source Economic Intelligence Platform

**Live Production Deployment (Vercel + Neon PostgreSQL):**
- **Web App:** https://stratum-web.vercel.app
- **Backend API:** https://stratum-api-delta.vercel.app (OpenAPI docs: https://stratum-api-delta.vercel.app/docs)
- **Database:** Neon Serverless PostgreSQL (`stratum-prod`, AWS `us-east-1`)

STRATUM (PS-BLK-03: Transaction Archaeology) is an evidence-backed economic intelligence platform that traces open-source grant funding, verifies on-chain transfers and provenance, maps occurrence-aware package dependency graphs, detects maintainer funding gaps, simulates maintainer-loss scenarios, and optimizes constrained funding budgets.

## Architecture

| Layer | Directory | Technology | Purpose |
| :--- | :--- | :--- | :--- |
| **Evidence Engine (Member 1)** | `evidence/` | Python, Pydantic, Web3, httpx | Optimism S8 grant ingestion, RPC transfer verification, 3-dimension confidence labels, SHA-256 snapshot bundles (`real-v2`, `demo-v1`) |
| **Risk Engine (Member 2)** | `risk/` | Python, NetworkX, Pydantic | Maintainer concentration (`B_p`, `R_p`), interval maintenance requirements (`M_p`), funding coverage (`K_p`), exclusion guardrails |
| **Dependency Mapper (Member 3)** | `risk/stratum_risk/` | Python, SQLAlchemy, Alembic | 558-node, 1,609-root-context-edge occurrence-aware dependency graph, criticality rankings, blast radius |
| **Simulation & Advisor (Member 4)** | `simulation/` | Python, NumPy, SciPy | Seeded Monte Carlo failure simulator (F5) and constrained greedy capital allocator with optimality/sensitivity checks (F6) |
| **Unified Backend API** | `api/` | FastAPI, SQLAlchemy 2.0, ReportLab | `/api/v1/*` REST API for F1–F6, SQLite/PostgreSQL persistence, HTML/PDF report generation & SHA-256 verification |
| **Production Web UI** | `web/` | Next.js 15, TypeScript, Tailwind CSS, Cytoscape.js, Recharts | 9-page interactive dashboard connected to the live FastAPI backend |

## Quick Start (Local Development)

### 1. Backend API (Port 8000)
```powershell
python -m venv .venv
.\.venv\Scripts\pip install -e ".[dev]"
.\.venv\Scripts\python -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

### 2. Frontend Web App (Port 3000)
```powershell
cd web
npm install
npm run build
npm run start
```
Open `http://localhost:3000`.

### 3. Full-Stack Docker Compose (PostgreSQL 16 + FastAPI + Next.js)
```bash
cp .env.example .env
docker compose up --build
```

## Running Tests

```powershell
# Full Python test suite (122 passed, 2 skipped when live Postgres is not configured)
.\.venv\Scripts\python -m pytest evidence/tests risk/tests simulation/tests api/tests app/tests -v

# Frontend typecheck & production build
cd web && npm run typecheck && npm run build
```

## Epistemic & Integrity Principles

1. **Observed facts vs. scenario assumptions**: Real observed grant/transfer/GitHub data is strictly separated from scenario models (F5 simulation, F6 `hypothetical_planning`, custom FX bands).
2. **Unknown funding is never zero**: Unverified payouts or unpriced OP/OPx tokens remain `null` (`UNKNOWN`) and are explicitly excluded from `observed_only` rankings and allocations.
3. **Sampled vs. global dependency counts**: Scoped dependency graph metrics (558 nodes) are never conflated with global deps.dev `v3alpha` dependent counts.
4. **Integrity vs. factual accuracy**: SHA-256 hashes on snapshots and reports prove byte integrity since publication; they never claim independent proof of factual accuracy.
5. **Ethereum Sepolia Testnet (`TESTNET_DEMO`) isolation**: MetaMask wallet integration (`Connect Wallet`, Money Tracker `Live Funding` & `Verify Transaction`, Funding Advisor `Sepolia Demo`) is restricted strictly to Ethereum Sepolia (Chain ID `11155111`). Every transfer is independently verified via `SEPOLIA_RPC_URL` JSON-RPC, persisted with raw evidence and SHA-256 fingerprints, labelled `TESTNET_DEMO`, and strictly excluded from historical Optimism funding, USD coverage, and observed funding rankings.
