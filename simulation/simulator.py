"""Module F5: Deterministic seeded Monte Carlo Maintainer Loss Simulator.

Implements `STRATUM_PS03_Project_Plan.md` §6:
- Computes P_fail(T) = 1 - exp(-lambda * T)
- Compares 4 remediation alternatives: fund_successor, migrate_dependents,
  fork_and_maintain, and accept_risk.
- Computes Spearman rank-correlation sensitivity ranking across stochastic inputs.
- Produces identical outputs for identical seeds and inputs.
"""

from __future__ import annotations

import math

import numpy as np

from simulation.models import (
    SensitivityDriver,
    SimulationAlternative,
    SimulationRequest,
    SimulationResult,
    compute_canonical_sha256,
)


def _percentiles(arr: np.ndarray) -> tuple[float, float, float, float]:
    p10, p50, p90 = np.percentile(arr, [10, 50, 90])
    return (
        round(float(p10), 2),
        round(float(p50), 2),
        round(float(p90), 2),
        round(float(np.mean(arr)), 2),
    )


def _average_ranks(arr: np.ndarray) -> np.ndarray:
    """Tie-aware average ranks matching scipy.stats.rankdata(method='average')."""
    order = np.argsort(arr, kind="mergesort")
    sorted_arr = arr[order]
    n = len(sorted_arr)
    ranks = np.empty(n, dtype=float)
    i = 0
    while i < n:
        j = i + 1
        while j < n and sorted_arr[j] == sorted_arr[i]:
            j += 1
        avg_rank = 0.5 * (i + j - 1) + 1.0
        ranks[order[i:j]] = avg_rank
        i = j
    return ranks


def _safe_spearman(x: np.ndarray, y: np.ndarray) -> float:
    if np.std(x) == 0 or np.std(y) == 0:
        return 0.0
    rx = _average_ranks(x)
    ry = _average_ranks(y)
    if np.std(rx) == 0 or np.std(ry) == 0:
        return 0.0
    corr = float(np.corrcoef(rx, ry)[0, 1])
    if not math.isfinite(corr):
        return 0.0
    return round(corr, 4)


