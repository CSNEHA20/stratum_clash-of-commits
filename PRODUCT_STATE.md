# STRATUM — Product State & Technical Architecture Audit

**Audit Date:** 2026-12-04  
**Repository:** `https://github.com/joeldeva/Clash-Of-Commits-Team.git`  
**Deployed URL Checked:** `https://stratum-real-v2-20261204.pottedharp32.chatgpt.site`  
**Baseline Spec:** `STRATUM_PS03_Project_Plan.md`

---

## A. Current Repository Branches, Commit Hashes, and Merge Status

| Branch / Ref | Commit Hash | Merge Status | Contents & Notes |
|---|---|---|---|
| `origin/member-1` (local `member-1`) | `7875014` | Merged into `origin/dev` (`99450df`) | Member 1 Modules 0–10: `evidence/`, `schemas/v1/`, `seed/`, `data/snapshots/demo-v1/`, `data/processed/demo-v1/`, `docs/member1_*.md`. |
| `origin/sneha-member2` | `b36e712` | Merged into `origin/dev` (`b60e7bb`) | Member 2 (`risk/`): Graph & Economic Risk Engine (Modules 01–10), `risk/tests/`, `docs/member2_*.md`. |
| `origin/dev` (`origin/HEAD`) | `b60e7bb` | Remote integration baseline | Contains Member 1 (`demo-v1`) + Sneha's Member 2 (`risk/`). Does **not** contain `real-v2`, `app/`, Joel's `stratum_risk`, Member 3 `simulation/`, or Member 4 `api/`/`web/`. |
| Local `dev` (and local `member1`) | `6804c67` | **5 commits ahead of `origin/dev` (UNPUSHED)** | Adds `evidence/release_validation.py`, `real-v2` snapshot/bundle (`data/snapshots/real-v2/`, `data/processed/real-v2/`), `app/server.py`, `app/index.html`, `app/tests/test_integration.py`, `docs/integration_status.md`, `docs/real_v2_validation.md`. |
| `origin/joel-member3` | `b536946` | **UNMERGED** (branched from `7875014`) | Contains **no `simulation/`** module. Instead implements a second `risk/` package (`risk/stratum_risk/`): 25-seed npm dependency mapper, criticality/blast radius, FastAPI router (`risk/stratum_risk/api.py`), PostgreSQL/Alembic (`risk/alembic/`), and `risk/data/bundles/snapshot-20261204T151000Z.tar.gz`. |
| Member 3 (`simulation/`) | — | **MISSING** | No branch or directory exists for Maintainer Loss Simulator or Capital Allocation Optimizer. |
| Member 4 (`api/`, `web/`) | — | **MISSING** | No branch or directory exists for Next.js frontend, FastAPI product backend, or PDF report generator. Replaced locally only by `app/server.py` + `app/index.html` prototype. |

**Working-tree anomalies on local `dev`:** `data/.gitkeep` has an unstaged modification (`M`); `STRATUM_Member_1_Real_Data_Audit_and_Execution_Plan.md` is untracked (`??`).

---

## B. Complete Architecture and Actual Technology Stack

### Currently Implemented (on local `dev` + unmerged `origin/joel-member3`)
- **Language & Core Validation:** Python 3.12 (`requires-python >=3.11`), Pydantic v2 (`2.14.4`), `jsonschema` (`4.26.0`), `httpx` (`0.29.0`), `tenacity` (`9.2.1`), `web3` (`7.16.0`), `pytest` (`8.4.2`).
- **Evidence Engine (`evidence/`):** File-based immutable raw HTTP/RPC snapshot store (`data/snapshots/<id>/`), JSON/RPC verifiers, weakest-link provenance, grant-level ledger, canonical SHA-256 exporter (`data/processed/<id>/bundle.json`), CLI (`stratum-evidence`).
- **Economic Risk Engine (`risk/` on `dev`):** Pure-Python + Pydantic graph builder, depth-weighted criticality ($D_p, C_p$), bus factor proxy ($R_p$), maintenance cost model ($M_p$), funding coverage ($K_p$), deterministic exposure helper, CLI (`stratum-risk`).
- **Dependency Mapper (`risk/stratum_risk/` on `origin/joel-member3`):** `networkx`, `SQLAlchemy 2.0`, `Alembic`, `psycopg[binary]` (PostgreSQL 16 via `docker-compose.postgres.yml`), `FastAPI` router (`api.py` — note `fastapi` is not in `risk/requirements.txt`), npm lockfile fallback (`npm` CLI), file-locked blob/envelope cache.
- **Local Preview & Deployed Demo (`app/` and `pottedharp32.chatgpt.site`):** Python stdlib `ThreadingHTTPServer` (`app/server.py`) + single-file vanilla HTML/CSS/JS (`app/index.html`) locally; static HTML + static `./api/*.json` bundle on the deployed site.

