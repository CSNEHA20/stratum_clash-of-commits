# STRATUM | Member 1 — Modular Execution Plan

**Problem statement:** PS-BLK-03 · Transaction Archaeology  
**Owner:** Sneha — Evidence & Data Engine  
**Features:** Money Tracker + Evidence Verification  
**Purpose:** Copy-paste execution prompts that lead to a tested, reproducible module ready for integration into STRATUM.  
**Baseline:** `STRATUM_PS03_Project_Plan.md`, especially §§5, 7–9, 11, 13–14, 16–17.  
**Scope:** Hackathon MVP; a real, frozen evidence snapshot, not a production live ingestion service.

---

## 1. What you are delivering

Member 1 is the financial detective of STRATUM. Your software collects public grant records, blockchain payments, wallet ownership evidence, repository and package data; connects the records without inventing relationships; and produces evidence-linked funding amounts that other members can use.

Your end product is **a runnable Python evidence pipeline, a real-data evidence bundle, a funding attribution ledger, and an evidence lookup interface**. It is not just a research document or a list of URLs. Member 2 owns graph analysis and risk scoring, Member 3 owns simulation and allocation, and Member 4 owns the public API, UI, reports and deployment. You supply the evidence and the reusable functions behind their features.

```mermaid
flowchart TD
    A[Public grant records] --> E[Raw evidence snapshots]
    B[Blockchain explorer and RPC] --> E
    C[GitHub] --> E
    D[deps.dev] --> E
    E --> F[Normalize and resolve entities]
    F --> G[Verify transactions, ownership and funding purpose]
    G --> H[Build labeled edges and attribution ledger]
    H --> I[Funding intervals and trace paths]
    I --> J[Member 2: risk inputs]
    I --> K[Member 3: funding context via Member 2]
    I --> L[Member 4: explorer and report evidence]
```

### Final acceptance targets

| Deliverable | Required result |
|---|---|
| Seeded ecosystem | One npm-oriented ecosystem; 15–25 packages coordinated with Member 2 |
| Grant records | One actual grant round, with public recipients and amounts where available |
| Wallet seed | Target 5–10 wallets with documented ownership; explicitly disclose any shortfall |
| Blockchain transactions | Real chain, transaction hash, transfer details, block/time and source evidence |
| End-to-end trace | At least one documented funder → treasury/recipient → funded project path; show contributor payments only if supported |
| Verification | Independent transaction, ownership and funding-purpose labels, weakest-link propagation |
| Attribution | Grant-level ledger, transfer deduplication, flow conservation, flagged conflicts and split assumptions |
| Risk inputs | Attributed funding bounds and unknowns, package/repository IDs, dependency and contributor observations |
| Reports support | Evidence lookup returning raw records, URLs, labels, timestamps and hashes |
| Reproducibility | Same frozen input snapshot and methodology version produce identical canonical outputs |
| Handoff | Versioned JSON bundle, schemas, tests, command instructions, known limitations and a demo trace |

**Do not substitute sample data for real evidence.** Synthetic fixtures are required for tests but must remain separate from the real-data bundle. If a target cannot be met, preserve the verified subset and publish the shortfall. A working pipeline with no real funding trace is not a completed hackathon deliverable.

## 2. Build approach and tooling

Use Python 3.12, Pydantic v2, HTTPX, tenacity, web3.py, pytest, and optionally PostgreSQL for persistence. Start with local JSON/JSONL snapshots and a simple evidence index to minimize setup; add PostgreSQL only if the team agrees it is necessary. GitHub and blockchain API credentials belong in environment variables; never commit them. Do not build a wallet, smart contract, payment system, risk algorithm or frontend in Member 1's scope.

The original plan mentions scheduled ingestion and PostgreSQL; for the hackathon its explicit static-snapshot scope takes priority. JSON-first persistence, CLI names and contract extensions below are proposed implementation choices, not facts already agreed by the team. Confirm them in Module 0.

### Proposed repository structure

```text
STRATUM/
  evidence/
    __init__.py
    cli.py
    config.py
    snapshots.py
    connectors/
      grants.py
      blockchain.py
      github_data.py
      deps_dev.py
    normalize.py
    entities.py
    transaction_verification.py
    wallet_verification.py
    funding_verification.py
    provenance.py
    attribution.py
    trace.py
    export.py
    tests/
      fixtures/                 # clearly synthetic or recorded public fixtures
  schemas/                     # shared, versioned contracts; coordinate changes
  seed/
    registry.json
    source_manifest.json
  data/
    snapshots/<snapshot_id>/   # frozen raw public responses and metadata
    processed/<snapshot_id>/   # normalized records and final bundle
  docs/
    member1_sources.md
    member1_methodology.md
    member1_validation.md
    member1_handoff.md
    member1_blockers.md
  .env.example
  pyproject.toml                # or team-approved dependency file
  README.md
```

Do not overwrite another member's files. If the repository already uses different names or conventions, adapt rather than scaffold a second application. Keep large raw files outside Git when appropriate; publish a documented, accessible snapshot artifact with checksums and licensing information. Keep secrets and private data out of all snapshots.

## 3. Execution order

