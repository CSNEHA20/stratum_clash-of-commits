"""Read-only npm registry and deps.dev v3 ingestion clients and snapshot builder.

Handles scoped package URL encoding, bounded retries/timeouts, SHA-256 response
fingerprinting, explicit error preservation (404, 429, timeouts, malformed JSON),
repo mapping with conflict/monorepo detection, and offline cache replay.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import httpx
from pydantic import BaseModel, ConfigDict, Field

from evidence.models import ConfidenceLevel, PackageObservation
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

DEPS_DEV_V3_BASE = "https://api.deps.dev/v3"
NPM_REGISTRY_BASE = "https://registry.npmjs.org"

DEFAULT_WEB3_NPM_SEEDS: list[dict[str, str]] = [
    {"ecosystem": "npm", "name": "ethers", "version": "6.17.0"},
    {"ecosystem": "npm", "name": "viem", "version": "2.21.0"},
    {"ecosystem": "npm", "name": "wagmi", "version": "2.14.11"},
    {"ecosystem": "npm", "name": "@noble/hashes", "version": "2.4.0"},
    {"ecosystem": "npm", "name": "@noble/curves", "version": "2.4.0"},
    {"ecosystem": "npm", "name": "@scure/base", "version": "2.4.0"},
]

_GITHUB_URL_RE = re.compile(
    r"(?:https?://|git\+https?://|git://|ssh://git@|git@)?github\.com[:/](?P<owner>[A-Za-z0-9_.-]+)/(?P<repo>[A-Za-z0-9_.-]+?)(?:\.git)?(?:[/?#].*)?$",
    re.IGNORECASE,
)


def extract_github_slug(url: Optional[str]) -> Optional[str]:
    """Normalize a GitHub repository URL into lowercase '<owner>/<repo>' if valid."""
    if not url or not isinstance(url, str):
        return None
    cleaned = url.strip()
    match = _GITHUB_URL_RE.match(cleaned)
    if not match:
        return None
    owner = match.group("owner").lower()
    repo = match.group("repo").lower()
    if repo.endswith(".git"):
        repo = repo[:-4]
    if not owner or not repo:
        return None
    return f"{owner}/{repo}"


def _sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _cache_key(url: str) -> str:
    return hashlib.sha256(url.encode("utf-8")).hexdigest()[:24]


class FetchRecord(BaseModel):
    """Normalized HTTP response wrapper preserving errors and provenance."""

    model_config = ConfigDict(extra="forbid")

    url: str
    ok: bool
    status_code: Optional[int] = None
    error: Optional[str] = None
    fetched_at: datetime
    response_hash: Optional[str] = None
    payload: Optional[Any] = None
    from_cache: bool = False


class _BaseJsonClient:
    """Shared read-only HTTPX client with timeouts, bounded retries, and optional cache."""

    def __init__(
        self,
        *,
        base_url: str,
        timeout_seconds: float = 15.0,
        max_retries: int = 2,
        backoff_seconds: float = 0.25,
        cache_dir: Optional[Path] = None,
        client: Optional[httpx.Client] = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.backoff_seconds = backoff_seconds
        self.cache_dir = cache_dir
        self._owns_client = client is None
        self._client = client or httpx.Client(timeout=timeout_seconds, follow_redirects=True)

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> _BaseJsonClient:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def _read_cache(self, url: str) -> Optional[FetchRecord]:
        if not self.cache_dir:
            return None
        path = self.cache_dir / f"{_cache_key(url)}.json"
        if not path.is_file():
            return None
        cached = json.loads(path.read_text(encoding="utf-8"))
        return FetchRecord.model_validate({**cached, "from_cache": True})

    def _write_cache(self, record: FetchRecord) -> None:
        if not self.cache_dir or not record.ok:
            return
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        path = self.cache_dir / f"{_cache_key(record.url)}.json"
        path.write_text(record.model_dump_json(indent=2), encoding="utf-8")

    def get_json(self, path: str, *, use_cache: bool = True) -> FetchRecord:
        """Fetch JSON from `base_url + path` with retries on 429/5xx and transport errors."""
        url = f"{self.base_url}{path}"
        if use_cache:
            cached = self._read_cache(url)
            if cached is not None:
                return cached

        last_error: Optional[str] = None
        last_status: Optional[int] = None

        for attempt in range(self.max_retries + 1):
            fetched_at = datetime.now(timezone.utc)
            try:
                resp = self._client.get(url)
                last_status = resp.status_code
                raw_bytes = resp.content
                resp_hash = _sha256_bytes(raw_bytes)

                if resp.status_code == 200:
                    try:
                        parsed = resp.json()
                    except ValueError as exc:
                        return FetchRecord(
                            url=url,
                            ok=False,
                            status_code=resp.status_code,
                            error=f"Malformed JSON response: {exc}",
                            fetched_at=fetched_at,
                            response_hash=resp_hash,
                        )
                    rec = FetchRecord(
                        url=url,
                        ok=True,
                        status_code=200,
                        fetched_at=fetched_at,
                        response_hash=resp_hash,
                        payload=parsed,
                    )
                    if use_cache:
                        self._write_cache(rec)
                    return rec

                if resp.status_code in (429, 500, 502, 503, 504) and attempt < self.max_retries:
                    last_error = f"HTTP {resp.status_code}"
                    if self.backoff_seconds > 0:
                        time.sleep(self.backoff_seconds * (2**attempt))
                    continue

                return FetchRecord(
                    url=url,
                    ok=False,
                    status_code=resp.status_code,
                    error=f"HTTP {resp.status_code}",
                    fetched_at=fetched_at,
                    response_hash=resp_hash,
                )
            except (httpx.TimeoutException, httpx.HTTPError) as exc:
                last_error = f"{type(exc).__name__}: {exc}"
                if attempt < self.max_retries and self.backoff_seconds > 0:
                    time.sleep(self.backoff_seconds * (2**attempt))

        return FetchRecord(
            url=url,
            ok=False,
            status_code=last_status,
            error=last_error or "Unknown HTTP failure",
            fetched_at=datetime.now(timezone.utc),
        )


class DepsDevClient(_BaseJsonClient):
    """Read-only client for the official deps.dev v3 API."""

    def __init__(self, *, base_url: str = DEPS_DEV_V3_BASE, **kwargs: Any) -> None:
        super().__init__(base_url=base_url, **kwargs)

    def get_package(self, name: str) -> FetchRecord:
        enc_name = urllib.parse.quote(name, safe="")
        return self.get_json(f"/systems/npm/packages/{enc_name}")

    def get_version(self, name: str, version: str) -> FetchRecord:
        enc_name = urllib.parse.quote(name, safe="")
        enc_ver = urllib.parse.quote(version, safe="")
        return self.get_json(f"/systems/npm/packages/{enc_name}/versions/{enc_ver}")

    def get_dependencies(self, name: str, version: str) -> FetchRecord:
        enc_name = urllib.parse.quote(name, safe="")
        enc_ver = urllib.parse.quote(version, safe="")
        return self.get_json(f"/systems/npm/packages/{enc_name}/versions/{enc_ver}:dependencies")


class NpmRegistryClient(_BaseJsonClient):
    """Read-only client for the npm registry metadata API."""

    def __init__(self, *, base_url: str = NPM_REGISTRY_BASE, **kwargs: Any) -> None:
        super().__init__(base_url=base_url, **kwargs)

    def get_package_version(self, name: str, version: str) -> FetchRecord:
        enc_name = urllib.parse.quote(name, safe="")
        enc_ver = urllib.parse.quote(version, safe="")
        return self.get_json(f"/{enc_name}/{enc_ver}")

    def get_package_latest(self, name: str) -> FetchRecord:
        enc_name = urllib.parse.quote(name, safe="")
        return self.get_json(f"/{enc_name}/latest")


class SnapshotBuilder:
    """Collects a bounded, reproducible `GraphSnapshot` from pinned npm seeds."""

    def __init__(
        self,
        *,
        deps_dev_client: DepsDevClient,
        npm_client: NpmRegistryClient,
        method_version: str = "risk-v1",
    ) -> None:
        self.deps_dev = deps_dev_client
        self.npm = npm_client
        self.method_version = method_version

    def _resolve_repo_link(
        self,
        *,
        pkg_node_id: str,
        deps_ver_rec: FetchRecord,
        npm_ver_rec: FetchRecord,
        seed_repo_id: Optional[str],
    ) -> Optional[RepoLink]:
        deps_slug: Optional[str] = None
        npm_slug: Optional[str] = None
        ev_refs: list[EvidenceRef] = []

        if deps_ver_rec.ok and isinstance(deps_ver_rec.payload, dict):
            ev_refs.append(
                EvidenceRef(
                    ref_id=f"depsdev:ver:{pkg_node_id}",
                    source_type=SourceType.DEPS_DEV,
                    source_url=deps_ver_rec.url,
                    fetched_at=deps_ver_rec.fetched_at,
                    response_hash=deps_ver_rec.response_hash,
                    evidence_label=ConfidenceLevel.DOCUMENTED,
                )
            )
            for link in deps_ver_rec.payload.get("links") or []:
                if isinstance(link, dict) and link.get("label") == "SOURCE_REPO":
                    deps_slug = extract_github_slug(link.get("url"))
                    if deps_slug:
                        break

        if npm_ver_rec.ok and isinstance(npm_ver_rec.payload, dict):
            ev_refs.append(
                EvidenceRef(
                    ref_id=f"npm:ver:{pkg_node_id}",
                    source_type=SourceType.NPM_REGISTRY,
                    source_url=npm_ver_rec.url,
                    fetched_at=npm_ver_rec.fetched_at,
                    response_hash=npm_ver_rec.response_hash,
                    evidence_label=ConfidenceLevel.DOCUMENTED,
                )
            )
            repo_field = npm_ver_rec.payload.get("repository")
            raw_repo_url = repo_field.get("url") if isinstance(repo_field, dict) else (
                repo_field if isinstance(repo_field, str) else None
            )
            npm_slug = extract_github_slug(raw_repo_url)

        limitations: list[str] = []
        conflict = False
        chosen_slug = deps_slug or npm_slug
        source = "deps.dev SOURCE_REPO" if deps_slug else ("npm repository.url" if npm_slug else "seed_override")

        if deps_slug and npm_slug and deps_slug != npm_slug:
            conflict = True
            limitations.append(
                f"Repository mismatch: deps.dev='{deps_slug}' vs npm='{npm_slug}'"
            )

        if seed_repo_id:
            seed_slug = seed_repo_id.replace("repository:github:", "").lower()
            if chosen_slug and chosen_slug != seed_slug:
                conflict = True
                limitations.append(
                    f"Repository mismatch against seed: seed='{seed_slug}' vs observed='{chosen_slug}'"
                )
            elif not chosen_slug:
                chosen_slug = seed_slug

        if not chosen_slug:
            return None

        return RepoLink.from_github_slug(
            chosen_slug,
            mapping_source=source,
            is_monorepo=False,
            conflict_flag=conflict,
            evidence_refs=ev_refs,
            limitations=limitations,
        )

    def build_snapshot(
        self,
        seed_packages: list[dict[str, Any]],
        *,
        snapshot_id: str,
        scope: str = "selected_npm_seed_graph",
        as_of: Optional[datetime] = None,
        include_npm_metadata: bool = True,
    ) -> GraphSnapshot:
        """Build a normalized `GraphSnapshot` preserving all resolution errors and partial states."""
        now = as_of or datetime.now(timezone.utc)
        nodes_by_id: dict[str, PackageVersionNode] = {}
        edges_by_triple: dict[tuple[str, str, DependencyScope], DependencyEdge] = {}
        errors: list[dict[str, Any]] = []
        seed_ids: list[str] = []
        repo_to_packages: dict[str, set[str]] = {}
        snapshot_limitations: list[str] = []

        for seed in seed_packages:
            name = (seed.get("name") or "").strip()
            version = (seed.get("version") or "").strip()
            eco = (seed.get("ecosystem") or "npm").strip().lower()
            seed_repo = seed.get("repository_id")

            if not name or not version or version in ("latest", "*") or " " in version:
                errors.append(
                    {"name": name, "version": version, "stage": "seed_validation", "error": "Unpinned version"}
                )
                continue

            vkey = PackageVersionKey(ecosystem=eco, name=name, version=version)
            seed_node_id = vkey.node_id
            if vkey.package_id not in seed_ids:
                seed_ids.append(vkey.package_id)

            deps_ver_rec = self.deps_dev.get_version(name, version)
            deps_graph_rec = self.deps_dev.get_dependencies(name, version)
            npm_ver_rec = (
                self.npm.get_package_version(name, version)
                if include_npm_metadata
                else FetchRecord(url="", ok=False, error="skipped", fetched_at=now)
            )

            repo_link = self._resolve_repo_link(
                pkg_node_id=seed_node_id,
                deps_ver_rec=deps_ver_rec,
                npm_ver_rec=npm_ver_rec,
                seed_repo_id=seed_repo,
            )
            if repo_link is not None:
                repo_to_packages.setdefault(repo_link.repo_id, set()).add(vkey.package_id)

            seed_ev_refs: list[EvidenceRef] = []
            seed_status = ResolutionStatus.RESOLVED
            seed_notes: list[str] = []

            if deps_ver_rec.ok:
                seed_ev_refs.append(
                    EvidenceRef(
                        ref_id=f"depsdev:ver:{seed_node_id}",
                        source_type=SourceType.DEPS_DEV,
                        source_url=deps_ver_rec.url,
                        fetched_at=deps_ver_rec.fetched_at,
                        response_hash=deps_ver_rec.response_hash,
                        evidence_label=ConfidenceLevel.DOCUMENTED,
                    )
                )
            else:
                seed_status = ResolutionStatus.PARTIAL
                errors.append(
                    {
                        "node_id": seed_node_id,
                        "stage": "deps_dev_version",
                        "url": deps_ver_rec.url,
                        "status_code": deps_ver_rec.status_code,
                        "error": deps_ver_rec.error,
                    }
                )

            if not deps_graph_rec.ok:
                seed_status = ResolutionStatus.UNRESOLVED if not deps_ver_rec.ok else ResolutionStatus.PARTIAL
                seed_notes.append(f"deps.dev dependencies failed: {deps_graph_rec.error}")
                errors.append(
                    {
                        "node_id": seed_node_id,
                        "stage": "deps_dev_dependencies",
                        "url": deps_graph_rec.url,
                        "status_code": deps_graph_rec.status_code,
                        "error": deps_graph_rec.error,
                    }
                )
            elif isinstance(deps_graph_rec.payload, dict):
                dep_ev = EvidenceRef(
                    ref_id=f"depsdev:deps:{seed_node_id}",
                    source_type=SourceType.DEPS_DEV,
                    source_url=deps_graph_rec.url,
                    fetched_at=deps_graph_rec.fetched_at,
                    response_hash=deps_graph_rec.response_hash,
                    evidence_label=ConfidenceLevel.DOCUMENTED,
                )
                seed_ev_refs.append(dep_ev)
                raw_nodes = deps_graph_rec.payload.get("nodes")
                raw_edges = deps_graph_rec.payload.get("edges")

                if not isinstance(raw_nodes, list) or not isinstance(raw_edges, list):
                    seed_status = ResolutionStatus.PARTIAL
                    errors.append(
                        {
                            "node_id": seed_node_id,
                            "stage": "deps_dev_schema",
                            "url": deps_graph_rec.url,
                            "error": "Missing or invalid 'nodes'/'edges' lists in deps.dev response",
                        }
                    )
                elif len(raw_nodes) == 0:
                    seed_status = ResolutionStatus.PARTIAL
                    seed_notes.append("deps.dev returned empty nodes[]; may reflect indexing lag, not zero deps")
                    errors.append(
                        {
                            "node_id": seed_node_id,
                            "stage": "deps_dev_empty_nodes",
                            "url": deps_graph_rec.url,
                            "error": "deps.dev returned empty nodes[]",
                        }
                    )
                else:
                    # Index nodes by position in deps.dev response
                    idx_to_node_id: dict[int, str] = {}
                    for idx, raw_node in enumerate(raw_nodes):
                        if not isinstance(raw_node, dict):
                            continue
                        vk = raw_node.get("versionKey") or {}
                        n_name = vk.get("name")
                        n_ver = vk.get("version")
                        if not n_name or not n_ver:
                            continue
                        n_eco = (vk.get("system") or eco).lower()
                        node_key = PackageVersionKey(ecosystem=n_eco, name=n_name, version=n_ver)
                        nid = node_key.node_id
                        idx_to_node_id[idx] = nid

                        if nid not in nodes_by_id:
                            node_errors = raw_node.get("errors") or []
                            n_res_status = (
                                ResolutionStatus.PARTIAL if node_errors else ResolutionStatus.RESOLVED
                            )
                            nodes_by_id[nid] = PackageVersionNode(
                                version_key=node_key,
                                is_seed=(nid == seed_node_id),
                                resolution_status=n_res_status,
                                evidence_refs=[dep_ev],
                                limitations=[str(e) for e in node_errors],
                            )

                    # Build directed consumer -> dependency edges from deps.dev edges[]
                    for raw_edge in raw_edges:
                        if not isinstance(raw_edge, dict):
                            continue
                        from_idx = raw_edge.get("fromNode")
                        to_idx = raw_edge.get("toNode")
                        if from_idx not in idx_to_node_id or to_idx not in idx_to_node_id:
                            continue
                        src_id = idx_to_node_id[from_idx]
                        tgt_id = idx_to_node_id[to_idx]
                        triple = (src_id, tgt_id, DependencyScope.RUNTIME)
                        if triple not in edges_by_triple:
                            edges_by_triple[triple] = DependencyEdge(
                                source_node_id=src_id,
                                target_node_id=tgt_id,
                                dependency_scope=DependencyScope.RUNTIME,
                                version_requirement=raw_edge.get("requirement") or None,
                                resolution_status=ResolutionStatus.RESOLVED,
                                source_confidence=ConfidenceLevel.DOCUMENTED,
                                evidence_refs=[dep_ev],
                            )

            existing = nodes_by_id.get(seed_node_id)
            if existing is None:
                nodes_by_id[seed_node_id] = PackageVersionNode(
                    version_key=vkey,
                    repo_link=repo_link,
                    is_seed=True,
                    resolution_status=seed_status,
                    evidence_refs=seed_ev_refs,
                    limitations=seed_notes,
                )
            else:
                merged_refs = {r.ref_id: r for r in existing.evidence_refs}
                for r in seed_ev_refs:
                    merged_refs[r.ref_id] = r
                nodes_by_id[seed_node_id] = existing.model_copy(
                    update={
                        "is_seed": True,
                        "repo_link": repo_link or existing.repo_link,
                        "resolution_status": seed_status,
                        "evidence_refs": list(merged_refs.values()),
                        "limitations": list(dict.fromkeys([*existing.limitations, *seed_notes])),
                    }
                )

        # Mark monorepos when multiple distinct package families share one repository
        shared_repos = {repo_id for repo_id, pkgs in repo_to_packages.items() if len(pkgs) > 1}
        if shared_repos:
            for nid, node in list(nodes_by_id.items()):
                if node.repo_link and node.repo_link.repo_id in shared_repos:
                    updated_link = node.repo_link.model_copy(
                        update={
                            "is_monorepo": True,
                            "limitations": list(
                                dict.fromkeys(
                                    [
                                        *node.repo_link.limitations,
                                        f"Monorepo shared by multiple packages: {sorted(repo_to_packages[node.repo_link.repo_id])}",
                                    ]
                                )
                            ),
                        }
                    )
                    nodes_by_id[nid] = node.model_copy(update={"repo_link": updated_link})

        if errors:
            snapshot_limitations.append(
                f"{len(errors)} resolution/fetch error(s) recorded; failed/empty items are not treated as zero-dependency packages."
            )

        sorted_nodes = [nodes_by_id[k] for k in sorted(nodes_by_id)]
        sorted_edges = [edges_by_triple[k] for k in sorted(edges_by_triple)]
        hash_payload = {
            "snapshot_id": snapshot_id,
            "nodes": [n.node_id for n in sorted_nodes],
            "edges": [e.edge_id for e in sorted_edges],
            "errors": errors,
        }
        snap_hash = hashlib.sha256(
            json.dumps(hash_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()

        return GraphSnapshot(
            metadata=SnapshotMetadata(
                snapshot_id=snapshot_id,
                scope=scope,
                as_of=now,
                fetched_at=now,
                snapshot_hash=snap_hash,
                method_version=self.method_version,
                seed_packages=sorted(seed_ids),
                is_synthetic=False,
                limitations=snapshot_limitations,
            ),
            nodes=sorted_nodes,
            edges=sorted_edges,
            resolution_errors=errors,
        )


def load_seed_packages_from_registry(registry_path: Path) -> list[dict[str, Any]]:
    """Load Member 1's pinned package list from `seed/registry.json`."""
    data = json.loads(registry_path.read_text(encoding="utf-8"))
    return list(data.get("packages", []))