### Missing from Stack (Planned in `STRATUM_PS03_Project_Plan.md` §10)
- **Simulation & Optimization (`simulation/`):** NumPy Monte Carlo simulator, migration alternatives model, greedy/exact capital allocator, rank-correlation sensitivity analysis.
- **Product Backend (`api/`):** Unified FastAPI app, OpenAPI spec, report PDF/HTML generator + fingerprint verifier, optional auth/persistence.
- **Product Frontend (`web/`):** Next.js (App Router), TypeScript, Tailwind CSS, shadcn/ui, Cytoscape.js / Sigma.js interactive graph, Recharts panels, TanStack Query.
- **CI/CD:** Zero `.github/workflows/` files exist in the repository.

---

## C. Feature Matrix

| Feature | Frontend | Backend | Data Source | Tests | Status | Primary Blocker |
|---|---|---|---|---|---|---|
| **F1: Money Tracker** | `app/index.html` (`Grant awards`, `Transfers` tabs; read-only list/detail) | `app/server.py` (`/api/grants`, `/api/transfers`), `evidence/` | `real-v2` (45 grants, 8 transfers) & `demo-v1` (24 ledger rows) | `evidence/tests/` (39), `app/tests/` (1) | **Partial** | `real-v2` has 0 confirmed grant-period payouts (`evidence-v2.0.0` requires `payout_tx_hashes`); no interactive treasury-hop/trace UI view; `app/index.html` doesn't render `trace_examples`. |
| **F2: Evidence Verification** | `app/index.html` (source links + hash/provenance notice on Package/Grant/Transfer detail) | `app/server.py` (`/api/evidence?id=`), `evidence/trace.py`, `evidence/release_validation.py` | `data/snapshots/real-v2/` (139 captures, 178 evidence records) | `test_module0_contracts.py`, `test_module4_blockchain.py`, `test_module6_entities.py`, `test_module7_provenance.py`, `test_real_data_release_gate.py` | **Partial** | Backend verification works; UI lacks `/api/evidence` lookup modal/panel, 3-dimension label filter (`ON_CHAIN_VERIFIED`, `DOCUMENTED`, `INFERRED`, `UNKNOWN`), and `edges` trace view. |
| **F3: Dependency Mapper** | None in `app/index.html` (deployed `graph.json` & `blasts.json` are unused by UI) | `app/server.py` (`/api/graph`, `/api/blast-radius`), `risk/graph/`, AND unmerged `origin/joel-member3` (`risk/stratum_risk/`) | `dev`: 20 seed pkgs / 108 edges; `joel-member3`: 25 roots / 558 nodes / 1,609 edges / 795 occurrences | `risk/tests/` (38 on `dev`), `joel-member3` (39 reported, unmerged) | **Partial** | Joel's expanded 558-node mapper is unmerged on `joel-member3`, collides on `risk/`, uses `npm:name@ver` IDs; frontend has **zero** graph/blast-radius visualization or reverse traversal UI. |
| **F4: Funding Gap Detector** | `app/index.html` (`Packages` tab shows `Criticality`, `Funding coverage`, `Funding gap USD`, `Exclusion`) | `app/server.py` (`/api/packages`, `/api/package`), `risk/engine.py`, `risk/funding/coverage.py`, `risk/maintenance/` | `real-v2/member2_risk_inputs.json` (20 packages) | `risk/tests/test_module05..09` | **Partial** | All **20/20** packages in `real-v2` are `excluded_from_ranking=True` (0 confirmed payouts in `real-v2`, no `OP->USD` FX table, no GitHub activity bounds passed from Member 1, `release_capable_maintainers=null`). |
| **F5: Failure Simulator** | **Missing** | **Missing** (`risk/engine.py` only has deterministic `compute_scenario_exposure` stub) | None | None | **Missing** | Member 3 (`simulation/`) was never built or pushed on `joel-member3` or any other branch. |
| **F6: Funding Advisor** | **Missing** | **Missing** | None | None | **Missing** | Member 3 (`simulation/`) greedy allocator, budget constraints, committee comparison, and sensitivity analysis do not exist. |
| **Report Gen & Hash Verification** | **Missing** (footer disclaimer only) | `evidence/export.py` (`reproducibility_sha256`, `demo_trace.md`) | `bundle.json` SHA-256 | `test_module9_export.py`, `test_module10_real_smoke.py` | **Partial** | Backend generates bundle SHA-256 and markdown trace; no downloadable PDF/HTML report endpoint, no UI report download or hash-verification tool. |