| Module | What it builds | Depends on | Gate |
|---|---|---|---|
| 0 | Contracts, repository and test scaffold | None | Shared IDs/schema agreed |
| 1 | Real-data source and seed selection | 0 | One independently checkable trace candidate |
| 2 | Raw snapshot infrastructure | 0 | Hash and offline replay tests pass |
| 3 | Grant records ingestion | 1, 2 | Real grant records with evidence |
| 4 | Blockchain ingestion and transaction verification | 1, 2 | Real transfer verified against chain |
| 5 | GitHub and dependency ingestion | 1, 2 | Package/repo and contributor observations |
| 6 | Entity resolution and ownership verification | 3–5 | Documented wallet/project identities |
| 7 | Funding links and provenance | 3, 4, 6 | Labeled edges, uncertainty explicit |
| 8 | Attribution and flow conservation | 7 | No duplicate or inflated funding |
| 9 | Trace, evidence lookup and export | 5, 8 | Consumer-ready evidence bundle |
| 10 | End-to-end tests, handoff and demo | 9 | Repeatable real trace and signed-off contracts |

Modules 1 and 2 can be worked on in parallel. Modules 3, 4 and 5 can also run in parallel once the snapshot layer exists. Begin with one complete trail, then expand to the target seed size. **Do not execute all prompts in one agent session without checkpoints.**

---

## 4. How to use the prompts

Open the shared repository in your coding agent (Codex, Claude Code, Cursor, or equivalent). Put the original STRATUM plan and this document in the agent's accessible workspace. Use the following master prompt once per new session, followed by **one module prompt at a time**. The prompts instruct an agent to perform work, not merely describe what code could be written.

### Master prompt — paste first

```text
You are the implementation engineer for STRATUM PS-BLK-03, Member 1:
Money Tracker and Evidence Verification. Read STRATUM_PS03_Project_Plan.md
and STRATUM_Member_1_Modular_Execution_Plan.md. Follow original sections 5,
7–9, 11, 13–14, 16–17. Preserve the team's architecture and respect module
ownership. Implement only the module I give you next.

Before editing, inspect the repository, existing schemas, tests and Git status.
Reuse existing conventions. Do not overwrite teammate changes or silently change
shared contracts. If a contract change is required, propose and document it;
coordinate with the team. Use a feature branch if the shared repo allows it.

Work directly in the repository: implement runnable code, add tests, execute
relevant commands, and inspect the output. Never claim a test or external API
request passed if you did not run it. If network, credentials, licensing or
source availability block a task, record the precise blocker and implement an
offline fixture test if possible. Do not mark live-data acceptance complete.
Use actual official public sources; never fabricate wallet addresses, hashes,
grant amounts, repo relationships or evidence URLs. Do not promote guesses to
verified facts. Do not expose secrets or sign/send blockchain transactions.

Separate raw source data, normalized facts, documented claims and assumptions.
Unknown funding is null, never zero. Preserve units, chain identity, time period,
source references and method version. Verify transaction execution, wallet
ownership and funding purpose independently. Do not count internal movements
of already attributed money as new funding. Keep synthetic fixtures isolated.

At the end of this module output:
1. Files added or modified and their purpose.
2. Commands actually run and observed results (including failures).
3. Sample output with explicit real/fixture status.
4. Contract changes, assumptions, blockers and remaining acceptance checks.
5. A short next-module handoff and the Git diff summary.
Stop at the module boundary. Do not implement later modules speculatively.
```

### Shared contracts — agree before implementation

Retain the original `Entity`, `Edge`, `Metric`, `Allocation` contract names. Member 1 owns entity/edge evidence and funding inputs; do not generate Members 2/3's metrics or allocations. The following additions resolve missing fields in the baseline and are proposals for Module 0 review.

| Record | Required fields (minimum) |
|---|---|
| Entity | `id`, `type`, `canonical_name`, `ecosystem`; optional aliases, chain/address, repo URL, package name/version, evidence IDs |
| Evidence | `evidence_id`, `source_url`, `source_type`, `snapshot_id`, `raw_path`, `raw_sha256`, `fetched_at`, `record_locator`, `observed_at` (nullable), `method_version` |
| Grant | `grant_id`, `program_id`, `round_id`, `recipient_id`, `project_ids`, `awarded_amount`, `paid_amount` (nullable), `currency`, `status`, `award_date`, `payment_date` (nullable), `evidence_ids` |
| Transfer | `transfer_id`, `chain_id`, `tx_hash`, `event_index` or trace locator, `asset_id`, `from_address`, `to_address`, `amount_raw`, `decimals`, `amount`, `block_number`, `block_hash`, `timestamp`, `execution_status`, `evidence_ids` |
| Edge | Original `source_id`, `target_id`, `relation`, `amount` (nullable), `transaction_label`, `ownership_label`, `funding_label`, derived `overall_label`, `evidence_url`, `observed_at`; add `edge_id`, `evidence_ids`, `tx_hash` (nullable), `transfer_ids`, asset/currency, bounds, flags, `method_version` |
| Funding ledger | `attribution_id`, `grant_id`, `project_id`, `package_id` (nullable), `asset_id`, `period`, `confirmed_amount`, `inferred_amount` (nullable), `value_low`, `value_high` (nullable), `transfer_ids`, `evidence_ids`, confidence, split/conflict flags |
| Package observation | `package_id`, `ecosystem`, `name`, `version`, `repository_id` (nullable), dependency edges, contributor/release observations, dates, source IDs, data completeness |
| Funding input | `package_id`, `period_start`, `period_end`, `currency`, `value_low`, `value_high`, `known_attributed_amount` (nullable), `status`, confidence, evidence IDs, ledger IDs, `method_version`, `inputs_hash` |

Money must use integer smallest units or decimal strings, never binary floats for accounting. Include chain ID and asset identity (token contract or native asset). ERC-20 decimals must come from a credible source. Do not sum ETH, OP, USDC or USD without an agreed conversion method and recorded rate/date/source; otherwise export per-asset totals. Stablecoins are not silently equated to USD. Do not treat a grant's promised amount as paid. Use UTC dates and define the trailing-12-month window with a fixed `as_of` date.

### Label semantics

