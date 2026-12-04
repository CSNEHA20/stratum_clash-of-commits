# STRATUM: Economic Intelligence for Critical Software Infrastructure

**Problem Statement:** PS-BLK-03, Transaction Archaeology
**Team size:** 4
**Document status:** Final plan for build kickoff. Revise only through the methodology changelog.

---

## 1. Executive Summary

Open-source software underpins most of the world's digital infrastructure, yet funding decisions about it are made with little evidence. Grant programs allocate money by application quality and community reputation. Nobody can easily see which critical dependencies are underfunded, what it would cost if one of them lost its maintainer, or whether a given transaction actually paid for the software it is credited with.

STRATUM is an economic intelligence product for this problem. It answers five questions:

1. **Where did the money go?** Trace grants, treasuries, and payments to the projects and contributors they reached.
2. **Which critical dependencies are being overlooked?** Measure criticality against funding and maintainer concentration.
3. **What happens if those dependencies become unmaintained?** Price the failure scenario with explicit assumptions and ranges.
4. **How much would remediation or replacement cost?** Compare fund-the-maintainer, replace, fork, and accept-risk options.
5. **Where should the next dollar go?** Recommend a budget allocation that reduces modeled maintenance risk, and show the committee how the recommendation changes under different assumptions.

The fifth question is what makes STRATUM a decision product rather than an analytics dashboard. The core buyer is a grant committee with a fixed budget. The core deliverable is an evidence-backed allocation recommendation that the committee can inspect, challenge, and defend.

**Hackathon demo:** a maintainer-loss simulator as the centerpiece, a side-by-side comparison of a committee's proposed allocation against an optimized one, and one fully traced example of money flowing from a funder to a dependency.

---

## 2. Honest Positioning and Competitive Landscape

Several existing products overlap with parts of this idea. Our plan must acknowledge them directly, because judges will.

| Product | What it does | Overlap with STRATUM | Our difference |
|---|---|---|---|
| Ecosyste.ms Funds | Dependency-driven funding allocation | High on allocation | We optimize against a maintenance-risk objective under a budget, and expose uncertainty |
| Ecosyste.ms Packages | Package criticality and funding intelligence | High on criticality | We price failure scenarios and separate funding evidence by confidence |
| Open Source Observer | Combined on-chain and off-chain project impact analytics | Medium on tracing | We focus on risk and allocation, not impact reporting |
| Drips | Funding distribution across software dependencies | Medium on distribution | We recommend allocations; we do not distribute funds |
| Deep Funding | Dependency valuation for public goods funding | High on dependency-based allocation | We target maintenance-risk reduction under budget constraints, with traceable financial evidence |
| Karma GAP | Grant accountability and milestone tracking | Low to medium | We do not track milestones; we model risk |

*Action item for Week 0:* verify each product's current feature set before the pitch. Product features change quickly, and an outdated comparison is an easy target for judges.

**What we do not claim:** that dependency-based funding is new, or that connecting GitHub, a dependency graph, and blockchain transactions is novel. Those are prerequisites, not differentiators.

---

## 3. Novelty: What Is Actually Defensible

We claim novelty in five specific areas. Each is a design decision that a competitor would have to actively choose to replicate.

**3.1 Risk-constrained allocation.** The product's output is a budget decision under an explicit objective: minimize modeled expected loss from maintenance failure, subject to the committee's budget and minimum-funding constraints. Most existing tools rank or distribute. Few optimize against a stated loss function and show how sensitive the answer is to its inputs.

**3.2 Separated evidence dimensions.** Every edge in the economic graph carries three independent labels, not one:
- *Transaction fact:* the transfer exists on-chain (transaction hash).
- *Ownership:* the wallet is verified as belonging to the entity.
- *Funding link:* the transfer is documented as funding a specific project.

An edge's overall confidence is the weakest of these three. A transfer can be real and verified while its link to a project is only inferred. Showing this separation is rare in crypto analytics, where edges are typically presented as equally certain.