---

## D. Complete Frontend Route and Backend Endpoint Inventory

### Frontend Routes
- **Local (`app/server.py` + `app/index.html`):** Only `/` (`GET /` serves `app/index.html`). Client-side tabs only (`packages`, `grants`, `transfers`) — no router, no `/trace`, `/graph`, `/simulator`, `/advisor`, `/methodology`, `/reports`.
- **Deployed (`stratum-real-v2-20261204.pottedharp32.chatgpt.site`):** Static host returning the same `index.html` (`10,030` bytes) for all HTML paths, plus 7 static JSON files under `/api/*.json`.

### Backend Endpoints (`app/server.py` — `dev` `6804c67`)
| Method & Path | Handler / Source | Status |
|---|---|---|
| `GET /` | Serves `app/index.html` | Working locally |
| `GET /api/summary` | `state["summary"]` (from `real-v2` + `risk.engine`) | Working locally (`summary.json` deployed) |
| `GET /api/packages` | `state["packages"]` (`RiskExportBundle.records`) | Working locally (`packages.json` deployed) |
| `GET /api/package?id=<pkg_id>` | Exact lookup in `state["packages"]` | Working locally; **not deployed** (404/HTML fallback) |
| `GET /api/grants` | `state["grants"]` (45 grants from `bundle.json`) | Working locally (`grants.json` deployed) |
| `GET /api/transfers` | `state["transfers"]` (8 transfers from `bundle.json`) | Working locally (`transfers.json` deployed) |
| `GET /api/graph` | `export_graph_json(graph)` (108 edges) | Working locally (`graph.json` deployed, **unused by UI**) |
| `GET /api/blast-radius?id=<pkg_id>` | `state["blasts"]` | Working locally (`blasts.json` deployed, **unused by UI**) |
| `GET /api/evidence?id=<ev_id>` | `state["evidence"]` | Working locally (`evidence.json` deployed, **unused by UI**) |

*(Note: `origin/joel-member3` also contains an unmounted FastAPI `APIRouter` in `risk/stratum_risk/api.py` with 18 functions including `get_criticality_rankings`, `get_blast_radius`, `get_cytoscape_graph`, `search_packages`, `get_reverse_dependencies`, `inspect_paths`, `run_dependency_pipeline`, `refresh_snapshot`, etc. — none of these are mounted or reachable on `dev` or the deployed site.)*

---

## E. Real Dataset Inventory

| Dataset / Snapshot | Location / Branch | Counts | Provenance & Sources | Known Limitations |
|---|---|---|---|---|
| `demo-v1` | `data/snapshots/demo-v1/`, `data/processed/demo-v1/` (`dev` & `origin/dev`) | `127` raw captures (`10` HTTP errors), `45` grants, `8` verified transfers, `20` packages, `24` ledger entries, `159` evidence records | Optimism Retro Funding S8 (`24c3bad6`), OSS Directory (`4842aa3a`), Optimism Blockscout + RPC (`chain_id=10`), `deps.dev`, GitHub REST | `6` GitHub 403s (no token), `3` deps.dev 404s; uses `evidence-v1.0.0` heuristic amount-matching (`hardhat=125k OP`, `ethers=100k OP`, `oz=25k OP`). |
| `real-v2` | `data/snapshots/real-v2/`, `data/processed/real-v2/` (local `dev` only, unpushed) | `139` raw captures (`3` deps.dev 404s), `45` grants, `8` transfers, `20` packages, `45` ledger entries, `178` evidence records | Same pinned sources re-fetched 2026-12-04; GitHub 403s resolved | `evidence-v2.0.0` requires explicit `payout_tx_hashes` on grant rows; since S8 JSON omits them, **all 20 `funding_inputs` have `known_attributed_amount=null`** (`10 UNKNOWN`, `10 INSUFFICIENT_DATA`). |
| `snapshot-20261204T151000Z` | `risk/data/bundles/snapshot-20261204T151000Z.tar.gz` (`origin/joel-member3`, unmerged) | `25` root npm seeds, `558` package-version nodes, `795` occurrences, `1,609` edges (`1,226` unique), `1,220` evidence entries, `555/558` GitHub mappings | `deps.dev` v3alpha + npm registry + `npm install --package-lock-only` fallback | Zero Member 1 grant/transfer/funding data; `8/25` global dependent counts unavailable. |

