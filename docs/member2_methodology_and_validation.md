# STRATUM Member 2 — Methodology, Validation & Demo Guide

**Owner:** Sneha (Member 2 — Economic Risk & Graph Engine)  
**Method Version:** `risk-v1`  
**Schema Version:** `1.0`

## 1. Methodology Summary

1. **Version-Resolved Dependency Graph (`risk/graph/builder.py`):**
   - Directed edges follow **`consumer -> dependency`** (`source_node_id` depends on `target_node_id`).
   - Graph traversal runs strictly on versioned nodes (`package:npm:<name>@<version>`) before grouping by package family (`package:npm:<name>`), preventing false cross-version transitive paths.
   - Financial evidence dimensions (`transaction_label`, `ownership_label`, `funding_label`) are explicitly marked `NOT_APPLICABLE` on dependency edges.
2. **Depth-Weighted Criticality & Blast Radius (`risk/graph/criticality.py`):**
   - $D(p) = \sum_d 0.5^{\text{depth}(d,p)-1}$ over unique dependent package identities $d \neq p$ using shortest reverse path depth.
   - $C(p) = \ln(1 + D(p)) / \ln(1 + D_{\max})$ (with $C(p) = 0$ when $D_{\max} = 0$).
   - Blast radius exports unique direct dependents, indirect-only dependents, shortest depth, and one supporting path per dependent.
3. **Maintainer Concentration Proxy (`risk/maintenance/concentration.py`):**
   - Over a trailing 365-day window, deduplicates merged PR and release events, excludes confirmed bots, and computes $B$ (smallest count of identifiable human actors reaching $\ge 50\%$ of counted activity) and $R = 1/B$.
   - Empty activity returns `unknown` (`None`), never $B = 1$. Public commit/PR counts never claim verified merge/release permissions (`release_capable_maintainers = null` unless independently documented).
4. **Annual Maintenance Requirement (`risk/maintenance/cost.py`):**
   - $M_{\text{low}} = \text{hours}_{\text{low}} \times \text{rate}_{\text{low}}$ and $M_{\text{high}} = \text{hours}_{\text{high}} \times \text{rate}_{\text{high}}$ in USD, explicitly labeled `scenario` (default baseline: `200–300 hrs @ $50–$80/hr = $10,000–$24,000/yr`).
   - Shared monorepos require a documented `MonorepoAllocationShare`; otherwise per-package cost returns `insufficient_data` (`null`) rather than copying full repo cost to every sub-package.
5. **Funding Coverage & Gap (`risk/funding/coverage.py`):**
   - Consumes Member 1's deduplicated attributed funding records (`FundingInput`).
   - $K_{\text{low}} = A_{\text{low}} / M_{\text{high}}$, $K_{\text{high}} = A_{\text{high}} / M_{\text{low}}$, $\text{Gap}_{\text{low}} = \max(0, M_{\text{low}} - A_{\text{high}})$, $\text{Gap}_{\text{high}} = \max(0, M_{\text{high}} - A_{\text{low}})$.
   - Unknown funding stays `null`; partial records preserve their known lower bound separately and fail the completeness gate; coverage is never capped at `1.0`.
6. **Composition & Scenario Exposure (`risk/engine.py`):**
   - Secondary priority $P = C \cdot R \cdot \max(0, 1 - K)$ uses conservative bounds and is computed **only** for records passing all completeness gates.
   - Failure exposure $P_{\text{fail}}(T) = 1 - e^{-\lambda T}$ and $\text{Exposure} = P_{\text{fail}}(T) \times \text{MigrationCost}$ are computed only when explicit scenario parameters are supplied; otherwise `affected_package_ids` are exported for Member 3.

## 2. Validation Results

### Offline Automated Test Suite
- Command: `.\.venv\Scripts\python.exe -m pytest risk/tests -v`
- Coverage: 3 hand-computed graph/coverage cases (diamond + isolated node, 3-node cycle + overfunded uncapped coverage, multi-version split + monorepo ambiguity + confirmed zero), schema boundary checks, mocked HTTP error/rate-limit/timeout handling, and real `demo-v1` provenance checks.

### Real `demo-v1` Snapshot & Edge Verification
Running Member 2 against Member 1's `data/processed/demo-v1/member2_risk_inputs.json`:
- **Graph size:** `117` versioned package nodes, `108` `depends_on` edges across `20` pinned seed packages (`d_max = 5.0`).
- **Representative raw source check:** Verified `ethers@6.17.0` direct dependency edges in the graph match `data/snapshots/demo-v1/raw/depsdev_deps_ethers-6-17-0.json` (including `@noble/hashes@1.3.2`, `@noble/curves@1.2.0`, `@adraffy/ens-normalize@1.11.1`, `aes-js@4.0.0-beta.5`, `ws@8.21.0`).
- **Top snapshot criticality (`demo-v1`):**
  - `package:npm:@noble/hashes`: `5` direct dependents (`@noble/curves`, `@scure/bip32`, `@scure/bip39`, `ethers`, `viem`), `D = 5.0`, `C = 1.0`, funding `UNKNOWN` (`null`).
  - `package:npm:@noble/curves`: `3` dependents, `D = 3.0`, `C = 0.7737`, funding `UNKNOWN`.
  - `package:npm:ws`: `3` dependents, `D = 3.0`, `C = 0.7737`, funding `UNKNOWN`.
  - `package:npm:hardhat`: `ATTRIBUTED` `125,000 OP` (`demo-v1` currency `OP`, requires explicit FX interval before USD gap comparison); `package:npm:ethers`: `PARTIAL` (`100,000 OP` award-only lower bound, `value_high = null`).

### Live API Smoke Checks
- `deps.dev` v3 + `npm` registry (`@noble/hashes@2.4.0`): verified live HTTP 200 response mapping to `repository:github:paulmillr/noble-hashes`.
- GitHub REST v3 (`paulmillr/noble-hashes`, unauthenticated): verified `6` events within trailing 365-day window (`B = 1`, `R = 1.0`, `completeness = partial` due to PR author proxy).

## 3. Known Limitations

- Criticality and blast radius reflect **only the pinned snapshot** (`demo-v1`), not global npm usage.
- Public GitHub endpoints do not verify repository merge/release authorization (`release_capable_maintainers` remains `null` unless independently documented).
- Maintenance requirement dollar bounds are **scenario assumptions**, not empirical maintainer timesheets.
- Multi-currency funding (`OP`, `OPx`) cannot be converted to USD without a team-approved FX rate table.

## 4. Command Reference (Demo)

```powershell
# Run full offline Member 2 test suite
.\.venv\Scripts\python.exe -m pytest risk/tests -v

# Export risk records, dependency graph, blast radius, and Member 3 inputs from demo-v1
.\.venv\Scripts\python.exe -m risk.cli run `
  --risk-inputs data/processed/demo-v1/member2_risk_inputs.json `
  --output-dir cache/demo-v1-risk-out

# Inspect blast radius for @noble/hashes
.\.venv\Scripts\python.exe -m risk.cli blast-radius `
  --risk-inputs data/processed/demo-v1/member2_risk_inputs.json `
  --package package:npm:@noble/hashes
```