**3.3 Priced counterfactuals with uncertainty.** The simulator outputs a distribution of migration cost, not a single number, with stated assumptions, migration alternatives, and a sensitivity analysis showing which assumption drives the result most.

**3.4 Unknown is not zero.** Missing funding records are represented as unknown, with interval estimates for coverage. A project with no recorded funding is shown as "funding unknown," never as "unfunded." This prevents the most common error in funding analytics.

**3.5 Integrity separated from accuracy.** Reports are cryptographically fingerprinted so that any later alteration is detectable. The product states clearly that a matching hash proves the report has not changed since publication. It does not prove the report's contents are correct. The factual accuracy of each claim is established separately, by the evidence trail behind it.

**Honest caveat:** each component has prior art in dependency analysis, funding research, and blockchain analytics. The defensible position is the combination: risk-constrained allocation, multi-dimensional evidence labels, priced uncertainty, and integrity separated from accuracy. Cite relevant academic work in the pitch, and check current research on open-source replacement cost and maintainer risk before the demo.

---

## 4. Product Principles

1. **Components before composites.** Never show a single risk score without its components visible.
2. **Evidence before numbers.** Every figure on screen links to the rows and sources that produce it.
3. **Uncertainty is an output.** Ranges are shown by default. Point estimates require an explicit reason.
4. **Assumptions are editable.** Users can change migration hours, hourly cost, and decay parameters and see the result update.
5. **Refuse to overclaim.** If data is insufficient for a conclusion, the product says so and does not produce a number.

---

## 5. The Four Intelligence Engines

### Engine 1: Economic Knowledge Graph

**Purpose:** a single model connecting funders, grants, wallets, treasuries, transactions, repositories, packages, maintainers, and downstream dependents.

**Entity types:** `funder`, `grant_program`, `grant`, `treasury`, `wallet`, `transaction`, `repository`, `package`, `maintainer`, `dependent`.

**Edge types:** `funds` (grant to project), `transfers_to` (wallet to wallet), `owns` (entity to wallet), `maintains` (maintainer to package), `depends_on` (package to package), `develops` (repository to package).

**Key rule:** a transaction is a fact about two addresses. It becomes a funding fact only through an explicit `funds` edge with its own evidence. Graph traversal never converts a transfer into a funding claim by itself.

### Engine 2: Evidence Verification Engine

**Purpose:** determine how strongly each claim is supported, and propagate that uncertainty through every downstream number.

**Three independent verification dimensions:**

| Dimension | Possible states | How it is established |
|---|---|---|
| Transaction | `ON_CHAIN_VERIFIED` / `UNVERIFIED` | Transaction hash exists and matches the chain |
| Ownership | `OWNERSHIP_VERIFIED` / `DOCUMENTED` / `INFERRED` / `UNKNOWN` | Signed message from wallet, Safe owner list, official published address, or heuristic |
| Funding link | `DOCUMENTED` / `INFERRED` / `UNKNOWN` | Grant program's public record, or pattern-based inference |

**Edge confidence rule:** the overall label of an edge is the minimum of its three dimensions, ordered `UNKNOWN < INFERRED < DOCUMENTED < VERIFIED`. Any metric built on an edge inherits the weakest label of that edge.

**Two-sided output:** every computed value carries `value_low` and `value_high`, derived by using the conservative and generous interpretation of each uncertain edge.

### Engine 3: Economic Risk Engine

**Purpose:** compute the components of risk for each package. Components are never merged into one headline score without being shown.

**Component definitions**

*Criticality (C):* how much of the ecosystem depends on the package, directly or transitively.

```
C_p = log(1 + D_p) / log(1 + D_max)
D_p = sum over dependents d of 0.5^(depth(d, p) - 1)
```

Depth-weighting reduces the influence of very distant transitive dependencies. Normalization by log scale keeps the value between 0 and 1.

