# STRATUM Member 1 — Evidence & Attribution Methodology (`evidence-v1.0.0`)

**Baseline:** [STRATUM_PS03_Project_Plan.md](file:///c:/Users/Lenovo/Downloads/Clash-of-Commits-Team/Clash-Of-Commits-Team/STRATUM_PS03_Project_Plan.md) §§3.2, 3.4, 3.5, 5, 7–9, 14, 17  
**Method Version:** `evidence-v1.0.0`  
**Schema Version:** `1.0.0`

---

## 1. Separation of Layers

Member 1 enforces four non-overlapping analytical layers across the pipeline:

1. **Raw Source Captures (`data/snapshots/<snapshot_id>/`):** Exact response bytes captured via `SnapshotHttpClient`, indexed by `manifest.json` with `raw_sha256`, `fetched_at` (UTC), HTTP status, and credential-sanitized request identities.
2. **Normalized Facts (`Entity`, `Grant`, `Transfer`, `PackageObservation`):** Objective source facts without cross-source speculation:
   - `Grant` records official published awards (`awarded_amount`) separately from `paid_amount`.
   - `Transfer` records on-chain execution facts verified directly against JSON-RPC receipts (`eth_getTransactionReceipt` + `eth_getBlockByNumber`).
   - `PackageObservation` records versioned `deps.dev` dependencies and public GitHub commit/release counts, leaving `release_capable_maintainers = null` when public APIs do not expose publish/merge permissions.
3. **Documented & Inferred Claims (`Edge`):** Directed links (`owns`, `transfers_to`, `funds`, `depends_on`, `develops`) carrying explicit `evidence_ids`, `record_locator`, and independent verification dimensions.
4. **Attribution & Interval Outputs (`FundingLedger`, `FundingInput`):** Deterministic grant-level accounting subject to flow conservation and non-inheritance rules.

---

## 2. Three-Dimensional Evidence Verification & Weakest-Link Rule

Every financial claim (`funds`, `transfers_to`) carries three independent labels:

| Dimension | Allowed Financial States | Normalized Confidence Mapping |
|---|---|---|
| `transaction_label` | `ON_CHAIN_VERIFIED`, `UNVERIFIED` | `ON_CHAIN_VERIFIED -> VERIFIED (3)`, `UNVERIFIED -> UNKNOWN (0)` |
| `ownership_label` | `OWNERSHIP_VERIFIED`, `DOCUMENTED`, `INFERRED`, `UNKNOWN` | `OWNERSHIP_VERIFIED -> VERIFIED (3)`, `DOCUMENTED -> DOCUMENTED (2)`, `INFERRED -> INFERRED (1)`, `UNKNOWN -> UNKNOWN (0)` |
| `funding_label` | `DOCUMENTED`, `INFERRED`, `UNKNOWN` | `DOCUMENTED -> DOCUMENTED (2)`, `INFERRED -> INFERRED (1)`, `UNKNOWN -> UNKNOWN (0)` |

- **Edge confidence:** `overall_label = min(transaction, ownership, funding)` in the total order `UNKNOWN < INFERRED < DOCUMENTED < VERIFIED`.
- **Path confidence (`propagate_path_confidence`):** Across a multi-edge trace path, path confidence equals the minimum `overall_label` of its constituent edges while preserving each edge's underlying three labels intact.
- **Non-financial applicability:** Software structure edges (`depends_on`, `develops`, `maintains`) mark irrelevant financial dimensions as `NOT_APPLICABLE` and derive `overall_label` from `source_confidence`. Financial edges (`funds`, `transfers_to`) **forbid** `NOT_APPLICABLE` in both Pydantic and Draft 2020-12 JSON Schema.

---

## 3. Wallet Ownership Hierarchy

1. **`OWNERSHIP_VERIFIED`:** Reserved exclusively for cryptographic EIP-191 signatures (`verify_signed_ownership_claim`) that recover the exact address and reference the canonical STRATUM `entity_id`.
2. **`DOCUMENTED`:** Address published in captured official project or public-goods registry files (e.g. `opensource-observer/oss-directory` project YAMLs or repository manifests).
3. **`INFERRED`:** Safe multisig signer lists alone, block-explorer tags, or operational custodial flows. A Safe signer list never upgrades an address to `DOCUMENTED` or `OWNERSHIP_VERIFIED`.
4. **`UNKNOWN`:** Addresses observed on-chain without corroborating ownership records, or addresses with overlapping ownership disputes across distinct entities.

---

## 4. Grant-Level Attribution, Flow Conservation & Null Semantics

1. **Single Counting (Rule 1):** Eligible paid grants are attributed once at the grant level (`FundingLedger`), never at downstream treasury hops or Superfluid `OPx -> OP` unwrap transactions.
2. **Flow Conservation (Rule 2 & Rule 5):** For every verified `transfer_id`, the sum of attributed slices across all ledger entries cannot exceed `Decimal(transfer.amount)`. Violations raise `FlowConservationError`.
3. **Unknown Is Null, Never Zero (§3.4 & §14):** Packages with no trustworthy funding records emit `FundingInput(status="UNKNOWN", known_attributed_amount=null, value_low=null, value_high=null, currency=null)`. Passing `"0"` for unknown funding fails contract validation.
4. **Non-Inheritance Across Dependencies:** Downstream libraries (`@noble/curves`, `@noble/hashes`, `ws`, etc.) never inherit upstream grant funding awarded to their consumers (`ethers`, `viem`, `hardhat`).
5. **Monorepo / Multi-Package Guard:** When a recipient project (`project:wevm`) maintains multiple `npm` packages (`viem`, `wagmi`, `@wagmi/core`) without documented per-package grant split shares, attribution remains at `project_id` (`package_id = null` on `FundingLedger`) and package-level `FundingInput`s emit `status = "INSUFFICIENT_DATA"` rather than inventing an arbitrary package split or double-counting.
6. **Asset & Currency Policy:** Money uses exact decimal strings (`DecimalStr`) and integer base-unit strings (`UIntStr`), never binary floats. `OPx` (`0x1828...cdb4`, 1:1 OP-backed SuperToken) is normalized to `OP` accounting units only with the explicit `SUPERFLUID_OPX_1TO1_OP_BACKED` flag; distinct assets (`OP`, `ETH`, `USDC`, `USD`) are never summed without a team-approved dated FX table.

---

## 5. Integrity vs. Factual Accuracy (§3.5)

Every exported bundle computes `reproducibility_sha256` over canonical sorted JSON bytes (with `reproducibility_sha256` set to `null` prior to hashing). A matching hash proves **integrity** (the bundle has not changed since publication); it **never** proves factual accuracy. Factual accuracy is evaluated solely through the linked `Evidence` trail behind each claim.

---

## 6. Methodology Changelog

| Version | Date | Summary |
|---|---|---|
| `evidence-v1.0.0` | `2026-12-04` | Initial STRATUM Member 1 contract v1, Optimism Retro Funding S8 DevTooling adapter, RPC receipt verifier, weakest-link provenance, flow-conserving ledger, and canonical offline exporter. |