def snapshot_from_member1_risk_inputs(risk_inputs_path: Path) -> GraphSnapshot:
    """Convert a Member 1 risk export into a snapshot-scoped dependency graph."""
    payload = json.loads(risk_inputs_path.read_text(encoding="utf-8"))
    snapshot_id = payload.get("snapshot_id", "demo-v1")
    as_of_dt = datetime.fromisoformat(f"{payload['as_of']}T00:00:00+00:00")
    is_synthetic = payload.get("dataset_status") == "SYNTHETIC"

    obs_by_pkg_id: dict[str, PackageObservation] = {}
    for raw_obs in payload.get("package_observations", []):
        obs = PackageObservation.model_validate(raw_obs)
        obs_by_pkg_id[obs.package_id] = obs

    repo_to_packages: dict[str, set[str]] = {}
    for obs in obs_by_pkg_id.values():
        if obs.repository_id:
            eco, name, _ = parse_package_identifier(obs.package_id)
            repo_to_packages.setdefault(obs.repository_id, set()).add(f"package:{eco}:{name}")

    nodes_by_id: dict[str, PackageVersionNode] = {}
    for raw_ent in payload.get("entities", []):
        if raw_ent.get("type") != "package":
            continue
        pid = raw_ent["id"]
        eco, name, version = parse_package_identifier(pid)
        if not version:
            continue
        vkey = PackageVersionKey(ecosystem=eco, name=name, version=version)
        obs = obs_by_pkg_id.get(pid)
        repo_link: Optional[RepoLink] = None
        if obs and obs.repository_id:
            shared = len(repo_to_packages.get(obs.repository_id, set())) > 1
            repo_link = RepoLink(
                repo_id=obs.repository_id,
                url=f"https://github.com/{obs.repository_id.split('repository:github:', 1)[-1]}",
                mapping_source="member1_package_observation",
                is_monorepo=shared,
                conflict_flag=False,
                limitations=[
                    f"Monorepo shared by packages: {sorted(repo_to_packages[obs.repository_id])}"
                ]
                if shared
                else [],
            )
        ev_refs = [
            EvidenceRef(
                ref_id=eid,
                source_type=SourceType.SYNTHETIC_FIXTURE if is_synthetic else SourceType.DEPS_DEV,
                evidence_label=ConfidenceLevel.DOCUMENTED,
            )
            for eid in raw_ent.get("evidence_ids", [])
        ]
        nodes_by_id[vkey.node_id] = PackageVersionNode(
            version_key=vkey,
            repo_link=repo_link,
            is_seed=(pid in obs_by_pkg_id),
            resolution_status=(
                ResolutionStatus.PARTIAL
                if obs and obs.data_completeness.value == "PARTIAL"
                else ResolutionStatus.RESOLVED
            ),
            external_dependent_count=obs.dependent_count if obs else None,
            evidence_refs=ev_refs,
            limitations=list(obs.notes) if obs else [],
        )

    edges_by_triple: dict[tuple[str, str, DependencyScope], DependencyEdge] = {}
    for raw_edge in payload.get("edges", []):
        if raw_edge.get("relation") != "depends_on":
            continue
        src = raw_edge["source_id"]
        tgt = raw_edge["target_id"]
        if src not in nodes_by_id or tgt not in nodes_by_id:
            continue
        triple = (src, tgt, DependencyScope.RUNTIME)
        if triple not in edges_by_triple:
            ev_refs = [
                EvidenceRef(
                    ref_id=eid,
                    source_type=SourceType.SYNTHETIC_FIXTURE if is_synthetic else SourceType.DEPS_DEV,
                    source_url=raw_edge.get("evidence_url"),
                    evidence_label=ConfidenceLevel(raw_edge.get("overall_label", "DOCUMENTED")),
                )
                for eid in raw_edge.get("evidence_ids", [])
            ]
            edges_by_triple[triple] = DependencyEdge(
                source_node_id=src,
                target_node_id=tgt,
                dependency_scope=DependencyScope.RUNTIME,
                resolution_status=ResolutionStatus.RESOLVED,
                source_confidence=ConfidenceLevel(raw_edge.get("source_confidence", "DOCUMENTED")),
                evidence_refs=ev_refs,
            )

    sorted_nodes = [nodes_by_id[k] for k in sorted(nodes_by_id)]
    sorted_edges = [edges_by_triple[k] for k in sorted(edges_by_triple)]
    seed_pkg_families = sorted({n.package_id for n in sorted_nodes if n.is_seed and n.package_id})
    snap_hash = payload.get("reproducibility_sha256") or hashlib.sha256(
        json.dumps([n.node_id for n in sorted_nodes]).encode("utf-8")
    ).hexdigest()

    return GraphSnapshot(
        metadata=SnapshotMetadata(
            snapshot_id=snapshot_id,
            scope=f"member1_{snapshot_id}_npm_seed_graph",
            as_of=as_of_dt,
            fetched_at=as_of_dt,
            snapshot_hash=snap_hash,
            method_version="risk-v1",
            seed_packages=seed_pkg_families,
            is_synthetic=is_synthetic,
            limitations=[
                f"Snapshot derived from Member 1 {snapshot_id} package observations and depends_on edges (bounded to {len(seed_pkg_families)} pinned seed packages and observed dependencies)."
            ],
        ),
        nodes=sorted_nodes,
        edges=sorted_edges,
        resolution_errors=[],
    )