*Maintainer concentration (R):* how fragile the maintenance base is.

```
B_p = minimum number of maintainers who together account for at least 50%
      of merged changes and releases in the trailing 12 months (floor of 1)
R_p = 1 / B_p
```

Merge permissions and release rights are recorded separately. A package where three people commit but only one can release is more fragile than the commit count alone suggests, so release-capable maintainers are tracked as a second count.

*Maintenance requirement (M):* estimated annual cost to keep the package healthy.

```
M_p = estimated maintainer hours per year × loaded hourly rate
hours_per_year estimated from release frequency, open issue volume,
and security advisory frequency, each with stated bounds
```

*Funding coverage (K):* how much documented funding reaches the package each year, relative to its maintenance requirement.

```
A_p = attributed funding over trailing 12 months (from funding-link edges)
K_p = A_p / M_p, reported as interval [A_low / M_p, A_high / M_p]
```

Unknown funding shares are handled explicitly. If the share of unknown funding exceeds a threshold, coverage is shown as "insufficient data" and no ranking is produced for that package.

*Exposure (E):* estimated financial consequence if the package becomes unmaintained within a horizon T.

```
P_fail_p(T) = 1 - exp(-lambda_p * T)
Exposure_p = P_fail_p(T) × MigrationCost_p
MigrationCost_p = sum over affected dependents of
                  (migration_hours_d × hourly_rate)
```

`lambda_p` is the hazard rate, estimated from activity decay, release gaps, and bus factor. Its parameters are part of the assumption set and appear in the sensitivity analysis.

**Composite priority (secondary, optional display):**

```
Priority_p = C_p × R_p × max(0, 1 - K_p)
```

This is a ranking aid only. Every ranking view must offer the component breakdown, and the composite must never be the sole reason a project is recommended for funding.

### Engine 4: Capital Allocation Engine

**Purpose:** recommend how a fixed budget should be distributed to reduce modeled expected loss.

**Decision variables:** `x_i` = funding allocated to project `i`, for `i` in the candidate set.

**Effect model:** additional funding reduces the modeled hazard. A simple, interpretable form:

```
lambda_i(x) = lambda0_i × exp(-kappa_i × (A_i + x) / M_i)
Loss_i(x)   = MigrationCost_i × (1 - exp(-lambda_i(x) × T))
```

`kappa_i` is the funding responsiveness parameter, estimated from historical data where available and otherwise set by assumption. Its value is the single most important uncertain input, so it is always shown.

**Objective:**

```
minimize   sum over i of Loss_i(x_i)
subject to sum over i of x_i <= B                 (budget)
           x_i >= floor_i                         (minimum maintenance funding)
           x_i >= 0
           sum of reserve allocations >= R_min    (maintenance reserve, optional)
```

**Solution method:** the problem is generally non-convex in its exact form, so we use greedy marginal allocation in small increments (the next dollar goes to the project with the largest marginal loss reduction per dollar). On instances small enough to brute-force, we report the optimality gap. This honesty about the solver is part of the product's credibility.

**Required outputs:**
- Recommended allocation with per-project rationale
- Committee's proposed allocation (uploaded or entered) compared against the recommended one, with modeled loss reduction for each
- Sensitivity analysis: how the allocation changes when `kappa` and `lambda` vary by plus or minus 50%
- Explicit list of projects excluded due to insufficient data, with reasons

**Illustrative output (for demo, labelled hypothetical):**

| Category | Committee proposal | Optimized recommendation | Modeled loss reduction |
|---|---|---|---|
| Cryptographic infrastructure | $175,000 | $140,000 | Shown per project |
| Core networking libraries | $125,000 | $160,000 | Shown per project |
| Developer tooling | $85,000 | $70,000 | Shown per project |
| Security dependencies | $75,000 | $95,000 | Shown per project |
| Maintenance reserve | $40,000 | $35,000 | n/a |

