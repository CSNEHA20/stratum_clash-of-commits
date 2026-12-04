"""Module 09 end-to-end validation: 3 hand-computed cases, edge verification, and reproducibility."""

from __future__ import annotations

import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest

from risk.clients.github import GitHubActivityClient
from risk.clients.npm_depsdev import DepsDevClient, NpmRegistryClient, SnapshotBuilder
from risk.engine import compose_risk_bundle, evaluate_from_member1_risk_inputs
from risk.graph.builder import build_dependency_graph
from risk.maintenance.concentration import analyze_maintainer_concentration
from risk.schemas import (
    ActivityObservation,
    DataStatus,
    DependencyEdge,
    FundingBatch,
    FundingCompleteness,
    GraphSnapshot,
    Member1FundingInput,
    MonorepoAllocationShare,
    NonNegativeInterval,
    PackageVersionKey,
    PackageVersionNode,
    RepoLink,
    RiskModelAssumptions,
    SnapshotMetadata,
)
from risk.tests.fixtures.loader import load_funding_fixture, load_graph_fixture

AS_OF = datetime(2026, 12, 1, tzinfo=timezone.utc)
WIN_START = AS_OF - timedelta(days=365)
REPO_ROOT = Path(__file__).resolve().parents[2]


def test_hand_case_1_diamond_complete_e2e_reproducibility() -> None:
    snap = load_graph_fixture("synthetic_diamond_graph.json")
    funding = load_funding_fixture()
    assumptions = RiskModelAssumptions(
        assumption_id="case1-assump",
        hours_low=150.0,
        hours_high=250.0,
        hourly_rate_usd_low=100.0,
        hourly_rate_usd_high=100.0,
        rationale="Case 1 hand-computed validation",
    )
    activities = {
        "package:npm:pkg-d": ActivityObservation(
            package_id="package:npm:pkg-d",
            window_start=WIN_START,
            window_end=AS_OF,
            merged_pr_events=10,
            bus_factor_proxy=2,
            concentration_r=0.5,
            completeness=DataStatus.OBSERVED,
        )
    }

    b1, _ = compose_risk_bundle(
        snapshot=snap,
        activities_by_package=activities,
        funding_batch=funding,
        assumptions=assumptions,
        generated_at=datetime(2026, 12, 1, 1, 0, tzinfo=timezone.utc),
    )
    b2, _ = compose_risk_bundle(
        snapshot=snap,
        activities_by_package=activities,
        funding_batch=funding,
        assumptions=assumptions,
        generated_at=datetime(2026, 12, 1, 2, 0, tzinfo=timezone.utc),
    )
    assert b1.export_sha256 == b2.export_sha256

    rec_d = next(r for r in b1.records if r.package_id == "package:npm:pkg-d")
    assert rec_d.criticality.value_low == pytest.approx(1.0)
    assert rec_d.funding_coverage.value_low == pytest.approx(0.16)
    assert rec_d.funding_coverage.value_high == pytest.approx(0.40)
    assert rec_d.funding_gap_usd.value_low == pytest.approx(9000.0)
    assert rec_d.funding_gap_usd.value_high == pytest.approx(21000.0)
    assert rec_d.priority is not None
    assert rec_d.priority.value_low == pytest.approx(0.30)
    assert rec_d.priority.value_high == pytest.approx(0.42)


def test_hand_case_2_cycle_and_overfunded_uncapped() -> None:
    snap = load_graph_fixture("synthetic_cycle_graph.json")
    assumptions = RiskModelAssumptions(
        assumption_id="case2-assump",
        hours_low=100.0,
        hours_high=200.0,
        hourly_rate_usd_low=100.0,
        hourly_rate_usd_high=100.0,
        rationale="Case 2 $10k-$20k",
    )
    batch = FundingBatch(
        batch_id="case2-overfunded",
        is_synthetic=True,
        records=[
            Member1FundingInput(
                attribution_id="attr-x",
                canonical_project_id="project:pkg-x",
                package_ids=["package:npm:pkg-x"],
                window_start=WIN_START,
                window_end=AS_OF,
                attributed_funding_usd=NonNegativeInterval(
                    value_low=30000.0, value_high=40000.0, status=DataStatus.OBSERVED, unit="USD"
                ),
                completeness=FundingCompleteness.COMPLETE,
                allocation_share_documented=True,
                is_synthetic=True,
            )
        ],
    )
    activities = {
        "package:npm:pkg-x": ActivityObservation(
            package_id="package:npm:pkg-x",
            window_start=WIN_START,
            window_end=AS_OF,
            merged_pr_events=8,
            bus_factor_proxy=1,
            concentration_r=1.0,
            completeness=DataStatus.OBSERVED,
        )
    }
    bundle, _ = compose_risk_bundle(
        snapshot=snap,
        activities_by_package=activities,
        funding_batch=batch,
        assumptions=assumptions,
    )
    rec_x = next(r for r in bundle.records if r.package_id == "package:npm:pkg-x")
    # Cycle terminates: X has 2 unique dependents (Z depth 1, Y depth 2) => D=1.5, C=1.0
    assert rec_x.total_unique_dependents == 2
    assert rec_x.criticality.value_low == pytest.approx(1.0)
    # Coverage [30k/20k, 40k/10k] = [1.5, 4.0], Gap = [0, 0], Priority = [0, 0]
    assert rec_x.funding_coverage.value_low == pytest.approx(1.5)
    assert rec_x.funding_coverage.value_high == pytest.approx(4.0)
    assert rec_x.funding_gap_usd.value_low == 0.0
    assert rec_x.funding_gap_usd.value_high == 0.0
    assert rec_x.priority is not None
    assert rec_x.priority.value_low == 0.0
    assert rec_x.priority.value_high == 0.0


