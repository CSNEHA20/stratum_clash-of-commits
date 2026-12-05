# STRATUM

**Economic Intelligence for Critical Open-Source Software Infrastructure**

[![Problem Statement](https://img.shields.io/badge/Problem%20Statement-PS--BLK--03%20Transaction%20Archaeology-1e293b)](#3-problem-statement)
[![Python](https://img.shields.io/badge/Python-3.11%2B%20(tested%203.14)-3776AB?logo=python&logoColor=white)](#8-tech-stack)
[![Pydantic](https://img.shields.io/badge/Pydantic-v2-E92063?logo=pydantic&logoColor=white)](#8-tech-stack)
[![NetworkX](https://img.shields.io/badge/Graph-NetworkX%203.7-0f766e)](#8-tech-stack)
[![JSON Schema](https://img.shields.io/badge/Contracts-JSON%20Schema%202020--12-0369a1)](#10-project-structure)
[![Tests](https://img.shields.io/badge/Risk%20Tests-38%20passed-16a34a)](#13-testing--verification)

---

## 2. Overview

**STRATUM** is an evidence-backed economic intelligence platform built for **open-source grant committees, foundations, and ecosystem stewards**. It connects public software dependency graphs (`npm` / `deps.dev`), GitHub maintenance activity, and on-chain + off-chain grant funding records (`Optimism Retro Funding`, `Blockscout`, `Optimism Mainnet RPC`) into auditable, uncertainty-aware risk and funding-gap diagnostics.

This repository currently implements:
- **Member 1 — Evidence & Data Engine (`evidence/`):** Immutable raw snapshotting, multi-source connectors, independent three-dimensional verification, single-counted grant attribution, and trace lookup.
- **Member 2 — Economic Risk & Graph Engine (`risk/`):** Version-resolved dependency graph, depth-weighted criticality, blast-radius analysis, maintainer concentration proxy, scenario maintenance cost estimation, funding gap detection, and deterministic exports/CLI.

---

## 3. Problem Statement

Open-source software underpins modern Web3 and digital infrastructure, yet grant and ecosystem funding decisions suffer from four structural blind spots:

1. **Opaque funding flows:** On-chain transfers between two addresses are frequently mistaken for verified project funding, or counted multiple times across treasury hops.
2. **Conflated confidence:** Verified transactions, inferred wallet ownership, and undocumented funding links are often collapsed into a single misleading certainty label.
3. **Unknown treated as zero:** Packages without public grant records are routinely displayed as `$0 funded`, confusing missing records with confirmed underfunding.
4. **Disconnected dependency risk:** Grant committees lack a version-accurate view of which critical transitive dependencies (e.g., `@noble/hashes` used by `ethers`, `viem`, and `@noble/curves`) carry high downstream blast radius and concentrated maintainer dependency.

---

## 4. Proposed Solution

STRATUM separates **factual provenance** from **economic modeling** and enforces conservative uncertainty propagation from raw API bytes to final risk outputs:

- **Three independent evidence dimensions:** Every financial edge tracks `transaction_label`, `ownership_label`, and `funding_label` separately, deriving `overall_label` via the weakest-link rule (`UNKNOWN < INFERRED < DOCUMENTED < VERIFIED`). Non-financial dependency edges (`depends_on`) explicitly mark financial dimensions as `NOT_APPLICABLE`.
- **Unknown is never zero:** Missing funding stays `null` (`UNKNOWN`), partial records preserve their known lower bound separately with `value_high = null`, and `CONFIRMED_ZERO` is allowed only within an explicitly documented scope.
- **Version-first graph traversal:** Dependency paths are traversed on versioned nodes (`package:npm:<name>@<version>`) before grouping by package family, preventing false cross-version transitive paths.
- **Interval-first metrics:** Maintenance requirements, attributed funding, coverage ratios, funding gaps, and optional priority scores are exported as `[value_low, value_high]` bounds with explicit `status`, `method_version`, `inputs_hash`, and `limitations`.
- **Integrity separated from accuracy:** Canonical SHA-256 fingerprints (`reproducibility_sha256`, `export_sha256`) prove an export has not changed since generation; factual accuracy rests on the linked raw evidence trail.

---

## 5. Key Features

### Evidence & Data Engine (`evidence/`)
- **Immutable Raw Snapshotting:** Captures raw JSON/YAML responses with `source_url`, `fetched_at`, and `raw_sha256` into `data/snapshots/<snapshot_id>/`, with offline integrity validation (`validate-snapshot`) and deterministic offline rebuild (`--offline`).
- **Multi-Source Connectors:** Read-only ingestion for Optimism Retro Funding S8 grant records, Blockscout v2 token transfers, Optimism Mainnet JSON-RPC receipts/blocks (`chain_id = 10`), `deps.dev` v3alpha, and GitHub REST v3.
- **Anti-Double-Counting Attribution Ledger:** Grant-level attribution with flow-conservation checks, `OP` vs Superfluid `OPx` asset isolation, and explicit conflict flagging (e.g., `Solhint` payout address mismatch in `demo-v1`).
- **One-Lookup Traceability:** Resolves any `grant_id`, `evidence_id`, or `attribution_id` directly back to raw files and JSON pointers (`evidence.cli trace` / `evidence.cli evidence`).

### Economic Risk & Graph Engine (`risk/`)
- **Versioned Dependency Graph & Export:** Builds a `networkx.DiGraph` (`consumer -> dependency`) from `deps.dev` v3, `npm` registry, or Member 1's `member2_risk_inputs.json`, handling cycles, self-edges, and unresolved nodes safely.
- **Depth-Weighted Criticality & Blast Radius:** Computes $D(p)$ and normalized $C(p)$, unique direct/indirect dependents, shortest depths, and one supporting path per dependent.
- **Maintainer Concentration Proxy:** Computes trailing 365-day 50% bus-factor proxy $B$ and $R = 1/B$ with bot exclusion and event deduplication, keeping `release_capable_maintainers` as `null` unless independently verified.
- **Scenario Maintenance Cost & Monorepo Guard:** Computes annual USD bounds from editable `RiskModelAssumptions`, blocking full-repo cost duplication across shared monorepos unless a `MonorepoAllocationShare` is documented.
- **Funding Gap Detector & CLI (`stratum-risk`):** Evaluates completeness gates, per-asset currency/FX policies, uncapped coverage intervals, USD gaps, and exports deterministic JSON bundles (`risk_records.json`, `dependency_graph.json`, `blast_radius.json`, `member3_simulation_inputs.json`).

---

## 6. System Architecture

```mermaid
flowchart LR
    subgraph Sources["External Public Data Sources"]
        G[Optimism Retro Funding S8]
        B[Blockscout & Optimism RPC]
        D[deps.dev v3 & npm Registry]
        H[GitHub REST v3]
    end

    subgraph M1["Member 1: Evidence & Data Engine (evidence/)"]
        S[SnapshotStore + SHA-256]
        V[Tx, Wallet & Funding Verification]
        A[Attribution Ledger & Trace Index]
        E1[member2_risk_inputs.json & bundle.json]
    end

    subgraph M2["Member 2: Risk & Graph Engine (risk/)"]
        GR[Versioned DiGraph & Blast Radius]
        CR[Criticality C & Concentration R]
        FG[Cost Model M & Funding Gap K]
        EX[Deterministic JSON Exports & CLI]
    end

    subgraph Downstream["Planned Downstream Consumers"]
        M3["Member 3: Simulation & Allocation (simulation/)"]
        M4["Member 4: FastAPI & Next.js UI (api/, web/)"]
    end

    G --> S
    B --> S
    D --> S
    H --> S
    S --> V --> A --> E1
    E1 --> GR --> CR --> EX
    D --> GR
    H --> CR
    E1 --> FG --> EX
    EX --> M3
    EX --> M4
    E1 --> M4
```

### Architecture Layers
1. **Contract Layer (`schemas/v1/`, `evidence/models.py`, `risk/schemas.py`):** Shared Draft 2020-12 JSON Schemas (`Entity`, `Edge`, `Metric`, `Allocation`, `FundingInput`, `PackageObservation`, `EvidenceBundle`) and Member 2 risk contracts.
2. **Acquisition & Evidence Layer (`evidence/`):** Fetches, hashes, verifies, and reconciles grant, wallet, on-chain transfer, and package metadata into `data/processed/demo-v1/`.
3. **Graph & Risk Intelligence Layer (`risk/`):** Transforms package observations and funding inputs into reproducible criticality, concentration, cost, coverage, and blast-radius exports.

---

## 7. Methodology / How It Works

1. **Snapshot & Verification (`evidence/`):**
   - Pinned seed packages (`seed/registry.json`, `20` npm packages) and S8 DevTooling grants (`45` grants, `8` verified Optimism transfers) are fetched and fingerprinted with SHA-256.
   - Each `Edge` enforces `ON_CHAIN_VERIFIED` $\implies$ valid `tx_hash` and sets `overall_label = min(transaction, ownership, funding)`.
2. **Versioned Graph & Criticality (`risk/graph/`):**
   - Reverse BFS runs on `package:<eco>:<name>@<version>` nodes (`consumer -> dependency`), deduplicating by `package_id` afterward using minimum shortest depth:
     $$D(p) = \sum_{d \neq p} 0.5^{\text{depth}(d, p) - 1}, \qquad C(p) = \frac{\ln(1 + D(p))}{\ln(1 + D_{\max})}$$
3. **Maintainer Concentration (`risk/maintenance/concentration.py`):**
   - Over a 365-day window, deduplicated human merged-PR and release events yield $B$ = minimum actors accounting for $\ge 50\%$ of counted events, and $R = 1/B$ (`null` if zero events).
4. **Maintenance Cost & Funding Gap (`risk/maintenance/cost.py`, `risk/funding/coverage.py`):**
   - Scenario maintenance bounds $M_{\text{low}} = h_{\text{low}} \cdot r_{\text{low}}$, $M_{\text{high}} = h_{\text{high}} \cdot r_{\text{high}}$ (USD).
   - For records passing the completeness gate and currency/FX checks:
     $$K_{\text{low}} = \frac{A_{\text{low}}}{M_{\text{high}}}, \quad K_{\text{high}} = \frac{A_{\text{high}}}{M_{\text{low}}}, \quad \text{Gap}_{\text{low}} = \max(0, M_{\text{low}} - A_{\text{high}}), \quad \text{Gap}_{\text{high}} = \max(0, M_{\text{high}} - A_{\text{low}})$$
5. **Composition & Deterministic Export (`risk/engine.py`, `risk/export.py`):**
   - Secondary priority $P = C \cdot R \cdot \max(0, 1 - K)$ is computed only when all components pass completeness gates; incomplete records are explicitly listed under `excluded_packages`.

---

## 8. Tech Stack

| Category | Technology / Library | Purpose in Codebase |
|---|---|---|
| **Language** | Python `>=3.11` (verified on `3.14.7`) | Core implementation for `evidence/` and `risk/` |
| **Data Validation** | `pydantic >=2.7,<3.0`, `jsonschema >=4.21,<5.0` | Typed models, strict interval/null rules, Draft 2020-12 schema checks |
| **HTTP & Retries** | `httpx >=0.27,<1.0`, `tenacity >=8.2,<10.0` | Read-only API clients (`deps.dev`, `npm`, GitHub, Blockscout) |
| **Blockchain** | `web3 >=6.15,<8.0` | Optimism Mainnet JSON-RPC transaction & receipt verification |
| **Graph & Math** | `networkx >=3.2,<4.0`, `numpy >=1.26,<3.0` | Directed dependency graph, reverse BFS, criticality & interval math |
| **Testing & Packaging** | `pytest >=8.0,<9.0`, `hatchling`, `uv` | Offline unit/integration suites and virtual environment management |
| **Storage / Exports** | Canonical JSON + SHA-256 manifests | Reproducible `demo-v1` snapshots, bundles, and Member 3/4 payloads |

---

## 9. Screenshots / Demo

> Real outputs captured directly from running `risk.cli`, `evidence.cli`, and `pytest` against the frozen `demo-v1` dataset.

### Member 2 Risk & Blast Radius CLI (`demo-v1` Real Snapshot)
![STRATUM Member 2 Risk CLI Demo](docs/screenshots/stratum_risk_cli_demo.png)
*Running `risk.cli run` across all 20 seeded packages (`export_sha256: 3988a182...`) and querying `risk.cli blast-radius` for `package:npm:@noble/hashes` (`5` direct dependents: `@noble/curves`, `@scure/bip32`, `@scure/bip39`, `ethers`, `viem`).*

### Member 1 Verified Grant Trace (`OpenZeppelin Contracts`)
![STRATUM Member 1 Grant Trace Demo](docs/screenshots/stratum_evidence_trace_demo.png)
*Running `evidence.cli trace` on `grant:optimism-retro-funding:s8-m11:openzeppelin-contracts-939241af`, showing `ON_CHAIN_VERIFIED` transfer (`25,000 OPx`, block `148142825`), `DOCUMENTED` ownership, `DOCUMENTED` overall label, and 7 SHA-256 evidence records.*

### Offline Automated Test Verification (`risk/tests`)
![STRATUM Offline Pytest Verification](docs/screenshots/stratum_pytest_verification.png)
*All `38` offline unit, hand-computed validation, and `demo-v1` provenance tests in `risk/tests/` passing in `0.56s`.*

---

## 10. Project Structure

```text
Clash-Of-Commits-Team/
├── pyproject.toml                       # Package metadata, dependencies, CLI entry points
├── .env.example                         # Environment variable template (no secrets committed)
├── README.md                            # Project documentation
├── STRATUM_PS03_Project_Plan.md         # Overall 4-member product & methodology specification
├── STRATUM_Member_1_Modular_Execution_Plan.md
├── sneha-member-2)plan.md               # Member 2 modular build plan (Modules 00–10)
├── schemas/
│   ├── README.md                        # Contract v1.0.0 ownership & resolution notes
│   └── v1/*.schema.json                 # 11 Draft 2020-12 JSON Schemas
├── seed/
│   ├── registry.json                    # 20 pinned npm seed packages + 8+1 wallets + flagship traces
│   └── source_manifest.json             # Pinned source URLs and time windows
├── data/
│   ├── snapshots/demo-v1/               # Frozen raw API captures + SHA-256 manifest.json
│   └── processed/demo-v1/               # bundle.json, member2_risk_inputs.json, demo_trace.md, audit
├── evidence/                            # Member 1: Evidence & Data Engine
│   ├── cli.py, config.py, models.py, ids.py, pipeline.py, snapshots.py
│   ├── attribution.py, export.py, trace.py, wallet_verification.py, ...
│   ├── connectors/                      # blockchain.py, deps_dev.py, github_data.py, grants.py
│   └── tests/                           # Member 1 tests + synthetic fixtures
├── risk/                                # Member 2: Economic Risk & Graph Engine
│   ├── __init__.py, schemas.py, engine.py, export.py, cli.py
│   ├── clients/                         # npm_depsdev.py, github.py
│   ├── graph/                           # builder.py, criticality.py
│   ├── maintenance/                     # concentration.py, cost.py
│   ├── funding/                         # coverage.py
│   └── tests/                           # 38 offline tests + synthetic diamond/cycle/funding fixtures
└── docs/
    ├── member1_*.md                     # Member 1 sources, methodology, validation, blockers, handoff
    ├── member2_methodology_and_validation.md
    ├── member2_handoff.md
    ├── module01_interfaces_and_testing.md
    └── screenshots/                     # Captured CLI and test verification screenshots
```

> **Note:** `simulation/` (Member 3) and `api/` + `web/` (Member 4) are defined in the project roadmap and are not yet implemented in this branch.

---

## 11. Getting Started (Installation & Setup)

### Prerequisites
- Python `3.11+` (tested on Python `3.14.7`)
- `uv` (recommended) or `pip`

### Environment Variables (`.env`)
Copy `.env.example` to `.env` for live ingestion (offline replay and tests require **no credentials**):

```env
GITHUB_TOKEN=
RPC_URL=https://mainnet.optimism.io
OPTIMISM_RPC_URL=https://mainnet.optimism.io
BLOCKSCOUT_BASE_URL=https://explorer.optimism.io/api/v2
STRATUM_SNAPSHOT_DIR=data/snapshots
STRATUM_PROCESSED_DIR=data/processed
STRATUM_AS_OF_DATE=2026-12-01
STRATUM_METHOD_VERSION=evidence-v1.0.0
```

### Local Installation (Windows PowerShell)

```powershell
git clone https://github.com/joeldeva/Clash-Of-Commits-Team.git
cd Clash-Of-Commits-Team
git checkout dev

python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

---

## 12. Usage / Examples

### Member 2 CLI (`risk.cli` / `stratum-risk`)

```powershell
# Run full risk pipeline on Member 1's frozen demo-v1 export
.\.venv\Scripts\python.exe -m risk.cli run `
  --risk-inputs data/processed/demo-v1/member2_risk_inputs.json `
  --output-dir cache/demo-v1-risk-out

# Optional: supply explicit OP -> USD FX interval bounds for funding gap calculation
.\.venv\Scripts\python.exe -m risk.cli run `
  --risk-inputs data/processed/demo-v1/member2_risk_inputs.json `
  --output-dir cache/demo-v1-risk-fx `
  --fx OP=1.0,1.5

# Query blast radius for a specific canonical package
.\.venv\Scripts\python.exe -m risk.cli blast-radius `
  --risk-inputs data/processed/demo-v1/member2_risk_inputs.json `
  --package package:npm:@noble/hashes
```

### Member 1 CLI (`evidence.cli` / `stratum-evidence`)

```powershell
# Rebuild demo-v1 completely offline and trace a flagship grant
.\.venv\Scripts\python.exe -m evidence.cli build --snapshot-id demo-v1 --offline
.\.venv\Scripts\python.exe -m evidence.cli trace --snapshot-id demo-v1 --grant-id grant:optimism-retro-funding:s8-m11:openzeppelin-contracts-939241af
```

### Python API Example

```python
from pathlib import Path
from risk.engine import evaluate_from_member1_risk_inputs

snapshot, dep_graph, risk_bundle, blast_reports = evaluate_from_member1_risk_inputs(
    Path("data/processed/demo-v1/member2_risk_inputs.json")
)
noble = blast_reports["package:npm:@noble/hashes"]
print(noble.total_unique_dependents, noble.direct_dependents)
```

---

## 13. Testing & Verification

```powershell
# Run all 38 Member 2 offline unit, hand-calculated, and demo-v1 provenance tests
.\.venv\Scripts\python.exe -m pytest risk/tests -v

# Run Member 1 unit, contract, attribution, and smoke tests
.\.venv\Scripts\python.exe -m pytest evidence/tests -v
```

> **Windows CRLF Note:** `evidence/tests/test_module10_real_smoke.py` verifies raw file SHA-256 digests byte-for-byte. If Git checks out `data/snapshots/demo-v1/raw/*.json` with `core.autocrlf=true`, LF-to-CRLF conversion will trigger a SHA mismatch on that smoke test (`34 passed, 1 failed` observed under `core.autocrlf=true`). Cloning/checking out with LF preserved avoids this.

---

## 14. Roadmap / Future Scope & Limitations

### Current Limitations
- **Snapshot-bounded graph:** Criticality and blast radius reflect only the `20` pinned seed packages and their observed dependencies in `demo-v1` (`117` nodes, `108` edges), not the global npm registry.
- **Public GitHub permission gap:** Unauthenticated GitHub limits (`60` req/hr) left `6` repos unresolved in `demo-v1`, and public REST endpoints do not verify merge/release permissions (`release_capable_maintainers = null`).
- **Scenario cost & FX assumptions:** Maintenance requirement USD bounds are editable scenario assumptions, not empirical timesheets; `OP`/`OPx` grants require a team-locked FX interval before USD gap comparison.

### Roadmap
- **Member 3 (`simulation/`):** Monte Carlo maintainer-loss simulator, migration alternatives model, and risk-constrained greedy capital allocator.
- **Member 4 (`api/`, `web/`):** FastAPI REST endpoints and Next.js + Cytoscape.js interactive trace, risk, and allocation UI.
- **Snapshot `demo-v2`:** Re-ingest with `GITHUB_TOKEN` configured and team-approved FX rates.

---

## 15. Contributing & License

### Contributing
1. Branch off `dev` using a descriptive feature branch (e.g., `sneha-member2`, `member-1`, `joel-member3`).
2. Never push directly to `main` or `master`.
3. Add offline deterministic tests (`pytest`) for all new logic and keep `.env` / API tokens out of commits.
4. Open a Pull Request into `dev` with test results and updated handoff notes in `docs/`.

### License
No `LICENSE` file is currently included in this repository. Contact the repository maintainers (`joeldeva/Clash-Of-Commits-Team`) before external redistribution.