*Hypothetical numbers demonstrating the interface. They are not results.*

---

## 6. The Hero Feature: Maintainer Loss Simulator

**Scenario:** the sole active maintainer of a critical library becomes unavailable.

**Inputs (all editable):**
- Annual maintenance funding (currently attributed)
- Number of projects requiring migration
- Migration hours per project (low, expected, high)
- Engineering cost per hour
- Probability the maintainer departs within horizon T
- Successor funding required to restore maintenance

**Migration alternatives compared:**
1. **Fund a successor** at the required annual rate
2. **Migrate dependents** to alternative libraries
3. **Fork and maintain** with a dedicated team
4. **Accept the risk** and do nothing

Each alternative shows its cost range, time to restore, and residual risk. Showing that migration is not the only option is essential for credibility.

**Method:** Monte Carlo simulation. Each run samples from the input distributions, producing a distribution of total cost and of modeled loss across alternatives. Output shows median, 10th to 90th percentile range, and the assumption most responsible for variation (computed from rank correlation between each input and the output).

**Hackathon presentation:** the illustrative example showing $5,000 annual maintenance funding against an estimated $240,000 migration cost (80 projects × 40 hours × $75/hour) is useful for explaining the mechanism. It must be presented as an illustrative cost model, not a prediction. The statement "migration is not inevitable, and additional funding does not guarantee failure is prevented" appears on the screen.

---

## 7. Attribution Rules: Avoiding Double Counting

Money can move through several hops: funder to treasury, treasury to contributor, contributor to project. Counting every hop as funding inflates coverage.

**Rule 1: Attribute at the grant level, not the transfer level.** A grant's amount is attributed once, to the project(s) it documentedly funds. Downstream transfers that move the same money are treated as path evidence, not additional funding.

**Rule 2: Flow conservation.** For any traced path, the amount attributed to a project cannot exceed the amount that entered the path. The engine checks this at every hop and fails loudly if violated.

**Rule 3: Source hierarchy.** When sources conflict, precedence is: grant program's published record, then on-chain transfer with documented purpose, then pattern-based inference. Conflicts are shown, not silently resolved.

**Rule 4: Split by documented shares.** If a grant funds several projects, the split must be documented. Undocumented splits are shown as an equal-split assumption with a flag.

**Rule 5: Ledger ownership.** Each on-chain transfer is attributed to at most one funding source for the purpose of coverage calculation. This prevents the same dollar from counting toward two projects.

---

## 8. Wallet Verification Versus Transaction Execution

These are separate problems, and conflating them is the most common error in this space.

**Transaction execution** answers: did this transfer happen? Verified by reading the chain and matching the hash.

**Ownership** answers: does this address belong to this entity? Established through:
- A message signed by the wallet, referencing the entity (strongest)
- Safe multisig owner lists, where public
- Official addresses published by the entity on its own website or governance forum
- Heuristic clustering (weakest, always labeled `INFERRED`)

A verified transaction between two addresses of unknown ownership is a fact about addresses, not about entities. The product displays it that way.

---

## 9. Data Sources and Feasibility

| Source | Data | Access | Risk |
|---|---|---|---|
| deps.dev API | Dependency graphs (npm, PyPI, Cargo, Go) | Public API | Rate limits; cache aggressively |
| GitHub GraphQL API | Contributors, commits, releases, merge permissions | Token required | Rate limits; permission data is partial |
| OpenSSF Scorecard | Maintenance and security signals | Public | Coverage varies by repo |
| Blockscout / Etherscan | Transfer history, labels | Public, key required | Label quality varies |
| Dune / Flipside | Bulk historical queries | Free tier | Query limits |
| Grant program records | Gitcoin, Optimism RetroPGF, Octant, Protocol Guild | Public datasets, varies | Incomplete; schema changes |
| Ecosyste.ms datasets | Funding and dependency data | Check license and terms | Verify before ingestion |