- Transaction: `ON_CHAIN_VERIFIED` or `UNVERIFIED`. The former requires a successful matching chain transaction/transfer and evidence, not just a hash string.
- Ownership: `OWNERSHIP_VERIFIED`, `DOCUMENTED`, `INFERRED`, `UNKNOWN`. A published address generally documents ownership; a valid signed identity claim may justify stronger verification. Safe signer lists alone do not prove legal ownership.
- Funding purpose: `DOCUMENTED`, `INFERRED`, `UNKNOWN`. A transfer alone is not evidence of purpose.
- Normalize applicable states to the order `UNKNOWN < INFERRED < DOCUMENTED < VERIFIED`; unverified transaction maps to unknown. The overall funding-claim label is the minimum of its three dimensions. Propagate the weakest relevant evidence label to any derived claim.
- **Proposed clarification:** non-financial edges (e.g. `depends_on`) should use their relevant source confidence and mark irrelevant verification dimensions as `NOT_APPLICABLE` (or null plus explicit applicability). Do not downgrade every dependency edge just because it has no transaction hash. Agree this extension with Member 2. Never use N/A to bypass a required dimension of a financial claim.
- When no trustworthy funding record exists, observed funding is null, not zero. When only a lower bound is known, the upper bound may be null (unknown/unbounded); do not invent a finite ceiling. Confirm this nullable-bound extension with Member 2 and Member 4. The interval describes documented/attributable evidence, not necessarily all real funding in the world.

---

## 5. Module 0 — Shared foundation and contracts

**Objective:** Make the project runnable and prevent integration problems before any data collection.

**Deliverables:** repo scaffold, versioned Pydantic/JSON contracts, `.env.example`, test setup, fixture bundle, agreed stable identifiers.

### Execution prompt

```text
Implement Module 0: STRATUM Member 1 foundation.
Inspect the existing shared repository and original project plan. Create only
missing Member 1 directories and dependencies; do not replace team config.
Propose a contract v1 for Entity, Evidence, Grant, Transfer, Edge,
FundingLedger, PackageObservation and FundingInput based on this plan.
Export JSON Schema and document how the other members will consume it.
Resolve the existing transaction-hash field omission and inconsistent VERIFIED
versus ON_CHAIN_VERIFIED naming using explicit aliases/migration notes, not
silent changes. Agree a stable ID strategy: chain + address, chain + tx + event
locator, canonical ecosystem/package/version, canonical repository, grant ID.
Preserve distinct grants and separate transfers from funding-purpose edges.
Provide strict validation of money, currency, dates, enum states and evidence
references. Define null and interval semantics, N/A applicability and evidence
confidence rules as proposals if not yet approved by teammates.
Create config that loads environment variables without logging credentials.
Create a minimal CLI entry point and synthetic fixture records that demonstrate
a documented grant, a real-shaped but explicitly fake transfer, a missing
ownership case and unknown funding. Label every fixture synthetic; use no
invented public source as genuine evidence.
Add pytest tests for invalid verified edge without tx hash, null funding,
invalid intervals, invalid money and ID collisions. Run the tests. Document
pending team decisions in docs/member1_blockers.md and provide fixture JSON to
Members 2 and 4 for parallel work. Do not make any real-data claims yet.
```

**Pass gate:** contracts parse valid fixtures, reject invalid ones, and teammate-facing IDs and shapes are ready for review. Do not proceed with incompatible shared changes until the team agrees.

## 6. Module 1 — Research and select the real seed dataset

**Objective:** Find a real financial story before investing in the rest of the pipeline.

**Deliverables:** `seed/registry.json`, `seed/source_manifest.json`, `docs/member1_sources.md`.

### Execution prompt

```text
Implement Module 1: real seed research for STRATUM Member 1.
Use available web/API access to inspect official public records from candidates
such as Gitcoin, Optimism Retro Funding, Octant or Protocol Guild. These are
candidate sources, not a requirement to use all four. Check current docs,
chain, funding asset, grant round recipient records, ownership documentation,
project/repository links, API access and data license/terms. Record actual
source URLs, record locators and dates accessed. Never invent sources or IDs.
Compare candidates on the ability to tie a grant recipient to an independently
checkable blockchain payout and a real npm package/repository. Prioritize a
round with one complete documented trail. Use a clear distinction between
award and payout; do not pick a round solely because it has large amounts.
Create a candidate trace for at least one grant: official grant record, funder
identity, published wallet evidence, chain and transaction hash/event, recipient
identity, explicit funding purpose and project repository/package mapping.
For each link record what it proves, what it does not prove and its preliminary
confidence. If no contributor-level payment is documented, stop at the funded
project and explicitly flag the missing hop. Do not force a direct treasury hop.
Expand the registry toward 5–10 documented wallets and 15–25 packages in the
same ecosystem, in coordination with Member 2. Include package versions and
which are actual grant recipients vs dependencies only. Dependencies must not
inherit the grant recipient's funding automatically.
Write a source feasibility matrix with access, license, rate limits (verified
or unknown), completeness and blockers. Set a fixed snapshot as_of and trailing
12-month window with the team. If source access is blocked, deliver a precise
research checklist with links that were actually accessible, and mark the real
trace gate incomplete. If no defensible seed exists, recommend a narrower
scope or alternative grant round based on evidence rather than fabrication.
```

**Pass gate:** a human can independently open the sources and follow at least one candidate grant-to-project trail. The full verification takes place in later modules. If this gate fails, continue fixture development but prioritize finding usable real data.

## 7. Module 2 — Immutable raw evidence snapshots

**Objective:** Every claim can be traced back to the actual source response captured at a known time.