def run_maintainer_loss_simulation(req: SimulationRequest) -> SimulationResult:
    """Run deterministic Monte Carlo maintainer-loss scenario simulation."""
    rng = np.random.default_rng(req.seed)
    n = req.monte_carlo_runs
    p_fail = round(1.0 - math.exp(-req.hazard_rate_lambda * req.horizon_years), 6)

    # Sample stochastic inputs with fixed seed
    if req.migration_hours_low == req.migration_hours_high:
        mig_hours = np.full(n, req.migration_hours_expected, dtype=float)
    else:
        mig_hours = rng.triangular(
            left=req.migration_hours_low,
            mode=req.migration_hours_expected,
            right=req.migration_hours_high,
            size=n,
        )

    rate_samples = rng.triangular(
        left=req.hourly_rate_usd * 0.8,
        mode=req.hourly_rate_usd,
        right=req.hourly_rate_usd * 1.25,
        size=n,
    )
    # Scope uncertainty: fraction of affected dependents actually requiring active migration (50%–100%)
    scope_factor = rng.uniform(0.5, 1.0, size=n)
    effective_dependents = max(1, req.affected_dependents_count) if req.affected_dependents_count > 0 else 0
    failure_occurs = rng.binomial(1, min(1.0, max(0.0, p_fail)), size=n).astype(float)

    # Direct vs indirect dependent cost breakdown (median scenario)
    direct_n = req.direct_dependents_count
    indirect_n = req.transitive_dependents_count
    if direct_n + indirect_n == 0 and effective_dependents > 0:
        direct_n = effective_dependents

    direct_cost_arr = direct_n * scope_factor * mig_hours * rate_samples
    # Transitive dependents face ~60% of direct migration effort on average (adaptation/testing/re-pinning)
    indirect_cost_arr = indirect_n * scope_factor * (mig_hours * 0.6) * rate_samples
    full_migration_cost_arr = direct_cost_arr + indirect_cost_arr

    # Alternative 1: Fund a successor maintainer (reduces residual hazard by ~70% in scenario model)
    successor_cost_multiplier = rng.triangular(0.85, 1.0, 1.3, size=n)
    successor_direct_cost = req.successor_annual_cost_usd * req.horizon_years * successor_cost_multiplier
    residual_fail = rng.binomial(1, min(1.0, p_fail * 0.30), size=n).astype(float)
    alt_fund_arr = successor_direct_cost + residual_fail * full_migration_cost_arr * 0.4

    # Alternative 2: Migrate affected dependents proactively / reactively
    alt_migrate_arr = full_migration_cost_arr

    # Alternative 3: Fork and maintain with dedicated team
    fork_setup_arr = req.fork_setup_hours * rate_samples
    fork_maint_arr = req.fork_annual_maintenance_usd * req.horizon_years * rng.triangular(0.85, 1.0, 1.25, size=n)
    alt_fork_arr = fork_setup_arr + fork_maint_arr

    # Alternative 4: Accept risk (do nothing -> incur migration + incident premium of 1.35x if failure occurs)
    alt_accept_arr = failure_occurs * full_migration_cost_arr * 1.35

    f_p10, f_p50, f_p90, f_mean = _percentiles(alt_fund_arr)
    m_p10, m_p50, m_p90, m_mean = _percentiles(alt_migrate_arr)
    k_p10, k_p50, k_p90, k_mean = _percentiles(alt_fork_arr)
    a_p10, a_p50, a_p90, a_mean = _percentiles(alt_accept_arr)

    alternatives = [
        SimulationAlternative(
            alternative_id="fund_successor",
            label="Fund a successor maintainer",
            p10_usd=f_p10,
            median_usd=f_p50,
            p90_usd=f_p90,
            mean_usd=f_mean,
            restore_time_weeks_low=2.0,
            restore_time_weeks_high=6.0,
            residual_risk_note="Reduces modeled departure hazard by ~70% in scenario; does not guarantee failure is prevented.",
        ),
        SimulationAlternative(
            alternative_id="migrate_dependents",
            label="Migrate affected dependents to alternatives",
            p10_usd=m_p10,
            median_usd=m_p50,
            p90_usd=m_p90,
            mean_usd=m_mean,
            restore_time_weeks_low=4.0,
            restore_time_weeks_high=16.0,
            residual_risk_note="Eliminates exposure to target package once migration completes; high coordination cost across dependents.",
        ),
        SimulationAlternative(
            alternative_id="fork_and_maintain",
            label="Fork and maintain with dedicated engineering team",
            p10_usd=k_p10,
            median_usd=k_p50,
            p90_usd=k_p90,
            mean_usd=k_mean,
            restore_time_weeks_low=1.0,
            restore_time_weeks_high=4.0,
            residual_risk_note="Fastest continuity for critical consumers; introduces ongoing internal maintenance liability.",
        ),
        SimulationAlternative(
            alternative_id="accept_risk",
            label="Accept risk (do nothing)",
            p10_usd=a_p10,
            median_usd=a_p50,
            p90_usd=a_p90,
            mean_usd=a_mean,
            restore_time_weeks_low=0.0,
            restore_time_weeks_high=24.0,
            residual_risk_note="Zero upfront spend; full emergency migration & security incident exposure if maintainer departs.",
        ),
    ]

    # Sensitivity analysis via Spearman rank correlation against expected failure loss (accept_risk + migrate)
    target_series = alt_accept_arr if np.std(alt_accept_arr) > 0 else alt_migrate_arr
    driver_specs = [
        ("departure_event", "Maintainer departure probability (lambda / horizon)", failure_occurs),
        ("migration_hours", "Migration hours per dependent project", mig_hours),
        ("hourly_rate_usd", "Loaded engineering hourly rate (USD)", rate_samples),
        ("affected_scope_fraction", "Share of dependents requiring active migration", scope_factor),
    ]
    drivers = [
        SensitivityDriver(
            parameter=param,
            label=label,
            rank_correlation=(rc := _safe_spearman(series, target_series)),
            abs_correlation=round(abs(rc), 4),
        )
        for param, label, series in driver_specs
    ]
    drivers.sort(key=lambda d: (-d.abs_correlation, d.parameter))

    assumptions_used = req.model_dump(mode="json")
    inputs_hash = compute_canonical_sha256(assumptions_used)

    return SimulationResult(
        package_id=req.package_id,
        canonical_name=req.canonical_name or req.package_id,
        snapshot_id=req.snapshot_id,
        seed=req.seed,
        runs=n,
        horizon_years=req.horizon_years,
        hazard_rate_lambda=req.hazard_rate_lambda,
        p_fail_horizon=p_fail,
        affected_dependents_count=req.affected_dependents_count,
        direct_dependents_count=direct_n,
        transitive_dependents_count=indirect_n,
        affected_package_ids=sorted(set(req.affected_package_ids)),
        current_annual_funding_usd=req.current_annual_funding_usd,
        direct_migration_cost_median_usd=round(float(np.median(direct_cost_arr)), 2),
        indirect_migration_cost_median_usd=round(float(np.median(indirect_cost_arr)), 2),
        alternatives=alternatives,
        sensitivity_drivers=drivers,
        assumptions_used=assumptions_used,
        inputs_hash=inputs_hash,
    )