**Scope for the hackathon:** one ecosystem (npm recommended), 15–25 packages, one grant round with published recipients, and 5–10 foundation wallets with documented ownership.

**Full product scope:** multiple ecosystems, continuous ingestion, expanded wallet ownership verification through signed messages.

---

## 10. Architecture and Stack

**Ingestion:** Python 3.12, `httpx`, `tenacity` for retries, `web3.py` for RPC, Prefect for scheduled jobs, PostgreSQL with raw tables storing `source_url`, `fetched_at`, and response hash.

**Graph and analysis:** PostgreSQL recursive CTEs for traversal in the MVP. Neo4j or Memgraph only if traversal becomes a bottleneck. `NetworkX` for prototyping metrics. `pandas`, `NumPy`, `SciPy` for computation.

**Simulation and optimization:** NumPy for Monte Carlo sampling with a fixed seed stored in each report. `SciPy.optimize` for constrained subproblems. Greedy allocator implemented in pure Python for transparency.

**Testing:** `pytest` for unit tests, `hypothesis` for property-based tests on scoring and allocation math, `vcrpy` for recorded HTTP fixtures, Playwright for end-to-end tests.

**Backend:** FastAPI, Pydantic v2, SQLAlchemy ORM, Alembic migrations, Redis for caching hot queries, Clerk or Supabase Auth.

**Frontend:** Next.js (App Router) with TypeScript, Tailwind CSS, shadcn/ui, Cytoscape.js for graph views (switch to Sigma.js for large graphs), Recharts for component panels, TanStack Query.

**Reports:** HTML templates rendered to PDF via Playwright. Each report stores: claims, values with ranges, labels, source URLs, method version, random seed (for simulations), generation timestamp, and a SHA-256 fingerprint. Optional pinning to IPFS.

**Infrastructure:** Docker Compose for local development, Render or Railway for services, Vercel for frontend, GitHub Actions for CI.

---

## 11. Hackathon Build Scope

The hackathon demo must be credible and complete within its window. The full product is a roadmap, and judges should see the roadmap as well.

**In scope for the demo:**
- Static snapshot of the seeded ecosystem (no live ingestion needed during the event)
- Graph view with label filtering
- Risk components for each package, with the composite hidden by default
- One fully traced funding path with every hop labeled
- Maintainer loss simulator with editable inputs and Monte Carlo ranges
- Allocation engine comparing a sample committee proposal with an optimized one, including sensitivity bands
- Downloadable evidence report with fingerprint and a verification step

**Out of scope for the demo (roadmap):**
- Live ingestion
- Multi-ecosystem coverage
- Automated wallet ownership verification beyond the seed set
- Accounts, billing, and alerts

---

## 12. Demo Script (5 Minutes)

1. **Hook (30 seconds):** "A foundation has $500,000 to distribute among 100 open-source projects. Today it decides by reading applications. We show what the dependency graph and the money flows say, and we show how confident we are in each claim."
2. **Trace (60 seconds):** Open one grant. Follow it from the funder, through the treasury, to the funded project. Point to the labels on each hop. Show one edge marked inferred and explain why.
3. **Risk (60 seconds):** Show a critical package with high criticality and low bus factor. Show its funding coverage as an interval, and show the "insufficient data" state on another package.
4. **Simulator (90 seconds):** Run the maintainer-loss scenario live. Change one assumption, then the migration hours. Show the range and the sensitivity ranking. Say clearly: "This is an illustrative cost model, not a prediction."
5. **Allocation (60 seconds):** Show the committee's proposal against the optimized recommendation. Show the modeled loss reduction and how the answer shifts when responsiveness is halved.
6. **Close (30 seconds):** Download the report, verify its hash, and state the limit: "The hash proves the report hasn't changed. The evidence trail is what proves it's accurate."

---

## 13. Team Split

The original four-way split placed too much on the scoring team. This version separates the simulation and allocation work, because it is the product's most visible value.

