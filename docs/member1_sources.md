# STRATUM Member 1 — Real Seed Research & Source Feasibility (`Module 1`)

**Date accessed:** `2026-12-04`  
**Fixed snapshot `as_of`:** `2026-12-01`  
**Trailing 12-month window:** `2025-12-01` to `2026-12-01` (UTC)  
**Selected ecosystem:** `npm` (Ethereum / TypeScript developer infrastructure)  
**Selected grant round:** **Optimism Retro Funding — Season 8 DevTooling (`M7`–`M11`)**

---

## 1. Candidate Grant Program Comparison

We evaluated the four baseline candidates from `STRATUM_PS03_Project_Plan.md` §9 on their ability to connect an official grant award record to an independently verifiable blockchain payout and a real `npm` package graph:

| Candidate | Chain & Asset | Public Recipient & Award Export | Checkable Payout Tx to Recipient | Direct `npm` Package Coverage | Data License | Selection Verdict |
|---|---|---|---|---|---|---|
| **Optimism Retro Funding (S8 DevTooling)** | Optimism (`chain_id=10`), `OP` & Superfluid `OPx` | **Yes** — static JSON/CSV in `ethereum-optimism/Retro-Funding` (`results/S8/M7..M11/outputs/devtooling__results.json`) | **Yes** — verified on-chain `OPx`/`OP` transfers from S8 delivery Safe `0x3f750de6...` to published `oss-directory` wallets | **High** — `ethers`, `viem`, `wagmi`, `hardhat`, `@openzeppelin/contracts`, `solady`, `solhint`, `solidity-coverage` | **MIT** (`Retro-Funding`) + **Apache-2.0** (`oss-directory`) | **SELECTED** |
| **Octant (Golem Foundation)** | Ethereum Mainnet (`chain_id=1`), `ETH` | Yes — REST API per epoch | Partial — payouts mix user-allocated matching pools; fewer pure `npm` library recipients vs protocol/community collectives | Low–Medium | Public API; dataset license terms less explicit than MIT/Apache Git repos | Backup only |
| **Protocol Guild** | Ethereum Mainnet (`chain_id=1`), `ETH`/tokens | Vesting split contract on-chain | Yes — smart-contract splits to L1 client contributors | **Low for `npm`** — primarily Go/Rust/C# L1 consensus & execution client individuals, not `npm` packages | Public docs / on-chain | Rejected for `npm` focus |
| **Gitcoin Grants (Allo / Grants Stack)** | Arbitrum / Optimism / Polygon / Base, mixed tokens | Scattered across chain/round indexers | Possible per round, but multi-chain/multi-token fragmentation complicates single-asset conservation in MVP | Medium | Mixed indexer terms | Rejected in favor of single-chain S8 DevTooling |

---

## 2. Source Feasibility Matrix

| Source | Endpoint / Repo Verified Live | Auth Required | Verified Rate Limit | License | Observed Completeness & Limitations |
|---|---|---|---|---|---|
| `ethereum-optimism/Retro-Funding` | `https://github.com/ethereum-optimism/Retro-Funding` (`commit 24c3bad6...`) | None | GitHub raw CDN (unmetered static fetch) | **MIT** (verified via GitHub API) | Complete `op_reward`, `op_atlas_id`, and `oso_project_id` for 83 rewarded S8 M11 DevTooling projects. Does **not** contain payout wallet addresses or tx hashes (hence award != payout). |
| `opensource-observer/oss-directory` | `https://github.com/opensource-observer/oss-directory` (`commit 4842aa3a...`) | None | GitHub raw CDN | **Apache-2.0** (verified via GitHub API) | Maps projects to GitHub repos, `npm` packages, and verified Optimism/EVM wallets. Missing wallets for `solidity-coverage` and `paulmillr` (`@noble/*`, `@scure/*`). |
| Optimism Blockscout v2 | `https://explorer.optimism.io/api/v2` (`301` target of `optimism.blockscout.com`) | Optional key | Unauthenticated public burst allowed (no `x-ratelimit-limit` header returned) | Public chain explorer API | Full ERC-20 transfer indexing. **Critical finding:** addresses contain lookalike phishing tokens (e.g. Unicode hair-space ` OP ` and Cyrillic `USDС`); Module 4 **must** match exact token contract hex (`0x4200...0042` / `0x1828...cdb4`). |
| Optimism Mainnet RPC | `https://mainnet.optimism.io` | Optional key | Public rate-limited JSON-RPC | Public chain state | Authoritative `eth_chainId` (`0xa` = `10`), `eth_getTransactionReceipt` (`status = 0x1`), `blockNumber`, `blockHash`, and raw `Transfer` event logs. |
| `deps.dev` API v3alpha | `https://api.deps.dev/v3alpha/systems/npm/...` | None | Public fair-use (no quota header) | **CC-BY 4.0** | Complete direct/transitive dependency graphs and `SOURCE_REPO` links for stable indexed versions (`ethers@6.17.0`, `viem@2.21.0`, `hardhat@2.22.17`, `@noble/curves@2.4.0`). **Critical finding:** newest releases (`viem@2.58.10`, `hardhat@3.24.0`, `wagmi@3.7.12`) return empty `nodes: []` due to `deps.dev` indexing lag. |
| GitHub REST API v3 | `https://api.github.com` | `GITHUB_TOKEN` recommended | **Verified `60` req/hr** unauthenticated (`5,000`/hr with token) | GitHub ToS + repo OSS licenses | Public commits, releases, and contributors available; merge/publish rights (`release_capable_maintainers`) are private and must be exported as `null`. |

