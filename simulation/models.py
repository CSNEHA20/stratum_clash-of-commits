"""Pydantic v2 schemas for STRATUM Failure Simulator (F5) and Funding Advisor (F6)."""

from __future__ import annotations

import hashlib
import json
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

SIMULATION_DISCLAIMER = (
    "SCENARIO MODEL: Migration is not inevitable, and additional funding does not guarantee "
    "failure is prevented. All probability and cost figures are editable scenario estimates, "
    "not empirical predictions."
)

ALLOCATOR_DISCLAIMER = (
    "DECISION SUPPORT SCENARIO: Capital allocation uses a greedy marginal loss-reduction "
    "heuristic under stated hazard and responsiveness (kappa) assumptions. It is decision "
    "support, not financial advice, and is not guaranteed globally optimal on non-convex instances."
)


def compute_canonical_sha256(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


class SimulationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    package_id: str = Field(min_length=1)
    canonical_name: str = Field(default="")
    affected_dependents_count: int = Field(ge=0)
    direct_dependents_count: int = Field(default=0, ge=0)
    transitive_dependents_count: int = Field(default=0, ge=0)
    affected_package_ids: list[str] = Field(default_factory=list)
    current_annual_funding_usd: Optional[float] = Field(default=None, ge=0)
    migration_hours_low: float = Field(default=16.0, gt=0)
    migration_hours_expected: float = Field(default=40.0, gt=0)
    migration_hours_high: float = Field(default=90.0, gt=0)
    hourly_rate_usd: float = Field(default=95.0, gt=0)
    horizon_years: float = Field(default=1.0, gt=0, le=10.0)
    hazard_rate_lambda: float = Field(default=0.25, gt=0, le=5.0)
    successor_annual_cost_usd: float = Field(default=60000.0, ge=0)
    fork_setup_hours: float = Field(default=120.0, gt=0)
    fork_annual_maintenance_usd: float = Field(default=85000.0, ge=0)
    monte_carlo_runs: int = Field(default=2000, ge=100, le=20000)
    seed: int = Field(default=42)
    snapshot_id: str = Field(default="real-v2")

    @model_validator(mode="after")
    def _validate_hours(self) -> SimulationRequest:
        if not (self.migration_hours_low <= self.migration_hours_expected <= self.migration_hours_high):
            raise ValueError(
                "migration_hours must satisfy low <= expected <= high"
            )
        return self


class SimulationAlternative(BaseModel):
    model_config = ConfigDict(extra="forbid")

    alternative_id: Literal[
        "fund_successor",
        "migrate_dependents",
        "fork_and_maintain",
        "accept_risk",
    ]
    label: str
    p10_usd: float
    median_usd: float
    p90_usd: float
    mean_usd: float
    restore_time_weeks_low: float
    restore_time_weeks_high: float
    residual_risk_note: str


class SensitivityDriver(BaseModel):
    model_config = ConfigDict(extra="forbid")

    parameter: str
    label: str
    rank_correlation: float
    abs_correlation: float


class SimulationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    method_version: str = Field(default="simulation-v1.0.0")
    is_scenario: Literal[True] = True
    disclaimer: str = Field(default=SIMULATION_DISCLAIMER)
    package_id: str
    canonical_name: str
    snapshot_id: str
    seed: int
    runs: int
    horizon_years: float
    hazard_rate_lambda: float
    p_fail_horizon: float
    affected_dependents_count: int
    direct_dependents_count: int
    transitive_dependents_count: int
    affected_package_ids: list[str]
    current_annual_funding_usd: Optional[float]
    direct_migration_cost_median_usd: float
    indirect_migration_cost_median_usd: float
    alternatives: list[SimulationAlternative]
    sensitivity_drivers: list[SensitivityDriver]
    assumptions_used: dict[str, Any]
    inputs_hash: str


class AllocationCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    package_id: str = Field(min_length=1)
    canonical_name: str = Field(min_length=1)
    maintenance_requirement_usd: Optional[float] = Field(default=None, gt=0)
    current_funding_usd: Optional[float] = Field(default=None, ge=0)
    migration_cost_usd: Optional[float] = Field(default=None, gt=0)
    base_hazard_lambda0: float = Field(default=0.25, gt=0, le=5.0)
    responsiveness_kappa: float = Field(default=1.0, gt=0, le=10.0)
    min_floor_usd: float = Field(default=0.0, ge=0)
    criticality: Optional[float] = Field(default=None, ge=0, le=1.0)
    bus_factor_proxy: Optional[int] = Field(default=None, ge=1)
    is_hypothetical_funding: bool = False
    evidence_ids: list[str] = Field(default_factory=list)


class AllocationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    budget_usd: float = Field(gt=0)
    horizon_years: float = Field(default=1.0, gt=0, le=10.0)
    step_usd: Optional[float] = Field(default=None, gt=0)
    maintenance_reserve_min_usd: float = Field(default=0.0, ge=0)
    planning_mode: Literal["observed_only", "hypothetical_planning"] = "observed_only"
    candidates: list[AllocationCandidate]
    committee_proposal: Optional[dict[str, float]] = None
    snapshot_id: str = Field(default="real-v2")
    seed: int = Field(default=42)

    @model_validator(mode="after")
    def _validate_reserve(self) -> AllocationRequest:
        if self.maintenance_reserve_min_usd > self.budget_usd:
            raise ValueError("maintenance_reserve_min_usd cannot exceed budget_usd")
        return self


class RecommendedAllocationItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    package_id: str
    canonical_name: str
    allocated_usd: float
    committee_proposed_usd: Optional[float] = None
    current_funding_usd: float
    maintenance_requirement_usd: float
    coverage_before: float
    coverage_after: float
    modeled_loss_before_usd: float
    modeled_loss_after_usd: float
    loss_reduction_usd: float
    marginal_return_per_dollar: float
    rationale: str
    is_hypothetical_funding: bool = False
    evidence_ids: list[str] = Field(default_factory=list)


class ExcludedCandidateItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    package_id: str
    canonical_name: str
    reasons: list[str]


class SensitivityScenarioSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_name: str
    kappa_multiplier: float
    lambda_multiplier: float
    total_loss_after_usd: float
    top_recipient_id: Optional[str]
    rank_flipped: bool
    allocations_usd: dict[str, float]


class AllocationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    method_version: str = Field(default="allocation-v1.0.0")
    solver_method: str = Field(
        default="greedy_marginal_loss_reduction_heuristic (not guaranteed globally optimal on non-convex instances)"
    )
    is_scenario: Literal[True] = True
    planning_mode: Literal["observed_only", "hypothetical_planning"]
    disclaimer: str = Field(default=ALLOCATOR_DISCLAIMER)
    snapshot_id: str
    budget_usd: float
    reserve_allocated_usd: float
    total_allocated_usd: float
    unallocated_budget_usd: float
    total_loss_before_usd: float
    total_loss_after_usd: float
    total_loss_reduction_usd: float
    committee_total_loss_after_usd: Optional[float] = None
    additional_loss_avoided_vs_committee_usd: Optional[float] = None
    optimality_gap_usd: Optional[float] = None
    optimality_gap_pct: Optional[float] = None
    optimality_gap_note: str
    fragile_under_sensitivity: bool
    recommendations: list[RecommendedAllocationItem]
    excluded_candidates: list[ExcludedCandidateItem]
    sensitivity_analysis: list[SensitivityScenarioSummary]
    inputs_hash: str