**Synthetic isolation check:** Production datasets `demo-v1` and `real-v2` contain **zero** `SYNTHETIC` records or `synthetic.example` URLs (verified by `test_module10_real_smoke.py` and `test_real_data_release_gate.py`).

---

## F. Integration and Schema Mismatches

1. **Duplicate `risk/` Namespace Collision:** Sneha's `risk/` (`dev`) and Joel's `risk/stratum_risk/` (`origin/joel-member3`) occupy the same directory (`risk/`) and collide on `README.md`, `.env.example`, `.gitignore`, and Python imports.
2. **Three Incompatible Package ID Formats:**
   - Member 1 (`evidence/`): `package:npm:<name>@<version>` (versioned).
   - Sneha (`risk/`): `package:npm:<name>` (family-level; collapses versions in `GraphSnapshot`).
   - Joel (`origin/joel-member3:risk/stratum_risk/`): `<ecosystem>:<name>@<version>` (omits `package:` prefix, e.g., `npm:ethers@6.17.0`).
3. **Member 1 `v2` vs. Member 2 Completeness Gate Deadlock:** `evidence-v2.0.0` (`real-v2`) sets all 20 `known_attributed_amount` to `null` because S8 JSON lacks `payout_tx_hashes`, and `risk/engine.py` excludes every package with `null` funding or missing `fx_rates_to_usd`, leaving **0/20** rankable packages.
4. **Unconnected GitHub Activity (`risk/engine.py` vs. `evidence/`):** `app/server.py` calls `evaluate_from_member1_risk_inputs(DATASET / "member2_risk_inputs.json")` without passing `activities_by_package` or `fx_rates_to_usd`, even though `package_observations` already carries `contributor_count`, `commit_count`, and `release_count`.
5. **Can Joel's Dataset Integrate with Sneha's Risk Engine?** **Yes — cleanly via an adapter, without discarding either member's work:**
   - Move/rename Joel's package (`risk/stratum_risk/` -> `risk/mapper/` or `dep_mapper/`) or unify inside `risk/` with a thin `joel_snapshot_to_graph_snapshot()` adapter.
   - Normalize Joel's `npm:<name>@<version>` to `package:npm:<name>@<version>` (via `evidence.ids.make_package_id`) and map Joel's `PackageNode` + `DependencyEdge` + `EvidenceRef` into Sneha's `GraphSnapshot` (`PackageSpec`, `DependencyEdgeSpec`, `EvidenceRef`).
   - Feed the resulting 558-node / 1,609-edge `GraphSnapshot` into Sneha's `risk.engine.compose_risk_bundle(...)` alongside Member 1's `funding_inputs` + `package_observations` + locked `OP->USD` FX table.

---

## G. Broken or Incomplete Functionality

- **Deployed site (`pottedharp32.chatgpt.site`) vs. GitHub:** Deployed site is a static-JSON build (`./api/*.json`) of `real-v2` that does not match `origin/dev` (`b60e7bb`). Local `dev` (`6804c67`) is unpushed and uses `/api/*` dynamic routes instead of `./api/*.json`.
- **Unused Backend Endpoints:** `/api/graph`, `/api/blast-radius`, `/api/evidence`, and `/api/package` exist in `app/server.py` and as static JSON on the deployed site, but `app/index.html` **never calls them**.
- **All 20 Packages Excluded from Funding-Gap Ranking:** In both `app/index.html` and the deployed site, every package shows `ranking excluded` because `real-v2` has no confirmed payouts and no FX rate.
- **No Interactive Graph, Simulator, Allocator, or Report Download:** Features F3 UI, F5, F6, and verifiable report export are absent from both `app/` and the deployed site.