---

## 3. Flagship Candidate Trace (Link-by-Link Evidence & Limits)

### Primary Trail: `OpenZeppelin Contracts` (`S8/M11` — `25,000.0 OP`)

1. **Link 1 — Official Grant Award Record (`results/S8/M11/outputs/devtooling__results.json`, locator `$[1]`):**
   - **Source URL:** https://raw.githubusercontent.com/ethereum-optimism/Retro-Funding/24c3bad69a0d7a5714f03decaebf44c999b6598c/results/S8/M11/outputs/devtooling__results.json
   - **Observed facts:** `display_name = "OpenZeppelin Contracts"`, `op_atlas_id = "0x939241afa4c4b9e1dda6b8250baa8f04fa8b0debce738cfd324c0b18f9926d25"`, `oso_project_id = "qG8wMwZc0z2iMNGmqEbE0yJCaHgGkvQgKL7w5NNjr2E="`, `op_reward = 25000.0`, `round_id = "8"`.
   - **What it proves:** Official grant program allocation and explicit DevTooling funding purpose (`funding_label = DOCUMENTED`).
   - **What it does NOT prove:** That `25,000.0 OP` was actually transferred on-chain (`paid_amount` remains separate from `awarded_amount`).

2. **Link 2 — Upstream Funder Treasury to S8 Delivery Safe (`chain_id = 10`):**
   - **Transaction:** `0xb11f02c82a1aa10ea3d84f76f87f75a34a30ec8a77a406b4e8d7a497dd1b9a52` (`block = 140350024`, `blockHash = 0x7d89d2e2b940787dff965767bc8326262b681bd4e481027e4f1d6375544eab63`, `log:160`, `status = 0x1`).
   - **Transfer:** `3,650,000.00 OP` (`0x4200000000000000000000000000000000000042`) from `0x2501c477d0a35545a387aa4a3eee4292a9a8b3f0` to S8 Delivery SafeProxy `0x3f750de67a00e8606ac74c298e4f910c721e1e37` (`2025-08-27`), wrapped into `3,650,000.00 OPx` (`0x1828bff08bd244f7990eddcd9b19cc654b33cdb4`) in `0xcfb9c95ac132875dbc5130788b0fcf6cae0c6920e04156a034e6d6573c6c6119`.
   - **What it proves:** `ON_CHAIN_VERIFIED` funding of the operational S8 disbursement pool.
   - **What it does NOT prove:** Formal legal ownership of `0x3f750de6...` without an explicit Optimism documentation page listing that Safe address; preliminary ownership on `0x3f750de6...` is kept conservative (`INFERRED`) unless matched to a primary Optimism governance registry URL in Module 6.

3. **Link 3 — S8 Delivery Safe Payout to OpenZeppelin Published Safe (`chain_id = 10`):**
   - **Payout Tx (`OPx`):** `0x0ae206bd0c01f27c30b3d82b60a75af91f8ddc27b245134b7261a8d814da5cda` (`block = 148142825`, `blockHash = 0xaea27d48c389186d4035f5fcdcc22b8016b4c9cf77fd882f74a0a1bc48b12154`, `2026-02-23T22:07:07Z`, `log:72`, `status = 0x1`) transferring `25000000000000000000000` raw units (`25,000.00 OPx`) from `0x3f750de67a00e8606ac74c298e4f910c721e1e37` to `0xbc125d485ee2f414c84674085538118265d3f168`.
   - **SuperToken Unwrap Tx (`OPx -> OP`):** `0x3db9aca4e1a52769da53f7f3cfa25dd128d39a5e9c078fb5ba9ef647b0815f31` (`block = 148258125`, `2026-02-26T14:10:27Z`, `log:101`) unwrapping `25,000.00 OPx` into `25,000.00 OP` inside `0xbc125d485ee2f414c84674085538118265d3f168`.
   - **What it proves:** `ON_CHAIN_VERIFIED` execution of the `25,000` token transfer; unwrap is internal asset conversion, **never** counted as an additional `25,000` of funding.