**Deliverables:** `snapshots.py`, HTTP client utilities, manifest, hash checks, offline replay tests.

### Execution prompt

```text
Implement Module 2: raw snapshot and reproducible ingestion infrastructure.
Create a reusable HTTP client using httpx and bounded retry/backoff for
transient failures and rate limiting. Respect Retry-After when present; use
explicit timeouts and pagination limits. Do not retry permanent errors forever.
Keep response caching explicit. Save raw response bytes (or an approved,
documented public-data projection if raw retention is not permitted) before
normalization. Store sanitized request identity, source URL, response status,
fetched_at UTC, content type, raw relative path and SHA-256 of stored bytes.
Do not store Authorization headers, API keys, signed URLs or private data.
If redaction/projection changes the bytes, identify exactly what is hashed.
Use a fixed snapshot_id, manifest and deterministic record IDs; prevent accidental
overwrites of a frozen snapshot. Detect corrupted content by recalculating hashes.
Provide live-fetch and offline-replay entry points; offline replay must never
make network requests. Handle partial/failed fetches as explicit status records,
not empty successful results. Add source record locators (JSON pointer, row key
or equivalent) so evidence IDs resolve to exact original rows.
Test hash tampering, repeat replay, pagination limits, rate limiting, redaction,
missing snapshot files and explicit network-disabled execution. Use fixtures.
Provide CLI examples and ensure secrets are excluded from Git. No connector
should implement a separate incompatible snapshot format.
```

**Pass gate:** repeated offline reads reproduce the same content and manifest checks; corrupted snapshots fail validation.

## 8. Module 3 — Grant records connector

**Objective:** Import official grant promises, recipient identities and payment information without treating them as equivalent.

**Deliverables:** `connectors/grants.py`, normalized grant records, evidence references, parser tests.

### Execution prompt

```text
Implement Module 3: grant ingestion for the selected real grant round.
Inspect the source manifest and current official dataset/API structure before
writing parser code. Implement a source-specific adapter, not a speculative
universal scraper. Support public CSV/JSON exports or approved manual seed
records when the official source lacks an API. Every manually entered value
must cite the exact public source and record locator. Snapshot the source via
Module 2 before normalization.
Normalize program, round, grant identifier, recipient, project links, award
amount and currency, separately documented paid amount, status, relevant dates
and payment references if available. Preserve original identifiers and distinguish
approved, allocated, paid, pending and unknown states. Preserve multiple payout
references and grant revisions without silently counting them twice. Do not
infer paid amount from award amount or use a missing amount as zero.
Handle missing recipient IDs, conflicting dates, repeated rows, partial payments,
multiple currencies and malformed amounts. Put uncertain project mappings into
a review queue. Output normalized grants and explicit funding-purpose source
claims for later verification; do not create verified transfer claims here.
Run fixture tests and, if access is available, ingest the real seed round.
Report record counts, excluded rows, source hashes, field completeness and one
real record with its evidence IDs. If blocked, report the actual reason and
keep fixtures distinct from the real export.
```

**Pass gate:** real normalized records can be tied to exact official grant rows, with award/payment status separate.

## 9. Module 4 — Blockchain connector and transaction verification

**Objective:** Prove the actual movement of funds between blockchain addresses.

**Deliverables:** `connectors/blockchain.py`, `transaction_verification.py`, normalized transfers, chain proof and tests.

### Execution prompt

```text
Implement Module 4: blockchain ingestion and transaction execution verification.
Use only the selected chain and asset types needed by the real seed. Confirm
current official Blockscout/explorer API and RPC documentation; configure chain
ID, explorer base URL, RPC URL and API keys through environment variables.
Fetch selected wallet transfer history with bounded pagination or targeted
transaction hashes from the grant records. Capture raw responses via Module 2.
For each candidate transfer, independently fetch the transaction and receipt
from the correct chain RPC, check chain identity, transaction hash, successful
execution and block reference. For ERC-20 transfers decode the receipt Transfer
event, match the token contract, from, to, event index and raw amount. Record
verified decimals/source and preserve exact integer units. For native transfers
verify top-level from/to/value and successful receipt. For internal calls,
require a supported trace source and explicit trace locator; if not supported,
flag them instead of treating top-level transaction value as internal payment.
Record block hash, timestamp, chain finality/confirmation policy, asset ID,
transaction hash and event/trace locator. Deduplicate by chain + tx + event/trace
locator, not tx hash alone. A single tx can contain multiple transfers. If chain
receipt, token or amount does not match, return UNVERIFIED with reason; a hash
string or explorer label by itself does not establish verification. Do not infer
wallet ownership or grant purpose here. Keep network fees separate from funding.
Test failed receipts, wrong chain, wrong recipient/amount/token, duplicate logs,
multiple logs in one transaction, missing decimals and unavailable RPC. If
possible verify the actual seed payout against real RPC and retain its proof
sources. No wallet signing, sending transactions, or private keys are needed.
```

**Pass gate:** at least one actual payout transfer matches the chain evidence. An unsupported transfer type must not be promoted to verified.

## 10. Module 5 — GitHub and deps.dev connectors

**Objective:** Give Member 2 reliable software and contributor observations that connect to the same funded projects.

**Deliverables:** `connectors/github_data.py`, `connectors/deps_dev.py`, package/repository records, dependency edges and contributor observations.

### Execution prompt

