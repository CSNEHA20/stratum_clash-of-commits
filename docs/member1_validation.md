# STRATUM Member 1 — Validation, Manual Reconciliation & Reproducibility Proof (`Module 10`)

**Snapshot ID:** `demo-v1` (`frozen = true`, `dataset_status = REAL`)  
**Canonical Bundle Path:** [bundle.json](file:///c:/Users/Lenovo/Downloads/Clash-of-Commits-Team/Clash-Of-Commits-Team/data/processed/demo-v1/bundle.json)  
**Canonical `reproducibility_sha256`:** `e81689a405761b63c5ddda706fefd02dfd1458348b663a77e10d03dfc58c828c`  
**Method Version:** `evidence-v1.0.0` | **Window:** `2025-12-01` to `2026-12-01` (`as_of = 2026-12-01`)

---

## 1. Manual Trace Reconciliation Against Official Raw Sources

### 1.1 Primary Flagship Trace — `OpenZeppelin Contracts` (`S8/M11`)

| Step | Source Artifact & Exact Locator | Raw Observed Value | Normalized / Pipeline Output | Verification & Accounting Check |
|---|---|---|---|---|
| **Official Grant Award** | `ethereum-optimism/Retro-Funding` (`24c3bad6...`) `results/S8/M11/outputs/devtooling__results.json` at `$[1]` | `display_name = "OpenZeppelin Contracts"`, `op_reward = 25000.0`, `op_atlas_id = 0x939241af...` | `grant:optimism-retro-funding:s8-m11:openzeppelin-contracts-939241af`, `awarded_amount = "25000"`, `paid_amount = null`, `status = ALLOCATED` | `funding_label = DOCUMENTED`. Award is not auto-copied into `paid_amount`. |
| **On-Chain Payout (`OPx`)** | Optimism RPC (`chain_id = 10`) `tx = 0x0ae206bd0c01f27c30b3d82b60a75af91f8ddc27b245134b7261a8d814da5cda`, `block = 148142825`, `log:72` | `status = 0x1`, `25000000000000000000000` raw `OPx` (`0x1828...cdb4`) from `0x3f750de6...` to `0xbc125d48...` | `transfer:eip155:10:0x0ae206bd...:log:72`, `amount = "25000"`, `transaction_label = ON_CHAIN_VERIFIED` | Decoded directly from raw receipt `Transfer` event log and block header (`2026-02-23T22:07:07Z`). |
| **Recipient Wallet Proof** | `opensource-observer/oss-directory` (`4842aa3a...`) `data/projects/o/openzeppelin.yaml` at `$.blockchain[0]` | `address: "0xbc125d485ee2f414c84674085538118265d3f168"`, `networks: [optimism]`, `tags: [safe, wallet]` | `edge:owns:project-openzeppelin-contracts-to-wallet-eip155-10-0xbc125d48...`, `ownership_label = DOCUMENTED` | Capped at `DOCUMENTED` (Safe signer list is not promoted to `OWNERSHIP_VERIFIED`). |
| **SuperToken Unwrap (`OPx -> OP`)** | Optimism RPC `tx = 0x3db9aca4e1a52769da53f7f3cfa25dd128d39a5e9c078fb5ba9ef647b0815f31`, `block = 148258125`, `log:100` & `log:101` | Burn `25,000 OPx` (`log:100`), transfer `25,000 OP` (`log:101`) to `0xbc125d48...` | Flagged `INTERNAL_SUPERTOKEN_UNWRAP_NOT_NEW_FUNDING`, `funding_label = UNKNOWN` | **Not double-counted** in `FundingLedger` (`25,000`, never `50,000`). |
| **Downstream Treasury Hop** | Optimism RPC `tx = 0x5a756c5f9195e569737febff2563c75b68458c9c28b10a48060397c982f01a2f`, `block = 148293908` | `25,000 OP` from `0xbc125d48...` to `0xb494e49b...` | Flagged `DOWNSTREAM_TREASURY_HOP_EXCLUDED_FROM_EXTERNAL_FUNDING`; trace stops at project and records `missing_hop = contributor_payout_distribution` | **Not double-counted** (`25,000`, never `75,000`). Recipient `0xb494e49b...` remains `UNKNOWN`. |
| **Package `FundingInput`** | `@openzeppelin/contracts@5.6.1` (`2025-12-01`..`2026-12-01`) | `M11` (`25,000` paid) + `M10` (`25,000` in-window award without captured tx) | `known_attributed_amount = "25000"`, `value_low = "25000"`, `value_high = "50000"`, `status = PARTIAL`, `confidence = DOCUMENTED` | Exact reconciliation between raw sources and exported `FundingInput`. |

### 1.2 Additional Reconciled Real Traces in `demo-v1`

- **`Ethers.js` (`package:npm:ethers@6.17.0`):**
  - Awarded `25,000.0 OP` across 5 periods (`M7`–`M11` = `125,000 OP`).
  - Verified cumulative payout `0x5630bab2007184388d3c213f70669c75b586d7d15a708121003da59037e7e783` (`block = 147077051`, `log:335`, `2026-01-30`) paid `100,000 OPx` (`M7`–`M10`) to `0x8ba1f109551bd432803012645ac136ddd64dba72` (`ricmoo.firefly.eth`), leaving `M11` (`25,000 OP`, `2026-01-08`) as an unpaid in-window award.
  - Exported `FundingInput`: `known_attributed_amount = "100000"`, `value_low = "100000"`, `value_high = "125000"`, `status = PARTIAL`.
  - Direct dependencies `@noble/curves@2.4.0` and `@noble/hashes@2.4.0` have `status = UNKNOWN` and `known_attributed_amount = null` (zero automatic inheritance).
- **`Hardhat` (`package:npm:hardhat@2.22.17`):**
  - Awarded `5 × 25,000.0 = 125,000 OP` (`M7`–`M11`), matched by verified payout `0x5c38e53651763042fedbffa6971aabce626e3bedf38ca01a82b37ff8ed36fb13` (`block = 148773088`, `log:176`, `2026-03-10`) of `125,000 OPx` to published Safe `0xbfff244f4f76f5f983e320f1d4708a7c91e7d3d2`.
  - Exported `FundingInput`: `known_attributed_amount = "125000"`, `value_low = "125000"`, `value_high = "125000"`, `status = ATTRIBUTED`.
- **`Solhint` (`package:npm:solhint@6.2.5`) — Real Uncertain Conflict Case:**
  - Awarded `8,471.83 OP` in `S8/M11` (`$[54]`). On-chain transfer `0xdeeb84a4b15e1211ca1567072ef845b2dedda0c4644723a6608fcca7b6ab693d` (`8,471.83 OPx`) went to `0x69ecafba...`, which does not match Solhint's published `oss-directory` Safe `0x63d6287d...`.
  - Recorded in `bundle.conflicts` as `UNVERIFIED_PAYOUT_RECIPIENT_WALLET`; `confirmed_amount = null`, `status = INSUFFICIENT_DATA`.

---

## 2. Offline Reproducibility Proof (Two Independent Network-Disabled Builds)

1. Frozen raw snapshot validated via `python -m evidence.cli validate-snapshot --snapshot-id demo-v1`:
   - `total_entries = 127`, `verified_files = 127`, `frozen = true`.
2. Two independent offline builds executed with `offline=True` (`OfflineModeError` enforced on any uncaptured socket call) in [test_module10_real_smoke.py](file:///c:/Users/Lenovo/Downloads/Clash-of-Commits-Team/Clash-Of-Commits-Team/evidence/tests/test_module10_real_smoke.py) and via CLI:
   - **Offline Build 1 `reproducibility_sha256`:** `e81689a405761b63c5ddda706fefd02dfd1458348b663a77e10d03dfc58c828c`
   - **Offline Build 2 `reproducibility_sha256`:** `e81689a405761b63c5ddda706fefd02dfd1458348b663a77e10d03dfc58c828c`
   - **Exported `data/processed/demo-v1/bundle.json` `reproducibility_sha256`:** `e81689a405761b63c5ddda706fefd02dfd1458348b663a77e10d03dfc58c828c`
   - **Result:** Exact 64-hex SHA-256 match across all runs (`0` nondeterministic fields).

> **Integrity vs. Accuracy Notice:** Matching `reproducibility_sha256` proves only that canonical bundle bytes have not changed since export. It does not prove factual accuracy; accuracy rests on the 159 underlying `Evidence` records.

---

## 3. Security, Privacy, Synthetic-Isolation & Licensing Checks

- **Secret scan:** Automated regex scan in `test_module10_real_smoke.py` verified zero `ghp_`, `github_pat_`, `Authorization`, or `PRIVATE_KEY` tokens across `manifest.json` and `bundle.json`.
- **Synthetic isolation:** Zero `SYNTHETIC` records or `synthetic.example` URLs appear in `data/processed/demo-v1/bundle.json`. All synthetic test fixtures remain isolated under `evidence/tests/fixtures/`.
- **Data licensing:** `ethereum-optimism/Retro-Funding` (`MIT`), `opensource-observer/oss-directory` (`Apache-2.0`), `deps.dev` (`CC-BY 4.0`), public Optimism chain state, and public GitHub repository metadata permit snapshot retention with attribution.