def test_hand_case_3_version_mismatch_monorepo_ambiguity_and_confirmed_zero() -> None:
    snap = GraphSnapshot(
        metadata=SnapshotMetadata(
            snapshot_id="case3-snap",
            scope="synthetic_unit_fixture",
            as_of=AS_OF,
            fetched_at=AS_OF,
            snapshot_hash="case3-hash",
            is_synthetic=True,
        ),
        nodes=[
            PackageVersionNode(
                version_key=PackageVersionKey(name="app", version="1.0.0"),
                repo_link=RepoLink.from_github_slug("org/mono", mapping_source="test", is_monorepo=True),
            ),
            PackageVersionNode(version_key=PackageVersionKey(name="mid", version="1.0.0")),
            PackageVersionNode(version_key=PackageVersionKey(name="mid", version="2.0.0")),
            PackageVersionNode(version_key=PackageVersionKey(name="leaf", version="1.0.0")),
        ],
        edges=[
            DependencyEdge(source_node_id="package:npm:app@1.0.0", target_node_id="package:npm:mid@1.0.0"),
            DependencyEdge(source_node_id="package:npm:mid@2.0.0", target_node_id="package:npm:leaf@1.0.0"),
        ],
    )
    assumptions = RiskModelAssumptions(
        assumption_id="case3-assump",
        hours_low=100.0,
        hours_high=200.0,
        hourly_rate_usd_low=100.0,
        hourly_rate_usd_high=100.0,
        rationale="Case 3 $10k-$20k",
    )
    batch = FundingBatch(
        batch_id="case3-funding",
        is_synthetic=True,
        records=[
            Member1FundingInput(
                attribution_id="attr-leaf-zero",
                canonical_project_id="project:leaf",
                package_ids=["package:npm:leaf"],
                window_start=WIN_START,
                window_end=AS_OF,
                attributed_funding_usd=NonNegativeInterval(
                    value_low=0.0, value_high=0.0, status=DataStatus.CONFIRMED_ZERO, unit="USD"
                ),
                completeness=FundingCompleteness.CONFIRMED_ZERO,
                allocation_share_documented=True,
                is_synthetic=True,
            )
        ],
    )
    activities = {
        "package:npm:leaf": ActivityObservation(
            package_id="package:npm:leaf",
            window_start=WIN_START,
            window_end=AS_OF,
            merged_pr_events=5,
            bus_factor_proxy=1,
            concentration_r=1.0,
            completeness=DataStatus.OBSERVED,
        )
    }
    bundle, _ = compose_risk_bundle(
        snapshot=snap,
        activities_by_package=activities,
        funding_batch=batch,
        assumptions=assumptions,
    )
    by_pkg = {r.package_id: r for r in bundle.records}

    # False cross-version path prevented: app@1.0.0 does NOT depend on leaf@1.0.0
    assert by_pkg["package:npm:leaf"].affected_package_ids == ["package:npm:mid"]
    assert by_pkg["package:npm:leaf"].funding_coverage.status == DataStatus.CONFIRMED_ZERO
    assert by_pkg["package:npm:leaf"].funding_gap_usd.value_low == pytest.approx(10000.0)
    assert by_pkg["package:npm:leaf"].funding_gap_usd.value_high == pytest.approx(20000.0)
    # Monorepo package without documented share has null maintenance cost and is excluded
    assert by_pkg["package:npm:app"].maintenance_requirement_usd.value_low is None
    assert by_pkg["package:npm:app"].excluded_from_ranking is True


def test_real_demo_v1_edges_match_raw_depsdev_sources_and_e2e_reproducible() -> None:
    m1_path = REPO_ROOT / "data" / "processed" / "demo-v1" / "member2_risk_inputs.json"
    raw_ethers_path = REPO_ROOT / "data" / "snapshots" / "demo-v1" / "raw" / "depsdev_deps_ethers-6-17-0.json"
    if not m1_path.is_file() or not raw_ethers_path.is_file():
        pytest.skip("demo-v1 artifacts not present")

    raw_ethers = json.loads(raw_ethers_path.read_text(encoding="utf-8"))
    raw_direct_targets = {
        f"package:npm:{n['versionKey']['name']}@{n['versionKey']['version']}"
        for n in raw_ethers["nodes"]
        if n["relation"] == "DIRECT"
    }

    snap, dg, bundle1, blasts = evaluate_from_member1_risk_inputs(m1_path)
    _, _, bundle2, _ = evaluate_from_member1_risk_inputs(m1_path)
    assert bundle1.export_sha256 == bundle2.export_sha256

    # Representative edge verification: ethers@6.17.0 direct deps match raw deps.dev JSON
    graph_direct = set(dg.direct_dependencies("package:npm:ethers@6.17.0"))
    assert raw_direct_targets.issubset(graph_direct)
    assert "package:npm:@noble/hashes@1.3.2" in graph_direct

    # Check @noble/hashes blast radius includes ethers, viem, @noble/curves
    noble_blast = blasts["package:npm:@noble/hashes"]
    assert "package:npm:ethers" in noble_blast.direct_dependents
    assert "package:npm:viem" in noble_blast.direct_dependents
    assert "package:npm:@noble/curves" in noble_blast.direct_dependents
    assert len(bundle1.records) == 20
