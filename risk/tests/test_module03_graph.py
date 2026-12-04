"""Offline hand-calculated and edge-case tests for Module 03 dependency graph."""

from __future__ import annotations

from datetime import datetime, timezone

from risk.graph.builder import build_dependency_graph, export_graph_json
from risk.schemas import (
    DependencyEdge,
    GraphSnapshot,
    PackageVersionKey,
    PackageVersionNode,
    ResolutionStatus,
    SnapshotMetadata,
)
from risk.tests.fixtures.loader import load_graph_fixture

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


def test_diamond_graph_counts_unique_dependents_and_isolated_node() -> None:
    snap = load_graph_fixture("synthetic_diamond_graph.json")
    dg = build_dependency_graph(snap)

    # Edge direction: consumer -> dependency
    assert dg.direct_dependencies("package:npm:pkg-a@1.0.0") == [
        "package:npm:pkg-b@1.0.0",
        "package:npm:pkg-c@1.0.0",
    ]
    assert dg.transitive_dependencies("package:npm:pkg-a@1.0.0") == [
        "package:npm:pkg-b@1.0.0",
        "package:npm:pkg-c@1.0.0",
        "package:npm:pkg-d@1.0.0",
    ]

    # Reverse traversal for D: B, C, E direct; A indirect-only
    assert dg.direct_dependents("package:npm:pkg-d@1.0.0") == [
        "package:npm:pkg-b@1.0.0",
        "package:npm:pkg-c@1.0.0",
        "package:npm:pkg-e@1.0.0",
    ]
    assert dg.indirect_only_dependents("package:npm:pkg-d@1.0.0") == [
        "package:npm:pkg-a@1.0.0",
    ]

    # Isolated node F has zero dependencies and zero dependents
    assert dg.direct_dependencies("package:npm:pkg-f@1.0.0") == []
    assert dg.direct_dependents("package:npm:pkg-f@1.0.0") == []


def test_cycle_graph_terminates_and_excludes_self() -> None:
    snap = load_graph_fixture("synthetic_cycle_graph.json")
    dg = build_dependency_graph(snap)

    trans = dg.transitive_dependencies("package:npm:pkg-x@1.0.0")
    assert trans == ["package:npm:pkg-y@1.0.0", "package:npm:pkg-z@1.0.0"]

    paths = dg.reverse_bfs_paths(["package:npm:pkg-x@1.0.0"])
    assert "package:npm:pkg-x@1.0.0" not in paths
    assert paths["package:npm:pkg-z@1.0.0"][0] == 1
    assert paths["package:npm:pkg-y@1.0.0"][0] == 2


def test_version_split_prevents_invented_false_path() -> None:
    # A@1.0.0 -> B@1.0.0, while B@2.0.0 -> C@1.0.0.
    # Collapsing B@1.0.0 and B@2.0.0 too early would falsely conclude A depends on C.
    snap = GraphSnapshot(
        metadata=SnapshotMetadata(
            snapshot_id="syn-version-split",
            scope="synthetic_unit_fixture",
            as_of=NOW,
            fetched_at=NOW,
            snapshot_hash="syn-ver-hash",
            is_synthetic=True,
        ),
        nodes=[
            PackageVersionNode(version_key=PackageVersionKey(name="pkg-a", version="1.0.0")),
            PackageVersionNode(version_key=PackageVersionKey(name="pkg-b", version="1.0.0")),
            PackageVersionNode(version_key=PackageVersionKey(name="pkg-b", version="2.0.0")),
            PackageVersionNode(version_key=PackageVersionKey(name="pkg-c", version="1.0.0")),
        ],
        edges=[
            DependencyEdge(
                source_node_id="package:npm:pkg-a@1.0.0",
                target_node_id="package:npm:pkg-b@1.0.0",
            ),
            DependencyEdge(
                source_node_id="package:npm:pkg-b@2.0.0",
                target_node_id="package:npm:pkg-c@1.0.0",
            ),
        ],
    )
    dg = build_dependency_graph(snap)
    assert dg.transitive_dependencies("package:npm:pkg-a@1.0.0") == ["package:npm:pkg-b@1.0.0"]
    c_dependents = dg.reverse_bfs_paths(["package:npm:pkg-c@1.0.0"])
    assert list(c_dependents) == ["package:npm:pkg-b@2.0.0"]
    assert "package:npm:pkg-a@1.0.0" not in c_dependents


def test_self_edge_unresolved_edge_and_stable_json_export() -> None:
    snap = GraphSnapshot(
        metadata=SnapshotMetadata(
            snapshot_id="syn-self-unresolved",
            scope="synthetic_unit_fixture",
            as_of=NOW,
            fetched_at=NOW,
            snapshot_hash="syn-self-hash",
            is_synthetic=True,
        ),
        nodes=[
            PackageVersionNode(version_key=PackageVersionKey(name="pkg-s", version="1.0.0")),
        ],
        edges=[
            DependencyEdge(
                source_node_id="package:npm:pkg-s@1.0.0",
                target_node_id="package:npm:pkg-s@1.0.0",
            ),
            DependencyEdge(
                source_node_id="package:npm:pkg-s@1.0.0",
                target_node_id="package:npm:missing@9.9.9",
                resolution_status=ResolutionStatus.UNRESOLVED,
            ),
        ],
    )
    dg = build_dependency_graph(snap)
    assert len(dg.self_edges_skipped) == 1
    assert len(dg.unresolved_edges) == 1
    exported = export_graph_json(dg)
    assert exported["edge_direction"] == "consumer -> dependency"
    assert exported["node_count"] == 1
    assert exported["edge_count"] == 0
    assert len(exported["unresolved_edges"]) == 1
