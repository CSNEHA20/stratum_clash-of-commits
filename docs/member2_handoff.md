# STRATUM Member 2 — Team Integration & Delivery Handoff (Module 10)

**Owner:** Sneha (Member 2 — Graph & Economic Risk Engine)  
**Working Branch:** `sneha-member2` (merged into `dev`)  
**Team Repository (`origin`):** `https://github.com/joeldeva/Clash-Of-Commits-Team.git`  
**Personal Repository (`personal`):** `https://github.com/CSNEHA20/clash-of-commits.git`

## 1. Handoff Contracts by Teammate

### For Member 1 (`evidence/`)
- **Consumed input:** `data/processed/demo-v1/member2_risk_inputs.json` (`PackageObservation`, `FundingInput`, `Entity`, `Edge`).
- **Adapter behavior:** `Member1FundingInput.from_core_funding_input()` preserves `UNKNOWN` as `null`, `PARTIAL` lower bounds separately, and non-USD currencies (`OP`, `OPx`) without silent FX conversion.
- **Unresolved / Pending items from `demo-v1`:**
  1. **FX conversion table:** `hardhat` (`125,000 OP`) and `ethers` (`100,000 OP` partial) require a team-locked `OP -> USD` interval before computing USD funding coverage/gaps.
  2. **6 GitHub repos rate-limited in `demo-v1`:** Supplying `GITHUB_TOKEN` for `demo-v2` will populate missing repository activity counts.
  3. **Monorepo allocation shares:** Shared repositories (e.g., `wevm/wagmi`, `paulmillr` family if grouped) need explicit `MonorepoAllocationShare` entries if per-package maintenance cost is desired.

### For Member 3 (`simulation/`)
- **Exported payload (`write_risk_outputs` -> `member3_simulation_inputs.json` / `build_member3_simulation_inputs`):**
  - `affected_package_ids`: Deduplicated downstream package IDs per target package (never double-counting diamond paths).
  - `criticality`, `bus_factor_proxy`, `maintenance_requirement_usd`, `attributed_funding_usd`, `funding_coverage`, `funding_gap_usd`, `excluded_from_ranking`, `exclusion_reasons`, `inputs_hash`.
  - `scenario_exposure`: Populated only when explicit `ScenarioExposureInput` (`hazard_rate_lambda`, `horizon_years`, `migration_cost_usd_low/high`) is supplied; otherwise `null` with `affected_package_ids` preserved for Monte Carlo sampling.

### For Member 4 (`api/` & `web/`)
- **Callable Python entry points:**
  - `risk.engine.evaluate_from_member1_risk_inputs(path, ...)` -> `(snapshot, dep_graph, risk_bundle, blast_reports)`
  - `risk.export.export_graph_json(dep_graph)` -> sorted `nodes` and `edges` (`consumer -> dependency`)
  - `risk.graph.criticality.compute_blast_radius(dep_graph, package_id)` -> `BlastRadiusReport`
- **CLI entry point:** `stratum-risk run --risk-inputs <path> --output-dir <dir>` and `stratum-risk blast-radius --risk-inputs <path> --package <package_id>`.
- **Proposed API endpoints (without modifying Member 4 files):**
  - `GET /api/v1/risk/packages` -> `RiskExportBundle.records`
  - `GET /api/v1/risk/packages/{package_id}/blast-radius` -> `BlastRadiusReport`
  - `GET /api/v1/risk/graph` -> `export_graph_json()`

## 2. Pull Request Summary (`sneha-member2` -> `dev`)

- **Scope:** Full Member 2 Graph & Economic Risk Engine (`risk/`), aligned with Member 1's `evidence.models` and `schemas/v1/`, with offline tests (`risk/tests/`), methodology/validation docs (`docs/member2_methodology_and_validation.md`), and CLI (`risk/cli.py`).
- **Tests verified:** `38 passed` offline via `.\.venv\Scripts\python.exe -m pytest risk/tests -v`, plus end-to-end CLI verification on `data/processed/demo-v1/member2_risk_inputs.json`.
- **Remaining integration blockers:** Members 3 (`simulation/`) and 4 (`api/`, `web/`) directories are not yet present in `dev`; live cross-module API/UI integration remains pending their commits.
