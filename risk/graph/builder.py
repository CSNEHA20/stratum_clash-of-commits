"""Version-resolved NetworkX dependency graph builder and cycle-safe traversals.

Edge direction convention: consumer -> dependency (`source_node_id` depends on
`target_node_id`). Reverse traversal from a target dependency identifies all
consumers exposed within the snapshot without collapsing distinct versions prior
to traversal.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Any, Optional

import networkx as nx

from risk.schemas import (
    GraphSnapshot,
    PackageVersionNode,
    ResolutionStatus,
)


@dataclass
class DependencyGraph:
    """In-memory versioned dependency DiGraph plus unresolved provenance."""

    snapshot: GraphSnapshot
    graph: nx.DiGraph
    nodes_by_id: dict[str, PackageVersionNode]
    package_to_node_ids: dict[str, list[str]]
    unresolved_edges: list[dict[str, Any]] = field(default_factory=list)
    self_edges_skipped: list[str] = field(default_factory=list)

    def node_ids_for_package(self, package_id: str) -> list[str]:
        """Return sorted versioned node IDs belonging to canonical `package_id`."""
        return list(self.package_to_node_ids.get(package_id, []))

    def direct_dependencies(self, node_id: str) -> list[str]:
        """Return sorted direct dependencies of `node_id` (forward edges)."""
        if node_id not in self.graph:
            return []
        return sorted(nbr for nbr in self.graph.successors(node_id) if nbr != node_id)

    def transitive_dependencies(self, node_id: str) -> list[str]:
        """Return sorted transitive dependencies of `node_id` (excluding self, cycle-safe)."""
        if node_id not in self.graph:
            return []
        visited: set[str] = {node_id}
        queue: deque[str] = deque(self.direct_dependencies(node_id))
        found: set[str] = set()
        while queue:
            curr = queue.popleft()
            if curr in visited:
                continue
            visited.add(curr)
            found.add(curr)
            for nxt in self.graph.successors(curr):
                if nxt not in visited:
                    queue.append(nxt)
        return sorted(found)

    def direct_dependents(self, node_id: str) -> list[str]:
        """Return sorted direct consumers depending on `node_id` (reverse edges)."""
        if node_id not in self.graph:
            return []
        return sorted(pred for pred in self.graph.predecessors(node_id) if pred != node_id)

    def reverse_bfs_paths(
        self, target_node_ids: list[str]
    ) -> dict[str, tuple[int, list[str]]]:
        """Compute shortest reverse-dependency depth and one path per dependent node.

        Returns mapping: `dependent_node_id -> (depth, path_from_dependent_to_target)`.
        Traversal stays strictly on versioned nodes (`consumer -> dependency`) and
        excludes the target node set itself.
        """
        seeds = sorted({nid for nid in target_node_ids if nid in self.graph})
        if not seeds:
            return {}

        seed_set = set(seeds)
        # Multi-source BFS over reverse edges (predecessors) for shortest paths
        best: dict[str, tuple[int, list[str]]] = {}
        visited: set[str] = set(seed_set)
        queue: deque[tuple[str, int, list[str]]] = deque()

        for target in seeds:
            for consumer in sorted(self.graph.predecessors(target)):
                if consumer in seed_set or consumer in visited:
                    continue
                visited.add(consumer)
                path = [consumer, target]
                best[consumer] = (1, path)
                queue.append((consumer, 1, path))

        while queue:
            curr, depth, path_to_target = queue.popleft()
            for consumer in sorted(self.graph.predecessors(curr)):
                if consumer in seed_set or consumer in visited:
                    continue
                visited.add(consumer)
                next_depth = depth + 1
                next_path = [consumer, *path_to_target]
                best[consumer] = (next_depth, next_path)
                queue.append((consumer, next_depth, next_path))

        return best

    def indirect_only_dependents(self, node_id: str) -> list[str]:
        """Return dependents at depth >= 2 (excluding direct dependents and self)."""
        paths = self.reverse_bfs_paths([node_id])
        return sorted(nid for nid, (depth, _) in paths.items() if depth >= 2)


def build_dependency_graph(snapshot: GraphSnapshot) -> DependencyGraph:
    """Build a version-resolved `DependencyGraph` from a normalized `GraphSnapshot`."""
    graph = nx.DiGraph()
    nodes_by_id: dict[str, PackageVersionNode] = {}
    package_to_node_ids: dict[str, list[str]] = {}
    unresolved_edges: list[dict[str, Any]] = []
    self_edges_skipped: list[str] = []

    for node in sorted(snapshot.nodes, key=lambda n: n.node_id or ""):
        assert node.node_id is not None
        assert node.package_id is not None
        nodes_by_id[node.node_id] = node
        package_to_node_ids.setdefault(node.package_id, []).append(node.node_id)
        graph.add_node(
            node.node_id,
            package_id=node.package_id,
            ecosystem=node.version_key.ecosystem,
            name=node.version_key.name,
            version=node.version_key.version,
            is_seed=node.is_seed,
            resolution_status=node.resolution_status.value,
            repo_id=node.repo_link.repo_id if node.repo_link else None,
        )

    for pkg_id in package_to_node_ids:
        package_to_node_ids[pkg_id].sort()

    for edge in sorted(snapshot.edges, key=lambda e: e.edge_id or ""):
        if edge.source_node_id == edge.target_node_id:
            self_edges_skipped.append(edge.edge_id or edge.source_node_id)
            continue

        if (
            edge.resolution_status != ResolutionStatus.RESOLVED
            or edge.source_node_id not in graph
            or edge.target_node_id not in graph
        ):
            unresolved_edges.append(
                {
                    "edge_id": edge.edge_id,
                    "source_node_id": edge.source_node_id,
                    "target_node_id": edge.target_node_id,
                    "resolution_status": edge.resolution_status.value,
                }
            )
            continue

        if not graph.has_edge(edge.source_node_id, edge.target_node_id):
            graph.add_edge(
                edge.source_node_id,
                edge.target_node_id,
                edge_id=edge.edge_id,
                relation=edge.relation,
                dependency_scope=edge.dependency_scope.value,
                version_requirement=edge.version_requirement,
                evidence_refs=[ref.ref_id for ref in edge.evidence_refs],
            )

    return DependencyGraph(
        snapshot=snapshot,
        graph=graph,
        nodes_by_id=nodes_by_id,
        package_to_node_ids=package_to_node_ids,
        unresolved_edges=unresolved_edges,
        self_edges_skipped=self_edges_skipped,
    )


def export_graph_json(dep_graph: DependencyGraph) -> dict[str, Any]:
    """Export deterministic sorted JSON representation of the dependency graph."""
    meta = dep_graph.snapshot.metadata
    nodes_out = []
    for nid in sorted(dep_graph.graph.nodes):
        attrs = dict(dep_graph.graph.nodes[nid])
        node_model = dep_graph.nodes_by_id[nid]
        nodes_out.append(
            {
                "node_id": nid,
                "package_id": attrs["package_id"],
                "ecosystem": attrs["ecosystem"],
                "name": attrs["name"],
                "version": attrs["version"],
                "is_seed": attrs["is_seed"],
                "resolution_status": attrs["resolution_status"],
                "repo_id": attrs["repo_id"],
                "evidence_refs": [ref.ref_id for ref in node_model.evidence_refs],
            }
        )

    edges_out = []
    for src, tgt in sorted(dep_graph.graph.edges):
        attrs = dict(dep_graph.graph.edges[src, tgt])
        edges_out.append(
            {
                "edge_id": attrs["edge_id"],
                "source": src,
                "target": tgt,
                "relation": attrs["relation"],
                "dependency_scope": attrs["dependency_scope"],
                "version_requirement": attrs["version_requirement"],
                "financial_evidence_policy": "NOT_APPLICABLE",
                "evidence_refs": sorted(attrs.get("evidence_refs", [])),
            }
        )

    return {
        "schema_version": "1.0",
        "snapshot_id": meta.snapshot_id,
        "snapshot_hash": meta.snapshot_hash,
        "fetched_at": meta.fetched_at.isoformat(),
        "is_synthetic": meta.is_synthetic,
        "edge_direction": "consumer -> dependency",
        "node_count": len(nodes_out),
        "edge_count": len(edges_out),
        "unresolved_edges": sorted(dep_graph.unresolved_edges, key=lambda item: str(item["edge_id"])),
        "self_edges_skipped": sorted(dep_graph.self_edges_skipped),
        "nodes": nodes_out,
        "edges": edges_out,
    }
