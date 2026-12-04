# STRATUM Shared Data Contracts — Version 1.0.0 (`schemas/v1`)

This directory contains the Draft 2020-12 JSON Schemas generated from `evidence/models.py` via:

```powershell
.\.venv\Scripts\python.exe -m evidence.cli export-schemas --output-dir schemas/v1
```

## 1. Contract Ownership

| Schema File | Model Name | Producer | Consumers |
|---|---|---|---|
| `entity.schema.json` | `Entity` | Member 1 | Members 2, 4 |
| `evidence.schema.json` | `Evidence` | Member 1 | Members 2, 4 |
| `grant.schema.json` | `Grant` | Member 1 | Member 4 (and Member 1 Ledger) |
| `transfer.schema.json` | `Transfer` | Member 1 | Member 4 (and Member 1 Ledger) |
| `edge.schema.json` | `Edge` | Member 1 | Members 2, 4 |
| `funding_ledger.schema.json` | `FundingLedger` | Member 1 | Members 2, 4 |
| `package_observation.schema.json` | `PackageObservation` | Member 1 | Member 2 |
| `funding_input.schema.json` | `FundingInput` | Member 1 | Member 2 (and Member 3 via Member 2) |
| `evidence_bundle.schema.json` | `EvidenceBundle` | Member 1 | Members 2, 3, 4 |
| `metric.schema.json` | `Metric` | Member 2 *(reference stub)* | Members 3, 4 |
| `allocation.schema.json` | `Allocation` | Member 3 *(reference stub)* | Member 4 |

Member 1 **never** emits `Metric` or `Allocation` records; those schemas are included strictly to preserve the baseline §14 contract names.

## 2. Explicit Baseline Migration & Discrepancy Resolutions (Module 0 Proposals)

1. **Missing `tx_hash` on `Edge` resolved:**
   - `STRATUM_PS03_Project_Plan.md` §14 states *"An edge cannot carry `transaction_label = VERIFIED` without a transaction hash. This is enforced in the schema"*, yet omitted `tx_hash` from the field list.
   - **Resolution:** Added `tx_hash: string | null` and `transfer_ids: string[]` to `Edge`. Both Pydantic and `edge.schema.json` (`if/then`) reject any verified transaction label when `tx_hash` is null or malformed.

2. **`VERIFIED` vs `ON_CHAIN_VERIFIED` naming resolved via explicit alias:**
   - Baseline §5 defines `Transaction` states as `ON_CHAIN_VERIFIED | UNVERIFIED` and normalized confidence order as `UNKNOWN < INFERRED < DOCUMENTED < VERIFIED`, whereas §14 wrote `transaction_label = VERIFIED`.
   - **Resolution:** Canonical `TransactionLabel` is `ON_CHAIN_VERIFIED | UNVERIFIED | NOT_APPLICABLE`. Legacy input `"VERIFIED"` is accepted by an explicit validator, normalized to `"ON_CHAIN_VERIFIED"`, and recorded in `Edge.flags` as `LEGACY_ALIAS_NORMALIZED:transaction_label:VERIFIED->ON_CHAIN_VERIFIED` (never changed silently).

3. **Non-financial `NOT_APPLICABLE` rule (Proposal for Member 2 sign-off):**
   - Financial edges (`funds`, `transfers_to`) **forbid** `NOT_APPLICABLE` on all three verification dimensions (`transaction_label`, `ownership_label`, `funding_label`).
   - Ownership edges (`owns`) **forbid** `NOT_APPLICABLE` on `ownership_label`.
   - Non-financial software edges (`depends_on`, `maintains`, `develops`) allow `NOT_APPLICABLE` on irrelevant financial dimensions and use `source_confidence` (`UNKNOWN | INFERRED | DOCUMENTED | VERIFIED`) so dependency edges are not downgraded to `UNKNOWN` solely for lacking a blockchain hash.

4. **Null funding and nullable upper bounds (Proposal for Members 2 & 4 sign-off):**
   - Unknown funding is strictly `null` (`status = "UNKNOWN"` forces `known_attributed_amount = null`, `value_low = null`, `value_high = null`). Passing `"0"` for unknown funding fails validation.
   - When only a conservative lower bound is documented and no upper ceiling can be bounded honestly, `value_high` may be `null`.

5. **`EntityType.PROJECT` addition (Proposal for Members 2 & 4 sign-off):**
   - Added `project` alongside baseline `funder`, `grant_program`, `grant`, `treasury`, `wallet`, `transaction`, `repository`, `package`, `maintainer`, `dependent` so multi-package recipients (monorepos) do not force false 1:1 grant-to-package inheritance.

## 3. Canonical Stable Identifier Strategy

- **Wallet:** `wallet:eip155:<chain_id>:<lowercase_0x_40_hex>`
- **Transaction:** `transaction:eip155:<chain_id>:<lowercase_0x_64_hex>`
- **Transfer:** `transfer:eip155:<chain_id>:<lowercase_0x_64_hex>:<locator>` (e.g. `log:0`, `native:top`)
- **Repository:** `repository:github:<owner_lower>/<repo_lower>`
- **Package (versioned):** `package:npm:<name>@<version>` (supports scoped `@scope/pkg@x.y.z`)
- **Grant:** `grant:<program_slug>:<round_slug>:<record_slug>`

## 4. Money & Accounting Rules

- All money fields (`amount`, `awarded_amount`, `paid_amount`, `value_low`, `value_high`, `known_attributed_amount`) use exact non-negative base-10 decimal strings (`"6000.00"`), and `Transfer.amount_raw` uses integer base-unit strings (`"6000000000000000000000"`). Binary floating-point numbers are rejected.
- Currencies (`OP`, `ETH`, `USDC`, `USD`) are never summed across assets without an explicit team-agreed FX policy.