```text
Implement Module 5: software metadata ingestion for Member 2.
Use the agreed package names and explicit versions. Check current official
GitHub REST/GraphQL and deps.dev API docs for supported endpoints. Do not assume
an endpoint exposes complete reverse dependencies or private permissions.
Snapshot the public source responses with Module 2. For deps.dev, collect
version-specific dependency nodes/edges and available dependent counts; mark
scope, direction, direct/transitive status when supported, and whether data
is sampled or complete. Preserve repository links from credible metadata.
For GitHub, collect repository canonical ID/URL, releases and available public
contributor, commit or merged-change observations within the fixed period.
Paginate responsibly. Record truncation and dates. Treat contributors as
contributors, not necessarily maintainers or release-capable owners. If public
merge permissions or release rights are unavailable, export null/unknown.
Normalize package-to-repository relationships with explicit evidence. Do not
assume every package in one monorepo receives the same grant. Provide unresolved
mappings for human review. Export edge direction as consumer DEPENDS_ON library,
and agree with Member 2 on interpretation and graph traversal conventions.
Test npm scoped names, version ambiguity, repo renames, duplicate observations,
private/missing metadata, pagination and incomplete dependency coverage.
Produce a real seeded package dataset if access is available. Document observed
counts and limitations. Do not calculate criticality, bus factor or funding-gap
scores; those belong to Member 2.
```

**Pass gate:** Member 2 can consume stable package/repository IDs and evidence-backed observations; unavailable fields are explicitly unknown.

## 11. Module 6 — Entity resolution and wallet ownership

**Objective:** Establish which address belongs to which entity, and which grant recipient corresponds to which software project.

**Deliverables:** `entities.py`, `wallet_verification.py`, entity registry, ownership edges, manual review queue.

### Execution prompt

```text
Implement Module 6: entity resolution and wallet ownership verification.
Read the normalized grants, transfers, software observations and seed registry.
Create canonical entities and aliases with stable IDs. Normalize chain-specific
wallet addresses and repository identifiers; preserve original values. Never
merge distinct organizations or projects only because they share a name or
wallet. Support multiple wallets per entity and time-bounded ownership claims.
Use official published addresses, documented public governance records, public
Safe owner data where relevant, or existing verifiable signed identity claims.
For signed claims, verify the message, address and referenced identity; do not
request private keys or create new signatures. A Safe signer list alone is not
proof of the legal entity's ownership. Explorer labels and heuristic similarity
are not strong verification; record their limited confidence.
Output ownership states OWNERSHIP_VERIFIED, DOCUMENTED, INFERRED, UNKNOWN,
with source evidence IDs, effective dates, reason and reviewer if manual.
Resolve grant recipient -> project -> repo -> package links independently.
Keep ambiguous mappings in a review queue and preserve disagreements. Build
owns/develops relations with appropriate evidence applicability. Do not label
funding as confirmed purely because a recipient controls a wallet.
Add tests for conflicting ownership claims, case normalization, same address on
different chains, common names, missing sources and reused wallet addresses.
Populate the real registry toward the documented wallet target; report actual
counts rather than pretending a target was reached. Provide one independently
reviewable ownership example and unresolved cases for Member 2/4.
```

**Pass gate:** documented entity mappings are distinguishable from inferred and unknown mappings; no ownership upgrade occurs without evidence.

## 12. Module 7 — Funding-purpose verification and provenance

**Objective:** Link the actual payment to the project it supports and calculate the confidence of each claim.

**Deliverables:** `funding_verification.py`, `provenance.py`, labeled evidence edges, propagation tests.

### Execution prompt

```text
Implement Module 7: independent funding-purpose verification and provenance.
Join normalized grant records, verified transfers, ownership claims and project
mappings only using explicit matching evidence. Check round, recipient, chain,
asset, payout references, amount and time; treat amount/date similarity alone
as an inferred relationship, not documented purpose. Support many payouts per
grant and one payout containing several explicitly documented grant allocations.
Keep transfer facts separate from grant-to-project funds edges. Store three
independent labels per financial claim: transaction, ownership and funding
purpose. Map their states to UNKNOWN < INFERRED < DOCUMENTED < VERIFIED and
compute overall confidence using the weakest applicable dimension. For a
multi-edge funding path use the weakest relevant edge; preserve the underlying
labels rather than replacing them with the aggregate. Required missing evidence
must not be ignored. For non-financial edges apply the team-approved N/A rule.
Each edge must include evidence IDs, source URLs, observed_at, method_version,
relevant tx_hash/transfer IDs, and an explanation of each label. Reject verified
transaction states without matching chain proof. Preserve separate grant award
claims even when no payout can be verified; do not convert awards to cash received.
Implement a pure function that propagates confidence across the actual supporting
claims used in a derived value, and another returning conservative and generous
attribution candidates, without assigning artificial confidence percentages.
Test all label combinations, weakest-link propagation, conflicting evidence,
verified transfer with unknown purpose, documented grant with unverified payout,
missing ownership, and non-financial edge handling. Use the real seed to build
one fully labeled trail and one genuinely uncertain example if available.
If no real uncertain example exists, use a separately marked test fixture.
```

**Pass gate:** a verified transaction with unknown project purpose remains unknown as a funding claim; a documented path retains independently inspectable evidence for each dimension.

## 13. Module 8 — Funding attribution ledger and flow conservation

**Objective:** Calculate how much funding is attributable to a project without counting the same money twice.

**Deliverables:** `attribution.py`, grant-level ledger, reconciliation output, package funding inputs and tests.

### Execution prompt

