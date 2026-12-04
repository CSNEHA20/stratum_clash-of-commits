# STRATUM Member 1 — Pending Team Decisions & Blockers

**Last updated:** Module 0 & Module 1 initialization  
**Owner:** Member 1 (Evidence & Data Engine)

## 1. Pending Cross-Team Contract Decisions (Require Members 2, 3 & 4 Sign-Off)

| ID | Topic | Proposed Rule in Contract v1 | Teammates Needed | Status |
|---|---|---|---|---|
| `DEC-01` | `Edge.tx_hash` & `ON_CHAIN_VERIFIED` alias | Require `tx_hash` when `transaction_label == ON_CHAIN_VERIFIED`; accept legacy `"VERIFIED"` and normalize with explicit flag | Members 2, 4 | PROPOSED |
| `DEC-02` | Non-financial `NOT_APPLICABLE` labels | Allow `NOT_APPLICABLE` on `depends_on`, `maintains`, `develops` with `source_confidence`; forbid `NOT_APPLICABLE` on `funds` and `transfers_to` | Member 2 | PROPOSED |
| `DEC-03` | Nullable `FundingInput.value_high` | Allow `value_high = null` when only a lower bound is evidenced rather than inventing a ceiling | Members 2, 3, 4 | PROPOSED |
| `DEC-04` | `EntityType.PROJECT` node | Use `project:<slug>` for multi-package grant recipients so monorepo sub-packages do not silently inherit grants | Members 2, 4 | PROPOSED |
| `DEC-05` | Multi-currency / FX policy | Export per-asset amounts (`OP`, `ETH`, `USDC`, `USD`) without silent USD conversion unless team locks a dated FX table | Members 2, 3, 4 | PROPOSED |
| `DEC-06` | Snapshot `as_of` & 12-month window | Fixed `as_of = 2026-12-01`, window `2025-12-01` to `2026-12-01` covering Optimism Retro Funding S8 DevTooling payouts (`seed/source_manifest.json`) | All | PROPOSED (Seeded in M1) |
| `DEC-07` | JSON-first persistence for MVP | Use canonical versioned `bundle.json` + raw file snapshots before introducing PostgreSQL | All | PROPOSED |
| `DEC-08` | `OP` vs Superfluid `OPx` asset accounting | Keep `OP` (`0x4200...0042`) and `OPx` (`0x1828...cdb4`) distinct by `asset_id` in `Transfer`, and prevent double-counting when a recipient Safe unwraps `OPx -> OP` | Members 2, 3, 4 | PROPOSED (Discovered in M1) |

## 2. Environment & Credential Status

- `GITHUB_TOKEN`: Not set in local environment yet (verified unauthenticated GitHub REST limit is `60` requests/hour per IP; sufficient for Module 1 inspection, token recommended before Module 5 bulk contributor pagination).
- `OPTIMISM_RPC_URL` / `RPC_URL`: Public Optimism endpoint (`https://mainnet.optimism.io`) and Optimism Blockscout v2 REST API (`https://explorer.optimism.io/api/v2`, canonical `301` target of `optimism.blockscout.com`) were verified live without private keys.
- `deps.dev` indexing lag: Latest releases (`viem@2.58.10`, `hardhat@3.24.0`, `wagmi@3.7.12`) currently return empty `nodes: []` on `deps.dev`; `seed/registry.json` pins graph-complete versions (`viem@2.21.0`, `hardhat@2.22.17`, `wagmi@2.14.11`) for coordination with Member 2.
- No secrets or `.env` files are committed to Git.