### Person 1: Evidence and Data Engine
**Owns:** ingestion, entity resolution, wallet ownership verification, label propagation, attribution rules, report evidence trail.
- Connectors for deps.dev, GitHub, Blockscout, and grant records
- Raw snapshotting with response hashes
- Ownership verification workflow for the seed wallet set
- Label propagation module with tests for the weakest-link rule
- Flow conservation checks and attribution ledger

**Definition of done:** any number in the system can be traced to its raw rows and labels in one query, and rerunning ingestion on the same snapshot reproduces identical outputs.

### Person 2: Economic Risk and Graph Engine
**Owns:** the knowledge graph, criticality, maintainer concentration, maintenance requirement, funding coverage, and exposure.
- Graph model and traversal for trace paths
- Criticality with depth weighting and tests against hand-computed examples
- Bus factor and release-capable maintainer counts
- Maintenance requirement model with stated bounds
- Coverage intervals and the "insufficient data" rule

**Definition of done:** every risk component has a test with a hand-computed expected value, and a stranger can reproduce a component from its documented inputs.

### Person 3: Simulation and Allocation Engine (Hero Feature)
**Owns:** the maintainer-loss simulator, migration alternatives, the allocation optimizer, and sensitivity analysis.
- Monte Carlo simulator with fixed random seeds stored per report
- Migration alternatives model (fund successor, migrate, fork, accept)
- Greedy allocator with optimality-gap testing on small instances
- Sensitivity analysis via rank correlation
- Committee proposal comparison logic

**Definition of done:** the simulator and allocator produce identical outputs for identical seeds and inputs, and the optimality gap is reported on every benchmark instance.

### Person 4: Product, API, and Interface
**Owns:** API, frontend, demo experience, pilot outreach, and the public story.
- FastAPI endpoints and OpenAPI spec delivered in Week 3 so the frontend can build against mocks
- Next.js interface: ecosystem overview, entity page, trace view, simulator, allocation comparison
- Report download and hash verification UI
- Methodology page and limitations page
- Pilot outreach to 3–5 grant programs, with every objection logged

**Definition of done:** a first-time visitor understands what a funding coverage interval means, can change one assumption in the simulator, and can download a verifiable report within five minutes without help.

---

## 14. Shared Foundation (Week 0, All Four Together)

**Repository layout**
```
/evidence    P1: ingestion, verification, labels, attribution
/risk        P2: graph, criticality, coverage, exposure
/simulation  P3: Monte Carlo, allocation, sensitivity
/api         P4: FastAPI, reports, auth
/web         P4: Next.js interface
/schemas     shared JSON schemas and OpenAPI spec
/seed        hand-curated wallets, packages, grant records, sources
/docs        methodology, limitations, validation, changelog
```

**Core data contract**
- `Entity`: id, type, canonical_name, ecosystem
- `Edge`: source_id, target_id, relation, amount (nullable), transaction_label, ownership_label, funding_label, overall_label (derived), evidence_url, observed_at
- `Metric`: entity_id, component_name, value_low, value_high, method_version, inputs_hash, computed_at
- `Allocation`: run_id, budget, project_id, amount, modeled_loss_before, modeled_loss_after, seed, method_version

**Non-negotiable rules**
- An edge cannot carry `transaction_label = VERIFIED` without a transaction hash. This is enforced in the schema.
- `unknown` funding is stored as null, never as zero. Code paths that treat null as zero fail tests.
- Every metric stores `value_low` and `value_high`. Point-only metrics are not permitted.
- Every metric carries a `method_version`. Changing a formula creates a new version and never silently rewrites old reports.
- Report fingerprints are described as integrity proofs. The product copy never describes them as accuracy proofs.

**Git workflow:** `main` is protected. Feature branches. One reviewer for all PRs. Two reviewers for `/risk` and `/simulation`, since those contain the core logic.

