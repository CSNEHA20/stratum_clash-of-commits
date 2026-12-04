"""Risk composition engine integrating graph criticality, maintenance, and funding."""

from __future__ import annotations

import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from evidence.models import ConfidenceLevel
from risk.clients.npm_depsdev import snapshot_from_member1_risk_inputs
from risk.funding.coverage import evaluate_funding_coverage, load_member1_funding_batch
from risk.graph.builder import DependencyGraph, build_dependency_graph
from risk.graph.criticality import PackageCriticalityResult, compute_ecosystem_criticality
from risk.maintenance.cost import (
    DEFAULT_SCENARIO_ASSUMPTIONS,
    estimate_annual_maintenance_cost,
)
from risk.schemas import (
    ActivityObservation,
    BlastRadiusReport,
    DataStatus,
    EvidenceRef,
    FundingBatch,
    FundingSnapshotAdapter,
    GraphSnapshot,
    MonorepoAllocationShare,
    NonNegativeInterval,
    PackageRiskRecord,
    RiskExportBundle,
    RiskModelAssumptions,
    ScenarioExposureInput,
    ScenarioExposureResult,
    compute_inputs_hash,
)

_LABEL_ORDER = {
    ConfidenceLevel.UNKNOWN: 0,
    ConfidenceLevel.INFERRED: 1,
    ConfidenceLevel.DOCUMENTED: 2,
    ConfidenceLevel.VERIFIED: 3,
}


def compute_scenario_exposure(
    *,
    affected_package_ids: list[str],
    scenario_input: Optional[ScenarioExposureInput],
) -> ScenarioExposureResult:
    """Compute deterministic §6E exposure ONLY when scenario inputs are supplied."""
    if scenario_input is None:
        return ScenarioExposureResult(
            p_fail=None,
            exposure_usd=NonNegativeInterval(
                value_low=None,
                value_high=None,
                status=DataStatus.INSUFFICIENT_DATA,
                unit="USD",
                limitations=[
                    "Scenario hazard_rate_lambda, horizon_years, and migration_cost bounds not supplied; "
                    "affected_package_ids exported for Member 3 simulator."
                ],
            ),
            affected_package_ids=sorted(affected_package_ids),
            is_scenario=True,
            limitations=[
                "Dependency exposure is not proof that every downstream package will fail or require migration.",
                "Member 3 owns Monte Carlo migration cost sampling and allocation optimization.",
            ],
        )

    p_fail = 1.0 - math.exp(-scenario_input.hazard_rate_lambda * scenario_input.horizon_years)
    p_fail = round(p_fail, 12)
    exp_low = round(p_fail * scenario_input.migration_cost_usd_low, 2)
    exp_high = round(p_fail * scenario_input.migration_cost_usd_high, 2)
    return ScenarioExposureResult(
        p_fail=p_fail,
        exposure_usd=NonNegativeInterval(
            value_low=exp_low,
            value_high=exp_high,
            status=DataStatus.SCENARIO,
            unit="USD",
            limitations=[
                f"Scenario-only deterministic exposure ({scenario_input.rationale}). Not a calibrated failure probability."
            ],
        ),
        affected_package_ids=sorted(affected_package_ids),
        is_scenario=True,
        limitations=[
            "Scenario-only output; do not sum overlapping exposures across shared downstream packages without deduplication."
        ],
    )


