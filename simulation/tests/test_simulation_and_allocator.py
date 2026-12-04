"""Tests for F5 Maintainer Loss Simulator and F6 Constrained Capital Allocator."""

from __future__ import annotations

import pytest

from simulation.allocator import optimize_capital_allocation
from simulation.models import AllocationCandidate, AllocationRequest, SimulationRequest
from simulation.simulator import run_maintainer_loss_simulation


def test_simulation_deterministic_reproducibility_and_four_alternatives() -> None:
    req = SimulationRequest(
        package_id="package:npm:@noble/hashes",
        canonical_name="@noble/hashes",
        affected_dependents_count=40,
        direct_dependents_count=12,
        transitive_dependents_count=28,
        affected_package_ids=["package:npm:ethers", "package:npm:viem"],
        current_annual_funding_usd=None,
        migration_hours_low=20.0,
        migration_hours_expected=40.0,
        migration_hours_high=80.0,
        hourly_rate_usd=85.0,
        horizon_years=1.0,
        hazard_rate_lambda=0.35,
        monte_carlo_runs=1000,
        seed=1234,
    )
    r1 = run_maintainer_loss_simulation(req)
    r2 = run_maintainer_loss_simulation(req)
    assert r1.model_dump() == r2.model_dump()
    assert r1.is_scenario is True
    assert r1.current_annual_funding_usd is None
    assert len(r1.alternatives) == 4
    assert {a.alternative_id for a in r1.alternatives} == {
        "fund_successor",
        "migrate_dependents",
        "fork_and_maintain",
        "accept_risk",
    }
    for alt in r1.alternatives:
        assert alt.p10_usd <= alt.median_usd <= alt.p90_usd
    assert len(r1.sensitivity_drivers) == 4
    assert r1.sensitivity_drivers[0].abs_correlation >= r1.sensitivity_drivers[-1].abs_correlation


def test_allocator_budget_conservation_exclusions_optimality_gap_and_committee_comparison() -> None:
    candidates = [
        AllocationCandidate(
            package_id="package:npm:pkg-high-risk",
            canonical_name="pkg-high-risk",
            maintenance_requirement_usd=50000.0,
            current_funding_usd=5000.0,
            migration_cost_usd=400000.0,
            base_hazard_lambda0=0.40,
            responsiveness_kappa=1.2,
            min_floor_usd=10000.0,
        ),
        AllocationCandidate(
            package_id="package:npm:pkg-medium-risk",
            canonical_name="pkg-medium-risk",
            maintenance_requirement_usd=80000.0,
            current_funding_usd=40000.0,
            migration_cost_usd=180000.0,
            base_hazard_lambda0=0.20,
            responsiveness_kappa=1.0,
            min_floor_usd=5000.0,
        ),
        # Unknown funding MUST be excluded (never treated as zero!)
        AllocationCandidate(
            package_id="package:npm:pkg-unknown-funding",
            canonical_name="pkg-unknown-funding",
            maintenance_requirement_usd=40000.0,
            current_funding_usd=None,
            migration_cost_usd=500000.0,
        ),
    ]

    req = AllocationRequest(
        budget_usd=100000.0,
        maintenance_reserve_min_usd=10000.0,
        horizon_years=1.0,
        planning_mode="observed_only",
        candidates=candidates,
        committee_proposal={
            "package:npm:pkg-high-risk": 20000.0,
            "package:npm:pkg-medium-risk": 70000.0,
        },
    )
    res = optimize_capital_allocation(req)
    assert res.total_allocated_usd + res.reserve_allocated_usd <= res.budget_usd + 0.01
    assert len(res.excluded_candidates) == 1
    assert res.excluded_candidates[0].package_id == "package:npm:pkg-unknown-funding"
    assert len(res.recommendations) == 2
    assert res.total_loss_after_usd < res.total_loss_before_usd
    assert res.additional_loss_avoided_vs_committee_usd is not None
    assert res.additional_loss_avoided_vs_committee_usd >= 0.0
    assert res.optimality_gap_usd is not None
    assert len(res.sensitivity_analysis) == 4


def test_allocator_excludes_hypothetical_in_observed_only_mode() -> None:
    c = AllocationCandidate(
        package_id="package:npm:hypo",
        canonical_name="hypo",
        maintenance_requirement_usd=30000.0,
        current_funding_usd=0.0,
        migration_cost_usd=100000.0,
        is_hypothetical_funding=True,
    )
    obs_res = optimize_capital_allocation(
        AllocationRequest(budget_usd=50000.0, planning_mode="observed_only", candidates=[c])
    )
    assert len(obs_res.recommendations) == 0
    assert len(obs_res.excluded_candidates) == 1

    hypo_res = optimize_capital_allocation(
        AllocationRequest(budget_usd=50000.0, planning_mode="hypothetical_planning", candidates=[c])
    )
    assert len(hypo_res.recommendations) == 1
    assert hypo_res.total_allocated_usd == 50000.0