**Seed decisions (joint, Week 0):** npm as the ecosystem, the 15–25 target packages, the grant round to use, and the 5–10 wallets with documented ownership.

---

## 15. Timeline

| Weeks | Shared | P1 Evidence | P2 Risk | P3 Simulation | P4 Product |
|---|---|---|---|---|---|
| 0 | Schemas, repo, seed decisions | Source inventory | Metric specs | Simulator spec | Wireframe brief |
| 1–2 | | Connectors | Graph model | Monte Carlo core | Wireframes, user tests |
| 3 | Integration checkpoint 1 | Snapshots, entity resolution | Criticality, concentration | Migration alternatives | OpenAPI spec, mocked UI |
| 4–5 | | Ownership verification, labels | Maintenance model, coverage | Allocator (greedy) | Simulator UI, trace view |
| 6 | Integration checkpoint 2 | Attribution ledger | Exposure, intervals | Optimality gap tests | Allocation comparison UI |
| 7 | | Flow conservation checks | Validation cases | Sensitivity analysis | Entity pages |
| 8–9 | Integration checkpoint 3 | Evidence trail API | Hand-validation write-up | Seeded reproducibility | Reports, hash verification |
| 10 | | Ingestion scheduling | | | Methodology and limitations pages |
| 11 | | | | | Pilot outreach |
| 12 | Go/no-go review | | | | Pilot readout |

**Integration checkpoints**
- **Week 3:** Evidence output feeds the risk engine. API contract agreed and frozen for the frontend.
- **Week 6:** First real risk and allocation outputs. The team reviews the ten highest-exposure packages and challenges each one.
- **Week 9:** End-to-end demo: seed data, labels, risk, simulation, allocation, report, hash verification.
- **Week 12:** Pilot readout and decision on continuing.

---

## 16. Validation Plan

A risk product that cannot be validated will not be trusted.

**Known-answer tests:** choose 3–5 packages where the maintenance history, funding, and dependents are known. Compute the components by hand and compare against the engine. Document the comparison in `/docs/validation.md`.

**Backtesting:** where historical funding and maintainer departures are documented, check whether the risk ranking at an earlier date would have flagged packages that later became unmaintained. Report results honestly, including misses.

**Sensitivity testing:** for every headline result, show how it changes when key assumptions move. A recommendation that flips under a 20% change in an assumption is labeled as fragile.

**Expert review:** share the methodology with two or three maintainers and one grant program officer. Log every objection. Objections about the math go to Person 2 and Person 3 before the next release.

**Reproducibility:** rerunning the pipeline on the same snapshot and seed produces identical outputs. This is checked in CI.

---

## 17. Limitations (Stated in the Product)

- Dependency criticality reflects published dependency metadata, which may not capture all runtime or vendored use.
- Maintainer activity is a proxy for maintenance capacity. Some maintainers work through private channels.
- Funding attribution depends on documented grant records. Undocumented funding appears as unknown.
- Wallet ownership is verified only for the seed set. Other attributions are labeled inferred.
- Migration costs and maintenance requirements are estimates with stated bounds. They are not quotes.
- Allocation recommendations are modeled optimizations under stated assumptions. They are decision support, not financial advice.
- Report integrity hashes prove that a report has not changed. They do not prove its contents are accurate.

---

## 18. Risks and Mitigations

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Existing products cover the same ground | High | High | Differentiate on risk-constrained allocation and evidence separation; verify competitors before pitch |
| Funding data is too sparse for coverage claims | High | High | Interval outputs; "insufficient data" state; restrict demo to well-documented grant round |
| Wallet attribution is wrong | Medium | High | Ownership separated from transactions; conservative default labels |
| Judges see the simulator as speculative | Medium | Medium | Illustrative labeling; sensitivity analysis; alternatives shown |
| Allocation recommendations seem arbitrary | Medium | High | Show the objective, constraints, sensitivity, and committee comparison |
| API rate limits or data licensing | Medium | Medium | Snapshot caching; check licenses before using Ecosyste.ms or grant datasets |
| Team scope too large for demo | High | High | Strict hackathon scope in Section 11; roadmap shown separately |