def _compute_priority_interval(
    *,
    criticality: NonNegativeInterval,
    concentration_r: Optional[float],
    coverage: NonNegativeInterval,
    passes_funding_gate: bool,
) -> tuple[Optional[NonNegativeInterval], list[str]]:
    """Compute secondary Priority = C * R * max(0, 1 - K) only for complete eligible records."""
    reasons: list[str] = []
    if criticality.value_low is None or criticality.value_high is None:
        reasons.append("Missing criticality bounds.")
    if concentration_r is None:
        reasons.append("Unknown maintainer concentration R (no identifiable maintenance events).")
    if not passes_funding_gate or coverage.value_low is None or coverage.value_high is None:
        reasons.append("Funding coverage failed completeness gate (unknown/partial/incompatible).")

    if reasons:
        return None, reasons

    assert criticality.value_low is not None and criticality.value_high is not None
    assert concentration_r is not None
    assert coverage.value_low is not None and coverage.value_high is not None

    # Conservative bounds: K_high gives priority_low; K_low gives priority_high
    p_low = round(criticality.value_low * concentration_r * max(0.0, 1.0 - coverage.value_high), 12)
    p_high = round(criticality.value_high * concentration_r * max(0.0, 1.0 - coverage.value_low), 12)

    return (
        NonNegativeInterval(
            value_low=p_low,
            value_high=p_high,
            status=DataStatus.SCENARIO,
            unit="priority_index",
            limitations=[
                "Secondary ranking aid only (C * R * max(0, 1 - K)); inspect individual components before decisions."
            ],
        ),
        [],
    )


