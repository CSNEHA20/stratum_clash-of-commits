# STRATUM — Member 2 Modular Build Plan

**Owner:** Sneha  
**Problem statement:** PS-BLK-03 — Transaction Archaeology  
**Module:** Graph & Economic Risk Engine  
**Product features:** Dependency Mapper and Funding Gap Detector  
**Execution style:** One module = one prompt = one tested checkpoint  
**Target tools:** Antigravity, Codex, GitHub Copilot and other coding agents  
**Team repository:** https://github.com/joeldeva/Clash-Of-Commits-Team.git  
**Personal repository:** https://github.com/CSNEHA20/clash-of-commits.git  
**Working branch:** `sneha-member2`

> Scope decision: This document covers **Member 2 only**. Member 1's money tracking and wallet verification, Member 3's financial simulator and allocation optimizer, and Member 4's application are separate responsibilities. The requested branch name `sneha - member2` contains spaces, which Git does not allow. Use `sneha-member2` instead. No repositories have been modified or pushed in preparing this plan.

## 1. What we are building

STRATUM helps grant committees discover critical open-source software that may need more maintenance funding.

Member 2 creates the intelligence that answers these questions:

1. Which software packages use other packages?
2. Which packages are important to the selected ecosystem?
3. Does maintenance depend on a small number of people?
4. How much maintenance might cost per year?
5. How much of that cost is covered by documented funding?
6. Which other packages could be exposed if maintenance stops?

Example: Package A uses B. B uses C. If C loses maintenance support, A and B may face increased risk. Your engine finds both packages, measures the dependency exposure, and checks whether the documented funding covers C's estimated maintenance needs. Member 3 estimates remediation costs and recommends how to allocate funds.

```mermaid
flowchart TD
    D[deps.dev and npm registry] --> G[Dependency graph]
    H[GitHub activity] --> R[Maintainer concentration]
    G --> C[Criticality and blast radius]
    H --> M[Maintenance requirement estimate]
    F[Member 1: attributed funding and evidence] --> K[Funding coverage and gap]
    M --> K
    C --> P[Risk components and priority]
    R --> P
    K --> P
    P --> O[Member 3: simulation inputs]
    G --> U[Member 4: graph and dashboard data]
    P --> U
```

## 2. Definition of done

- A pinned snapshot of 15–25 agreed npm seed packages, with actual dependency data and source links. Expand the reachable dependency graph where practical; disclose its bounds. Smaller truthful coverage is acceptable if APIs block collection, but report the shortfall.
- A directed graph of version-specific dependency connections, with named direct and indirect dependents within the snapshot.
- Depth-weighted criticality scores and reproducible calculations.
- Public GitHub maintenance activity, a concentration-based bus-factor proxy, and release-capability information where evidence exists.
- Annual maintenance cost estimates with editable assumptions and ranges.
- Funding coverage and funding gap intervals using Member 1's attributed funding, without double counting or converting unknown values to zero.
- A blast-radius query returning unique potentially exposed packages and paths.
- A risk export and documented interface for Members 3 and 4. Include exposure-model inputs, not an independently implemented Monte Carlo simulator.
- Tests, a reproducible offline demo, a methodology document and a feature branch pushed to both repositories after authorization.

### Out of scope

Do not implement blockchain ingestion, wallet ownership verification, grant attribution, the allocation solver, Monte Carlo simulation, report generation, frontend pages, user accounts or billing. Do not add an LLM, Neo4j or a complex deployment stack just to finish this feature.

## 3. Technical stack and working rules

