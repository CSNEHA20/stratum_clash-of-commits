"""Offline validation tests for Module 01 Member 2 schemas, Member 1 alignment, and fixtures."""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path

import pytest
from pydantic import ValidationError

from evidence.models import (
    ConfidenceLevel,
    DatasetStatus,
    EdgeRelation,
    EntityType,
    FundingInput,
    Metric,
    OwnershipLabel,
    TransactionLabel,
)
from risk.schemas import (
    ActivityObservation,
    DataStatus,
    DependencyEdge,
    DependencyScope,
    EvidenceRef,
    FundingBatch,
    FundingCompleteness,
    FundingSnapshotAdapter,
    GraphSnapshot,
    Member1FundingInput,
    MetricInterval,
    NonNegativeInterval,
    PackageId,
    PackageRiskRecord,
    PackageVersionKey,
    PackageVersionNode,
    ResolutionStatus,
    RiskModelAssumptions,
    SnapshotMetadata,
    SourceType,
    compute_inputs_hash,
)
from risk.tests.fixtures.loader import load_funding_fixture, load_graph_fixture

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)
WIN_START = datetime(2025, 1, 1, tzinfo=timezone.utc)
WIN_END = datetime(2025, 12, 31, 23, 59, 59, tzinfo=timezone.utc)
REPO_ROOT = Path(__file__).resolve().parents[2]


def _make_snapshot_meta(snapshot_id: str = "test-snap") -> SnapshotMetadata:
    return SnapshotMetadata(
        snapshot_id=snapshot_id,
        scope="synthetic_test",
        as_of=NOW,
        fetched_at=NOW,
        snapshot_hash="hash-abc",
        is_synthetic=True,
    )


def _make_node(name: str, version: str = "1.0.0") -> PackageVersionNode:
    return PackageVersionNode(
        version_key=PackageVersionKey(ecosystem="npm", name=name, version=version),
        is_seed=True,
    )


def test_package_id_matches_member1_convention() -> None:
    pkg = PackageId(name="@noble/hashes")
    assert pkg.canonical_id == "package:npm:@noble/hashes"
    entity = pkg.to_core_entity(dataset_status=DatasetStatus.SYNTHETIC)
    assert entity.id == "package:npm:@noble/hashes"
    assert entity.type == EntityType.PACKAGE


def test_dependency_edge_marks_financial_evidence_not_applicable() -> None:
    dep = DependencyEdge(
        source_node_id="package:npm:pkg-a@1.0.0",
        target_node_id="package:npm:pkg-b@1.0.0",
        evidence_refs=[
            EvidenceRef(
                ref_id="ev-syn-1",
                source_type=SourceType.SYNTHETIC_FIXTURE,
                source_url="https://synthetic.example/pkg-a",
                evidence_label=ConfidenceLevel.DOCUMENTED,
            )
        ],
    )
    core_edge = dep.to_core_edge(observed_at=NOW, dataset_status=DatasetStatus.SYNTHETIC)
    assert core_edge.source_id == "package:npm:pkg-a@1.0.0"
    assert core_edge.target_id == "package:npm:pkg-b@1.0.0"
    assert core_edge.relation == EdgeRelation.DEPENDS_ON
    assert core_edge.transaction_label == TransactionLabel.NOT_APPLICABLE
    assert core_edge.ownership_label == OwnershipLabel.NOT_APPLICABLE
    assert core_edge.overall_label == ConfidenceLevel.DOCUMENTED


def test_negative_amounts_and_reversed_ranges_rejected() -> None:
    with pytest.raises(ValidationError, match="negative"):
        NonNegativeInterval(value_low=-1.0, value_high=10.0, status=DataStatus.OBSERVED)

    with pytest.raises(ValidationError, match="Reversed range"):
        MetricInterval(value_low=100.0, value_high=50.0, status=DataStatus.SCENARIO)

    with pytest.raises(ValidationError, match="hours_low"):
        RiskModelAssumptions(
            assumption_id="bad-hours",
            hours_low=300.0,
            hours_high=200.0,
            hourly_rate_usd_low=50.0,
            hourly_rate_usd_high=80.0,
            rationale="Reversed hours test",
        )

    with pytest.raises(ValidationError, match="finite"):
        MetricInterval(value_low=math.nan, value_high=1.0, status=DataStatus.PARTIAL)


def test_null_funding_never_coerced_to_zero() -> None:
    unknown_rec = Member1FundingInput(
        attribution_id="attr-unk",
        canonical_project_id="project:unk",
        package_ids=["package:npm:unk"],
        window_start=WIN_START,
        window_end=WIN_END,
        attributed_funding_usd=NonNegativeInterval(
            value_low=None,
            value_high=None,
            status=DataStatus.UNKNOWN,
        ),
        completeness=FundingCompleteness.UNKNOWN,
        is_synthetic=True,
    )
    assert unknown_rec.attributed_funding_usd.value_low is None
    assert unknown_rec.attributed_funding_usd.value_high is None

    with pytest.raises(ValidationError, match="null"):
        Member1FundingInput(
            attribution_id="attr-unk-bad",
            canonical_project_id="project:unk",
            package_ids=["package:npm:unk"],
            window_start=WIN_START,
            window_end=WIN_END,
            attributed_funding_usd=NonNegativeInterval(
                value_low=0.0,
                value_high=0.0,
                status=DataStatus.UNKNOWN,
            ),
            completeness=FundingCompleteness.UNKNOWN,
        )

    with pytest.raises(ValidationError, match="COMPLETE"):
        Member1FundingInput(
            attribution_id="attr-comp-missing",
            canonical_project_id="project:comp",
            package_ids=["package:npm:comp"],
            window_start=WIN_START,
            window_end=WIN_END,
            attributed_funding_usd=NonNegativeInterval(
                value_low=1000.0,
                value_high=None,
                status=DataStatus.PARTIAL,
            ),
            completeness=FundingCompleteness.COMPLETE,
        )