def compose_risk_bundle(
    *,
    snapshot: GraphSnapshot,
    dep_graph: Optional[DependencyGraph] = None,
    candidate_package_ids: Optional[list[str]] = None,
    activities_by_package: Optional[dict[str, ActivityObservation]] = None,
    funding_batch: Optional[FundingBatch] = None,
    assumptions: Optional[RiskModelAssumptions] = DEFAULT_SCENARIO_ASSUMPTIONS,
    monorepo_shares: Optional[dict[str, MonorepoAllocationShare]] = None,
    scenario_exposures: Optional[dict[str, ScenarioExposureInput]] = None,
    fx_rates_to_usd: Optional[dict[str, tuple[float, float]]] = None,
    generated_at: Optional[datetime] = None,
) -> tuple[RiskExportBundle, dict[str, BlastRadiusReport]]:
    """Compose all Member 2 risk components into deterministic per-package records."""
    graph = dep_graph or build_dependency_graph(snapshot)
    candidates = sorted(
        set(candidate_package_ids)
        if candidate_package_ids is not None
        else set(graph.package_to_node_ids)
    )

    depth_decay = assumptions.depth_decay if assumptions is not None else 0.5
    crit_map, d_max = compute_ecosystem_criticality(
        graph,
        candidate_package_ids=candidates,
        depth_decay=depth_decay,
    )

    adapter = (
        FundingSnapshotAdapter.from_batch(funding_batch)
        if funding_batch is not None
        else FundingSnapshotAdapter({})
    )
    act_map = activities_by_package or {}
    shares_map = monorepo_shares or {}
    exposure_inputs = scenario_exposures or {}

    records: list[PackageRiskRecord] = []
    blast_reports: dict[str, BlastRadiusReport] = {}
    excluded_list: list[dict[str, object]] = []

    for pkg_id in candidates:
        crit_res: PackageCriticalityResult = crit_map[pkg_id]
        blast_reports[pkg_id] = crit_res.blast_radius
        affected_ids = sorted(d.package_id for d in crit_res.blast_radius.dependents)

        # Pick first matching repo link across versions of this package
        node_ids = graph.node_ids_for_package(pkg_id)
        repo_links = [
            graph.nodes_by_id[nid].repo_link
            for nid in node_ids
            if graph.nodes_by_id[nid].repo_link is not None
        ]
        repo_link = repo_links[0] if repo_links else None
        repo_id = repo_link.repo_id if repo_link else None

        activity = act_map.get(pkg_id)
        bus_factor = activity.bus_factor_proxy if activity else None
        conc_r = activity.concentration_r if activity else None
        rel_maintainers = activity.release_capable_maintainers if activity else None

        cost_est = estimate_annual_maintenance_cost(
            pkg_id,
            assumptions=assumptions,
            repo_link=repo_link,
            activity=activity,
            monorepo_share=shares_map.get(pkg_id),
        )

        win_start = activity.window_start if activity else None
        win_end = activity.window_end if activity else None
        funding_res = evaluate_funding_coverage(
            pkg_id,
            funding_adapter=adapter,
            maintenance_requirement_usd=cost_est.maintenance_requirement_usd,
            target_window_start=win_start,
            target_window_end=win_end,
            fx_rates_to_usd=fx_rates_to_usd,
        )

        priority_interval, excl_reasons = _compute_priority_interval(
            criticality=crit_res.criticality,
            concentration_r=conc_r,
            coverage=funding_res.funding_coverage,
            passes_funding_gate=funding_res.passes_completeness_gate,
        )
        excluded = bool(excl_reasons)
        if excluded:
            excluded_list.append({"package_id": pkg_id, "reasons": excl_reasons})

        exposure_res = compute_scenario_exposure(
            affected_package_ids=affected_ids,
            scenario_input=exposure_inputs.get(pkg_id),
        )

        # Combine evidence refs & weakest applicable evidence label
        combined_refs: dict[str, EvidenceRef] = {}
        for nid in node_ids:
            for ref in graph.nodes_by_id[nid].evidence_refs:
                combined_refs[ref.ref_id] = ref
        if activity:
            for ref in activity.evidence_refs:
                combined_refs[ref.ref_id] = ref
        for ref in funding_res.evidence_refs:
            combined_refs[ref.ref_id] = ref

        refs_sorted = [combined_refs[k] for k in sorted(combined_refs)]
        weakest = (
            min((r.evidence_label for r in refs_sorted), key=lambda c: _LABEL_ORDER[c])
            if refs_sorted
            else ConfidenceLevel.UNKNOWN
        )
        if funding_res.weakest_evidence_label != ConfidenceLevel.UNKNOWN or not refs_sorted:
            if _LABEL_ORDER[funding_res.weakest_evidence_label] < _LABEL_ORDER[weakest]:
                weakest = funding_res.weakest_evidence_label

        combined_limits = list(
            dict.fromkeys(
                [
                    *crit_res.criticality.limitations,
                    *(activity.limitations if activity else ["No GitHub activity observation supplied."]),
                    *cost_est.limitations,
                    *funding_res.limitations,
                    *exposure_res.limitations,
                ]
            )
        )

        input_refs = sorted(
            dict.fromkeys(
                [
                    snapshot.metadata.snapshot_id,
                    *( [assumptions.assumption_id] if assumptions else [] ),
                    *funding_res.attribution_ids,
                    *[r.ref_id for r in refs_sorted],
                ]
            )
        )
        inputs_hash = compute_inputs_hash(
            {
                "snapshot_hash": snapshot.metadata.snapshot_hash,
                "package_id": pkg_id,
                "versions": crit_res.package_versions,
                "criticality": crit_res.criticality.model_dump(mode="json"),
                "bus_factor_proxy": bus_factor,
                "maintenance_requirement_usd": cost_est.maintenance_requirement_usd.model_dump(mode="json"),
                "attributed_funding_usd": funding_res.attributed_funding_usd.model_dump(mode="json"),
                "funding_coverage": funding_res.funding_coverage.model_dump(mode="json"),
                "funding_gap_usd": funding_res.funding_gap_usd.model_dump(mode="json"),
                "method_version": snapshot.metadata.method_version,
            }
        )

        records.append(
            PackageRiskRecord(
                schema_version="1.0",
                method_version=snapshot.metadata.method_version,
                snapshot_id=snapshot.metadata.snapshot_id,
                as_of=snapshot.metadata.as_of,
                scope=snapshot.metadata.scope,
                package_id=pkg_id,
                package_versions=crit_res.package_versions,
                repo_id=repo_id,
                direct_dependents=crit_res.direct_dependents,
                indirect_only_dependents=crit_res.indirect_only_dependents,
                total_unique_dependents=crit_res.total_unique_dependents,
                weighted_dependents=crit_res.weighted_dependents,
                affected_package_ids=affected_ids,
                criticality=crit_res.criticality,
                bus_factor_proxy=bus_factor,
                concentration_r=conc_r,
                release_capable_maintainers=rel_maintainers,
                maintenance_requirement_usd=cost_est.maintenance_requirement_usd,
                attributed_funding_usd=funding_res.attributed_funding_usd,
                funding_coverage=funding_res.funding_coverage,
                funding_gap_usd=funding_res.funding_gap_usd,
                priority=priority_interval,
                scenario_exposure=exposure_res,
                excluded_from_ranking=excluded,
                exclusion_reasons=excl_reasons,
                weakest_evidence_label=weakest,
                input_refs=input_refs,
                inputs_hash=inputs_hash,
                evidence_refs=refs_sorted,
                limitations=combined_limits,
                is_synthetic=snapshot.metadata.is_synthetic or bool(funding_batch and funding_batch.is_synthetic),
            )
        )

    # Deterministic content hash excluding volatile generation timestamp
    deterministic_sha = compute_inputs_hash(
        {
            "schema_version": "1.0",
            "method_version": snapshot.metadata.method_version,
            "snapshot_id": snapshot.metadata.snapshot_id,
            "as_of": snapshot.metadata.as_of.isoformat(),
            "scope": snapshot.metadata.scope,
            "d_max": d_max,
            "records": [r.model_dump(mode="json") for r in records],
            "excluded_packages": excluded_list,
        }
    )

    bundle = RiskExportBundle(
        schema_version="1.0",
        method_version=snapshot.metadata.method_version,
        snapshot_id=snapshot.metadata.snapshot_id,
        as_of=snapshot.metadata.as_of,
        generated_at=generated_at or datetime.now(timezone.utc),
        scope=snapshot.metadata.scope,
        is_synthetic=snapshot.metadata.is_synthetic or bool(funding_batch and funding_batch.is_synthetic),
        candidate_package_count=len(candidates),
        d_max=d_max,
        records=records,
        excluded_packages=excluded_list,
        limitations=list(dict.fromkeys(snapshot.metadata.limitations)),
        export_sha256=deterministic_sha,
    )
    return bundle, blast_reports


