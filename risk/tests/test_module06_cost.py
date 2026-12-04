"""Offline tests for Module 06 annual maintenance cost estimator."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from risk.maintenance.cost import (
    DEFAULT_SCENARIO_ASSUMPTIONS,
    estimate_annual_maintenance_cost,
)
from risk.schemas import (
    DataStatus,
    MonorepoAllocationShare,
    RepoLink,
    RiskModelAssumptions,
)


def test_default_200_300_hours_at_50_80_rate_gives_10k_to_24k() -> None:
    est = estimate_annual_maintenance_cost(
        "package:npm:ethers",
        assumptions=DEFAULT_SCENARIO_ASSUMPTIONS,
        repo_link=RepoLink.from_github_slug("ethers-io/ethers.js", mapping_source="test"),
    )
    assert est.maintenance_requirement_usd.value_low == pytest.approx(10000.0)
    assert est.maintenance_requirement_usd.value_high == pytest.approx(24000.0)
    assert est.central_estimate_usd == pytest.approx(16250.0)
    assert est.maintenance_requirement_usd.status == DataStatus.SCENARIO
    assert est.is_observed_bill is False


def test_missing_assumptions_returns_unknown() -> None:
    est = estimate_annual_maintenance_cost("package:npm:ethers", assumptions=None)
    assert est.maintenance_requirement_usd.value_low is None
    assert est.maintenance_requirement_usd.value_high is None
    assert est.maintenance_requirement_usd.status == DataStatus.UNKNOWN


def test_invalid_ranges_and_zero_denominator_rejected() -> None:
    with pytest.raises(ValidationError):
        RiskModelAssumptions(
            assumption_id="zero-hours",
            hours_low=0.0,
            hours_high=100.0,
            hourly_rate_usd_low=50.0,
            hourly_rate_usd_high=80.0,
            rationale="Zero hours invalid for denominator",
        )

    with pytest.raises(ValidationError):
        RiskModelAssumptions(
            assumption_id="reversed-rates",
            hours_low=100.0,
            hours_high=200.0,
            hourly_rate_usd_low=90.0,
            hourly_rate_usd_high=80.0,
            rationale="Reversed rates",
        )


def test_monorepo_ambiguity_blocks_copying_full_cost_without_share() -> None:
    mono_repo = RepoLink.from_github_slug(
        "wevm/wagmi",
        mapping_source="test",
        is_monorepo=True,
    )
    ambig = estimate_annual_maintenance_cost(
        "package:npm:wagmi",
        assumptions=DEFAULT_SCENARIO_ASSUMPTIONS,
        repo_link=mono_repo,
    )
    assert ambig.monorepo_ambiguous is True
    assert ambig.maintenance_requirement_usd.value_low is None
    assert ambig.maintenance_requirement_usd.value_high is None
    assert ambig.maintenance_requirement_usd.status == DataStatus.INSUFFICIENT_DATA

    allocated = estimate_annual_maintenance_cost(
        "package:npm:wagmi",
        assumptions=DEFAULT_SCENARIO_ASSUMPTIONS,
        repo_link=mono_repo,
        monorepo_share=MonorepoAllocationShare(
            repo_id="repository:github:wevm/wagmi",
            package_id="package:npm:wagmi",
            share_fraction=0.4,
            rationale="Documented 40% share across monorepo packages",
        ),
    )
    assert allocated.monorepo_ambiguous is False
    assert allocated.maintenance_requirement_usd.value_low == pytest.approx(4000.0)
    assert allocated.maintenance_requirement_usd.value_high == pytest.approx(9600.0)
    assert allocated.scope_level == "monorepo_allocated"