---

## 19. Business Model and Go-to-Market

**Customers**
1. **Grant programs and foundations:** paid allocation analysis per funding round, plus subscription monitoring. Primary early buyer.
2. **Enterprises with open-source supply-chain obligations:** risk reports on the dependencies they consume, with funding-gap context.
3. **Funding intermediaries:** platforms that distribute public-goods funding and want better allocation evidence.

**Pricing hypothesis (to test in pilot, not a commitment):** per-round fee for grant programs; annual subscription for continuous monitoring; enterprise plans priced by dependency footprint.

**Pilot plan:** approach 3–5 grant programs in Week 11. Offer a free allocation analysis for one round in exchange for feedback and permission to publish results. Track willingness to pay explicitly.

**Success metric for pilot:** at least two programs state they would use the allocation output in a real decision, and the objections they raise are logged and triaged.

---

## 20. Judge Q&A Preparation

**Q: Ecosyste.ms already does dependency-based funding. Why is this different?**
A: They distribute or inform funding by dependency structure. We optimize allocation against a stated maintenance-risk objective under a budget constraint, and we show how sensitive the answer is to each assumption. The distinction is the objective and the uncertainty, not the dependency data.

**Q: A transaction is public. Why isn't that proof of funding?**
A: It isn't. A transfer proves money moved between two addresses. It becomes funding evidence only when a documented grant or verified relationship links it to a project. Our edges keep those three facts separate and carry the weakest label forward.

**Q: How do you know your migration cost is right?**
A: We don't claim it is exact. It's a distribution built from stated hours, rates, and dependent counts, with a sensitivity ranking showing which input matters most. We present it as a model with ranges.

**Q: What if the optimizer's answer is wrong?**
A: It's a heuristic with a measured optimality gap on small instances, reported in the product. The committee can compare it against its own proposal and see the modeled difference. It supports a decision; it doesn't replace one.

**Q: Isn't the hash just decoration?**
A: No, but it proves less than people assume. It proves the report hasn't been altered since publication. It doesn't prove the report is correct. Correctness comes from the evidence trail behind each claim, which we show.

**Q: Why would a grant committee trust this?**
A: Because it shows its uncertainty. It refuses to produce numbers where data is insufficient, and it shows which assumptions drive each recommendation. Committees are used to being challenged; this gives them the material to do it.

**Q: What is the defensible moat?**
A: The evidence model, the labeled and versioned dataset that accumulates over time, and relationships with grant programs that adopt the allocation workflow. The code alone is not the moat.

**Q: Why not just build this as a research paper?**
A: Because the decision workflow is the product. Research establishes the method; STRATUM turns it into a tool a committee uses before a deadline.

---

## 21. Open Decisions for the Team (Resolve in Week 0)

1. Confirm ecosystem (npm recommended) and package set.
2. Confirm grant round and recipient data source for the demo.
3. Confirm wallet set and ownership evidence available for each.
4. Decide on the default hazard model and its parameter ranges, with written justification.
5. Decide whether the composite priority score is shown at all in the demo, or only components.
6. Confirm licensing and terms for each external dataset before ingestion.
7. Agree on the hackathon scope list in Section 11 and freeze it.

---

## 22. Closing Position

STRATUM does not claim to have discovered that open-source software is underfunded or that dependency data matters. Those ideas are established. What it offers is a decision tool: a way for a grant committee to see where its money goes, how confident the evidence is, what failure would cost, and where the next dollar would reduce the most modeled risk, with every assumption visible.

The team's job is to make that tool credible before it is impressive. Build the evidence model first, validate the numbers second, and make the demo show the uncertainty honestly. A product that says "we don't know yet" in the right places will be trusted more than one that is certain everywhere.
