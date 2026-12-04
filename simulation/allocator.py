"""Module F6: Constrained Capital Allocation Engine (`STRATUM_PS03_Project_Plan.md` §5 Engine 4).

Effect model:
  lambda_i(x) = lambda0_i * exp(-kappa_i * (A_i + x) / M_i)
  Loss_i(x)   = MigrationCost_i * (1 - exp(-lambda_i(x) * T))

Objective:
  minimize sum_i Loss_i(x_i)
  subject to sum_i x_i + reserve <= budget_usd, x_i >= floor_i, x_i >= 0, reserve >= R_min.

Uses greedy marginal loss reduction per dollar, reports exact grid optimality gap on
small instances (<= 5 eligible candidates), compares against optional committee proposal,
and runs +/-50% sensitivity sweeps on kappa and lambda0.
"""

from __future__ import annotations

import itertools
import math

from simulation.models import (
    AllocationCandidate,
    AllocationRequest,
    AllocationResult,
    ExcludedCandidateItem,
    RecommendedAllocationItem,
    SensitivityScenarioSummary,
    compute_canonical_sha256,
)


def modeled_loss(
    *,
    migration_cost_usd: float,
    lambda0: float,
    kappa: float,
    current_funding_usd: float,
    allocated_usd: float,
    maintenance_req_usd: float,
    horizon_years: float,
) -> float:
    """Compute exact Engine 4 modeled expected loss Loss_i(x)."""
    cov = (current_funding_usd + allocated_usd) / maintenance_req_usd
    lam_x = lambda0 * math.exp(-kappa * cov)
    p_fail = 1.0 - math.exp(-lam_x * horizon_years)
    return migration_cost_usd * p_fail


def _run_greedy_allocation(
    *,
    eligible: list[AllocationCandidate],
    budget_usd: float,
    reserve_min_usd: float,
    horizon_years: float,
    step_usd: float,
    kappa_mult: float = 1.0,
    lambda_mult: float = 1.0,
) -> tuple[dict[str, float], float]:
    """Allocate `budget_usd - reserve_min_usd` via greedy marginal loss reduction."""
    alloc: dict[str, float] = {c.package_id: 0.0 for c in eligible}
    distributable = max(0.0, budget_usd - reserve_min_usd)

    # First satisfy minimum floors deterministically
    total_floors = sum(c.min_floor_usd for c in eligible)
    if total_floors > distributable + 1e-6:
        raise ValueError(
            f"Sum of minimum floors (${total_floors:,.2f}) exceeds distributable budget (${distributable:,.2f})"
        )
    for c in eligible:
        alloc[c.package_id] = c.min_floor_usd
    remaining = distributable - total_floors

    while remaining > 1e-6 and eligible:
        inc = min(step_usd, remaining)
        best_pkg: str | None = None
        best_gain = -1.0

        for c in sorted(eligible, key=lambda item: item.package_id):
            assert c.migration_cost_usd is not None
            assert c.current_funding_usd is not None
            assert c.maintenance_requirement_usd is not None
            cur_x = alloc[c.package_id]
            l_before = modeled_loss(
                migration_cost_usd=c.migration_cost_usd,
                lambda0=c.base_hazard_lambda0 * lambda_mult,
                kappa=c.responsiveness_kappa * kappa_mult,
                current_funding_usd=c.current_funding_usd,
                allocated_usd=cur_x,
                maintenance_req_usd=c.maintenance_requirement_usd,
                horizon_years=horizon_years,
            )
            l_after = modeled_loss(
                migration_cost_usd=c.migration_cost_usd,
                lambda0=c.base_hazard_lambda0 * lambda_mult,
                kappa=c.responsiveness_kappa * kappa_mult,
                current_funding_usd=c.current_funding_usd,
                allocated_usd=cur_x + inc,
                maintenance_req_usd=c.maintenance_requirement_usd,
                horizon_years=horizon_years,
            )
            gain = l_before - l_after
            if gain > best_gain:
                best_gain = gain
                best_pkg = c.package_id

        if best_pkg is None or best_gain <= 0.0:
            break
        alloc[best_pkg] = round(alloc[best_pkg] + inc, 6)
        remaining = round(remaining - inc, 6)

    total_loss_after = 0.0
    for c in eligible:
        assert c.migration_cost_usd is not None
        assert c.current_funding_usd is not None
        assert c.maintenance_requirement_usd is not None
        total_loss_after += modeled_loss(
            migration_cost_usd=c.migration_cost_usd,
            lambda0=c.base_hazard_lambda0 * lambda_mult,
            kappa=c.responsiveness_kappa * kappa_mult,
            current_funding_usd=c.current_funding_usd,
            allocated_usd=alloc[c.package_id],
            maintenance_req_usd=c.maintenance_requirement_usd,
            horizon_years=horizon_years,
        )
    return alloc, total_loss_after


