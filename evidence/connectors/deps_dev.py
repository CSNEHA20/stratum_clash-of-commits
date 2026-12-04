"""Module 5a: `deps.dev` v3alpha connector for versioned `npm` dependency metadata.

Snapshots raw `deps.dev` version and dependency responses via Module 2, builds
`DependencyObservation` items, canonical `package` entities, and directed
`consumer DEPENDS_ON library` edges without computing Member 2 risk scores.
"""

from __future__ import annotations

import urllib.parse
from datetime import date, datetime, timezone
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from evidence.ids import make_package_id, make_repository_id
from evidence.models import (
    ConfidenceLevel,
    DataCompleteness,
    DatasetStatus,
    DependencyObservation,
    Edge,
    EdgeRelation,
    Entity,
    EntityType,
    Evidence,
    FundingLabel,
    OwnershipLabel,
    PackageObservation,
    SourceType,
    TransactionLabel,
)
from evidence.normalize import extract_github_owner_repo, slugify
from evidence.snapshots import FetchStatus, SnapshotHttpClient, SnapshotStore

DEPS_DEV_BASE_URL = "https://api.deps.dev/v3alpha"


class DepsDevPackageResult(BaseModel):
    """Output of `deps.dev` ingestion for a set of seeded `npm` packages."""

    model_config = ConfigDict(extra="forbid")

    package_entities: list[Entity] = Field(default_factory=list)
    dependency_edges: list[Edge] = Field(default_factory=list)
    observations: dict[str, PackageObservation] = Field(default_factory=dict)
    discovered_repo_ids: dict[str, str] = Field(default_factory=dict)
    evidence_records: list[Evidence] = Field(default_factory=list)
    unresolved_mappings: list[dict[str, Any]] = Field(default_factory=list)


