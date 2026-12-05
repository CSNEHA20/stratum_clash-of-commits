"""Integration tests for canonical ID normalization and Joel -> Sneha GraphSnapshot adapter."""

from __future__ import annotations

from pathlib import Path

from risk.graph.builder import build_dependency_graph
from risk.graph.criticality import compute_ecosystem_criticality
from risk.mapper_adapter import (
    canonical_to_joel_id,
    ensure_joel_snapshot_extracted,
    joel_id_to_family_canonical,
    joel_id_to_versioned_canonical,
    load_joel_snapshot_as_graph_snapshot,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
JOEL_TAR = REPO_ROOT / "risk" / "data" / "bundles" / "snapshot-20261204T151000Z.tar.gz"


def test_canonical_package_id_roundtrip() -> None:
    assert joel_id_to_versioned_canonical("npm:ethers@6.17.0") == "package:npm:ethers@6.17.0"
    assert joel_id_to_versioned_canonical("npm:@noble/hashes@1.8.0") == "package:npm:@noble/hashes@1.8.0"
    assert joel_id_to_family_canonical("npm:@noble/hashes@1.8.0") == "package:npm:@noble/hashes"
    assert canonical_to_joel_id("package:npm:@noble/hashes@1.8.0") == "npm:@noble/hashes@1.8.0"


def test_joel_558_node_snapshot_loads_into_sneha_graph_and_criticality(tmp_path: Path) -> None:
    extracted = ensure_joel_snapshot_extracted(JOEL_TAR, tmp_path / "joel_snap")
    graph_snap, meta = load_joel_snapshot_as_graph_snapshot(extracted)

    assert graph_snap.metadata.snapshot_id == "snapshot-20261204T151000Z"
    assert graph_snap.metadata.is_synthetic is False
    assert meta["node_count"] == 558
    assert meta["root_context_edge_count"] == 1609
    assert meta["evidence_count"] == 1220
    assert len(graph_snap.nodes) == 558
    assert len(graph_snap.edges) >= 1200

    dep_graph = build_dependency_graph(graph_snap)
    crit_map, d_max = compute_ecosystem_criticality(dep_graph)
    assert d_max > 0
    assert "package:npm:@noble/hashes" in crit_map
    assert crit_map["package:npm:@noble/hashes"].criticality.value_low is not None
