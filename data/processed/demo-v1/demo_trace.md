# STRATUM Demo Funding Trace — `grant:optimism-retro-funding:s8-m11:openzeppelin-contracts-939241af`

- **Dataset Status:** `REAL`
- **Trace Status:** `COMPLETE_TO_PROJECT`
- **Overall Path Confidence (Weakest-Link):** `DOCUMENTED`
- **Awarded Amount:** `25000 OP` (`status = ALLOCATED`)
- **Bundle Reproducibility SHA-256:** `e81689a405761b63c5ddda706fefd02dfd1458348b663a77e10d03dfc58c828c`
- **Disclaimer:** INTEGRITY NOTICE: reproducibility_sha256 proves only that canonical bundle bytes have not been altered since export. It does NOT prove factual accuracy; accuracy rests on the independent evidence records linked to each claim.

## 1. Confirmed On-Chain Transfers

- **Transfer `transfer:eip155:10:0x0ae206bd0c01f27c30b3d82b60a75af91f8ddc27b245134b7261a8d814da5cda:log:72`:** `25000 OPx` (`raw=25000000000000000000000`, `block=148142825`) from `0x3f750de67a00e8606ac74c298e4f910c721e1e37` to `0xbc125d485ee2f414c84674085538118265d3f168` — [Optimism Explorer](https://explorer.optimism.io/tx/0x0ae206bd0c01f27c30b3d82b60a75af91f8ddc27b245134b7261a8d814da5cda)

## 2. Wallet Ownership Claims

- **Edge `edge:owns:project-openzeppelin-contracts-to-wallet-eip155-10-0xbc125d485ee2f414c84674085538118265d3f168`:** `project:openzeppelin-contracts` -> `wallet:eip155:10:0xbc125d485ee2f414c84674085538118265d3f168` | `ownership_label = DOCUMENTED` | Source: https://raw.githubusercontent.com/opensource-observer/oss-directory/4842aa3ac634b254e5a4b6ae1b7b53f199cc47c0/data/projects/o/openzeppelin.yaml

## 3. Documented Funding Links

- **Edge `edge:funds:grant-optimism-retro-funding-s8-m11-openzeppelin-contracts-939241af-to-project-openzeppelin-contracts`:** `tx=ON_CHAIN_VERIFIED`, `ownership=DOCUMENTED`, `funding=DOCUMENTED` -> **`overall=DOCUMENTED`** | Source: https://raw.githubusercontent.com/ethereum-optimism/Retro-Funding/24c3bad69a0d7a5714f03decaebf44c999b6598c/results/S8/M11/outputs/devtooling__results.json

## 4. Attribution Ledger (Single Counting)

- **Ledger `attribution:grant-optimism-retro-funding-s8-m11-openzeppelin-contracts-939241af:project-openzeppelin-contracts:op`:** `confirmed=25000`, `interval=[25000, 25000] OP`, `package_id=package:npm:@openzeppelin/contracts@5.6.1`

## 5. Explicit Missing / Unverified Hops

- **`contributor_payout_distribution`:** No public contributor-level payout schedule is documented; trace stops at funded project per STRATUM attribution rules (downstream treasury transfers are not assumed contributor pay).