def evaluate_from_member1_risk_inputs(
    risk_inputs_path: Path,
    *,
    assumptions: Optional[RiskModelAssumptions] = DEFAULT_SCENARIO_ASSUMPTIONS,
    activities_by_package: Optional[dict[str, ActivityObservation]] = None,
    monorepo_shares: Optional[dict[str, MonorepoAllocationShare]] = None,
    fx_rates_to_usd: Optional[dict[str, tuple[float, float]]] = None,
    generated_at: Optional[datetime] = None,
) -> tuple[GraphSnapshot, DependencyGraph, RiskExportBundle, dict[str, BlastRadiusReport]]:
    """Run the Member 2 pipeline end-to-end on Member 1's `member2_risk_inputs.json`."""
    snapshot = snapshot_from_member1_risk_inputs(risk_inputs_path)
    dep_graph = build_dependency_graph(snapshot)
    funding_batch = load_member1_funding_batch(risk_inputs_path, fx_rates_to_usd=fx_rates_to_usd)
    # Candidate set defaults to the seeded packages in Member 1's registry
    candidates = sorted(snapshot.metadata.seed_packages)
    bundle, blasts = compose_risk_bundle(
        snapshot=snapshot,
        dep_graph=dep_graph,
        candidate_package_ids=candidates,
        activities_by_package=activities_by_package,
        funding_batch=funding_batch,
        assumptions=assumptions,
        monorepo_shares=monorepo_shares,
        fx_rates_to_usd=fx_rates_to_usd,
        generated_at=generated_at,
    )
    return snapshot, dep_graph, bundle, blasts