4. **Link 4 — Recipient Wallet Ownership Documentation:**
   - **Source URL:** https://raw.githubusercontent.com/opensource-observer/oss-directory/4842aa3ac634b254e5a4b6ae1b7b53f199cc47c0/data/projects/o/openzeppelin.yaml (`$.blockchain[0]`).
   - **What it proves:** `0xbc125d485ee2f414c84674085538118265d3f168` is publicly documented as OpenZeppelin's Optimism Safe (`ownership_label = DOCUMENTED`).
   - **What it does NOT prove:** Cryptographic signed attestation (`OWNERSHIP_VERIFIED`). Safe signer lists alone are not used to claim `OWNERSHIP_VERIFIED`.

5. **Link 5 — Project to Repository to `npm` Package Mapping:**
   - `openzeppelin.yaml` + `deps.dev` link `project:openzeppelin-contracts` -> `repository:github:openzeppelin/openzeppelin-contracts` -> `package:npm:@openzeppelin/contracts@5.6.1`.

6. **Link 6 — Missing Contributor Hop (Explicit Stop):**
   - On `2026-02-27T10:03:13Z`, `0xbc125d485ee2f414c84674085538118265d3f168` transferred `25,000.00 OP` (`tx: 0x5a756c5f9195e569737febff2563c75b68458c9c28b10a48060397c982f01a2f`) to `0xb494e49b78d5901ea95dd0a71f04358f48204dfe`.
   - Because `0xb494e49b...` has **no public contributor identity documentation**, STRATUM **stops attribution at the funded project (`project:openzeppelin-contracts`)**, marks the onward recipient `ownership_label = UNKNOWN`, and excludes the onward hop from new funding totals per Flow Conservation.

---

## 4. Additional Real Evidence Cases Captured in `seed/registry.json`

- **Award vs. Paid Distinction & Unfunded Critical Dependencies (`Ethers.js` -> `@noble/*`):**
  - `Ethers.js` (`$[16]`) earned `25,000.0 OP` across 5 periods (`M7`–`M11` = `125,000.0 OP` awarded) and received `100,000.00 OPx` (`M7`–`M10`) on `2026-01-30` in `tx: 0x5630bab2007184388d3c213f70669c75b586d7d15a708121003da59037e7e783` (`block = 147077051`, `log:335`) to `0x8ba1f109551bd432803012645ac136ddd64dba72` (`ricmoo.firefly.eth`).
  - Its direct runtime dependencies `@noble/curves@2.4.0` and `@noble/hashes@2.4.0` (`paulmillr`) are **not** S8 grant recipients and have **no** wallet in `oss-directory`. Their funding is strictly `UNKNOWN` (`null`), never `0`, and they never inherit `Ethers.js` grant funding.
- **Exact Multi-Period Cumulative Payout (`Hardhat`):**
  - `Hardhat` (`$[14]`, `125,000.0 OP` across `M7`–`M11`) received `125,000.00 OPx` on `2026-03-10` in `tx: 0x5c38e53651763042fedbffa6971aabce626e3bedf38ca01a82b37ff8ed36fb13` (`block = 148773088`, `log:176`) to its published Optimism Safe `0xbfff244f4f76f5f983e320f1d4708a7c91e7d3d2`.
- **Real Uncertain / Unmatched Wallet Case (`Solhint`):**
  - `Solhint` (`$[54]`) was awarded `8,471.83 OP` in `S8/M11`. On `2026-02-26`, `0x3f750de6...` sent exactly `8,471.83 OPx` (`tx: 0xdeeb84a4b15e1211ca1567072ef845b2dedda0c4644723a6608fcca7b6ab693d`) to `0x69ecafbac149ab7b0d6af080289542c615e53021`, which differs from Solhint's published `oss-directory` Safe (`0x63d6287d5b853ccfedba1247fbeb9a40512f709a`). This provides a genuine real-data `INFERRED` / `UNKNOWN` conflict case for Modules 6–8.
- **Real Missing Wallet Case (`solidity-coverage`):**
  - Awarded `11,798.47 OP` in `S8/M11` (`$[91]`), with zero blockchain addresses published in `solidity-coverage-sc-forks.yaml`.

---

## 5. Seed Counts vs. Acceptance Targets

| Metric | Target | Actual in `seed/registry.json` | Disclosure |
|---|---:|---:|---|
| Seeded `npm` packages | 15–25 | **20** | 10 S8 DevTooling grant-recipient packages + 10 dependency-only packages (`inherits_upstream_grant_funding = false`). |
| Documented wallets | 5–10 | **8 `DOCUMENTED` + 1 `INFERRED` delivery Safe (9 total)** | All 8 recipient wallets cite exact `oss-directory` commit `4842aa3a...` YAML locators; delivery Safe `0x3f750de6...` is explicitly marked `INFERRED`. |
| Checkable real payout trails | >= 1 | **3 verified trails** | OpenZeppelin (`25k OPx`), Ethers.js (`100k OPx`), and Hardhat (`125k OPx`) all verified against Optimism RPC receipts (`status = 0x1`). |
