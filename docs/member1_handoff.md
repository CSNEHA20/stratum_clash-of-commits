# STRATUM Member 1 — Final Integration & Handoff Guide (`Module 10`)

**Owner:** Member 1 — Evidence & Data Engine  
**Schema Version:** `1.0.0` (`schemas/v1/*.schema.json`)  
**Method Version:** `evidence-v1.0.0`  
**Frozen Real Snapshot:** `data/snapshots/demo-v1/` (`127` raw files, `frozen = true`)  
**Consumer Bundle:** [bundle.json](file:///c:/Users/Lenovo/Downloads/Clash-of-Commits-Team/Clash-Of-Commits-Team/data/processed/demo-v1/bundle.json) (`reproducibility_sha256 = e81689a405761b63c5ddda706fefd02dfd1458348b663a77e10d03dfc58c828c`)

---

## 1. Clean Setup & Verified Command Sequence

All commands below exist in the repository and were executed and verified on Python `3.12.13`:

```powershell
# 1. Create virtual environment and install Member 1 package + dev dependencies
uv venv --python 3.12 .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"

# 2. Validate frozen snapshot SHA-256 integrity (no network or API keys required)
.\.venv\Scripts\python.exe -m evidence.cli validate-snapshot --snapshot-id demo-v1

# 3. Rebuild and export deterministically offline (zero network calls)
.\.venv\Scripts\python.exe -m evidence.cli build --snapshot-id demo-v1 --offline
.\.venv\Scripts\python.exe -m evidence.cli export --snapshot-id demo-v1 --output data/processed/demo-v1/bundle.json

# 4. Inspect flagship grant trace and raw evidence records
.\.venv\Scripts\python.exe -m evidence.cli trace --snapshot-id demo-v1 --grant-id grant:optimism-retro-funding:s8-m11:openzeppelin-contracts-939241af
.\.venv\Scripts\python.exe -m evidence.cli evidence --snapshot-id demo-v1 --evidence-id evidence:demo-v1:grant-s8-m10:8854bbd86290

# 5. Run full synthetic + real-data smoke test suite (35 tests)
.\.venv\Scripts\python.exe -m pytest evidence/tests -v

# Optional: Live acquisition for a new snapshot ID (requires internet; GITHUB_TOKEN optional)
# .\.venv\Scripts\python.exe -m evidence.cli fetch --registry seed/registry.json --snapshot-id demo-v2
```

---

## 2. Exported Artifacts & Teammate Handoff Locations

| Consumer | File Location | Contents |
|---|---|---|
| **Member 2 (Graph & Risk)** | [member2_risk_inputs.json](file:///c:/Users/Lenovo/Downloads/Clash-of-Commits-Team/Clash-Of-Commits-Team/data/processed/demo-v1/member2_risk_inputs.json) | `20` `package_observations`, `20` `funding_inputs`, `201` `entities`, `183` `edges`, `currency_policy`, and completeness flags |
| **Member 3 (Simulation & Allocation)** | Via Member 2 + [bundle.json](file:///c:/Users/Lenovo/Downloads/Clash-of-Commits-Team/Clash-Of-Commits-Team/data/processed/demo-v1/bundle.json) | `funding_inputs` intervals (`value_low`, `value_high`, `status`) and `evidence_ids` |
| **Member 4 (API, UI & Reports)** | [member4_explorer_payload.json](file:///c:/Users/Lenovo/Downloads/Clash-of-Commits-Team/Clash-Of-Commits-Team/data/processed/demo-v1/member4_explorer_payload.json) & [demo_trace.md](file:///c:/Users/Lenovo/Downloads/Clash-of-Commits-Team/Clash-Of-Commits-Team/data/processed/demo-v1/demo_trace.md) | Full graph, `trace_examples`, `evidence_index`, `conflicts`, `limitations`, `reproducibility_sha256`, and integrity disclaimer |
| **Audit & Schemas** | [reconciliation_audit.json](file:///c:/Users/Lenovo/Downloads/Clash-of-Commits-Team/Clash-Of-Commits-Team/data/processed/demo-v1/reconciliation_audit.json) & `schemas/v1/*.schema.json` | Included/excluded/disputed attribution audit + 11 Draft 2020-12 JSON Schemas |

---

## 3. Reusable Python Consumer Functions

```python
from evidence.export import load_bundle
from evidence.trace import (
    EvidenceLookupIndex,
    get_claim_evidence,
    get_evidence,
    get_funding_input,
    get_grant_trace,
)

bundle = load_bundle("data/processed/demo-v1/bundle.json")
index = EvidenceLookupIndex(bundle)

trace = get_grant_trace(index, "grant:optimism-retro-funding:s8-m11:openzeppelin-contracts-939241af")
ev = get_evidence(index, trace["supporting_evidence_ids"][0], snapshot_root="data/snapshots/demo-v1")
claim = get_claim_evidence(index, trace["ledger_entries"][0]["attribution_id"])
fin = get_funding_input(index, "package:npm:ethers@6.17.0")
```

---

## 4. Observed Real Dataset Counts (`demo-v1`)

| Collection | Count | Notes |
|---|---:|---|
| `entities` | `201` | Funders, grant program, treasury, projects, 45 grants, wallets, GitHub repos, and versioned `npm` packages |
| `evidence_index` | `159` | Every record resolves to raw bytes in `data/snapshots/demo-v1/raw/` with verified SHA-256 |
| `grants` | `45` | 9 seeded S8 DevTooling projects across measurement periods `M7`–`M11` |
| `transfers` | `8` | Verified directly against Optimism Mainnet RPC (`chain_id = 10`, `status = 0x1`) |
| `edges` | `183` | `owns`, `transfers_to`, `funds`, `depends_on`, and `develops` |
| `funding_ledger` | `24` | Grant-level single-counted ledger entries inside `2025-12-01`..`2026-12-01` |
| `package_observations` | `20` | 20 seeded `npm` packages (`10` grant recipients + `10` dependencies) |
| `funding_inputs` | `20` | Includes `ATTRIBUTED` (`hardhat`), `PARTIAL` (`ethers`, `@openzeppelin/contracts`), `INSUFFICIENT_DATA` (`viem`, `wagmi`, `solhint`, `solady`, `solidity-coverage`), and `UNKNOWN` (`@noble/*`, `@scure/*`, `ws`, `aes-js`) |
| `conflicts` | `1` | Real `Solhint` `8,471.83 OPx` transfer to unpublished wallet `0x69ecafba...` |

---

## 5. Known Limitations & Outstanding Blockers

1. **Unauthenticated GitHub rate limit during initial `fetch`:** Without `GITHUB_TOKEN` (`60` req/hr limit), `6` of the unique GitHub repositories returned `HTTP 403` and were recorded transparently as `unresolved_repo_fetches = 6` (`contributor_count = null`, never `0`). Supplying `GITHUB_TOKEN` in `.env` for a future `demo-v2` snapshot will populate those 6 repos.
2. **Pending teammate sign-offs ([member1_blockers.md](file:///c:/Users/Lenovo/Downloads/Clash-of-Commits-Team/Clash-Of-Commits-Team/docs/member1_blockers.md)):** Members 2, 3, and 4 code directories (`risk/`, `simulation/`, `api/`, `web/`) have not yet been committed to `dev`; live cross-module integration tests remain pending their commits.

---

## 6. Final Acceptance Checklist (`Module 10`)

| Criterion | Status | Evidence / Proof |
|---|---|---|
| Seeded `npm` ecosystem (15–25 packages) | **PASS** | `20` versioned `npm` packages in `seed/registry.json` and `bundle.json` |
| Real grant round with public records | **PASS** | Optimism Retro Funding S8 DevTooling (`M7`–`M11`), `45` normalized grants |
| Documented wallet seed (5–10 wallets) | **PASS** | `8` `DOCUMENTED` wallets (`oss-directory` commit `4842aa3a...`) + `1` `INFERRED` delivery Safe |
| Real chain RPC transaction verification | **PASS** | `8` Optimism Mainnet (`chain_id=10`) transfers verified against RPC receipts & block headers |
| End-to-end flagship trace | **PASS** | `OpenZeppelin` (`25k`), `Ethers.js` (`100k`), and `Hardhat` (`125k`) verified end-to-end; missing contributor hop explicitly flagged |
| Three independent verification dimensions & weakest-link | **PASS** | Tested in `test_module0_contracts.py` and `test_module7_provenance.py` |
| Grant-level attribution & flow conservation | **PASS** | Tested in `test_module8_attribution.py` and reconciled in `test_module10_real_smoke.py` |
| Unknown funding stored as `null`, never `0` | **PASS** | Enforced in Pydantic + JSON Schema; verified on `@noble/curves@2.4.0` and `@noble/hashes@2.4.0` |
| One-lookup evidence resolution | **PASS** | `159/159` `Evidence` records verified against on-disk SHA-256 in `test_module10_real_smoke.py` |
| Offline deterministic reproducibility (2x rebuild SHA-256) | **PASS** | Matching SHA-256 `e81689a405761b63c5ddda706fefd02dfd1458348b663a77e10d03dfc58c828c` |
| Synthetic fixture isolation & secret scan | **PASS** | Verified in `test_module10_real_smoke.py` (`35 passed`) |
| Live integration with Members 2, 3 & 4 code | **BLOCKED (Team Pending)** | Schemas (`schemas/v1/`) and consumer bundles (`data/processed/demo-v1/`) delivered; awaiting teammates' `risk/`, `simulation/`, and `api/` code |