def _compute_exact_grid_optimality_gap(
    *,
    eligible: list[AllocationCandidate],
    budget_usd: float,
    reserve_min_usd: float,
    horizon_years: float,
    greedy_loss_after: float,
) -> tuple[float | None, float | None, str]:
    """Compute exact discrete-grid optimality gap when <= 5 eligible candidates exist."""
    k = len(eligible)
    if k == 0:
        return None, None, "No eligible candidates to benchmark."
    if k > 5:
        return (
            None,
            None,
            f"Instance has {k} eligible candidates (>5); brute-force optimality gap skipped for performance.",
        )

    distributable = max(0.0, budget_usd - reserve_min_usd)
    floors = [c.min_floor_usd for c in eligible]
    free_budget = distributable - sum(floors)
    grid_units = 10 if k <= 4 else 8
    unit_usd = free_budget / grid_units if grid_units > 0 else 0.0

    best_exact_loss = greedy_loss_after

    def _compositions(total: int, parts: int):
        if parts == 1:
            yield (total,)
            return
        for v in range(total + 1):
            for rest in _compositions(total - v, parts - 1):
                yield (v,) + rest

    for comp in _compositions(grid_units, k):
        loss_sum = 0.0
        for idx, c in enumerate(eligible):
            assert c.migration_cost_usd is not None
            assert c.current_funding_usd is not None
            assert c.maintenance_requirement_usd is not None
            x_val = floors[idx] + comp[idx] * unit_usd
            loss_sum += modeled_loss(
                migration_cost_usd=c.migration_cost_usd,
                lambda0=c.base_hazard_lambda0,
                kappa=c.responsiveness_kappa,
                current_funding_usd=c.current_funding_usd,
                allocated_usd=x_val,
                maintenance_req_usd=c.maintenance_requirement_usd,
                horizon_years=horizon_years,
            )
        if loss_sum < best_exact_loss:
            best_exact_loss = loss_sum

    gap_usd = max(0.0, round(greedy_loss_after - best_exact_loss, 2))
    gap_pct = round((gap_usd / best_exact_loss * 100.0), 4) if best_exact_loss > 0 else 0.0
    note = f"Benchmarked against {grid_units}-unit exact discrete grid across {k} eligible candidates."
    return gap_usd, gap_pct, note


