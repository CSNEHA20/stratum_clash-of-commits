"""Canonical package-ID and snapshot adapter unifying Joel's `stratum_risk` mapper
(558 nodes / 1,609 edges / 795 occurrences) with Sneha's `risk` economic engine
and Member 1's `evidence` contracts without discarding either member's work.
"""

from __future__ import annotations

import hashlib
import json
import tarfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from evidence.ids import make_package_id
from evidence.models import ConfidenceLevel
from risk.schemas import (
    DependencyEdge,
    DependencyScope,
    EvidenceRef,
    GraphSnapshot,
    PackageVersionKey,
    PackageVersionNode,
    RepoLink,
    ResolutionStatus,
    SnapshotMetadata,
    SourceType,
    parse_package_identifier,
)

_DEP_TYPE_TO_SCOPE: dict[str, DependencyScope] = {
    "REGULAR": DependencyScope.RUNTIME,
    "OPTIONAL": DependencyScope.OPTIONAL,
    "PEER": DependencyScope.PEER,
    "OPTIONAL_PEER": DependencyScope.PEER,
    "DEV": DependencyScope.DEV,
}


def joel_id_to_versioned_canonical(raw_id: str) -> str:
    """Convert Joel's `npm:<name>@<version>` (or canonical) ID to `package:npm:<name>@<version>`."""
    eco, name, version = parse_package_identifier(raw_id)
    if not version:
        return make_package_id(eco, name)
    return make_package_id(eco, name, version)


def joel_id_to_family_canonical(raw_id: str) -> str:
    """Convert any STRATUM package ID to canonical family ID `package:<ecosystem>:<name>`."""
    eco, name, _ = parse_package_identifier(raw_id)
    return make_package_id(eco, name)


def canonical_to_joel_id(raw_id: str) -> str:
    """Convert canonical `package:npm:<name>@<version>` to Joel's `npm:<name>@<version>`."""
    eco, name, version = parse_package_identifier(raw_id)
    if version:
        return f"{eco}:{name}@{version}"
    return f"{eco}:{name}"


def ensure_joel_snapshot_extracted(
    bundle_tar_path: Path,
    target_dir: Path,
) -> Path:
    """Safely extract Joel's validated portable tar.gz snapshot bundle if not already extracted."""
    manifest_file = target_dir / "snapshot_manifest.json"
    if manifest_file.is_file():
        return target_dir
    target_dir.mkdir(parents=True, exist_ok=True)
    with tarfile.open(bundle_tar_path, "r:gz") as tf:
        for member in tf.getmembers():
            if not member.isfile():
                continue
            parts = Path(member.name).parts
            if any(p in ("..", "") for p in parts) or Path(member.name).is_absolute():
                raise ValueError(f"Unsafe tar archive member path: {member.name!r}")
            dest = target_dir / parts[-1]
            extracted = tf.extractfile(member)
            if extracted is not None:
                dest.write_bytes(extracted.read())
    if not manifest_file.is_file():
        raise FileNotFoundError(f"Extracted bundle missing snapshot_manifest.json in {target_dir}")
    return target_dir