```text
Implement Module 8: deterministic grant-level attribution and flow conservation.
Read labeled funding links, transfers and grants. Follow original plan section 7.
Count each eligible paid grant allocation once, not each treasury hop. Maintain
unique attribution IDs and ledger ownership of transfer/allocation slices. A
transfer must not be assigned independently to multiple funding sources; if a
batch payout is demonstrably split, allocate non-overlapping documented slices
whose total never exceeds the original transfer. Reject unsupported overlaps.
Implement conservation per asset, grant/path and hop using exact Decimal or
integer units. Prevent downstream transfers from adding to total external
funding. Do not claim fungible pooled balances prove particular onward payment
provenance; mark unsupported path continuity inferred or unknown. Handle
partial payment, refunds/reversals (where evidenced), duplicate rows, repeated
transactions, ambiguous splits and conflicting records. Do not use a max/min
shortcut to silently reconcile conflicts; preserve them with explicit reasons.
Apply documented grant shares first. If project shares are not documented,
produce an explicitly labeled equal-split scenario only, not confirmed funding.
Do not split a project's funding among packages without a defensible allocation
basis. Report project-only funding separately if package-level attribution is
unknown. Prevent double counting across project and package rollups.
Follow the original source hierarchy for funding-purpose conflicts, but do not
let a published award override actual chain evidence of cash transfer. Preserve
award, received and attributable amounts separately. Treat missing records as
unknown. Compute conservative and generous bounds for the observed attributable
funding; if the upper bound cannot be established, export null rather than
inventing it. Do not imply these bounds cover all undisclosed funding.
Use fixed as_of, trailing-12-month dates, original currencies and agreed FX policy.
Generate funding input records for Member 2 with value_low, value_high, status,
confidence, source IDs, ledger IDs, method_version and inputs_hash. Exclude
records that cannot be safely aggregated from a numerical funding coverage
input; let Member 2 apply the agreed insufficient-data rule.
Add known-answer and property tests: $100 entering and $60 passing onward
must not become $160 funded; $40/$60 split sums to $100; $110 attributed from
$100 must fail; duplicate input does not change totals; two independent grants
remain separate; unknown stays null; currencies never sum silently; out-of-period
payouts are excluded; inferred-only allocations do not enter confirmed totals.
Run the actual seed reconciliation and export a readable audit of included,
excluded and disputed records. Document any modeling limitations.
```

**Pass gate:** the ledger passes all conservation and deduplication tests, and every attributable amount is linked to underlying evidence. It must fail loudly on over-attribution.

### Manual example for the team (synthetic test only)

| Event | Amount | Treatment |
|---|---:|---|
| Grant A paid to treasury | $100 | External payment, candidate for attribution |
| Treasury pays contributor | $60 | Path evidence; not new funding |
| Treasury retains balance | $40 | Not an additional payment |
| Documented grant allocation to Project X | $100 | Count once, if the evidence supports attribution to X |
| Total attributable grant | $100 | Never $160 or $200 |

If the grant document specifies only $60 for Project X and leaves the rest unspecified, only the supported allocation enters the confirmed project amount. Do not assume a treasury balance is still earmarked for the project.

## 14. Module 9 — Money trace, evidence lookup and export

**Objective:** Convert the verified pipeline into reusable data and functions that the product can consume.

**Deliverables:** `trace.py`, `export.py`, evidence index, bundle schema, CLI, integration fixtures.

### Execution prompt

```text
Implement Module 9: trace queries, evidence lookup and consumer exports.
Use existing team schemas and produce a deterministic bundle with entities,
edges, grants, transfers, funding_ledger, package_observations, funding_inputs,
evidence_index, trace_examples, conflicts, limitations and snapshot manifest.
Include schema_version, method_version, snapshot_id, as_of, currency policy,
source completeness and synthetic/real dataset status. Sort records by stable
IDs and canonicalize JSON; hash canonical bytes. Keep transient runtime metadata
outside reproducibility hashes. Preserve source fetch times from the snapshot.
Implement reusable pure/local functions for get_evidence(evidence_id),
get_claim_evidence(edge_id or attribution_id), get_funding_input(package_id),
and get_grant_trace(grant_id). Use an index to resolve any claim/amount back to
its underlying raw rows and labels in one logical lookup. Validate foreign keys
and return explicit not-found or incomplete states. Do not fabricate a path if
one is missing, or treat a graph path itself as proof of funding purpose.
Trace output must distinguish confirmed transfers, ownership claims, documented
funding links, inferred hops and missing hops. Supply a human-readable demo
trace with clickable public source URLs and exact chain/transaction references.
Export separate teammate-facing examples: Member 2 funding + dependency
observations; Member 4 entities/edges/evidence/trace with label reasons; Member
3 gets funding context through Member 2. Align IDs with their code. Document
function signatures and payloads; Member 4 owns FastAPI and public endpoints.
Add JSON Schema validation, canonical export hashing, referential-integrity
checks and offline evidence-lookup tests. Verify that every real-data claim has
resolvable evidence and that each published evidence file matches its stored
hash. If raw data cannot legally be redistributed, clearly document accessible
source/approved projection and the reproducibility limitation.
```

**Pass gate:** another teammate can load the bundle and retrieve a full trace and underlying evidence without knowing how the ingestion pipeline works.

### Proposed consumer interface (agree with Member 4)

| Local function | Result |
|---|---|
| `get_grant_trace(grant_id)` | Ordered nodes/edges, amounts, independent labels, gaps and supporting evidence IDs |
| `get_evidence(evidence_id)` | Source URL, raw locator, snapshot hash and observation metadata |
| `get_claim_evidence(claim_id)` | All contributing evidence records, labels, method version and flags |
| `get_funding_input(package_id)` | Period, currency, attributable funding bounds or unknown, evidence and ledger IDs |
| `load_bundle(path)` | Validated consumer-ready snapshot |

Member 4 may wrap these in API routes such as `/api/grants/{id}/trace` and `/api/evidence/{id}`. These routes are suggestions, not part of Member 1's required backend work.

### Sample bundle structure (schema illustration, not real data)

