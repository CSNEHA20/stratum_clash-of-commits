"""Offline hand-computed validation tests for Module 04 criticality & blast radius."""

from __future__ import annotations

import math
from datetime import datetime, timezone

import pytest

from risk.graph.builder import build_dependency_graph
from risk.graph.criticality import compute_blast_radius, compute_ecosystem_criticality
from risk.schemas import (
    DataStatus,
    DependencyEdge,
    GraphSnapshot,
    PackageVersionKey,
    PackageVersionNode,
    SnapshotMetadata,
)
from risk.tests.fixtures.loader import load_graph_fixture

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


def test_diamond_example_exact_hand_calculated_criticality_and_blast_radius() -> None:
    # A->B, A->C, B->D, C->D, E->D, isolated F
    snap = load_graph_fixture("synthetic_diamond_graph.json")
    dg = build_dependency_graph(snap)
    results, d_max = compute_ecosystem_criticality(dg)

    d_res = results["package:npm:pkg-d"]
    assert d_res.direct_dependents == 3
    assert d_res.indirect_only_dependents == 1
    assert d_res.total_unique_dependents == 4
    # D(D) = 1 (B) + 1 (C) + 1 (E) + 0.5 (A) = 3.5
    assert d_res.weighted_dependents == pytest.approx(3.5)
    assert d_max == pytest.approx(3.5)
    assert d_res.criticality.value_low == pytest.approx(1.0)
    assert d_res.criticality.value_high == pytest.approx(1.0)
    assert d_res.criticality.status == DataStatus.SNAPSHOT_ONLY

    # Check B: A->B (depth 1) => D(B) = 1.0 => C(B) = ln(2) / ln(4.5)
    b_res = results["package:npm:pkg-b"]
    assert b_res.weighted_dependents == pytest.approx(1.0)
    assert b_res.criticality.value_low == pytest.approx(math.log(2.0) / math.log(4.5))

    # Isolated node F has 0 dependents and criticality 0
    f_res = results["package:npm:pkg-f"]
    assert f_res.total_unique_dependents == 0
    assert f_res.criticality.value_low == 0.0

    # Blast radius details for D
    br = compute_blast_radius(dg, "package:npm:pkg-d")
    assert br.direct_dependents == [
        "package:npm:pkg-b",
        "package:npm:pkg-c",
        "package:npm:pkg-e",
    ]
    assert br.indirect_only_dependents == ["package:npm:pkg-a"]
    a_entry = next(d for d in br.dependents if d.package_id == "package:npm:pkg-a")
    assert a_entry.shortest_depth == 2
    assert a_entry.supporting_path[0] == "package:npm:pkg-a@1.0.0"
    assert a_entry.supporting_path[-1] == "package:npm:pkg-d@1.0.0"


def test_cycle_criticality_excludes_self_and_terminates() -> None:
    snap = load_graph_fixture("synthetic_cycle_graph.json")
    dg = build_dependency_graph(snap)
    results, d_max = compute_ecosystem_criticality(dg)

    # In 3-cycle X->Y->Z->X, each node has 1 direct dependent (depth 1) and 1 indirect (depth 2)
    # D = 1 + 0.5 = 1.5 for every node => C = 1.0
    assert d_max == pytest.approx(1.5)
    for pkg_id in ("package:npm:pkg-x", "package:npm:pkg-y", "package:npm:pkg-z"):
        assert results[pkg_id].total_unique_dependents == 2
        assert results[pkg_id].weighted_dependents == pytest.approx(1.5)
        assert results[pkg_id].criticality.value_low == pytest.approx(1.0)


def test_all_zero_normalization_no_division_by_zero() -> None:
    snap = GraphSnapshot(
        metadata=SnapshotMetadata(
            snapshot_id="syn-all-isolated",
            scope="synthetic_unit_fixture",
            as_of=NOW,
            fetched_at=NOW,
            snapshot_hash="syn-zero",
            is_synthetic=True,
        ),
        nodes=[
            PackageVersionNode(version_key=PackageVersionKey(name="iso-1", version="1.0.0")),
            PackageVersionNode(version_key=PackageVersionKey(name="iso-2", version="1.0.0")),
        ],
        edges=[],
    )
    dg = build_dependency_graph(snap)
    results, d_max = compute_ecosystem_criticality(dg)
    assert d_max == 0.0
    assert results["package:npm:iso-1"].criticality.value_low == 0.0
    assert results["package:npm:iso-2"].criticality.value_low == 0.0


def test_multiple_versions_union_and_minimum_depth_dedup() -> None:
    # app@1.0.0 -> lib@1.0.0 (depth 1 to lib)
    # app@1.0.0 -> mid@1.0.0 -> lib@2.0.0 (depth 2 to lib)
    # Deduplicated by package_id AFTER traversal => app has shortest depth 1 to lib!
    snap = GraphSnapshot(
        metadata=SnapshotMetadata(
            snapshot_id="syn-multi-version",
            scope="synthetic_unit_fixture",
            as_of=NOW,
            fetched_at=NOW,
            snapshot_hash="syn-mv",
            is_synthetic=True,
        ),
        nodes=[
            PackageVersionNode(version_key=PackageVersionKey(name="app", version="1.0.0")),
            PackageVersionNode(version_key=PackageVersionKey(name="mid", version="1.0.0")),
            PackageVersionNode(version_key=PackageVersionKey(name="lib", version="1.0.0")),
            PackageVersionNode(version_key=PackageVersionKey(name="lib", version="2.0.0")),
        ],
        edges=[
            DependencyEdge(source_node_id="package:npm:app@1.0.0", target_node_id="package:npm:lib@1.0.0"),
            DependencyEdge(source_node_id="package:npm:app@1.0.0", target_node_id="package:npm:mid@1.0.0"),
            DependencyEdge(source_node_id="package:npm:mid@1.0.0", target_node_id="package:npm:lib@2.0.0"),
        ],
    )
    dg = build_dependency_graph(snap)
    results, _ = compute_ecosystem_criticality(dg)
    lib_res = results["package:npm:lib"]
    assert lib_res.package_versions == ["1.0.0", "2.0.0"]
    assert lib_res.direct_dependents == 2  # app and mid
    assert lib_res.indirect_only_dependents == 0
    assert lib_res.weighted_dependents == pytest.approx(2.0)