def ingest_deps_dev_packages(
    *,
    http_client: SnapshotHttpClient,
    store: SnapshotStore,
    seed_packages: list[dict[str, Any]],
    period_start: date,
    period_end: date,
    base_url: str = DEPS_DEV_BASE_URL,
    method_version: str = "evidence-v1.0.0",
    include_transitive: bool = False,
) -> DepsDevPackageResult:
    """Ingest versioned `npm` metadata and dependency graphs from `deps.dev`."""
    res = DepsDevPackageResult()
    evidence_by_id: dict[str, Evidence] = {}
    entities_by_id: dict[str, Entity] = {}
    edges_by_id: dict[str, Edge] = {}
    seen_pkg_keys: set[tuple[str, str]] = set()

    for item in seed_packages:
        name = (item.get("name") or "").strip()
        version = (item.get("version") or "").strip()
        if not name or not version or (" " in version) or version in ("latest", "*"):
            res.unresolved_mappings.append(
                {
                    "name": name,
                    "version": version,
                    "reason": "Ambiguous or missing explicit package version",
                }
            )
            continue

        dedup_key = (name, version)
        if dedup_key in seen_pkg_keys:
            continue
        seen_pkg_keys.add(dedup_key)

        pkg_id = make_package_id("npm", name, version)
        enc_name = urllib.parse.quote(name, safe="")
        enc_ver = urllib.parse.quote(version, safe="")
        pkg_slug = slugify(f"{name}-{version}")[:48]

        ver_url = f"{base_url.rstrip('/')}/systems/npm/packages/{enc_name}/versions/{enc_ver}"
        dep_url = f"{ver_url}:dependencies"

        ver_entry = http_client.fetch(
            ver_url,
            source_type=SourceType.DEPS_DEV_API,
            capture_key=f"depsdev_ver_{pkg_slug}",
            file_ext=".json",
        )
        dep_entry = http_client.fetch(
            dep_url,
            source_type=SourceType.DEPS_DEV_API,
            capture_key=f"depsdev_deps_{pkg_slug}",
            file_ext=".json",
        )

        pkg_eids: list[str] = []
        notes: list[str] = [
            "deps.dev v3alpha does not expose complete reverse dependent counts; dependent_count is null unless separately supplied."
        ]
        repo_id: str | None = item.get("repository_id")
        observed_dt = ver_entry.fetched_at

        if ver_entry.fetch_status == FetchStatus.SUCCESS:
            ver_json = store.read_json(ver_entry.capture_key)
            ver_ev = store.make_evidence(
                ver_entry.capture_key,
                "$",
                observed_at=observed_dt,
                evidence_slug="depsdev-version",
            )
            evidence_by_id[ver_ev.evidence_id] = ver_ev
            pkg_eids.append(ver_ev.evidence_id)

            links = ver_json.get("links", []) if isinstance(ver_json, dict) else []
            src_url = next(
                (lnk.get("url") for lnk in links if lnk.get("label") == "SOURCE_REPO"),
                None,
            )
            owner_repo = extract_github_owner_repo(src_url)
            if owner_repo:
                discovered = make_repository_id(owner_repo)
                res.discovered_repo_ids[pkg_id] = discovered
                if repo_id is None:
                    repo_id = discovered
                elif repo_id != discovered:
                    res.unresolved_mappings.append(
                        {
                            "package_id": pkg_id,
                            "seed_repository_id": repo_id,
                            "depsdev_repository_id": discovered,
                            "reason": "Disagreement between seed repository_id and deps.dev SOURCE_REPO",
                        }
                    )
            elif repo_id is None:
                res.unresolved_mappings.append(
                    {
                        "package_id": pkg_id,
                        "reason": "Missing credible GitHub SOURCE_REPO link in deps.dev metadata",
                    }
                )
        else:
            res.unresolved_mappings.append(
                {
                    "package_id": pkg_id,
                    "reason": f"deps.dev version endpoint failed ({ver_entry.status_code})",
                }
            )

        dep_obs: list[DependencyObservation] = []
        completeness = DataCompleteness.UNKNOWN

        if dep_entry.fetch_status == FetchStatus.SUCCESS:
            dep_json = store.read_json(dep_entry.capture_key)
            dep_ev = store.make_evidence(
                dep_entry.capture_key,
                "$",
                observed_at=dep_entry.fetched_at,
                evidence_slug="depsdev-deps",
            )
            evidence_by_id[dep_ev.evidence_id] = dep_ev
            pkg_eids.append(dep_ev.evidence_id)

            nodes = dep_json.get("nodes", []) if isinstance(dep_json, dict) else []
            raw_edges = dep_json.get("edges", []) if isinstance(dep_json, dict) else []
            req_by_to_node: dict[int, str] = {}
            for edge_row in raw_edges:
                if edge_row.get("fromNode") == 0 and "toNode" in edge_row:
                    req_by_to_node[int(edge_row["toNode"])] = edge_row.get("requirement") or ""

            if not nodes:
                completeness = DataCompleteness.UNKNOWN
                notes.append("deps.dev returned empty nodes[] (possible indexing lag or zero-dep package).")
            else:
                completeness = DataCompleteness.PARTIAL
                seen_targets: set[str] = set()
                for n_idx, node in enumerate(nodes):
                    rel = node.get("relation")
                    if rel == "SELF":
                        continue
                    is_direct = rel == "DIRECT"
                    if not is_direct and not include_transitive:
                        continue
                    vkey = node.get("versionKey") or {}
                    dep_name = vkey.get("name")
                    dep_ver = vkey.get("version")
                    if not dep_name or not dep_ver:
                        continue
                    target_pkg_id = make_package_id("npm", dep_name, dep_ver)
                    if target_pkg_id in seen_targets:
                        continue
                    seen_targets.add(target_pkg_id)

                    dep_obs.append(
                        DependencyObservation(
                            target_package_id=target_pkg_id,
                            version_requirement=req_by_to_node.get(n_idx) or None,
                            is_direct=is_direct,
                            scope="runtime",
                        )
                    )

                    # Ensure target package exists as an Entity node for graph referential integrity
                    if target_pkg_id not in entities_by_id:
                        entities_by_id[target_pkg_id] = Entity(
                            id=target_pkg_id,
                            type=EntityType.PACKAGE,
                            canonical_name=f"{dep_name}@{dep_ver}",
                            ecosystem="npm",
                            package_name=dep_name,
                            package_version=dep_ver,
                            evidence_ids=[dep_ev.evidence_id],
                            dataset_status=store.manifest.dataset_status,
                        )

                    edge_id = f"edge:depends_on:{slugify(pkg_id)}-to-{slugify(target_pkg_id)}"
                    edges_by_id[edge_id] = Edge(
                        edge_id=edge_id,
                        source_id=pkg_id,
                        target_id=target_pkg_id,
                        relation=EdgeRelation.DEPENDS_ON,
                        transaction_label=TransactionLabel.NOT_APPLICABLE,
                        ownership_label=OwnershipLabel.NOT_APPLICABLE,
                        funding_label=FundingLabel.NOT_APPLICABLE,
                        source_confidence=ConfidenceLevel.DOCUMENTED,
                        overall_label=ConfidenceLevel.DOCUMENTED,
                        evidence_url=dep_ev.source_url,
                        evidence_ids=[dep_ev.evidence_id],
                        observed_at=dep_entry.fetched_at,
                        flags=["DIRECT_DEPENDENCY" if is_direct else "TRANSITIVE_DEPENDENCY"],
                        label_explanations={
                            "source_confidence": f"Observed {rel} dependency in deps.dev v3alpha graph."
                        },
                        method_version=method_version,
                        dataset_status=store.manifest.dataset_status,
                    )

        entities_by_id[pkg_id] = Entity(
            id=pkg_id,
            type=EntityType.PACKAGE,
            canonical_name=f"{name}@{version}",
            ecosystem="npm",
            package_name=name,
            package_version=version,
            evidence_ids=pkg_eids,
            dataset_status=store.manifest.dataset_status,
        )

        if pkg_eids:
            res.observations[pkg_id] = PackageObservation(
                package_id=pkg_id,
                ecosystem="npm",
                name=name,
                version=version,
                repository_id=repo_id,
                dependency_edges=dep_obs,
                dependent_count=None,
                contributor_count=None,
                commit_count=None,
                release_count=None,
                release_capable_maintainers=None,
                observed_period_start=period_start,
                observed_period_end=period_end,
                observed_at=observed_dt,
                evidence_ids=pkg_eids,
                data_completeness=completeness,
                notes=notes,
                dataset_status=store.manifest.dataset_status,
            )

    res.package_entities = [entities_by_id[k] for k in sorted(entities_by_id.keys())]
    res.dependency_edges = [edges_by_id[k] for k in sorted(edges_by_id.keys())]
    res.evidence_records = list(evidence_by_id.values())
    return res