---

## H. Production Blockers Ranked P0 / P1 / P2

### P0 — Critical (Blocks Functional Product)
1. **Member 3 (`simulation/`) Missing:** Maintainer Loss Simulator (Monte Carlo, 4 alternatives, rank-correlation sensitivity) and Capital Allocation Optimizer (greedy + optimality gap + committee comparison) do not exist.
2. **Member 4 (`api/` + `web/`) Missing:** No FastAPI product API, no Next.js multi-page UI (Overview, Trace Explorer, Dependency Graph, Funding Gaps, Simulator, Capital Advisor, Methodology/Limitations, Verifiable Report PDF/JSON download).
3. **Unmerged & Colliding `origin/joel-member3` Branch:** Joel's 558-node dependency mapper & PostgreSQL layer are unmerged and collide on `risk/`.
4. **0/20 Rankable Packages on `real-v2`:** Need curated/verified payout-link evidence (e.g., Safe execution logs / governance disbursement CSVs linking `0x3f750de6...` payouts to S8 awards) + explicit `OP -> USD` FX interval table so F4/F5/F6 have non-excluded real candidates while preserving `UNKNOWN` as `null` for unattributed packages.
5. **Local `dev` Unpushed (`5` commits ahead of `origin/dev`)** and `data/.gitkeep` dirty.

