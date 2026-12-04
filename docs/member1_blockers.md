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
| `DEC-06` | Snapshot `as_of` & 12-month window | Propose fixed `as_of` and trailing 12-month window aligned with the selected real grant round in Module 1 | All | PROPOSED |
| `DEC-07` | JSON-first persistence for MVP | Use canonical versioned `bundle.json` + raw file snapshots before introducing PostgreSQL | All | PROPOSED |

## 2. Environment & Credential Status

- `GITHUB_TOKEN`: Not set in local environment yet (unauthenticated GitHub REST limit is 60 requests/hour per IP; sufficient for targeted Module 1 inspection, token recommended before Module 5 bulk ingestion).
- `OPTIMISM_RPC_URL` / `RPC_URL`: Public Optimism endpoint (`https://mainnet.optimism.io`) and Optimism Blockscout v2 REST API (`https://optimism.blockscout.com/api/v2`) are publicly reachable without private keys; dedicated RPC key recommended for Module 4 rate stability.
- No secrets or `.env` files are committed to Git.