```json
{
  "schema_version": "1.0.0",
  "method_version": "evidence-v1",
  "snapshot_id": "synthetic-test-fixture",
  "dataset_status": "SYNTHETIC",
  "entities": [],
  "edges": [],
  "grants": [],
  "transfers": [],
  "funding_ledger": [],
  "package_observations": [],
  "funding_inputs": [],
  "evidence_index": [],
  "trace_examples": [],
  "conflicts": [],
  "limitations": []
}
```

## 15. Module 10 — Final integration, validation and handoff

**Objective:** Deliver the completed Member 1 system and verify that it works without network access during the demo.

**Deliverables:** frozen evidence bundle, test results, real trace walkthrough, reproducibility proof, handoff document, limitations list.

### Execution prompt

```text
Implement Module 10: STRATUM Member 1 final validation and integration.
Inspect all prior modules, original requirements and team contracts. Do not
replace verified real evidence with sample rows to make tests or UI pass.
Provide one documented command sequence for a clean install, live acquisition
(if permitted), offline replay, export and evidence lookup. Use actual commands
that exist in the repository. Run all Member 1 unit/contract/integration tests.
Create a real-data smoke test separate from synthetic tests. Validate the frozen
manifest, source hashes, transfer proofs, entity links, label logic, ledger
conservation, null handling, date/asset policies and foreign keys. Rebuild from
the identical snapshot twice with networking disabled; compare canonical bundle
SHA-256 and record the result. If a mismatch occurs, isolate nondeterministic
fields rather than hiding the difference.
Manually reconcile one real grant-to-project trace against the original source
records, including awarded vs paid vs attributed amount. Document observed
numbers and whether all required links are supported; show any missing hop
explicitly. Check that the same grant is not counted through multiple hops.
Run contract tests with Member 2 and Member 4's actual inputs if available;
otherwise use their agreed schema and mark real integration pending. Provide
package funding intervals, graph records, evidence lookup and the example trace.
Ensure synthetic fixtures cannot enter the real demo bundle. Scan for secrets,
private data, invalid public URLs and unsupported evidence claims. Review data
licensing before committing snapshots. Do not label a hash as proof of accuracy;
it proves integrity relative to a trusted recorded fingerprint only.
Write docs/member1_handoff.md with architecture, setup, actual run commands,
file locations, schema version, function signatures, expected data counts,
source provenance, actual test outcomes, limitations and outstanding blockers.
Write docs/member1_validation.md with manual reconciliation and reproducibility
results. Update README and record contract/method changes in the team changelog.
Produce a final acceptance checklist with PASS/FAIL/BLOCKED for each criterion.
Only mark PASS when demonstrated. Commit on the agreed feature branch if
permitted; do not merge protected main without reviewer approval. Deliver the
final bundle location and a concise demo walkthrough to the team.
```

**Pass gate:** all critical accounting, evidence and offline replay tests pass; the real trace is independently reviewable; the other members can consume the outputs. Unresolved live-data or integration blockers must be declared, not hidden.

---

## 16. Suggested CLI contract

Agree with the team and implement these command names or document equivalent commands. These are planned interfaces, not claims that a runnable CLI already exists.

```bash
# Setup (adapt to existing dependency management)
python -m venv .venv
# Activate on Windows PowerShell: .\.venv\Scripts\Activate.ps1
# Activate on macOS/Linux: source .venv/bin/activate
python -m pip install -e '.[dev]'

# One-time evidence acquisition; real public sources only
python -m evidence.cli fetch --registry seed/registry.json --snapshot-id demo-v1

# Validate and rebuild without external API calls
python -m evidence.cli validate-snapshot --snapshot-id demo-v1
python -m evidence.cli build --snapshot-id demo-v1 --offline
python -m evidence.cli export --snapshot-id demo-v1 --output data/processed/demo-v1/bundle.json

# Query and test (replace IDs with real IDs from the generated bundle)
python -m evidence.cli trace --snapshot-id demo-v1 --grant-id GRANT_ID
python -m evidence.cli evidence --snapshot-id demo-v1 --evidence-id EVIDENCE_ID
python -m pytest evidence/tests -q
```

Use `.env.example` with placeholder variable names (`GITHUB_TOKEN`, `RPC_URL`, `BLOCKSCOUT_API_KEY` if required). The implementation agent must verify the actual selected APIs and required variables. No secrets in prompts, shell history examples, commits or demo screenshots.

## 17. Final integration handoff

| Recipient | What to hand over | What they should not have to do |
|---|---|---|
| Member 2 — Graph & Risk | `package_observations`, `funding_inputs`, entities/edges, confidence and data completeness | Reconstruct grants or guess wallet identities |
| Member 3 — Simulation & Allocation | Attributed funding inputs and uncertainty via Member 2; evidence IDs for assumptions | Treat unknown funding as zero or derive maintenance costs from transfers |
| Member 4 — Product & Interface | `bundle.json`, schema, trace and evidence functions, lookup examples, source URLs, limitations | Reimplement provenance or financial accounting in the frontend |
| Entire team | Source manifest, raw snapshot or authorized reproduction instructions, tests, methodology, verified demo trace | Rely on uncheckable screenshots or fabricated demo records |

### Integration checklist

- [ ] Same stable project/package IDs across all modules.
- [ ] Same as_of date, currency policy and funding interval semantics.
- [ ] Three independent financial evidence labels visible in the consumer payload.
- [ ] Transaction facts are separate from funding purpose and ownership.
- [ ] Every claim can resolve to source evidence and original row locator.
- [ ] Unknown, partial and inferred funding states are supported by Member 2 and Member 4.
- [ ] Real data and synthetic examples are visually and structurally distinguishable.
- [ ] No cross-team contract changes without review.
- [ ] Report generation can reference the evidence bundle fingerprint without claiming factual accuracy from the hash.
- [ ] Frozen bundle loads with no API credentials or network requests.

