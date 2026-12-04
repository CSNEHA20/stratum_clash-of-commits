"""Transparent scenario-based annual maintenance requirement estimator (§6C).

Computes M_low = hours_low * hourly_rate_usd_low and
M_high = hours_high * hourly_rate_usd_high, keeping public issue/release/advisory
activity strictly as context and handling monorepo allocation ambiguity safely.
"""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from risk.schemas import (
    ActivityObservation,
    DataStatus,
    MonorepoAllocationShare,
    NonNegativeInterval,
    RepoLink,
    RiskModelAssumptions,
)


class MaintenanceCostEstimate(BaseModel):
    """Scenario-labeled annual maintenance requirement estimate in USD."""

    model_config = ConfigDict(extra="forbid")

    package_id: str
    repo_id: Optional[str] = None
    assumption_id: Optional[str] = None
    method_version: str = "risk-v1"
    annual_horizon_years: float = 1.0
    maintenance_requirement_usd: NonNegativeInterval
    central_estimate_usd: Optional[float] = Field(default=None, ge=0)
    is_scenario: bool = True
    is_observed_bill: bool = False
    monorepo_ambiguous: bool = False
    scope_level: str = "package"  # package | monorepo_allocated | repo_unallocated_missing
    activity_context: dict[str, Optional[int]] = Field(default_factory=dict)
    rationale: str = ""
    limitations: list[str] = Field(default_factory=list)


DEFAULT_SCENARIO_ASSUMPTIONS = RiskModelAssumptions(
    assumption_id="scenario-default-oss-v1",
    method_version="risk-v1",
    annual_horizon_years=1.0,
    depth_decay=0.5,
    hours_low=200.0,
    hours_high=300.0,
    hours_central=250.0,
    hourly_rate_usd_low=50.0,
    hourly_rate_usd_high=80.0,
    hourly_rate_usd_central=65.0,
    currency="USD",
    rationale=(
        "Illustrative scenario baseline: 200-300 maintainer hours/year at "
        "$50-$80/hour loaded engineering rate (not an observed maintenance bill)."
    ),
    is_scenario=True,
)


def estimate_annual_maintenance_cost(
    package_id: str,
    *,
    assumptions: Optional[RiskModelAssumptions],
    repo_link: Optional[RepoLink] = None,
    activity: Optional[ActivityObservation] = None,
    monorepo_share: Optional[MonorepoAllocationShare] = None,
) -> MaintenanceCostEstimate:
    """Estimate annual maintenance requirement bounds in USD for a package."""
    context = {
        "merged_pr_events": activity.merged_pr_events if activity else None,
        "release_events": activity.release_events if activity else None,
        "issue_events_context": activity.issue_events_context if activity else None,
        "advisory_events_context": activity.advisory_events_context if activity else None,
    }
    base_limitations = [
        "Scenario-based cost assumption, not an observed maintenance bill or time-tracking ledger.",
        "Public activity counts are displayed as context only; no empirical mapping from counts to labor hours is claimed.",
    ]

    if assumptions is None:
        return MaintenanceCostEstimate(
            package_id=package_id,
            repo_id=repo_link.repo_id if repo_link else None,
            assumption_id=None,
            maintenance_requirement_usd=NonNegativeInterval(
                value_low=None,
                value_high=None,
                status=DataStatus.UNKNOWN,
                unit="USD",
                limitations=[*base_limitations, "Maintenance cost assumptions were not supplied."],
            ),
            central_estimate_usd=None,
            is_scenario=True,
            is_observed_bill=False,
            scope_level="unknown",
            activity_context=context,
            rationale="Missing cost assumptions.",
            limitations=[*base_limitations, "Maintenance cost assumptions were not supplied."],
        )

    m_low = assumptions.hours_low * assumptions.hourly_rate_usd_low
    m_high = assumptions.hours_high * assumptions.hourly_rate_usd_high
    central = (
        assumptions.hours_central * assumptions.hourly_rate_usd_central
        if assumptions.hours_central is not None and assumptions.hourly_rate_usd_central is not None
        else None
    )

    is_monorepo = bool(repo_link and repo_link.is_monorepo)
    if is_monorepo:
        assert repo_link is not None
        if monorepo_share is None or monorepo_share.package_id != package_id or monorepo_share.repo_id != repo_link.repo_id:
            mono_limits = [
                *base_limitations,
                f"Repository '{repo_link.repo_id}' is a shared monorepo without a documented package allocation share; "
                "full repository cost is not copied to individual packages.",
            ]
            return MaintenanceCostEstimate(
                package_id=package_id,
                repo_id=repo_link.repo_id,
                assumption_id=assumptions.assumption_id,
                method_version=assumptions.method_version,
                annual_horizon_years=assumptions.annual_horizon_years,
                maintenance_requirement_usd=NonNegativeInterval(
                    value_low=None,
                    value_high=None,
                    status=DataStatus.INSUFFICIENT_DATA,
                    unit="USD",
                    limitations=mono_limits,
                ),
                central_estimate_usd=None,
                is_scenario=assumptions.is_scenario,
                is_observed_bill=False,
                monorepo_ambiguous=True,
                scope_level="repo_unallocated_missing",
                activity_context=context,
                rationale=assumptions.rationale,
                limitations=mono_limits,
            )

        frac = monorepo_share.share_fraction
        m_low = round(m_low * frac, 2)
        m_high = round(m_high * frac, 2)
        if central is not None:
            central = round(central * frac, 2)
        limits = [
            *base_limitations,
            f"Monorepo cost scaled by documented share {frac:.4f}: {monorepo_share.rationale}",
        ]
        return MaintenanceCostEstimate(
            package_id=package_id,
            repo_id=repo_link.repo_id,
            assumption_id=assumptions.assumption_id,
            method_version=assumptions.method_version,
            annual_horizon_years=assumptions.annual_horizon_years,
            maintenance_requirement_usd=NonNegativeInterval(
                value_low=m_low,
                value_high=m_high,
                status=DataStatus.SCENARIO,
                unit="USD",
                limitations=limits,
            ),
            central_estimate_usd=central,
            is_scenario=assumptions.is_scenario,
            is_observed_bill=False,
            monorepo_ambiguous=False,
            scope_level="monorepo_allocated",
            activity_context=context,
            rationale=assumptions.rationale,
            limitations=limits,
        )

    m_low = round(m_low, 2)
    m_high = round(m_high, 2)
    if central is not None:
        central = round(central, 2)
    return MaintenanceCostEstimate(
        package_id=package_id,
        repo_id=repo_link.repo_id if repo_link else None,
        assumption_id=assumptions.assumption_id,
        method_version=assumptions.method_version,
        annual_horizon_years=assumptions.annual_horizon_years,
        maintenance_requirement_usd=NonNegativeInterval(
            value_low=m_low,
            value_high=m_high,
            status=DataStatus.SCENARIO,
            unit="USD",
            limitations=base_limitations,
        ),
        central_estimate_usd=central,
        is_scenario=assumptions.is_scenario,
        is_observed_bill=False,
        monorepo_ambiguous=False,
        scope_level="package",
        activity_context=context,
        rationale=assumptions.rationale,
        limitations=base_limitations,
    )