def test_duplicate_ids_rejected() -> None:
    n1 = _make_node("pkg-a")
    n2 = _make_node("pkg-a")
    with pytest.raises(ValidationError, match="Duplicate node_id"):
        GraphSnapshot(metadata=_make_snapshot_meta(), nodes=[n1, n2], edges=[])

    na = _make_node("pkg-a")
    nb = _make_node("pkg-b")
    e1 = DependencyEdge(source_node_id="package:npm:pkg-a@1.0.0", target_node_id="package:npm:pkg-b@1.0.0")
    e2 = DependencyEdge(source_node_id="package:npm:pkg-a@1.0.0", target_node_id="package:npm:pkg-b@1.0.0")
    with pytest.raises(ValidationError, match="Duplicate edge_id"):
        GraphSnapshot(metadata=_make_snapshot_meta(), nodes=[na, nb], edges=[e1, e2])

    rec = Member1FundingInput(
        attribution_id="dup-attr",
        canonical_project_id="project:a",
        package_ids=["package:npm:pkg-a"],
        window_start=WIN_START,
        window_end=WIN_END,
        attributed_funding_usd=NonNegativeInterval(
            value_low=1000.0,
            value_high=1000.0,
            status=DataStatus.OBSERVED,
        ),
        completeness=FundingCompleteness.COMPLETE,
        is_synthetic=True,
    )
    with pytest.raises(ValidationError, match="Duplicate attribution_id"):
        FundingBatch(batch_id="b1", is_synthetic=True, records=[rec, rec.model_copy()])


def test_package_risk_record_projects_finite_core_metrics() -> None:
    inputs_hash = compute_inputs_hash({"snapshot": "synthetic", "pkg": "package:npm:pkg-d"})
    record = PackageRiskRecord(
        snapshot_id="synthetic-diamond-isolated-v1",
        as_of=NOW,
        scope="synthetic_unit_fixture",
        package_id="package:npm:pkg-d",
        package_versions=["1.0.0"],
        direct_dependents=3,
        indirect_only_dependents=1,
        total_unique_dependents=4,
        weighted_dependents=3.5,
        criticality=NonNegativeInterval(value_low=1.0, value_high=1.0, status=DataStatus.SNAPSHOT_ONLY),
        maintenance_requirement_usd=NonNegativeInterval(
            value_low=15000.0, value_high=25000.0, status=DataStatus.SCENARIO, unit="USD"
        ),
        attributed_funding_usd=NonNegativeInterval(
            value_low=None, value_high=None, status=DataStatus.UNKNOWN, unit="USD"
        ),
        funding_coverage=NonNegativeInterval(
            value_low=None, value_high=None, status=DataStatus.INSUFFICIENT_DATA
        ),
        funding_gap_usd=NonNegativeInterval(
            value_low=None, value_high=None, status=DataStatus.INSUFFICIENT_DATA, unit="USD"
        ),
        inputs_hash=inputs_hash,
        is_synthetic=True,
    )
    metrics = record.to_core_metrics(computed_at=NOW)
    assert all(isinstance(m, Metric) for m in metrics)
    names = {m.component_name for m in metrics}
    assert names == {"criticality", "maintenance_requirement_usd"}


def test_member1_demo_v1_funding_inputs_adapt_cleanly() -> None:
    path = REPO_ROOT / "data" / "processed" / "demo-v1" / "member2_risk_inputs.json"
    if not path.is_file():
        pytest.skip("demo-v1 member2_risk_inputs.json not present")
    payload = json.loads(path.read_text(encoding="utf-8"))
    adapted = [
        Member1FundingInput.from_core_funding_input(FundingInput.model_validate(item))
        for item in payload["funding_inputs"]
    ]
    assert len(adapted) == 20
    by_pkg = {rec.package_ids[0]: rec for rec in adapted}
    assert by_pkg["package:npm:@noble/hashes"].completeness == FundingCompleteness.UNKNOWN
    assert by_pkg["package:npm:@noble/hashes"].attributed_funding_usd.value_low is None
    assert by_pkg["package:npm:hardhat"].currency == "OP"


def test_synthetic_diamond_cycle_and_funding_fixtures() -> None:
    diamond = load_graph_fixture("synthetic_diamond_graph.json")
    assert diamond.metadata.is_synthetic is True
    assert len(diamond.nodes) == 6
    assert len(diamond.edges) == 5

    cycle = load_graph_fixture("synthetic_cycle_graph.json")
    assert cycle.metadata.is_synthetic is True
    assert len(cycle.nodes) == 3

    batch = load_funding_fixture()
    assert batch.is_synthetic is True
    assert len(batch.records) == 4
    adapter = FundingSnapshotAdapter.from_batch(batch)
    assert len(adapter.get_for_package("package:npm:pkg-d")) == 1
    assert adapter.get_for_package("package:npm:unmapped") == []
    assert ActivityObservation(
        package_id="package:npm:pkg-d", window_start=WIN_START, window_end=WIN_END
    ).bus_factor_proxy is None
    assert DependencyScope.RUNTIME == "runtime"
    assert ResolutionStatus.RESOLVED == "resolved"
