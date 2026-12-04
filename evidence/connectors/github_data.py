"""Module 5b: GitHub REST v3 connector for repository, contributor, and release facts.

Responsibilities:
- Snapshot repository metadata, releases, and contributor lists via Module 2.
- Handle repository renames cleanly using GitHub's canonical `full_name` while recording aliases.
- Respect bounded pagination and record truncation explicitly (`DataCompleteness.SAMPLED`).
- Never promote contributors to release-capable maintainers (`release_capable_maintainers = None`
  unless public permission proof exists).
"""

from __future__ import annotations

from datetime import date
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from evidence.ids import make_repository_id
from evidence.models import (
    ConfidenceLevel,
    DataCompleteness,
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
from evidence.normalize import parse_optional_utc_datetime, slugify
from evidence.snapshots import FetchStatus, SnapshotHttpClient, SnapshotStore

GITHUB_API_BASE_URL = "https://api.github.com"


class GitHubIngestionResult(BaseModel):
    """Output of GitHub repository metadata ingestion."""

    model_config = ConfigDict(extra="forbid")

    repository_entities: list[Entity] = Field(default_factory=list)
    develops_edges: list[Edge] = Field(default_factory=list)
    updated_observations: list[PackageObservation] = Field(default_factory=list)
    evidence_records: list[Evidence] = Field(default_factory=list)
    unresolved_repos: list[dict[str, Any]] = Field(default_factory=list)


def ingest_github_repositories(
    *,
    http_client: SnapshotHttpClient,
    store: SnapshotStore,
    package_observations: dict[str, PackageObservation],
    period_start: date,
    period_end: date,
    github_token: str | None = None,
    base_url: str = GITHUB_API_BASE_URL,
    max_contributor_pages: int = 2,
    method_version: str = "evidence-v1.0.0",
) -> GitHubIngestionResult:
    """Enrich `PackageObservation` records with GitHub repository, release, and contributor facts."""
    res = GitHubIngestionResult()
    headers: dict[str, str] = {"Accept": "application/vnd.github+json"}
    if github_token:
        headers["Authorization"] = f"Bearer {github_token}"

    evidence_by_id: dict[str, Evidence] = {}
    repo_entities_by_id: dict[str, Entity] = {}
    develops_edges_by_id: dict[str, Edge] = {}

    # Group packages by requested repository_id so shared monorepos are fetched once
    pkgs_by_repo: dict[str, list[str]] = {}
    for pkg_id, obs in sorted(package_observations.items()):
        if obs.repository_id and obs.repository_id.startswith("repository:github:"):
            owner_repo = obs.repository_id.split("repository:github:", 1)[1]
            pkgs_by_repo.setdefault(owner_repo, []).append(pkg_id)

    repo_metrics_cache: dict[str, dict[str, Any]] = {}

    for requested_slug, pkg_ids in sorted(pkgs_by_repo.items()):
        slug_safe = slugify(requested_slug)
        repo_url = f"{base_url.rstrip('/')}/repos/{requested_slug}"
        repo_entry = http_client.fetch(
            repo_url,
            source_type=SourceType.GITHUB_API,
            headers=headers,
            capture_key=f"github_repo_{slug_safe}",
            file_ext=".json",
        )
        if repo_entry.fetch_status != FetchStatus.SUCCESS:
            res.unresolved_repos.append(
                {
                    "requested_repository": requested_slug,
                    "status_code": repo_entry.status_code,
                    "reason": f"GitHub repo fetch failed ({repo_entry.fetch_status.value})",
                }
            )
            continue

        repo_json = store.read_json(repo_entry.capture_key)
        canonical_full_name = (repo_json.get("full_name") or requested_slug).lower()
        canonical_repo_id = make_repository_id(canonical_full_name)
        aliases: list[str] = []
        if canonical_full_name != requested_slug.lower():
            aliases.append(f"repository:github:{requested_slug.lower()}")

        repo_ev = store.make_evidence(
            repo_entry.capture_key,
            "$",
            observed_at=repo_entry.fetched_at,
            evidence_slug="github-repo",
        )
        evidence_by_id[repo_ev.evidence_id] = repo_ev
        repo_eids = [repo_ev.evidence_id]

        # Fetch releases (page 1 up to 100 items) and count releases inside [period_start, period_end]
        rel_url = f"{base_url.rstrip('/')}/repos/{canonical_full_name}/releases?per_page=100"
        rel_entry = http_client.fetch(
            rel_url,
            source_type=SourceType.GITHUB_API,
            headers=headers,
            capture_key=f"github_releases_{slugify(canonical_full_name)}",
            file_ext=".json",
        )
        release_count: int | None = None
        rel_truncated = False
        if rel_entry.fetch_status == FetchStatus.SUCCESS:
            rel_list = store.read_json(rel_entry.capture_key)
            if isinstance(rel_list, list):
                rel_ev = store.make_evidence(
                    rel_entry.capture_key,
                    "$",
                    observed_at=rel_entry.fetched_at,
                    evidence_slug="github-releases",
                )
                evidence_by_id[rel_ev.evidence_id] = rel_ev
                repo_eids.append(rel_ev.evidence_id)
                in_window = 0
                for r_item in rel_list:
                    pub_dt = parse_optional_utc_datetime(
                        r_item.get("published_at") or r_item.get("created_at")
                    )
                    if pub_dt and period_start <= pub_dt.date() <= period_end:
                        in_window += 1
                release_count = in_window
                if len(rel_list) == 100:
                    rel_truncated = True

        # Fetch contributors with bounded pagination
        contrib_base = f"{base_url.rstrip('/')}/repos/{canonical_full_name}/contributors?per_page=100"
        page_num = 1

        def _next_contrib_url(body: Any, _hdrs: Any) -> str | None:
            nonlocal page_num
            if isinstance(body, list) and len(body) == 100:
                page_num += 1
                return f"{contrib_base}&page={page_num}"
            return None

        contrib_entries, contrib_truncated = http_client.fetch_paginated(
            f"{contrib_base}&page=1",
            source_type=SourceType.GITHUB_API,
            next_url_fn=_next_contrib_url,
            headers=headers,
            max_pages=max_contributor_pages,
        )
        seen_logins: set[str] = set()
        total_contributions = 0
        contrib_ok = False
        for c_entry in contrib_entries:
            if c_entry.fetch_status != FetchStatus.SUCCESS:
                break
            c_list = store.read_json(c_entry.capture_key)
            if not isinstance(c_list, list):
                break
            contrib_ok = True
            c_ev = store.make_evidence(
                c_entry.capture_key,
                "$",
                observed_at=c_entry.fetched_at,
                evidence_slug="github-contributors",
            )
            evidence_by_id[c_ev.evidence_id] = c_ev
            if c_ev.evidence_id not in repo_eids:
                repo_eids.append(c_ev.evidence_id)
            for c_row in c_list:
                login = (c_row.get("login") or "").lower()
                if login and login not in seen_logins:
                    seen_logins.add(login)
                    total_contributions += int(c_row.get("contributions") or 0)

        repo_entities_by_id[canonical_repo_id] = Entity(
            id=canonical_repo_id,
            type=EntityType.REPOSITORY,
            canonical_name=canonical_full_name,
            ecosystem="npm",
            aliases=aliases,
            repo_url=repo_json.get("html_url") or f"https://github.com/{canonical_full_name}",
            evidence_ids=repo_eids,
            dataset_status=store.manifest.dataset_status,
        )

        repo_metrics_cache[requested_slug] = {
            "canonical_repo_id": canonical_repo_id,
            "repo_ev": repo_ev,
            "repo_eids": repo_eids,
            "contributor_count": len(seen_logins) if contrib_ok else None,
            "commit_count": total_contributions if contrib_ok else None,
            "release_count": release_count,
            "truncated": contrib_truncated or rel_truncated,
            "renamed_from": requested_slug if aliases else None,
        }

    # Merge repository observations back into PackageObservation records
    for pkg_id, obs in sorted(package_observations.items()):
        if not obs.repository_id or not obs.repository_id.startswith("repository:github:"):
            res.updated_observations.append(obs)
            continue
        req_slug = obs.repository_id.split("repository:github:", 1)[1]
        metrics = repo_metrics_cache.get(req_slug)
        if not metrics:
            res.updated_observations.append(obs)
            continue

        canonical_repo_id = metrics["canonical_repo_id"]
        merged_eids = list(obs.evidence_ids)
        for eid in metrics["repo_eids"]:
            if eid not in merged_eids:
                merged_eids.append(eid)

        merged_notes = list(obs.notes)
        merged_notes.append(
            "GitHub contributors represent all-time public commit authors, not necessarily release-capable maintainers (release_capable_maintainers=null)."
        )
        if metrics["renamed_from"]:
            merged_notes.append(
                f"Repository renamed on GitHub from {metrics['renamed_from']} to {canonical_repo_id}."
            )
        completeness = obs.data_completeness
        if metrics["truncated"]:
            completeness = DataCompleteness.SAMPLED
            merged_notes.append("GitHub contributor/release pagination truncated at configured page limit.")

        updated_obs = obs.model_copy(
            update={
                "repository_id": canonical_repo_id,
                "contributor_count": metrics["contributor_count"],
                "commit_count": metrics["commit_count"],
                "release_count": metrics["release_count"],
                "release_capable_maintainers": None,
                "evidence_ids": merged_eids,
                "data_completeness": completeness,
                "notes": merged_notes,
            }
        )
        res.updated_observations.append(updated_obs)

        dev_edge_id = f"edge:develops:{slugify(canonical_repo_id)}-to-{slugify(pkg_id)}"
        repo_ev = metrics["repo_ev"]
        develops_edges_by_id[dev_edge_id] = Edge(
            edge_id=dev_edge_id,
            source_id=canonical_repo_id,
            target_id=pkg_id,
            relation=EdgeRelation.DEVELOPS,
            transaction_label=TransactionLabel.NOT_APPLICABLE,
            ownership_label=OwnershipLabel.NOT_APPLICABLE,
            funding_label=FundingLabel.NOT_APPLICABLE,
            source_confidence=ConfidenceLevel.DOCUMENTED,
            overall_label=ConfidenceLevel.DOCUMENTED,
            evidence_url=repo_ev.source_url,
            evidence_ids=[repo_ev.evidence_id],
            observed_at=repo_ev.fetched_at,
            flags=["MONOREPO_SHARED_PACKAGE_CHECK"],
            label_explanations={
                "source_confidence": "Package-to-repository link verified against GitHub metadata."
            },
            method_version=method_version,
            dataset_status=store.manifest.dataset_status,
        )

    res.repository_entities = [repo_entities_by_id[k] for k in sorted(repo_entities_by_id.keys())]
    res.develops_edges = [develops_edges_by_id[k] for k in sorted(develops_edges_by_id.keys())]
    res.evidence_records = list(evidence_by_id.values())
    return res
