"""Depth-weighted criticality and blast-radius calculations (§6A & §6E).

All traversals execute on the version-resolved DiGraph first, then deduplicate
dependents by canonical `package_id` using minimum shortest distance.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

from risk.graph.builder import DependencyGraph
from risk.schemas import (
    BlastRadiusDependent,
    BlastRadiusReport,
    DataStatus,
    NonNegativeInterval,
    ResolutionStatus,
)


@dataclass
class PackageCriticalityResult:
    """Criticality and snapshot-scoped dependent counts for one canonical package."""

    package_id: str
    package_versions: list[str]
    direct_dependents: int
    indirect_only_dependents: int
    total_unique_dependents: int
    weighted_dependents: float
    criticality: NonNegativeInterval
    blast_radius: BlastRadiusReport
    distinct_dependent_repos_observed: int
    external_dependent_count_context: Optional[int]


def _snapshot_is_incomplete(dep_graph: DependencyGraph) -> tuple[bool, list[str]]:
    limitations: list[str] = list(dep_graph.snapshot.metadata.limitations)
    incomplete = bool(dep_graph.snapshot.resolution_errors or dep_graph.unresolved_edges)
    for node in dep_graph.nodes_by_id.values():
        if node.resolution_status != ResolutionStatus.RESOLVED:
            incomplete = True
            break
    limitations.append(
        "Counts and criticality are strictly relative to this pinned snapshot, not the global ecosystem."
    )
    if incomplete:
        limitations.append(
            "Snapshot contains partial or unresolved nodes/edges; zero observed dependents does not imply zero real-world usage."
        )
    return incomplete, list(dict.fromkeys(limitations))


def compute_blast_radius(
    dep_graph: DependencyGraph,
    target_package_id: str,
) -> BlastRadiusReport:
    """Compute unique direct/indirect dependents and one supporting path per dependent."""
    target_nodes = dep_graph.node_ids_for_package(target_package_id)
    meta = dep_graph.snapshot.metadata
    incomplete, limitations = _snapshot_is_incomplete(dep_graph)

    if not target_nodes:
        return BlastRadiusReport(
            snapshot_id=meta.snapshot_id,
            scope=meta.scope,
            target_package_id=target_package_id,
            target_node_ids=[],
            direct_dependents=[],
            indirect_only_dependents=[],
            total_unique_dependents=0,
            dependents=[],
            is_incomplete=True,
            limitations=[*limitations, f"Target package '{target_package_id}' not found in snapshot."],
        )

    raw_paths = dep_graph.reverse_bfs_paths(target_nodes)

    # Group versioned dependents by canonical package_id AFTER versioned traversal
    by_pkg: dict[str, list[tuple[str, int, list[str]]]] = {}
    for dep_node_id, (depth, path) in sorted(raw_paths.items()):
        dep_pkg_id = dep_graph.nodes_by_id[dep_node_id].package_id
        assert dep_pkg_id is not None
        if dep_pkg_id == target_package_id:
            continue
        by_pkg.setdefault(dep_pkg_id, []).append((dep_node_id, depth, path))

    direct_pkgs: list[str] = []
    indirect_pkgs: list[str] = []
    dependents_out: list[BlastRadiusDependent] = []

    for dep_pkg_id in sorted(by_pkg):
        entries = by_pkg[dep_pkg_id]
        # Minimum observed distance across any version of dep_pkg_id to any target version
        entries.sort(key=lambda item: (item[1], item[0]))
        _, min_depth, best_path = entries[0]
        rel = "direct" if min_depth == 1 else "indirect_only"
        if rel == "direct":
            direct_pkgs.append(dep_pkg_id)
        else:
            indirect_pkgs.append(dep_pkg_id)

        dependents_out.append(
            BlastRadiusDependent(
                package_id=dep_pkg_id,
                dependent_node_ids=sorted(item[0] for item in entries),
                shortest_depth=min_depth,
                relationship=rel,
                supporting_path=best_path,
            )
        )

    dependents_out.sort(key=lambda d: (d.shortest_depth, d.package_id))
    return BlastRadiusReport(
        snapshot_id=meta.snapshot_id,
        scope=meta.scope,
        target_package_id=target_package_id,
        target_node_ids=target_nodes,
        direct_dependents=sorted(direct_pkgs),
        indirect_only_dependents=sorted(indirect_pkgs),
        total_unique_dependents=len(dependents_out),
        dependents=dependents_out,
        is_incomplete=incomplete,
        limitations=limitations,
    )


def compute_ecosystem_criticality(
    dep_graph: DependencyGraph,
    *,
    candidate_package_ids: Optional[list[str]] = None,
    depth_decay: float = 0.5,
) -> tuple[dict[str, PackageCriticalityResult], float]:
    """Compute depth-weighted dependent counts D(p) and normalized criticality C(p).

    Formulas (§6A):
        D(p) = sum(depth_decay ** (depth(d, p) - 1) for each unique dependent package d)
        C(p) = ln(1 + D(p)) / ln(1 + D_max)   (or 0.0 when D_max == 0)
    """
    if not (0.0 < depth_decay <= 1.0):
        raise ValueError(f"depth_decay must be in (0, 1], got {depth_decay}")

    candidates = sorted(
        set(candidate_package_ids)
        if candidate_package_ids is not None
        else set(dep_graph.package_to_node_ids)
    )

    blast_by_pkg: dict[str, BlastRadiusReport] = {}
    weighted_by_pkg: dict[str, float] = {}

    for pkg_id in candidates:
        blast = compute_blast_radius(dep_graph, pkg_id)
        blast_by_pkg[pkg_id] = blast
        d_val = sum(depth_decay ** (dep.shortest_depth - 1) for dep in blast.dependents)
        weighted_by_pkg[pkg_id] = round(d_val, 12)

    d_max = max(weighted_by_pkg.values(), default=0.0)
    incomplete, base_limitations = _snapshot_is_incomplete(dep_graph)
    crit_status = DataStatus.PARTIAL if incomplete else DataStatus.SNAPSHOT_ONLY

    results: dict[str, PackageCriticalityResult] = {}
    for pkg_id in candidates:
        blast = blast_by_pkg[pkg_id]
        d_val = weighted_by_pkg[pkg_id]
        c_val = 0.0 if d_max <= 0.0 else math.log1p(d_val) / math.log1p(d_max)
        c_val = round(c_val, 12)

        node_ids = dep_graph.node_ids_for_package(pkg_id)
        versions = sorted(dep_graph.nodes_by_id[nid].version_key.version for nid in node_ids)

        # Distinct repo IDs among dependents (kept distinct from package count)
        dep_repos = {
            dep_graph.nodes_by_id[nid].repo_link.repo_id
            for dep in blast.dependents
            for nid in dep.dependent_node_ids
            if dep_graph.nodes_by_id[nid].repo_link is not None
        }

        ext_counts = [
            dep_graph.nodes_by_id[nid].external_dependent_count
            for nid in node_ids
            if dep_graph.nodes_by_id[nid].external_dependent_count is not None
        ]
        ext_context = max(ext_counts) if ext_counts else None

        crit_limits = list(base_limitations)
        if d_max == 0.0:
            crit_limits.append("D_max=0 across candidate set; criticality normalized to 0.0.")

        results[pkg_id] = PackageCriticalityResult(
            package_id=pkg_id,
            package_versions=versions,
            direct_dependents=len(blast.direct_dependents),
            indirect_only_dependents=len(blast.indirect_only_dependents),
            total_unique_dependents=blast.total_unique_dependents,
            weighted_dependents=d_val,
            criticality=NonNegativeInterval(
                value_low=c_val,
                value_high=c_val,
                status=crit_status,
                unit="normalized_score",
                limitations=crit_limits,
            ),
            blast_radius=blast,
            distinct_dependent_repos_observed=len(dep_repos),
            external_dependent_count_context=ext_context,
        )

    return results, d_max
