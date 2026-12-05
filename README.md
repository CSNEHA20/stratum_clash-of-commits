# STRATUM — Open-Source Economic Intelligence Platform

**Evidence-backed grant archaeology, occurrence-aware dependency mapping, maintainer-loss simulation, and constrained capital allocation for open-source infrastructure.**

[![Live Demo](https://img.shields.io/badge/Live%20App-stratum--web.vercel.app-0ea5e9?style=flat-square&logo=vercel)](https://stratum-web.vercel.app)
[![Live API](https://img.shields.io/badge/FastAPI-stratum--api--delta.vercel.app-10b981?style=flat-square&logo=fastapi)](https://stratum-api-delta.vercel.app/docs)
[![Python](https://img.shields.io/badge/Python-3.12-3776ab?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![Next.js](https://img.shields.io/badge/Next.js-15.5-000000?style=flat-square&logo=nextdotjs)](https://nextjs.org/)
[![Database](https://img.shields.io/badge/PostgreSQL-Neon%20Serverless-00e599?style=flat-square&logo=postgresql&logoColor=black)](https://neon.tech/)
[![Network](https://img.shields.io/badge/Testnet-Ethereum%20Sepolia%20(11155111)-627eea?style=flat-square&logo=ethereum&logoColor=white)](https://sepolia.etherscan.io/)
[![Tests](https://img.shields.io/badge/Pytest-124%2B%20Tests-22c55e?style=flat-square&logo=pytest)](./.github/workflows/ci.yml)

---

## Overview

**STRATUM** (built for **PS-BLK-03: Transaction Archaeology**) is a full-stack economic intelligence platform that connects public open-source grant records, on-chain blockchain transfers, software package dependency trees, and maintainer activity into a single verifiable decision system.

It is designed for:
- **Ecosystem Grant Committees & Foundations** (e.g., Optimism Retro Funding, Ethereum ecosystem funds) allocating constrained budgets across critical developer tooling.
- **Security & Supply-Chain Analysts** assessing single-maintainer concentration, reverse-dependency blast radius, and migration exposure.
- **Open-Source Maintainers & Auditors** verifying grant-to-wallet-to-project provenance trails and generating tamper-evident HTML/PDF dossiers.

**Live Production Deployment:**
- **Frontend Web App:** https://stratum-web.vercel.app
- **Backend REST API:** https://stratum-api-delta.vercel.app (Interactive OpenAPI Docs: https://stratum-api-delta.vercel.app/docs)
- **Database:** Neon Serverless PostgreSQL (`stratum-prod`, AWS `us-east-1`)

---

## Problem Statement

Modern Web3 and cloud ecosystems rely on deep transitive trees of open-source packages (such as `viem`, `wagmi`, `@noble/hashes`, and `@solana/*`), yet public funding decisions suffer from four structural failures:

1. **Broken Funding Provenance:** Grant awards announced in spreadsheets or APIs are frequently conflated with actual on-chain payouts, even when payout transaction hashes, wallet ownership, or dated token-to-USD FX rates are missing.
2. **Opaque Transitive Blast Radius:** Flat package lists hide which deeply nested versioned dependencies carry the highest structural weight across multiple root installation contexts.
3. **Fabricated Zeroes & Silent Conflation:** Existing dashboards routinely coerce missing funding data to `$0` or mix sampled dependency counts with global registry metrics, distorting risk rankings.
4. **Unquantified Capital Allocation:** Funding committees lack reproducible scenario models comparing expected maintainer-loss exposure against concrete remediation alternatives (`fund_successor`, `fork_and_maintain`, `migrate_dependents`, `accept_risk`) and constrained budget optimization.

---

## Proposed Solution

STRATUM solves these gaps with an **epistemically strict, multi-engine architecture** that separates **observed public evidence** from **configurable scenario models**:

- **Three Independent Verification Labels:** Transaction confirmation (`tx_status`), wallet ownership (`ownership_confidence`), and grant-to-package attribution (`funding_confidence`) are tracked independently—a confirmed on-chain transfer never implies verified ownership or package attribution.
- **Unknown Is Never Zero:** Unverified payouts or unpriced `OP`/`OPx` tokens remain `null` (`UNKNOWN`). Packages lacking required observed inputs are explicitly excluded from `observed_only` risk rankings and capital allocations with itemized reasons.
- **Occurrence-Aware Dependency Mapping:** Preserves versioned package identities and per-root resolution contexts across 558 nodes and 1,609 root-context edges, keeping sampled ecosystem counts strictly separated from global `deps.dev` `v3alpha` dependent counts.
- **Live Testnet Workflow Without Data Pollution:** MetaMask + Ethereum Sepolia (Chain ID `11155111`) transfers are independently verified via backend JSON-RPC (`SEPOLIA_RPC_URL`), persisted with raw RPC evidence and SHA-256 fingerprints, labelled `TESTNET_DEMO`, and strictly isolated from historical Optimism funding and USD coverage.
- **Tamper-Evident Reports:** Generates downloadable HTML, PDF, and JSON reports with canonical SHA-256 fingerprints and an explicit *Integrity vs. Factual Accuracy* disclaimer.

---

## Key Features

- **F1 · Money Tracker (`/money-tracker`)**
  - Search and filter 45 real Optimism Retro Funding S8 grants and 8 RPC-verified on-chain transfers with Optimism Explorer links.
  - Inspect live grant-to-project funding traces (`/api/v1/traces/{grant_id}`).
  - **Live Funding (Sepolia)** tab: connect MetaMask, enforce Ethereum Sepolia (`11155111`), send demonstration test ETH with explicit wallet approval, view `pending` / `confirmed` / `rejected` / `failed` states, and verify automatically via backend JSON-RPC.
  - **Verify Transaction** tab: paste any Sepolia transaction hash for independent backend RPC verification (chain ID, receipt status, sender, recipient, exact wei/ETH, block number & timestamp, gas fees, confirmations, SHA-256 raw evidence hash).
- **F2 · Evidence Verification (`/evidence`)**
  - Browse 178 hashed evidence records (`real-v2`) plus persisted `sepolia_testnet_demo` raw RPC evidence.
  - Run live SHA-256 snapshot reproducibility verification (`/api/v1/evidence/verify-bundle`) and inspect raw artifacts on disk or in the database.
  - Surface recorded evidence conflicts openly without silent merging.
- **F3 · Dependency Intelligence (`/dependencies`)**
  - Interactive **Cytoscape.js** dependency graph over 558 nodes and 1,609 root-context edges (`snapshot-20261204T151000Z`) with zoom/pan/fit controls and search filtering.
  - Depth-weighted criticality rankings separating sampled direct/indirect dependents from global `deps.dev` `v3alpha` counts.
  - Click any node or table row to inspect occurrence-aware reverse-dependency blast radius and shortest paths.
- **F4 · Funding Risk & Gap Detector (`/funding-risk`)**
  - Computes GitHub contributor bus-factor proxy (`B_p`), concentration (`R_p = 1 / B_p`), annual maintenance requirement intervals (`M_p`), funding coverage (`K_p`), and explicit exclusion reasons.
  - Interactive assumption controls (`hours_low`, `hours_high`, `hourly_rate_usd_low/high`, optional `OP/USD` scenario FX band) with Recharts visualization.
- **F5 · Maintainer-Loss Failure Simulator (`/simulator`)**
  - Deterministic seeded NumPy Monte Carlo simulator comparing 4 remediation strategies (`fund_successor`, `migrate_dependents`, `fork_and_maintain`, `accept_risk`) across P10 / Median / P90 USD bands.
  - Computes pure-NumPy tie-aware Spearman rank-correlation sensitivity across stochastic drivers.
- **F6 · Capital Allocation Advisor (`/advisor`)**
  - Constrained greedy marginal risk-reduction allocator with budget conservation, minimum maintenance reserve, exact discrete-grid optimality gap on small instances, committee proposal comparison, and ±50% sensitivity fragility checks.
  - Strict separation between `observed_only` (excludes packages with unknown USD funding) and `hypothetical_planning` (explicitly labelled scenario baseline).
  - Per-transfer **Sepolia Demo** execution option requiring explicit MetaMask approval for each transfer.
- **Evidence-Backed Reports & SHA-256 Verifier (`/reports`)**
  - Generate, persist, and download standalone HTML, ReportLab PDF, and JSON intelligence dossiers (including a separated `TESTNET_DEMO` Sepolia section when present).
  - Independently verify report canonical SHA-256 fingerprints against tampering.
- **Data Sources & Methodology (`/methodology`)**
  - Inspect registered evidence snapshots (`real-v2`, `demo-v1`), dependency mapper snapshot metadata, epistemic boundaries, and mathematical formulas.

---

## System Architecture

```mermaid
flowchart LR
    subgraph Client["Next.js 15 Frontend (web/ · Vercel)"]
        UI["9 Interactive Pages\n(Overview, F1-F6, Reports, Methodology)"]
        CY["Cytoscape.js Graph\n& Recharts Visualizations"]
        MM["WalletContext (ethers.js)\nMetaMask · Sepolia 11155111"]
    end

    subgraph Backend["Unified FastAPI Backend (api/ · Vercel Python 3.12)"]
        API["REST API (/api/v1/*)\nCORS · Admin Refresh · Health/Ready"]
        SEP["Sepolia JSON-RPC Verifier\n(api/sepolia.py)"]
        REP["HTML / PDF Report Engine\n& SHA-256 Verifier (api/reports.py)"]
        STATE["StratumRuntimeState\n(api/state.py)"]
    end

    subgraph Engines["Domain Intelligence Engines"]
        E1["Member 1: evidence/\nGrants, Transfers, Provenance"]
        E2["Member 2: risk/\nConcentration, Cost, Coverage"]
        E3["Member 3: risk/stratum_risk/\n558-Node Occurrence Mapper"]
        E4["Member 4: simulation/\nMonte Carlo F5 & Allocator F6"]
    end

    subgraph Storage["Persistence & External Sources"]
        DB[("Neon PostgreSQL / SQLite\n(SQLAlchemy 2.0 + Alembic)")]
        SNAP[("Frozen Evidence Bundles\ndata/ & risk/data/bundles/")]
        RPC["Ethereum Sepolia JSON-RPC\n(SEPOLIA_RPC_URL)"]
    end

    UI --> API
    CY --> API
    MM -->|"Explicit User Approval\n(Sepolia ETH Only)"| RPC
    MM -->|"tx_hash"| API

    API --> STATE
    API --> SEP
    API --> REP
    SEP -->|"eth_chainId, getTx,\ngetReceipt, getBlock"| RPC
    SEP -->|"Persist TESTNET_DEMO\n+ Raw Evidence SHA-256"| DB
    REP --> DB

    STATE --> E1
    STATE --> E2
    STATE --> E3
    STATE --> E4
    STATE --> SNAP
    STATE --> DB
```

### Layer Breakdown
1. **Frontend (`web/`):** Next.js 15 App Router + TypeScript + Tailwind CSS UI featuring a global snapshot switcher (`real-v2` / `demo-v1`), MetaMask wallet header (`Connect Wallet`, Sepolia switcher, balance, disconnect), Cytoscape.js graph rendering, and Recharts analytics.
2. **Backend API (`api/`):** FastAPI service exposing all `/api/v1/*` endpoints (plus legacy `/api/*` aliases), thread-safe snapshot/engine state loading, independent Sepolia JSON-RPC verification, and ReportLab PDF / XSS-safe HTML report generation.
3. **Domain Engines (`evidence/`, `risk/`, `risk/stratum_risk/`, `simulation/`):** Modular Python packages preserving all four team members' contributions, unified via canonical package-ID adapters (`risk/mapper_adapter.py`) and GitHub activity adapters (`risk/activity_adapter.py`).
4. **Persistence (`api/db.py`, `risk/alembic/`):** SQLAlchemy 2.0 supporting Neon Serverless PostgreSQL (`STRATUM_DATABASE_URL`) in production and local SQLite (`data/stratum_app.db`) for zero-config development and CI.

---

## Methodology / How It Works

1. **Snapshot Ingestion & Provenance (`evidence/`):**
   - Public grant records (Optimism Retro Funding S8), on-chain RPC receipts, npm registry metadata, `deps.dev` responses, and GitHub contributor/release endpoints are captured into frozen snapshots (`data/snapshots/real-v2/`).
   - Every raw artifact is SHA-256 hashed and indexed into `data/processed/real-v2/bundle.json` with a bundle-level `reproducibility_sha256`.
2. **Occurrence-Aware Dependency Resolution (`risk/stratum_risk/` & `risk/mapper_adapter.py`):**
   - Resolves 25 seed packages into 558 versioned nodes, 795 installation occurrences, 1,609 root-context edges, and 1,220 evidence records (`risk/data/bundles/snapshot-20261204T151000Z.tar.gz`).
   - Canonical ID adapters map between `npm:<name>@<ver>`, `package:npm:<name>@<ver>`, and package-family IDs `package:npm:<name>` without duplicating funding or merging incompatible scopes.
3. **Economic Risk & Funding Gap Evaluation (`risk/engine.py` & `risk/activity_adapter.py`):**
   - **Bus Factor Proxy ($B_p$):** Minimum number of GitHub contributors accounting for $\ge 50\%$ of observed contributions (`release_capable_maintainers` remains `null`).
   - **Concentration ($R_p$):** $R_p = 1 / B_p$.
   - **Maintenance Requirement ($M_p$):** Interval $[\text{hours}_{\text{low}} \times \text{rate}_{\text{low}},\; \text{hours}_{\text{high}} \times \text{rate}_{\text{high}}]$ scaled by observed activity.
   - **Coverage ($K_p$):** $K_p = A_p / M_p$ computed **only** when confirmed USD funding $A_p$ exists; otherwise `UNKNOWN` and excluded from ranking.
4. **Seeded Monte Carlo Failure Simulation (`simulation/simulator.py`):**
   - Models maintainer departure probability over horizon $T$ as $P_{\text{fail}}(T) = 1 - e^{-\lambda T}$.
   - Samples triangular migration hours, hourly rates, and departure events with a deterministic NumPy `default_rng(seed)` across 4 remediation alternatives, outputting P10 / Median / P90 costs and tie-aware Spearman rank-correlation sensitivity.
5. **Constrained Capital Allocation (`simulation/allocator.py`):**
   - Models post-grant hazard decay as $\lambda_i(x) = \lambda_{0,i} \cdot \exp\big(-\kappa_i (A_i + x) / M_i\big)$ and allocates budget greedily by marginal expected-loss reduction per dollar while enforcing budget conservation and minimum reserves.
   - Computes exact discrete-grid optimality gaps on small instances ($\le 5$ eligible candidates) and runs $\pm 50\%$ parameter sensitivity checks.
6. **Independent Sepolia Verification (`api/sepolia.py`):**
   - Validates transaction hash format, verifies `eth_chainId == 11155111`, fetches `eth_getTransactionByHash`, `eth_getTransactionReceipt`, `eth_getBlockByNumber`, and `eth_blockNumber`, computes exact wei/ETH values and gas fees, hashes the raw JSON-RPC payload with SHA-256, and persists the record in `stratum_sepolia_testnet_transfers` with `label = "TESTNET_DEMO"`.

---

## Tech Stack

| Category | Technologies |
| :--- | :--- |
| **Frontend** | Next.js 15.5 (App Router), React 19, TypeScript 5.7, Tailwind CSS 3.4 |
| **Data Visualization** | Cytoscape.js 3.30 (interactive dependency graph), Recharts 2.15 (bar charts), Lucide React |
| **Web3 / Wallet** | `ethers` v6 (`BrowserProvider`, MetaMask EIP-1193), Ethereum Sepolia Testnet (`11155111`) |
| **Backend API** | Python 3.12, FastAPI 0.119, Uvicorn, Pydantic v2, `httpx`, `jsonschema` |
| **Analytics & Simulation** | NetworkX 3.x, NumPy 2.x, ReportLab 4.x (PDF generation), Jinja2 |
| **Database & Migrations** | Neon Serverless PostgreSQL, SQLAlchemy 2.0, `psycopg[binary]`, Alembic, SQLite (local/CI) |
| **Testing & QA** | Pytest, FastAPI `TestClient`, Playwright (headless Chrome E2E), TypeScript `tsc --noEmit` |
| **Deployment & DevOps** | Vercel (Next.js + Python Serverless), Docker & Docker Compose, GitHub Actions CI |

---

## Screenshots / Demo

> **Live Interactive Demo:** Visit **https://stratum-web.vercel.app** to explore all 9 screens live against the Neon PostgreSQL + FastAPI backend.

| Screen | Screenshot | Description |
| :--- | :--- | :--- |
| **Overview Dashboard (`/`)** | ![Overview Dashboard](docs/screenshots/overview.png) | Executive KPIs (`45` grants, `8` verified transfers, `558` dep nodes, `20/20` excluded), snapshot selector (`real-v2`), and MetaMask Connect Wallet header. |
| **F1 · Money Tracker & Sepolia (`/money-tracker`)** | ![Money Tracker](docs/screenshots/money-tracker.png) | Historical Optimism S8 grants/transfers, Grant-to-Project Trace panel, Live Sepolia Funding form, and independent JSON-RPC Verify Transaction view. |
| **F2 · Evidence Explorer (`/evidence`)** | ![Evidence Explorer](docs/screenshots/evidence.png) | 178 hashed evidence records, SHA-256 bundle verification banner, and `sepolia_testnet_demo` raw RPC receipt inspection. |
| **F3 · Dependency Mapper (`/dependencies`)** | ![Dependency Mapper](docs/screenshots/dependencies.png) | Interactive Cytoscape.js dependency graph, criticality rankings, and occurrence-aware reverse blast-radius inspector. |
| **F4 · Funding Risk (`/funding-risk`)** | ![Risk and Simulator](docs/screenshots/risk-simulator.png) | Configurable maintenance requirement intervals, maintainer concentration proxy, and explicit exclusion reasons. |
| **F6 · Funding Advisor (`/advisor`)** | ![Advisor and Reports](docs/screenshots/advisor-reports.png) | `observed_only` vs `hypothetical_planning` capital allocation, Sepolia Demo execution panel, and budget optimization comparison. |

<details>
<summary><strong>CLI &amp; Offline Test Verification Captures</strong></summary>

| Capture | Screenshot | Description |
| :--- | :--- | :--- |
| **Member 2 Risk CLI (`risk.cli`)** | ![STRATUM Risk CLI](docs/screenshots/stratum_risk_cli_demo.png) | Running `risk.cli run` and `risk.cli blast-radius` on `demo-v1` (`package:npm:@noble/hashes`). |
| **Member 1 Grant Trace (`evidence.cli`)** | ![STRATUM Evidence Trace](docs/screenshots/stratum_evidence_trace_demo.png) | Tracing `openzeppelin-contracts` (`25,000 OPx`, `ON_CHAIN_VERIFIED`, 7 SHA-256 evidence records). |
| **Offline Test Suite (`pytest`)** | ![STRATUM Pytest](docs/screenshots/stratum_pytest_verification.png) | `38 passed in 0.56s` across Member 2 (`risk/tests`). |

</details>

---

## Project Structure

```text
.
├── api/                                  # Unified FastAPI backend (Vercel + Docker + local)
│   ├── db.py                             # SQLAlchemy 2.0 models (snapshots, reports, runs, Sepolia transfers)
│   ├── index.py                          # Vercel ASGI entrypoint exporting `app`
│   ├── main.py                           # All /api/v1/* endpoints, CORS, health/ready, admin refresh
│   ├── reports.py                        # Canonical SHA-256 report builder, XSS-safe HTML & ReportLab PDF
│   ├── sepolia.py                        # Independent Ethereum Sepolia JSON-RPC verifier (TESTNET_DEMO)
│   ├── state.py                          # Thread-safe snapshot, risk, and 558-node mapper state loader
│   └── tests/                            # API E2E & live Sepolia RPC verification tests
├── evidence/                             # Member 1: Evidence ingestion, provenance, attribution & CLI
│   └── tests/                            # Contract, snapshot, grant, blockchain, attribution & release-gate tests
├── risk/                                 # Member 2 & Member 3: Economic risk & occurrence-aware dep mapper
│   ├── activity_adapter.py               # Extracts GitHub contributor/release metrics from real-v2 snapshots
│   ├── engine.py                         # Economic risk evaluation (B_p, R_p, M_p, K_p, exclusions)
│   ├── mapper_adapter.py                 # Canonical ID bridge between Joel's mapper and Sneha's risk engine
│   ├── stratum_risk/                     # Member 3: 558-node occurrence-aware dependency mapper + Alembic DB
│   ├── alembic/                          # Alembic PostgreSQL migrations for stratum_risk
│   ├── data/bundles/                     # Portable snapshot-20261204T151000Z.tar.gz (558 nodes, 1,609 edges)
│   └── tests/                            # Risk engine unit tests + relocated mapper/audit/remediation tests
├── simulation/                           # Member 4: Seeded Monte Carlo simulator (F5) & capital allocator (F6)
│   ├── simulator.py                      # Deterministic NumPy Monte Carlo + tie-aware Spearman sensitivity
│   ├── allocator.py                      # Constrained greedy allocator, grid optimality gap & ±50% sensitivity
│   └── tests/                            # Simulation determinism & allocation conservation tests
├── web/                                  # Production Next.js 15 TypeScript frontend
│   ├── Dockerfile                        # Multi-stage standalone Next.js container
│   └── src/
│       ├── app/                          # 9 App Router pages (/, /money-tracker, /evidence, /dependencies,
│       │                                 # /funding-risk, /simulator, /advisor, /reports, /methodology)
│       ├── components/                   # AppShell, SnapshotContext, WalletContext (ethers.js), UI primitives
│       └── lib/api.ts                    # Typed fetch client & formatters
├── data/                                 # Frozen real-v2 & demo-v1 snapshots and processed bundles
├── schemas/v1/                           # Shared JSON schemas for cross-module contracts
├── seed/                                 # Curated package registry & source manifest
├── app/                                  # Legacy lightweight server preserved for compatibility tests
├── .github/workflows/ci.yml              # GitHub Actions CI (full pytest + Next.js typecheck & build)
├── Dockerfile.api                        # Python 3.12 FastAPI container image
├── docker-compose.yml                    # Local full-stack PostgreSQL 16 + FastAPI + Next.js stack
├── vercel.json / requirements.txt        # Vercel Python serverless configuration
├── pyproject.toml                        # Python package metadata, dependencies, CLI scripts & pytest config
├── .env.example                          # Environment variable template
├── PRODUCT_STATE.md                      # Architecture & integration discovery report
└── PRODUCT_COMPLETION_REPORT.md          # Final verification results, counts & known limitations
```

---

## Getting Started (Installation & Setup)

### Prerequisites
- **Python 3.11+** (tested with Python 3.12)
- **Node.js 20+** and **npm 10+** (tested with Node 24)
- *(Optional)* **Docker & Docker Compose** for containerized PostgreSQL 16 + API + Web
- *(Optional)* **MetaMask** browser extension configured for **Ethereum Sepolia** (Chain ID `11155111`)

### Environment Variables

Copy `.env.example` to `.env` (never commit `.env` or `.env.local`):

```bash
cp .env.example .env
```

```env
# Database (leave unset to use local SQLite at data/stratum_app.db)
STRATUM_DATABASE_URL=postgresql+psycopg://stratum:stratum_dev_password@localhost:5432/stratum
POSTGRES_USER=stratum
POSTGRES_PASSWORD=stratum_dev_password
POSTGRES_DB=stratum

# Backend API
STRATUM_CORS_ORIGINS=http://localhost:3000,http://127.0.0.1:3000
STRATUM_ADMIN_TOKEN=

# Frontend
NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000

# Optional live ingestion & Sepolia verification RPCs
GITHUB_TOKEN=
OPTIMISM_RPC_URL=https://mainnet.optimism.io
SEPOLIA_RPC_URL=https://ethereum-sepolia-rpc.publicnode.com
```

### Option A: Local Development (Python + Next.js)

**1. Install and start the FastAPI backend (Port `8000`):**
```powershell
python -m venv .venv
.\.venv\Scripts\pip install -e ".[dev]"
.\.venv\Scripts\python -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

**2. Install, build, and start the Next.js frontend (Port `3000`):**
```powershell
cd web
npm install
npm run build
npm run start -- -p 3000
```

Open **http://localhost:3000** (API docs at **http://127.0.0.1:8000/docs**).

### Option B: Full-Stack Docker Compose (PostgreSQL 16 + FastAPI + Next.js)

```bash
cp .env.example .env
docker compose up --build
```

---

## Usage / Examples

### Key REST API Endpoints

<details>
<summary><strong>Expand Full REST API Reference (/api/v1/*)</strong></summary>

| Method & Path | Feature | Description |
| :--- | :--- | :--- |
| `GET /api/v1/health` / `GET /api/v1/ready` | Ops | Liveness & readiness probes (DB connectivity, loaded snapshots, mapper status) |
| `GET /api/v1/summary?snapshot_id=real-v2` | Overview | Executive counts, bundle SHA-256, limitations, and mapper metadata |
| `GET /api/v1/snapshots` | Methodology | Registered snapshots in DB + Member 3 dependency mapper metadata |
| `GET /api/v1/grants`, `/transfers`, `/projects` | F1 | Filter Optimism S8 grants, RPC-verified transfers, and software projects |
| `GET /api/v1/traces/{grant_id}` | F1 | Trace a grant to its recipient, wallets, payout hashes, and evidence |
| `POST /api/v1/sepolia/verify` | F1 / Sepolia | Independently verify a Sepolia tx hash via JSON-RPC & persist as `TESTNET_DEMO` |
| `GET /api/v1/sepolia/transfers` | F1 / Sepolia | List persisted `TESTNET_DEMO` Sepolia transfers |
| `GET /api/v1/evidence`, `/evidence/{id}` | F2 | Browse evidence records (`grant_api`, `rpc_tx`, `sepolia_testnet_demo`, etc.) & inspect raw artifacts |
| `POST /api/v1/evidence/verify-bundle` | F2 | Verify snapshot `reproducibility_sha256` and raw file integrity |
| `GET /api/v1/dependencies/graph` | F3 | Cytoscape.js graph elements from the 558-node occurrence-aware snapshot |
| `GET /api/v1/dependencies/criticality` | F3 | Depth-weighted criticality rankings + separate `deps.dev` `v3alpha` global counts |
| `GET /api/v1/dependencies/blast-radius?package_id=...` | F3 | Occurrence-aware reverse dependency traversal & shortest paths |
| `GET /api/v1/risk`, `POST /api/v1/risk/evaluate` | F4 | Evaluate package risk intervals with custom maintenance hours/rates & optional OP/USD FX |
| `POST /api/v1/simulate` | F5 | Run seeded Monte Carlo maintainer-loss simulation across 4 remediation alternatives |
| `POST /api/v1/allocate` | F6 | Run constrained capital allocation (`observed_only` or `hypothetical_planning`) |
| `POST /api/v1/reports` | Reports | Generate & persist an evidence-backed report with canonical SHA-256 |
| `GET /api/v1/reports/{id}?format=html\|pdf\|json` | Reports | Download report as HTML, ReportLab PDF, or canonical JSON |
| `POST /api/v1/reports/verify` | Reports | Recompute canonical SHA-256 and detect post-publication tampering |
| `POST /api/v1/admin/refresh` | Admin | Protected snapshot reload (requires `X-Admin-Token` matching `STRATUM_ADMIN_TOKEN`) |

</details>

### Example API Calls

```bash
# Check live production readiness
curl https://stratum-api-delta.vercel.app/api/v1/ready

# Independently verify an Ethereum Sepolia transaction via live JSON-RPC
curl -X POST https://stratum-api-delta.vercel.app/api/v1/sepolia/verify \
  -H "Content-Type: application/json" \
  -d '{
    "tx_hash": "0x00245136a21b68267ffecb93cccf3138367b1c77b9eea8e92709b4ca88623d1d",
    "project_id": "package:npm:viem",
    "project_name": "viem"
  }'

# Run a deterministic Monte Carlo failure simulation (seed=42, horizon=2 years)
curl -X POST https://stratum-api-delta.vercel.app/api/v1/simulate \
  -H "Content-Type: application/json" \
  -d '{"package_id": "package:npm:viem", "horizon_years": 2.0, "seed": 42}'
```

### Installed CLI Entrypoints

Defined in `pyproject.toml`:
```bash
stratum-evidence --help   # Member 1 evidence ingestion, provenance & export CLI
stratum-risk --help       # Member 2 economic risk evaluation CLI
```

---

## Testing & Verification

### 1. Full Python Test Suite
```powershell
.\.venv\Scripts\python.exe -m pytest evidence/tests risk/tests simulation/tests api/tests app/tests -v
```
- **Observed Result:** `122 passed, 2 skipped, 0 failed` across `evidence`, `risk`, `risk/tests/mapper`, `simulation`, `api`, and `app` (the 2 skipped tests require a live `STRATUM_TEST_DATABASE_URL` PostgreSQL instance).
- **Focused Sepolia Live-RPC Test:**
  ```powershell
  .\.venv\Scripts\python.exe -m pytest api/tests/test_sepolia_verification.py -v
  ```
  Independently verifies `0x00245136a21b68267ffecb93cccf3138367b1c77b9eea8e92709b4ca88623d1d` (`CONFIRMED`, `0.01 SepoliaETH`, Block `#12271646`, `TESTNET_DEMO`) and asserts strict isolation from Optimism funding & `observed_only` rankings.

### 2. Frontend Typecheck & Production Build
```powershell
cd web
npm run typecheck   # tsc --noEmit (0 errors)
npm run build       # Next.js 15.5 production build (0 errors across all 9 routes)
```

### 3. Continuous Integration
GitHub Actions workflow [`.github/workflows/ci.yml`](./.github/workflows/ci.yml) runs both the Python pytest suite and Next.js `typecheck` + `build` on pushes and pull requests to `dev`.

---

## Roadmap / Future Scope & Limitations

### Current Limitations (By Design & Observed)
1. **Real-v2 Observed Funding Coverage (`0 / 20` eligible in `observed_only`):** In the frozen `real-v2` snapshot, all 45 Optimism Retro Funding S8 grants are documented as awarded in `OP`/`OPx` without confirmed grant-period payout transaction hashes or dated FX feeds. Rather than fabricating `$0` or unverified exchange rates, STRATUM keeps `known_attributed_amount = null` (`UNKNOWN`) and excludes these packages from `observed_only` rankings.
2. **GitHub Contributor Proxy vs. Release-Capable Maintainers:** `bus_factor_proxy` reflects public commit authors, not npm publish-key holders (`release_capable_maintainers` remains `null`).
3. **Multi-Package Monorepos:** Recipients spanning multiple packages (e.g., `wevm/viem`, `wevm/wagmi`) retain project-level attribution unless explicit per-package split shares are documented.
4. **Testnet Isolation:** Sepolia ETH transfers (`TESTNET_DEMO`) have zero monetary value and never establish real project funding or recipient wallet ownership.
5. **Integrity vs. Accuracy:** SHA-256 hashes on bundles and reports prove byte integrity since publication; they never independently prove factual accuracy.

### Planned Future Scope
- Ingest confirmed on-chain payout transaction hashes and dated historical `OP`/`OPx`→`USD` FX feeds to unlock `observed_only` funding rankings for `real-v2`.
- Add EIP-191 signed wallet-ownership attestations to upgrade `DOCUMENTED` ownership labels to cryptographically verified ownership.
- Support additional ecosystems beyond npm (PyPI, Cargo, Go modules) in the occurrence-aware dependency mapper.
- Automated scheduled snapshot refreshes with diff alerts via the protected `/api/v1/admin/refresh` endpoint.

---

## Contributing & License

### Contributing
1. Fork the repository and create a feature branch from `dev` (`git checkout -b feat/your-feature`).
2. Follow STRATUM's epistemic guardrails: never fabricate production data, never coerce unknown funding to `$0`, and keep synthetic fixtures strictly inside isolated tests.
3. Ensure all Python tests (`pytest`) and frontend checks (`cd web && npm run typecheck && npm run build`) pass before opening a pull request targeting `dev` (do not push directly to `main`).

### License
No explicit `LICENSE` file is currently committed in this repository. All rights reserved by the **Clash of Commits / STRATUM** team until an open-source license file is added.
