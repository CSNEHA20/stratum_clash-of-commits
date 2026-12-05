# Local integration status — 4 December 2026

The latest remote `dev` (commit `b60e7bb`) contained Sneha's Member 2 risk engine. It was merged with Member 1's `real-v2` evidence work into local `dev` without file conflicts. The Member 2 adapter now labels its graph with the actual snapshot ID. The read-only localhost preview loads `real-v2`, validates its raw source pointers, evaluates Member 2's engine, and exposes evidence, grants, transfers, packages, graph and blast radius through local API routes.

The remote `joel-member3` branch (commit `b536946`) contains a different `risk/` implementation and dependency mapper. It does not contain the planned `simulation/` module, so it was not merged over Sneha's risk engine. No `api/` or `web/` branch is present on this remote. The local preview is a usable integration surface for the available modules; it is not a completed Member 3 simulation or Member 4 product.

`real-v2` has 45 grant allocations, eight verified transfer events and 20 package observations. No grant-period payment can be confirmed under the v2 attribution rule without an explicit payout reference. All 20 Member 2 package risk records are excluded from funding-gap ranking because essential funding or maintenance observations are missing. Model estimates and unknown historical values remain labeled separately.

Checks: 78 Member 1, Member 2, and local integration tests pass; the release gate verifies all 139 raw captures and 178 evidence records. The localhost preview was opened and its package and grant views checked. Three deps.dev requests remain HTTP 404. Generated risk JSON can be reproduced with `python -m risk.cli run --risk-inputs data/processed/real-v2/member2_risk_inputs.json --output-dir data/processed/real-v2/risk`.