def load_joel_snapshot_as_graph_snapshot(snapshot_dir: Path) -> tuple[GraphSnapshot, dict[str, Any]]:
    """Convert Joel's validated snapshot directory into Sneha's `GraphSnapshot` contract.

    Preserves explicit snapshot scope, resolution tiers, occurrence counts, and
    repository mappings without conflating with Member 1's `real-v2` graph.
    """
    manifest_bytes = (snapshot_dir / "snapshot_manifest.json").read_bytes()
    manifest = json.loads(manifest_bytes.decode("utf-8"))
    nodes_doc = json.loads((snapshot_dir / "nodes.json").read_text(encoding="utf-8"))
    edges_doc = json.loads((snapshot_dir / "edges.json").read_text(encoding="utf-8"))
    nodes_raw: list[dict[str, Any]] = nodes_doc["nodes"] if isinstance(nodes_doc, dict) else nodes_doc
    edges_raw: list[dict[str, Any]] = edges_doc["edges"] if isinstance(edges_doc, dict) else edges_doc

    global_counts: dict[str, int | None] = {}
    gc_path = snapshot_dir / "global_counts.json"
    if gc_path.is_file():
        gc_raw = json.loads(gc_path.read_text(encoding="utf-8"))
        for row in gc_raw.get("records", gc_raw if isinstance(gc_raw, list) else []):
            if isinstance(row, dict) and row.get("package_id"):
                cnt = row.get("dependent_count")
                if isinstance(cnt, int) and cnt >= 0:
                    global_counts[joel_id_to_versioned_canonical(row["package_id"])] = cnt

    snapshot_id = manifest["snapshot_id"]
    created_at_raw = manifest.get("created_at")
    as_of = (
        datetime.fromisoformat(created_at_raw.replace("Z", "+00:00"))
        if isinstance(created_at_raw, str)
        else datetime.now(timezone.utc)
    )

    ev_by_id: dict[str, EvidenceRef] = {}
    for ev in manifest.get("evidence_index", []):
        eid = ev.get("evidence_id") or ev.get("envelope_id")
        if not eid:
            continue
        src_str = str(ev.get("source_type", "deps_dev")).lower()
        if "npm" in src_str:
            src_type = SourceType.NPM_REGISTRY
        elif "github" in src_str:
            src_type = SourceType.GITHUB
        else:
            src_type = SourceType.DEPS_DEV
        ev_by_id[eid] = EvidenceRef(
            ref_id=eid,
            source_type=src_type,
            source_url=ev.get("source_url"),
            response_hash=ev.get("response_sha256"),
        )

    nodes: list[PackageVersionNode] = []
    seed_ids: list[str] = []
    resolution_tiers: dict[str, str] = {}
    occurrence_counts: dict[str, int] = {}
    valid_node_ids: set[str] = set()

    for node in nodes_raw:
        eco = node.get("ecosystem", "npm")
        name = node["canonical_name"]
        ver = node["version"]
        vkey = PackageVersionKey(ecosystem=eco, name=name, version=ver)
        valid_node_ids.add(vkey.node_id)
        if node.get("is_seed"):
            seed_ids.append(vkey.node_id)
        if node.get("resolution_tier"):
            resolution_tiers[vkey.node_id] = str(node["resolution_tier"])
        occurrence_counts[vkey.node_id] = int(node.get("installation_occurrences_count", 1))

        repo_link: RepoLink | None = None
        repo_map = node.get("repository") or {}
        if isinstance(repo_map, dict) and repo_map.get("owner") and repo_map.get("repo"):
            owner = str(repo_map["owner"]).lower()
            repo = str(repo_map["repo"]).lower()
            repo_link = RepoLink(
                host="github.com",
                owner=owner,
                repo=repo,
                canonical_url=f"https://github.com/{owner}/{repo}",
                confidence=ConfidenceLevel.DOCUMENTED,
            )

        node_evs = [ev_by_id[eid] for eid in node.get("evidence_ids", []) if eid in ev_by_id]
        lims: list[str] = []
        if node.get("resolution_tier") == "older_indexed_version":
            lims.append(
                f"Analyzed older indexed version {ver} (requested {node.get('requested_version')})."
            )
        nodes.append(
            PackageVersionNode(
                version_key=vkey,
                repo_link=repo_link,
                is_seed=bool(node.get("is_seed", False)),
                resolution_status=ResolutionStatus.RESOLVED,
                external_dependent_count=global_counts.get(vkey.node_id),
                evidence_refs=node_evs,
                limitations=lims,
            )
        )

    seen_edges: set[tuple[str, str, DependencyScope]] = set()
    edges: list[DependencyEdge] = []
    for edge in edges_raw:
        src_eco, src_name, src_ver = parse_package_identifier(edge["source_id"])
        tgt_eco, tgt_name, tgt_ver = parse_package_identifier(edge["target_id"])
        if not src_ver or not tgt_ver:
            continue
        src_nid = PackageVersionKey(ecosystem=src_eco, name=src_name, version=src_ver).node_id
        tgt_nid = PackageVersionKey(ecosystem=tgt_eco, name=tgt_name, version=tgt_ver).node_id
        if src_nid not in valid_node_ids or tgt_nid not in valid_node_ids:
            continue
        scope = _DEP_TYPE_TO_SCOPE.get(str(edge.get("dependency_type", "REGULAR")).upper(), DependencyScope.RUNTIME)
        ekey = (src_nid, tgt_nid, scope)
        if ekey in seen_edges:
            continue
        seen_edges.add(ekey)
        edge_evs = [ev_by_id[eid] for eid in edge.get("evidence_ids", []) if eid in ev_by_id]
        edges.append(
            DependencyEdge(
                source_node_id=src_nid,
                target_node_id=tgt_nid,
                dependency_scope=scope,
                version_requirement=edge.get("requirement"),
                resolution_status=ResolutionStatus.RESOLVED,
                source_confidence=ConfidenceLevel.DOCUMENTED,
                evidence_refs=edge_evs,
            )
        )

    metadata = SnapshotMetadata(
        snapshot_id=snapshot_id,
        scope="joel-25-seed-npm-dependency-mapper",
        as_of=as_of,
        fetched_at=as_of,
        snapshot_hash=hashlib.sha256(manifest_bytes).hexdigest(),
        method_version=str(manifest.get("method_version", "dep-mapper-v0.2.0")),
        seed_packages=sorted(set(seed_ids)),
        is_synthetic=bool(manifest.get("is_synthetic", False)),
        limitations=[str(manifest.get("scope_disclaimer", ""))] if manifest.get("scope_disclaimer") else [],
    )
    graph_snap = GraphSnapshot(metadata=metadata, nodes=nodes, edges=edges)
    meta = {
        "snapshot_id": snapshot_id,
        "method_version": manifest.get("method_version"),
        "node_count": len(nodes_raw),
        "root_context_edge_count": len(edges_raw),
        "unique_scoped_edge_count": len(edges),
        "evidence_count": len(manifest.get("evidence_index", [])),
        "resolution_tiers": resolution_tiers,
        "occurrence_counts": occurrence_counts,
        "scope_disclaimer": manifest.get("scope_disclaimer"),
    }
    return graph_snap, meta