| Tool | Use |
|---|---|
| Python 3.12 (or team's existing supported Python version) | Main implementation |
| HTTPX | HTTP requests and timeouts |
| deps.dev v3 API | Resolved, version-specific dependency graphs |
| npm Registry | Package metadata and repository links |
| GitHub REST API or team's existing GraphQL client | Public activity, merged pull requests and releases |
| NetworkX | Directed graph, reverse traversal, shortest paths |
| Pydantic | Data validation and shared contracts |
| NumPy | Calculations, only if needed |
| pytest | Offline and deterministic tests |
| JSON | Snapshot and integration exports |
| PostgreSQL | Team integration if already used; not needed for first local demo |

Official references (check actual responses and documentation when implementing):
- https://docs.deps.dev/api/v3/
- https://docs.deps.dev/api/v3alpha/ (experimental; optional aggregate dependent counts, not a full named reverse graph)
- https://registry.npmjs.org/
- https://docs.github.com/en/rest/repos/repos
- https://docs.github.com/en/rest/pulls/pulls
- https://docs.github.com/en/rest/releases/releases
- https://networkx.org/documentation/stable/
- https://git-scm.com/docs/git-check-ref-format

Use public read-only sources. Keep API tokens in environment variables. Never put tokens in code, examples, logs, URLs, snapshots or Git commits. Use an optional `GITHUB_TOKEN` with minimum required access. Do not require a token for offline tests.

## 4. Repository strategy — one clone, two remotes

The team repository is the source of truth. The personal repository receives the same commits and full tracked project tree on your feature branch. Do not create an independent project or copy just the `risk/` directory.

### First setup (new clone only)

```bash
git clone https://github.com/joeldeva/Clash-Of-Commits-Team.git
cd Clash-Of-Commits-Team
git status
git remote -v
git fetch origin
git remote show origin
git check-ref-format --branch sneha-member2
```

Find the team's actual default branch using `git remote show origin`. The example below assumes it is `main`. If it is not, replace `origin/main` with the actual default branch. First check whether `sneha-member2` already exists locally or remotely. If it does, switch to the existing branch (or track the existing remote branch) instead of creating it again.

```bash
git switch -c sneha-member2 origin/main
git remote add personal https://github.com/CSNEHA20/clash-of-commits.git
git fetch personal
git remote -v
git branch --show-current
```

If the workspace is already cloned, inspect existing remotes and branches. Reuse correct remotes. Do not replace a remote, reset a branch, stash or discard uncommitted work without approval. If `personal` already exists with the expected URL, skip the add command. If remote histories differ, do not force-push or merge unrelated histories. Preserve existing personal work; ask before reconciling conflicts. The user must have write access to both repositories.

### Checkpoint after each module

Review changes, run tests, and commit only files you own. The following is an example; substitute actual paths and a descriptive message. Never blindly stage every change in a shared repository.

```bash
git status --short
git diff
# Stage the specific files from this module, for example:
git add risk/ tests/test_risk_graph.py
git diff --cached
git commit -m "feat(risk): build dependency graph"
```

Do not push until you review the changes and authorize the push. When ready, fetch both remotes, check that both accept a fast-forward update and use:

```bash
git push -u origin sneha-member2
git push personal sneha-member2
git rev-parse HEAD
git ls-remote --heads origin sneha-member2
git ls-remote --heads personal sneha-member2
```

The two remote branch hashes must match the local commit. If the second push fails, report which push succeeded. Do not claim the repositories match until verified. Open a pull request from `sneha-member2` into the team's actual default branch. Do not merge the PR yourself unless the team explicitly approves. Never push to either default branch or use force-push. To make your personal default branch display the project, change its default to the feature branch in GitHub settings if desired and authorized; the feature branch already contains the full tracked tree. Sync future team changes through the feature branch with a reviewed merge; no automatic bidirectional mirroring.

## 5. Shared interfaces — agree before coding

The uploaded STRATUM plan defines `Entity`, `Edge`, `Metric` and `Allocation`. Reuse the team's existing schemas if present. Propose extensions in a separate document if needed. Do not silently alter other members' contracts.

### Inputs

| Input | Provider | Minimum fields |
|---|---|---|
| Seed packages | Team jointly | ecosystem, name, pinned version, source URL |
| Resolved dependencies | deps.dev | version keys, nodes, edges, resolution errors |
| Repository activity | GitHub | canonical repo ID, observation window, actors, merged changes, release data, provenance |
| Funding attribution | Member 1 | canonical project/package ID, observation window, currency, attributed funding bounds, completeness status, source references and evidence labels |
| Model assumptions | Member 2 with team | hours, hourly rate, maintenance estimates, depth decay, method version |

Use IDs such as `npm:@noble/hashes@<pinned-version>` for graph nodes, plus a separate package-level ID such as `npm:@noble/hashes` and a verified repo/project mapping. Several versions or packages can map to one repository. Never allocate the same project's full funding to every package in a monorepo. Ask Member 1 for documented shares; otherwise coverage remains unknown or is marked scenario-only.

### Output contract (proposed example, not real data)

```json
{
  "schema_version": "1.0",
  "method_version": "risk-v1",
  "snapshot_id": "fixture-demo",
  "as_of": "2026-01-01T00:00:00Z",
  "scope": "selected_npm_seed_graph",
  "package_id": "npm:example-lib",
  "package_versions": ["1.0.0"],
  "repo_id": null,
  "direct_dependents": 2,
  "indirect_only_dependents": 3,
  "total_unique_dependents": 5,
  "weighted_dependents": 3.5,
  "criticality": {"value_low": 0.8, "value_high": 0.8, "status": "snapshot_only"},
  "bus_factor_proxy": null,
  "release_capable_maintainers": null,
  "maintenance_requirement_usd": {"value_low": 15000, "value_high": 25000, "status": "scenario"},
  "attributed_funding_usd": {"value_low": null, "value_high": null, "status": "unknown"},
  "funding_coverage": {"value_low": null, "value_high": null, "status": "insufficient_data"},
  "funding_gap_usd": {"value_low": null, "value_high": null, "status": "insufficient_data"},
  "priority": null,
  "evidence_refs": [],
  "limitations": ["Illustrative fixture, not actual data"]
}
```

Graph export: `nodes` and `edges` with IDs, version, source/target, relation `depends_on`, source URL, fetch time and snapshot hash. Direction: **consumer → dependency**. A reverse traversal identifies the consumers of a dependency. For non-financial dependency edges, transaction and wallet verification dimensions are not applicable. Agree on an explicit N/A policy with Member 1; never label a dependency edge as on-chain verified.

For every metric, store the input references/hash, method version, timestamp and bounds. Exact counts can have equal lower and upper bounds **within a complete, defined snapshot**; do not treat those bounds as complete global ecosystem coverage. Use null bounds and an explanation when a metric is not identifiable. Distinguish observed facts from model assumptions. Evidence confidence is not a calibrated statistical probability.

## 6. Methodology to implement

The formulas below follow the uploaded project plan, with explicit edge-case and interval rules added for implementation. Treat new thresholds and assumptions as proposals to agree with the team.

### A. Criticality

For each distinct dependent package, use the shortest valid version-resolved path to the target. Exclude the target itself. Preserve the version graph during traversal; collapsing versions too early can invent paths that do not exist. Deduplicate by package identity only after traversal, using the minimum observed distance to any selected target version. Document the version union policy.

```
D(p) = sum(0.5 ** (depth(d,p) - 1) for each unique dependent d)
C(p) = ln(1 + D(p)) / ln(1 + D_max)
```

`D_max` is the maximum weighted count across the fixed candidate set. If `D_max = 0`, define all criticality values as 0. If graph completeness is unknown, do not infer zero real-world dependents. Use an explicit partial status. Counts and criticality are relative to this snapshot, not the world.

### B. Maintainer concentration

For a fixed trailing 12-month window, count merged-change activity and release activity by identifiable human actor. Establish which events and actor roles count, deduplicate events, record missing data and exclude confirmed bots with a documented rule. The original plan uses the minimum number of maintainers responsible for at least 50% of merged changes and releases. Operationalize this as a clearly documented event-count proxy, with separate activity counts so release events are not mistaken for merge permissions. If no observable events, return unknown rather than a bus factor of one.

```
B = smallest number of observed actors reaching >= 50% of counted activity
R = 1 / B
```

A contributor, PR author or release author is not automatically an authorized maintainer. Report merge and release permissions only when independently documented. Otherwise use null. Report the proxy and limitations explicitly.

### C. Annual maintenance requirement

```
M_low  = hours_low  * loaded_hourly_rate_low
M_high = hours_high * loaded_hourly_rate_high
```

Use issue workload, releases and security advisory activity as context for setting hours. If no historical time records exist, use editable assumptions and mark the result scenario-only. Do not invent an empirical cost model. Use USD and the same annual horizon as the funding input. Validate positive denominators and nonnegative values.

### D. Funding coverage and funding gap

Use Member 1's attributable funding, not raw transfer sums. Do not double count a transfer path, repeated grant records or project-to-package allocations. Do not convert missing funds to zero. Require Member 1 to distinguish complete, partial, unknown and confirmed-zero scope. Incomplete records may provide a known lower bound; do not fabricate a finite upper bound. Define a completeness gate jointly with Member 1 rather than guessing the share of unknown money.

For finite compatible ranges with adequate evidence:

```
K_low  = A_low / M_high
K_high = A_high / M_low
Gap_low  = max(0, M_low - A_high)
Gap_high = max(0, M_high - A_low)
```

Coverage can exceed 100%. Do not cap it in the data. Unknown or insufficiently supported coverage stays null; known funding can still be displayed separately. These are bounds under the supplied assumptions, not statistical confidence intervals.

Optional secondary priority from the source plan:

```
Priority = C * R * max(0, 1 - K)
```

If C and R are point values and K is an interval, use K_high for the low priority bound and K_low for the high bound. If C or R also have nonnegative ranges, use their appropriate endpoints and document conservative bounds. Never rank excluded projects as low risk. The primary display is component metrics, not a composite score.

### E. Exposure and blast radius

Return the unique direct and indirect dependents, shortest depth, and a supporting path per dependent. Include the IDs and limitations for Member 3. Dependency exposure is not proof that every package will fail or require migration.

The source plan defines `P_fail(T) = 1 - exp(-lambda*T)` and `Exposure = P_fail(T) * MigrationCost`. Coordinate this interface with Member 3. If a team-approved hazard rate, horizon and migration cost are supplied, compute the deterministic exposure component and label it a scenario; otherwise return null plus the graph inputs. Do not estimate a calibrated failure probability from bus factor alone. Member 3 owns cost alternatives, sampling and allocation. Deduplicate downstream projects across combined scenarios with Member 3; do not add overlapping exposures blindly.

## 7. Module roadmap

| Module | Deliverable | Depends on |
|---|---|---|
| 00 | Repository setup and scope audit | None |
| 01 | Shared schemas, fixtures and test foundation | 00 |
| 02 | Real npm and deps.dev snapshot | 01 |
| 03 | Dependency graph and reverse traversal | 02 or fixtures |
| 04 | Criticality and blast-radius metrics | 03 |
| 05 | GitHub maintainer activity and concentration | 01; repo mapping from 02 |
| 06 | Maintenance cost model | 05 or explicit assumptions |
| 07 | Funding coverage and gap detector | 06; Member 1 contract |
| 08 | Risk composition, exposure interface and exports | 04, 05, 07 |
| 09 | End-to-end tests, real demo and documentation | 08 |
| 10 | Integration and dual-repository delivery | 09 |

Recommended working layout, subject to the repository audit:

```text
risk/
  __init__.py
  schemas.py
  clients/              # npm, deps.dev, GitHub
  graph/                # builder, traversal, criticality, blast radius
  maintenance/          # activity, concentration, cost
  funding/              # adapter and coverage
  engine.py             # compose risk components
  export.py
  cli.py
seed/                   # team-agreed seeds; coordinate edits
schemas/                # shared contracts; coordinate edits
tests/                 # existing team tests + Member 2 tests
docs/                  # methodology, handoff, limitations
```

Use the team's real structure, not this tree if it conflicts. Put test fixtures under the team's existing test layout. Keep raw snapshots in a designated location; only commit small public fixtures and demo snapshots permitted by source terms and team policy. Never commit secrets or large caches.

## 8. How to use the prompts

1. Put this file in your local workspace (or paste it into the agent context). Save it as `plan.md`.
2. Copy the **common instruction** below into your coding agent's project context, or prepend it to each module prompt.
3. Paste only the prompt for the current module. Start with Module 00. Do not ask the agent to implement the entire plan at once.
4. Review the agent's changes and run its stated test command. Complete the exit gate before moving on.
5. Save the module summary and commit reviewed work. If tests fail, fix this module rather than building the next.
6. When switching IDEs or agents, open the same clone and branch. Give the new agent this plan, the last checkpoint and `git status`. Do not create duplicate implementations.

### Common instruction — prepend to every module prompt

```text
You are a senior Python engineer helping Sneha implement STRATUM Member 2 only (Dependency Mapper and Funding Gap Detector). Read plan.md, the existing repository, its README, schemas, and current Git status before changing files. Respect the team's architecture and other members' code.

Implement only the requested module. Explain the purpose in simple technical English. First list the files you will change and relevant dependencies. Keep the implementation small, typed, deterministic and testable. Use existing conventions and dependency management; do not reinitialize the repository or install global packages. Avoid unnecessary frameworks. Write offline tests with explicitly labeled synthetic fixtures. Never present fixture results as real data. For live requests use timeouts, bounded retries, caching and source metadata. Do not expose secrets. Preserve unknown values as null. Never fabricate funding, ownership, maintainers or missing API results.

Do not modify other members' modules, shared schemas, root configurations or secrets without explaining the need and obtaining approval where required. Do not commit, push, force-push, merge, delete files or overwrite existing work without my approval. If a shared contract or prerequisite is missing, implement a clearly labeled adapter or fixture, record the blocker and do not fake integration.

Run the relevant tests and report actual results, exact commands, changed files, assumptions, blockers, example output and the exit gate status. Stop after this module; do not implement the next module. Give me the exact next action and proposed commit message. If a test or live request cannot run, state that explicitly.
```

---

## Module 00 — Workspace and repository setup

**Goal:** Create a safe working branch and inspect the project. No feature coding.

**Prompt 00**

```text
Execute Module 00 of plan.md. Inspect my workspace and determine whether it is already a Git clone. The team remote is https://github.com/joeldeva/Clash-Of-Commits-Team.git and the personal remote is https://github.com/CSNEHA20/clash-of-commits.git. Use the valid branch sneha-member2 (spaces are not valid in Git refs). Check existing remotes, remote default branch, local and remote feature branches, uncommitted work, and access. Reuse the existing clone/branch if correct; if no clone exists, propose the exact clone/setup commands. Configure origin and personal only after confirming they do not conflict with existing remotes. Do not push or merge anything. Inspect the repository structure, Python version, existing dependency manager, test commands, shared schemas, and other members' folders. Identify where Member 2 code belongs. Explain the setup steps for a beginner. Produce a short inventory and a list of blockers. Stop after setup and inspection.
```

**Exit gate:** Correct repo, correct branch, remotes reviewed, existing work preserved, team layout understood. No secret or remote modifications beyond approved setup.

**Suggested commit:** none unless an approved documentation change exists.

## Module 01 — Schemas, sample data and test foundation

**Goal:** Agree on the shape of the data before writing algorithms.

**Prompt 01**

```text
Execute Module 01 of plan.md. Reuse the existing Entity, Edge and Metric schemas if available. Create Member 2 types or adapters for package versions, package IDs, repo links, dependency edges, snapshot metadata, evidence references, activity observations, funding input, assumptions and metric intervals. Include null for unknown values, status and limitations, input references/hash, method version and observation timestamps. Define edge direction consumer -> dependency. Agree on the funding adapter contract with Member 1; do not change their schema. Treat financial evidence dimensions as not applicable on dependency edges rather than as verified. Create a small synthetic graph fixture: A->B, A->C, B->D, C->D, E->D, plus an isolated node and a cycle fixture. Add funding fixtures for complete, partial, unknown and explicitly confirmed zero. Configure pytest using the existing environment. Write validation tests for negative amounts, missing bounds, reversed ranges, duplicate IDs and null funding. Document how to run tests. Do not call external APIs yet.
```

**Exit gate:** Types load; fixtures are labeled; schema tests pass; Member 1/3/4 interface proposals are available. If shared schema approval is pending, flag it.

**Suggested commit:** `feat(risk): define schemas and test fixtures`

## Module 02 — Fetch real package and dependency data

**Goal:** Obtain a reproducible snapshot from public sources.

**Prompt 02**

```text
Execute Module 02 of plan.md. Implement read-only npm and deps.dev clients using HTTPX or the team's existing client. Start with one real npm package agreed by the team. If no seed list exists, propose a small Web3/npm candidate list, including ethers, viem, wagmi, @noble/hashes, @noble/curves and @scure/base, but do not claim these are funded or underfunded. Pin actual versions from source responses. Use the official deps.dev v3 package and resolved dependency endpoints; verify the response schema in the docs and actual response, URL-encode scoped names, and parse node/edge indices according to the documented schema. Preserve errors, version keys, dependency relationship type and source metadata. Map repositories using documented project links or npm metadata, flag conflicts and monorepos. Record fetched_at, source URL, SHA-256 response fingerprint, and snapshot ID. Handle rate limits, 404s, timeouts, malformed responses and partial resolution without silently treating failures as empty graphs. Add a CLI or script that builds a bounded snapshot from pinned seeds, with optional offline cache. Cache raw public responses according to team and source policies. Add mocked tests including scoped names and failed fetches. Run one real request if network is available, then collect the agreed 15–25 seeds if feasible. Save a reproducible manifest and report actual coverage. Never substitute mock data for a failed real fetch.
```

**Exit gate:** One real response verified if network permits; snapshot reader works offline; exact seed and failure counts are visible. If network is unavailable, the implementation can pass fixture tests but real-data collection remains open.

**Suggested commit:** `feat(risk): ingest npm dependency snapshots`

## Module 03 — Build the dependency graph

**Goal:** Turn API data into a reliable directed network.

**Prompt 03**

```text
Execute Module 03 of plan.md. Build a NetworkX DiGraph from normalized resolved snapshots. Each node is a unique ecosystem/package/version; each dependency edge points from consumer to dependency. Preserve source references and unresolved nodes separately. Deduplicate identical version nodes and edges without collapsing distinct versions. Handle self-edges, cycles, disconnected components and missing node references safely. Implement direct dependencies, transitive dependencies, direct dependents and indirect-only dependents within the snapshot. Use reverse traversal with visited sets or NetworkX equivalents. Do not claim a global named reverse graph from deps.dev aggregate counts. Implement JSON graph export with stable sorted ordering. Test the diamond graph so D is counted once per dependent identity, isolated nodes, cycles and a fixture where joining two versions would create a false path. Explain the edge direction and prove the outputs with hand-calculated tests.
```

**Exit gate:** Graph builds from a cached snapshot or fixture; traversal terminates on cycles; version identities and unique counts are correct.

**Suggested commit:** `feat(risk): construct versioned dependency graph`

## Module 04 — Criticality and blast-radius engine

**Goal:** Find important packages and the projects potentially exposed to a maintenance loss.

**Prompt 04**

```text
Execute Module 04 of plan.md. Implement shortest reverse dependency distances, package-level deduplication after valid version traversal, weighted dependent counts and normalized criticality using the exact formulas in section 6A. Exclude self, handle D_max=0, and use a fixed candidate-set denominator stored in metadata. Implement blast radius: target package/version, unique direct and indirect-only dependents, shortest depth and one supporting path per dependent. Distinguish package IDs from repo IDs and do not treat them as counts of distinct companies. If multiple target versions exist, union valid results and take minimum distance. Store scope and incomplete-data flags. Optional external dependent counts are separate approximate context, never merged with named graph counts. Test the example A->B, A->C, B->D, C->D, E->D: D has B,C,E at depth 1, A at depth 2, four unique dependents and weighted count 3.5. Test cycles, duplicate paths, all-zero normalization, multiple versions, and stable ordering. Export metrics and affected IDs. Do not implement financial failure simulation.
```

**Exit gate:** Known-answer graph tests pass; every result has snapshot scope and evidence; output is consumable by Member 3.

**Suggested commit:** `feat(risk): calculate criticality and blast radius`

## Module 05 — GitHub maintenance analysis

**Goal:** Estimate dependence on individual people without overstating their authority.

**Prompt 05**

```text
Execute Module 05 of plan.md. Build a read-only GitHub client for canonical public repos mapped in Module 02. Use a pinned observation date and a trailing 12-month window. Collect merged PR events and release events with pagination and bounded limits, recording actor identity, role and source URLs. Use documented merge actors or release authors where available; if the API does not expose the necessary actor, mark that field unknown rather than substituting a PR author without labeling the proxy. Deduplicate events and use an explicit bot exclusion rule. Implement the 50% concentration-based bus-factor proxy and R=1/B, with event counts, actor coverage and limitations. Keep active observed actors separate from authorized maintainers; report verified release-capable and merge-capable counts only with supporting evidence, otherwise null. Handle unavailable repo, rate limit, no activity and partial pagination as distinct states. Do not expose personal emails or tokens. Test 6/3/1 events -> B=1, 3/3/2/2 -> B=2, empty activity -> unknown, bot exclusion, duplicates and incomplete observation. Run a real repo request if possible; otherwise preserve the blocker. Export evidence-linked activity metrics.
```

**Exit gate:** Concentration math is reproducible; activity and authority are distinct; incomplete data is not falsely labeled complete.

**Suggested commit:** `feat(risk): analyze public maintenance concentration`

## Module 06 — Annual maintenance requirement

**Goal:** Estimate what it may cost to maintain a package for one year.

**Prompt 06**

```text
Execute Module 06 of plan.md. Implement a transparent maintenance cost estimator using annual maintainer-hours bounds multiplied by loaded hourly-rate bounds. Add editable assumptions with IDs, units, annual horizon, source or rationale and method version. Where available, show public issue, release and advisory activity as context; do not fabricate a validated mapping from counts to labor hours. For demo estimates use explicit scenario assumptions with low/high values and optional central estimate. Validate finite positive hours and rates for coverage denominators, nonnegative monetary outputs, ordered intervals and USD currency. If a repository maintains several packages, do not assign the whole repo cost to every package; require a documented allocation or use repo-level estimates with a limitation. Test 200–300 hours at $50–$80/hour -> $10,000–$24,000 annually, missing assumptions, invalid ranges, zero denominator and monorepo ambiguity. Export maintenance requirement bounds and their source/rationale. Do not call this an observed maintenance bill.
```

**Exit gate:** Cost model returns transparent ranges or a clear unknown state; assumptions are editable and tested.

**Suggested commit:** `feat(risk): estimate maintenance requirement ranges`

## Module 07 — Funding Gap Detector

**Goal:** Compare Member 1's documented funding with estimated maintenance needs.

**Prompt 07**

```text
Execute Module 07 of plan.md. Implement a read-only adapter for Member 1's agreed funding export. Match canonical project/package IDs with an explicit mapping table, not fuzzy name guesses. Preserve grant identifiers, evidence references, time window, currency, funding attribution bounds and completeness status. Consume Member 1's deduplicated attributed funding rather than summing raw transfers. Never copy a project's full grant to multiple packages. Reject incompatible currencies or periods unless a team-approved conversion record is provided. Implement funding coverage and gap intervals using section 6D. Keep missing funding null; show documented lower bounds separately when upper bounds are unavailable. Only calculate ranked coverage for records meeting the agreed completeness gate. Confirmed zero is valid only for the documented scope; it does not prove globally unfunded. Test funding [4000,6000], requirement [15000,25000] -> coverage [0.16,0.40], gap [$9000,$21000]; test funding above requirement, explicit zero, unknown, partial, missing mapping, duplicate attribution IDs, and zero denominator. Preserve source evidence and limitations. If Member 1's data is unavailable, use a labeled fixture adapter and mark actual integration pending. Do not implement blockchain tracing or allocation.
```

**Exit gate:** Coverage and gap bounds match hand calculations; unknown funding never becomes zero; no duplicate funding is accepted; actual Member 1 handoff status is explicit.

**Suggested commit:** `feat(risk): detect evidence-backed funding gaps`

## Module 08 — Combine the risk components and export

**Goal:** Deliver one usable risk engine to Members 3 and 4.

**Prompt 08**

```text
Execute Module 08 of plan.md. Compose the dependency graph, criticality, maintenance activity, cost estimates and funding coverage into per-package risk records. Keep each component visible and maintain its own evidence references, interval, status, method version and input hash. Implement the optional secondary priority interval C*R*max(0,1-K) only for eligible complete records. Return excluded packages with reasons; never substitute low risk for missing data. Preserve the weakest applicable evidence labels without interpreting them as probabilities. Implement the deterministic exposure interface from section 6E using only supplied, explicitly scenario-labeled hazard rate, horizon and migration cost; if they are absent, return null and provide affected IDs and inputs to Member 3. Do not build the simulator or allocation optimizer. Export stable JSON for graph nodes/edges, metrics, blast radius and integration manifests. Provide a simple CLI and Python callable functions. Reuse the team's interfaces; propose API endpoints to Member 4 without changing their files. Test priority intervals, unknown propagation, deterministic exports, schema validation and a scenario exposure calculation. Provide exact invocation examples and sample responses labeled real or fixture.
```

**Exit gate:** A single local command produces valid graph/risk exports; Member 3 can consume unique dependent IDs; Member 4 can consume risk records and graph data. Exclusions are visible.

**Suggested commit:** `feat(risk): integrate risk components and exports`

## Module 09 — Validation, real demo and documentation

**Goal:** Verify the engine and prepare a credible hackathon story.

**Prompt 09**

```text
Execute Module 09 of plan.md. Run all Member 2 unit and integration tests offline. Add a deterministic end-to-end test from a labeled snapshot through graph, criticality, concentration, maintenance and funding output. Validate three hand-computed graph/coverage cases. Test no-data cases, cycles, version mismatch, rate limits, monorepo funding ambiguity, duplicate paths and reproducibility. Compare a representative sample of real graph edges against their source responses and log actual checks, including any failures. If Member 1 has supplied real attributed funding, join one documented package and show a fully traceable risk output. If not, demonstrate the real dependency graph separately from an explicitly synthetic funding scenario; do not claim a real funding-gap discovery. Produce a concise methodology, limitations, validation results, command reference, example outputs and demo notes for judges. Include input assumptions and the limitations of public graph coverage, contributor proxies and cost estimates. Run the complete relevant test suite, report actual pass/fail counts and stop at any unresolved critical defect.
```

**Exit gate:** Tests pass; real versus illustrative records are unmistakable; evidence paths are inspectable; known blockers are documented. Do not claim live tests passed if they did not run.

**Suggested commit:** `test(risk): validate reproducible risk pipeline`

## Module 10 — Team integration and Git delivery

**Goal:** Deliver the complete Member 2 module on both remotes safely.

**Prompt 10**

```text
Execute Module 10 of plan.md. Inspect the current branch, status, diffs and commits. Confirm Member 2's exports conform to the shared contracts. Give Member 1 the funding adapter requirements and unresolved mapping list, Member 3 the risk records and blast-radius inputs, and Member 4 the graph export and callable interface. Run the relevant tests and one end-to-end command. Check for secrets, accidental generated files, large caches and unrelated changes. Prepare a pull request summary with feature scope, actual tests, demo instructions, data limitations and remaining integration blockers. Review the proposed commits with me. After I explicitly approve pushing, fetch origin and personal, confirm both remote URLs, check fast-forward compatibility, and push the exact same sneha-member2 branch to origin and personal. Compare the two remote commit hashes to local HEAD. If either push fails or access is missing, stop and explain; never force-push or overwrite existing history. Do not push or merge either default branch. Provide the PR creation instructions and final handoff. Stop when delivery is verified or when a blocker is reported.
```

**Exit gate:** Clean reviewed changes; test evidence; shared interface agreement or recorded blockers; same feature-branch commit hash on both remotes; team PR ready. The full project is present in the personal feature branch through Git history.

**Suggested commit:** `docs(risk): finalize member 2 integration handoff`

---

## 9. Acceptance tests to keep visible

| Test | Expected result |
|---|---|
| Diamond graph with repeated paths | Each dependent counted once |
| Cycle | Traversal terminates; target excluded |
| Distinct versions | No invented cross-version paths |
| All complete candidates with zero dependents | Criticality 0, no division by zero |
| Partial dependency response | Partial/unknown status, not global zero |
| No GitHub observations | Unknown concentration, not B=1 |
| Funding absent | Null coverage and gap; excluded from ranking |
| Verified zero for defined scope | Zero coverage when denominator valid; scope visible |
| Funding greater than maintenance | Coverage can exceed 1; gap floors at 0 |
| Conflicting project/package mapping | No automatic financial attribution |
| Same inputs and snapshot | Same calculations and stable output; generation timestamps handled separately |
| Two remote feature branches | Both hashes equal local HEAD after approved push |

## 10. Suggested demo sequence

1. Choose one real, pinned npm package from the agreed seed set.
2. Show its direct and indirect dependency relationships and their source links.
3. Select a shared dependency; show its blast radius and weighted criticality within the snapshot.
4. Show observable maintenance concentration and any unknown permissions.
5. Display estimated maintenance requirements with assumptions.
6. Join Member 1's documented funding and calculate coverage and the funding gap; if not available, show the honest insufficient-data state.
7. Send the affected IDs and risk components to Member 3's simulator, then show Member 4's integrated view.

The objective is not to claim a library is underfunded because it has few public grants. The objective is to expose the evidence, uncertainty and model behind a potential funding gap.

## 11. Time-boxing for the hackathon

This plan is modular, not a promise of completion in a fixed duration. If time is short, prioritize Modules 00–04, a simple documented cost scenario in 06, a fixture-tested funding adapter in 07, and a minimal export in 08. Collect public GitHub activity in parallel when possible. Finish validation and handoff before optional refinements. A small real graph and honest missing-data state are preferable to fabricated complete results. Do not skip correctness tests to add extra features.

## 12. Progress checklist

- [ ] 00 — Repository and workspace ready
- [ ] 01 — Data contracts and fixtures validated
- [ ] 02 — Real dependency snapshot collected or blocker recorded
- [ ] 03 — Graph built and traversal tested
- [ ] 04 — Criticality and blast radius validated
- [ ] 05 — Maintainer concentration proxy validated
- [ ] 06 — Maintenance cost estimates validated
- [ ] 07 — Funding gap detector validated
- [ ] 08 — Risk engine exports ready
- [ ] 09 — End-to-end validation and methodology complete
- [ ] 10 — Team integration and both remote branches verified

## 13. Source and open decisions

Based on the supplied `STRATUM_PS03_Project_Plan.md`, especially sections 5 (engines), 9–11 (data, architecture, MVP), 13–14 (Person 2 and shared contracts), 16–17 (validation and limitations). The graph algorithm and risk formulas follow that plan. This execution document adds explicit version deduplication, incomplete-data handling, Git safeguards and module-specific acceptance tests. The current repository contents, actual default branch, push permissions, package list, grant mapping, funding completeness threshold and hazard assumptions have not been verified in this planning session. Module 00 and the team checkpoints must resolve them. Any methodology changes should be documented in the team's changelog.

**Start now:** Paste the common instruction and Prompt 00 into Antigravity. Complete and review that module before using Prompt 01.