## 18. Hackathon time-box and priorities

The actual hackathon duration has not been supplied in this request. The following is a proposed 24-hour Member 1 work budget; scale it to your event window, and coordinate rest and integration checkpoints with the team.

| Elapsed work window | Priority | Milestone |
|---|---|---|
| 0–2 h | P0 | Module 0 contracts and fixture handoff; start Module 1 immediately |
| 2–5 h | P0 | Choose actual source round and validate a candidate funding trail; snapshot layer |
| 5–10 h | P0 | Modules 3–5: grant, chain and software ingestion for flagship trace |
| 10–14 h | P0 | Modules 6–7: resolve entities and independently label evidence |
| 14–18 h | P0 | Module 8: attribution and conservation tests |
| 18–21 h | P0 | Module 9: export and teammate integration |
| 21–24 h | P0 | Module 10: offline replay, real trace and final handoff |

P1 only if time allows: expand the wallet/package seed toward the target, additional real traces, richer connector coverage, database storage. P2/roadmap: scheduled ingestion, multiple chains/ecosystems, automatic ownership workflows and continuous monitoring. Expanding the data volume is not more important than proving one complete trail. The 5–10 wallet and 15–25 package targets remain the original scope; if time forces a reduction, record that as a deviation, not a completed target.

## 19. Final definition of done — Member 1 sign-off

Fill this table with actual observed results after executing Module 10. All rows are initially **NOT RUN**. Do not mark completion based on the existence of code alone.

| Criterion | Required proof | Status |
|---|---|---|
| Real grant round | Official source + exact record locators | PASS (`Optimism Retro Funding S8 DevTooling M7–M11`, `45` grants) |
| Actual payout | Matching chain receipt and transfer details | PASS (`8` Optimism `chain_id=10` transfers verified via RPC receipts) |
| Wallet ownership | Documented evidence for seed set, actual count | PASS (`8` `DOCUMENTED` wallets in `oss-directory` + `1` `INFERRED` delivery Safe) |
| Real software dataset | Versioned package observations + source IDs, actual count | PASS (`20` versioned `npm` packages, `183` total graph edges) |
| Complete flagship trace | Independently inspectable grant-to-project path | PASS (`OpenZeppelin` `25k`, `Ethers.js` `100k`, `Hardhat` `125k`; contributor hop stop flagged) |
| Independent labels | Tested verification states, weakest-link propagation | PASS (`test_module0_contracts.py` & `test_module7_provenance.py`) |
| No double counting | Grant-level accounting and conservation tests | PASS (`test_module8_attribution.py` & `test_module10_real_smoke.py`) |
| Unknown funding handling | Null semantics, no false zero, incomplete-data flags | PASS (`@noble/curves@2.4.0`, `@noble/hashes@2.4.0` -> `UNKNOWN` / `null`) |
| Evidence lookup | Trace claims resolve to raw rows in one logical lookup | PASS (`159/159` `Evidence` records verified against disk SHA-256) |
| Offline reproducibility | Two canonical builds with matching SHA-256 | PASS (`e81689a405761b63c5ddda706fefd02dfd1458348b663a77e10d03dfc58c828c`) |
| Team integration | Contract tests + acceptance from Members 2 and 4 | BLOCKED (Schemas & `demo-v1` payloads exported; awaiting Members 2 & 4 code in repo) |
| Source integrity & limitations | Manifest, source review, reproducibility and privacy checks | PASS (`127/127` raw files verified, `0` secrets, MIT/Apache-2.0/CC-BY-4.0) |

### Minimum demo narrative

1. Open a real grant record and show the amount awarded.
2. Open the actual transaction and demonstrate the paid amount, sender, recipient and successful execution.
3. Show the source proving (or limiting) the wallet ownership claim.
4. Show the record linking the funding purpose to the software project.
5. Inspect the independent labels and overall confidence for the trail.
6. Show the attribution ledger: how the same grant is counted once, not again at each hop.
7. Open the package's funding input and its evidence lookup; show an unknown or incomplete state when warranted.
8. Hand off to Member 2's risk analysis and Member 4's report view.

**The winning result is not the number of transactions collected. It is a single defensible financial story, a reproducible evidence engine, and an auditable dataset that the rest of STRATUM can safely build on.**

---

## 20. Open decisions and known blockers (before execution)

- The real grant round, blockchain network, actual wallets, package versions, and source licenses have not yet been selected or verified by this plan. Module 1 must resolve them with the team.
- API credentials, network access, repository state, and teammate contracts were not tested while writing this document. The prompts instruct the implementation agent to inspect them and log blockers.
- The original contract omits a transaction hash field despite requiring it and uses inconsistent verified-label naming; Module 0 proposes explicit corrections for review.
- Null upper bounds and non-financial label applicability are necessary contract clarifications proposed here; they are not pre-approved changes to the original methodology.
- JSON-first storage, exact CLI functions, stable ID conventions, transfer-slice accounting for documented batch payouts and time-box are proposed implementation details. Agree them before integration.
- Public transactions do not establish ownership or project purpose on their own. Public grant records do not establish complete project funding. A lack of records never establishes that a project is unfunded.
- This document is an execution plan and a set of coding-agent prompts. No pipeline, API calls, seed data verification, code execution tests or actual Member 1 deliverables have been performed merely by creating this plan.

**Start now:** paste the master prompt into your coding agent, then paste Module 0. Share the agreed schema and synthetic fixture with the team as soon as that gate passes, and prioritize Module 1's real evidence trail.