### P1 — High (Blocks Commercial Quality & Reliability)
6. **No Unified FastAPI Backend + PostgreSQL Persistence:** `app/server.py` uses stdlib `ThreadingHTTPServer` reading raw JSON on boot; `joel-member3`'s Alembic/PostgreSQL schema covers only dependency graphs, not grants/transfers/ledger/simulations/allocations.
7. **Incomplete `risk/engine.py` Wiring:** `app/server.py` omits `activities_by_package` (from Member 1's `package_observations`) and `fx_rates_to_usd` when calling `evaluate_from_member1_risk_inputs`.
8. **Missing `fastapi` / `uvicorn` / `numpy` / `scipy` in Root `pyproject.toml`:** Dependencies are fragmented across root `pyproject.toml` and `risk/requirements.txt`.
9. **No CI/CD Pipeline:** No GitHub Actions workflow runs tests, schema checks, or reproducibility checks on PRs.

### P2 — Medium (Polish, Security & Ops)
10. **No Rate Limiting, CORS Policy, or Request Timeout Middleware** on `app/server.py` or `joel-member3`'s `api.py`.
11. **Accessibility & Responsive Graph Controls:** `app/index.html` lacks keyboard graph navigation, ARIA tabs (`role="tab"`), and pagination for >500 nodes.
12. **Deployment Reproducibility:** No `Dockerfile`, `docker-compose.yml` (full-stack), or Vercel/Render config exists for the deployed static site.

---

## I. Exact Files Requiring Changes

- **Repo & Branch Hygiene:** Push `dev` to `origin/dev`; resolve `data/.gitkeep`; relocate or integrate `origin/joel-member3:risk/stratum_risk/` into `risk/mapper/` (with `risk/alembic/` kept intact).
- **Root Packaging & CI:** `pyproject.toml`, `.env.example`, `.github/workflows/ci.yml` (new).
- **Evidence & Seed (`evidence/`, `seed/`):** `seed/fx_rates.json` (new, dated `OP->USD` interval with source), `seed/payout_links.json` (new, reviewed Safe/on-chain payout references for verified S8 traces so `real-v2` can confirm documented payouts without guessing).
- **Risk Integration (`risk/`):** `risk/clients/npm_depsdev.py` & `risk/engine.py` (add adapter from Joel's `stratum_risk` 558-node snapshot + wire `package_observations` activity counts and `fx_rates_to_usd` into `evaluate_from_member1_risk_inputs`).
- **New Simulation Package (`simulation/`):** `simulation/__init__.py`, `simulation/models.py`, `simulation/simulator.py` (Monte Carlo + 4 migration alternatives), `simulation/allocator.py` (greedy optimizer + optimality gap + sensitivity), `simulation/tests/`.
- **New Product API (`api/`):** `api/main.py` (FastAPI mounting Member 1 trace/evidence, Member 2 risk/graph/blast-radius, Member 3 simulate/allocate, and verifiable HTML/PDF report + hash check), replacing `app/server.py` prototype.
- **New Product Frontend (`web/`):** Next.js App Router (`web/app/`) implementing Overview, Money Trace Explorer, Interactive Dependency Graph (Cytoscape.js), Funding Gaps, Maintainer Loss Simulator, Capital Advisor, Reports & Hash Verifier, Methodology & Limitations.

---

## J. Consolidated Implementation Plan to Finish the Product

1. **Phase 1 — Branch Consolidation & Schema Alignment (Day 1):**
   - Push local `dev` (`6804c67`) to `origin/dev` (keeping `main`/`master` untouched).
   - Integrate `origin/joel-member3` by placing `stratum_risk` under `risk/mapper/` (no collision with Sneha's `risk/`), adding a canonical ID normalizer (`npm:<name>@<ver>` -> `package:npm:<name>@<ver>`) and `GraphSnapshot` adapter, and verifying all `39` + `38` + `39` tests pass together.
2. **Phase 2 — Unblock Real Funding Coverage Inputs (Day 1–2):**
   - Add a team-signed dated `OP -> USD` FX source (`seed/fx_rates.json`) and reviewed Safe payout-link manifest (`seed/payout_links.json`) for verified Optimism S8 payouts (`Hardhat`, `Ethers.js`, `OpenZeppelin`), keeping unlinked/dependency packages strictly `UNKNOWN` (`null`).
   - Wire `package_observations` GitHub activity counts and FX rates into `risk.engine.evaluate_from_member1_risk_inputs`.
3. **Phase 3 — Build Member 3 `simulation/` Engine (Day 2–3):**
   - Implement `MaintainerLossSimulator` (seeded NumPy Monte Carlo, 4 alternatives, Spearman rank-correlation sensitivity) and `CapitalAllocator` (greedy marginal loss reduction, budget/floor constraints, optimality gap on small instances, committee proposal comparison) consuming `member3_simulation_inputs.json` and `schemas/v1/allocation.schema.json`.
4. **Phase 4 — Build Unified FastAPI Backend & Persistence (`api/`) (Day 3–4):**
   - Consolidate `app/server.py` + `joel-member3` `api.py` + `simulation/` + `evidence.trace` into FastAPI with OpenAPI docs, PostgreSQL/SQLite persistence via SQLAlchemy + Alembic, and SHA-256 verifiable report export (HTML/PDF + JSON).
5. **Phase 5 — Build Next.js Frontend (`web/`) & CI/Deploy (Day 4–6):**
   - Build interactive Cytoscape.js dependency & trace graph, Recharts risk/coverage component panels, live Simulator & Capital Advisor controls, and Report Hash Verifier.
   - Add GitHub Actions CI (`pytest`, schema validation, offline bundle SHA-256 check, frontend build) + Docker Compose & deployment config matching GitHub `dev`.

---

## K. Actual Test and Deployment Verification Results

| Check | Command / Target | Observed Result |
|---|---|---|
| **Local `dev` Pytest Suite** | `.\.venv\Scripts\python.exe -m pytest evidence/tests risk/tests app/tests -q` | **78 passed, 0 failed** (`39` in `evidence/tests`, `38` in `risk/tests`, `1` in `app/tests`) |
| **Joel `origin/joel-member3` Suite** | *(Unmerged branch; not executed on `dev`)* | `risk/REMEDIATION_REPORT.md` reports `39 / 39` passed including PostgreSQL 16 + Alembic checks |
| **Deployed Site HTML** | `GET https://stratum-real-v2-20261204.pottedharp32.chatgpt.site/` | `HTTP 200`, `text/html`, `10,030` bytes (differs from local `app/index.html` `8,903` bytes; fetches `./api/*.json`) |
| **Deployed Static JSONs** | `GET /api/{summary,packages,grants,transfers,graph,blasts,evidence}.json` | All `7` return `HTTP 200` `application/json` with `real-v2` data (`45` grants, `8` transfers, `20` packages, `178` evidence records) |
| **Deployed Dynamic APIs** | `GET /api/health`, `/openapi.json`, `/api/overview`, `/api/packages` | All return `HTTP 200` `text/html` (SPA fallback to `index.html`; **no FastAPI or live backend is deployed**) |