def optimize_capital_allocation(req: AllocationRequest) -> AllocationResult:
    """Solve constrained capital allocation with explicit exclusion & sensitivity analysis."""
    eligible: list[AllocationCandidate] = []
    excluded: list[ExcludedCandidateItem] = []

    for c in sorted(req.candidates, key=lambda item: item.package_id):
        reasons: list[str] = []
        if c.maintenance_requirement_usd is None:
            reasons.append("Missing maintenance requirement M_i.")
        if c.migration_cost_usd is None:
            reasons.append("Missing migration cost exposure estimate.")
        if c.current_funding_usd is None:
            reasons.append("Current attributed funding A_i is UNKNOWN (null; never treated as zero).")
        if req.planning_mode == "observed_only" and c.is_hypothetical_funding:
            reasons.append("Candidate relies on hypothetical planning funding, excluded in observed_only mode.")

        if reasons:
            excluded.append(
                ExcludedCandidateItem(
                    package_id=c.package_id,
                    canonical_name=c.canonical_name,
                    reasons=reasons,
                )
            )
        else:
            eligible.append(c)

    step_usd = req.step_usd or max(100.0, round((req.budget_usd - req.maintenance_reserve_min_usd) / 200.0, 2))

    alloc_map, total_loss_after = _run_greedy_allocation(
        eligible=eligible,
        budget_usd=req.budget_usd,
        reserve_min_usd=req.maintenance_reserve_min_usd,
        horizon_years=req.horizon_years,
        step_usd=step_usd,
    )

    recommendations: list[RecommendedAllocationItem] = []
    total_loss_before = 0.0
    for c in eligible:
        assert c.migration_cost_usd is not None
        assert c.current_funding_usd is not None
        assert c.maintenance_requirement_usd is not None
        x_i = round(alloc_map[c.package_id], 2)
        l_before = modeled_loss(
            migration_cost_usd=c.migration_cost_usd,
            lambda0=c.base_hazard_lambda0,
            kappa=c.responsiveness_kappa,
            current_funding_usd=c.current_funding_usd,
            allocated_usd=0.0,
            maintenance_req_usd=c.maintenance_requirement_usd,
            horizon_years=req.horizon_years,
        )
        l_after = modeled_loss(
            migration_cost_usd=c.migration_cost_usd,
            lambda0=c.base_hazard_lambda0,
            kappa=c.responsiveness_kappa,
            current_funding_usd=c.current_funding_usd,
            allocated_usd=x_i,
            maintenance_req_usd=c.maintenance_requirement_usd,
            horizon_years=req.horizon_years,
        )
        total_loss_before += l_before
        reduction = max(0.0, l_before - l_after)
        cov_before = round(c.current_funding_usd / c.maintenance_requirement_usd, 4)
        cov_after = round((c.current_funding_usd + x_i) / c.maintenance_requirement_usd, 4)
        m_ret = round(reduction / x_i, 4) if x_i > 0 else 0.0

        comm_x = (
            round(float(req.committee_proposal.get(c.package_id, 0.0)), 2)
            if req.committee_proposal is not None
            else None
        )
        rationale = (
            f"Reduces modeled expected loss by ${reduction:,.2f} (coverage {cov_before:.0%} -> {cov_after:.0%}; "
            f"kappa={c.responsiveness_kappa}, lambda0={c.base_hazard_lambda0})."
            if x_i > 0
            else "Marginal loss reduction per dollar ranked below funded peers within budget."
        )
        recommendations.append(
            RecommendedAllocationItem(
                package_id=c.package_id,
                canonical_name=c.canonical_name,
                allocated_usd=x_i,
                committee_proposed_usd=comm_x,
                current_funding_usd=round(c.current_funding_usd, 2),
                maintenance_requirement_usd=round(c.maintenance_requirement_usd, 2),
                coverage_before=cov_before,
                coverage_after=cov_after,
                modeled_loss_before_usd=round(l_before, 2),
                modeled_loss_after_usd=round(l_after, 2),
                loss_reduction_usd=round(reduction, 2),
                marginal_return_per_dollar=m_ret,
                rationale=rationale,
                is_hypothetical_funding=c.is_hypothetical_funding,
                evidence_ids=c.evidence_ids,
            )
        )

    recommendations.sort(key=lambda r: (-r.allocated_usd, -r.loss_reduction_usd, r.package_id))
    total_allocated = round(sum(r.allocated_usd for r in recommendations), 2)
    reserve_allocated = round(req.maintenance_reserve_min_usd, 2)
    unallocated = max(0.0, round(req.budget_usd - total_allocated - reserve_allocated, 2))

    # Optional committee proposal comparison
    committee_loss_after: float | None = None
    additional_avoided: float | None = None
    if req.committee_proposal is not None and eligible:
        c_loss = 0.0
        for c in eligible:
            assert c.migration_cost_usd is not None
            assert c.current_funding_usd is not None
            assert c.maintenance_requirement_usd is not None
            cx = max(0.0, float(req.committee_proposal.get(c.package_id, 0.0)))
            c_loss += modeled_loss(
                migration_cost_usd=c.migration_cost_usd,
                lambda0=c.base_hazard_lambda0,
                kappa=c.responsiveness_kappa,
                current_funding_usd=c.current_funding_usd,
                allocated_usd=cx,
                maintenance_req_usd=c.maintenance_requirement_usd,
                horizon_years=req.horizon_years,
            )
        committee_loss_after = round(c_loss, 2)
        additional_avoided = round(c_loss - total_loss_after, 2)

    gap_usd, gap_pct, gap_note = _compute_exact_grid_optimality_gap(
        eligible=eligible,
        budget_usd=req.budget_usd,
        reserve_min_usd=req.maintenance_reserve_min_usd,
        horizon_years=req.horizon_years,
        greedy_loss_after=total_loss_after,
    )

    # Sensitivity analysis: +/- 50% on kappa and lambda0 per §5 Engine 4
    base_top = recommendations[0].package_id if recommendations and recommendations[0].allocated_usd > 0 else None
    sweeps = [
        ("kappa_minus_50pct", 0.5, 1.0),
        ("kappa_plus_50pct", 1.5, 1.0),
        ("lambda_minus_50pct", 1.0, 0.5),
        ("lambda_plus_50pct", 1.0, 1.5),
    ]
    sensitivity: list[SensitivityScenarioSummary] = []
    any_flip = False
    for s_name, km, lm in sweeps:
        s_alloc, s_loss = _run_greedy_allocation(
            eligible=eligible,
            budget_usd=req.budget_usd,
            reserve_min_usd=req.maintenance_reserve_min_usd,
            horizon_years=req.horizon_years,
            step_usd=step_usd,
            kappa_mult=km,
            lambda_mult=lm,
        )
        s_top = (
            max(s_alloc.items(), key=lambda kv: (kv[1], kv[0]))[0]
            if s_alloc and max(s_alloc.values()) > 0
            else None
        )
        flipped = base_top is not None and s_top != base_top
        if flipped:
            any_flip = True
        sensitivity.append(
            SensitivityScenarioSummary(
                scenario_name=s_name,
                kappa_multiplier=km,
                lambda_multiplier=lm,
                total_loss_after_usd=round(s_loss, 2),
                top_recipient_id=s_top,
                rank_flipped=flipped,
                allocations_usd={k: round(v, 2) for k, v in sorted(s_alloc.items())},
            )
        )

    inputs_hash = compute_canonical_sha256(req.model_dump(mode="json"))

    return AllocationResult(
        planning_mode=req.planning_mode,
        snapshot_id=req.snapshot_id,
        budget_usd=round(req.budget_usd, 2),
        reserve_allocated_usd=reserve_allocated,
        total_allocated_usd=total_allocated,
        unallocated_budget_usd=unallocated,
        total_loss_before_usd=round(total_loss_before, 2),
        total_loss_after_usd=round(total_loss_after, 2),
        total_loss_reduction_usd=round(max(0.0, total_loss_before - total_loss_after), 2),
        committee_total_loss_after_usd=committee_loss_after,
        additional_loss_avoided_vs_committee_usd=additional_avoided,
        optimality_gap_usd=gap_usd,
        optimality_gap_pct=gap_pct,
        optimality_gap_note=gap_note,
        fragile_under_sensitivity=any_flip,
        recommendations=recommendations,
        excluded_candidates=excluded,
        sensitivity_analysis=sensitivity,
        inputs_hash=inputs_hash,
    )
