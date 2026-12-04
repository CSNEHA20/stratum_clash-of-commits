"""Module 5 tests: scoped npm packages, repo renames, version ambiguity, pagination, and missing metadata."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import httpx

from evidence.connectors.deps_dev import ingest_deps_dev_packages
from evidence.connectors.github_data import ingest_github_repositories
from evidence.models import DataCompleteness, DatasetStatus, EdgeRelation
from evidence.snapshots import SnapshotHttpClient, SnapshotStore


def test_scoped_packages_version_ambiguity_repo_rename_and_pagination(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.raw_path.decode("utf-8")
        # 1. Scoped npm package @noble/curves@2.4.0 with renamed GitHub repo old-paul/noble-curves -> paulmillr/noble-curves
        if "%40noble%2Fcurves/versions/2.4.0:dependencies" in path:
            return httpx.Response(
                200,
                json={
                    "nodes": [
                        {
                            "versionKey": {
                                "system": "NPM",
                                "name": "@noble/curves",
                                "version": "2.4.0",
                            },
                            "relation": "SELF",
                        },
                        {
                            "versionKey": {
                                "system": "NPM",
                                "name": "@noble/hashes",
                                "version": "2.4.0",
                            },
                            "relation": "DIRECT",
                        },
                    ],
                    "edges": [{"fromNode": 0, "toNode": 1, "requirement": "^2.4.0"}],
                },
            )
        if "%40noble%2Fcurves/versions/2.4.0" in path:
            return httpx.Response(
                200,
                json={
                    "versionKey": {"system": "NPM", "name": "@noble/curves", "version": "2.4.0"},
                    "links": [
                        {
                            "label": "SOURCE_REPO",
                            "url": "git+https://github.com/old-paul/noble-curves.git",
                        }
                    ],
                },
            )
        # 2. Package with missing SOURCE_REPO and empty dependency nodes
        if "orphan-pkg/versions/1.0.0:dependencies" in path:
            return httpx.Response(200, json={"nodes": [], "edges": []})
        if "orphan-pkg/versions/1.0.0" in path:
            return httpx.Response(
                200,
                json={
                    "versionKey": {"system": "NPM", "name": "orphan-pkg", "version": "1.0.0"},
                    "links": [],
                },
            )
        # 3. GitHub repo rename: old-paul/noble-curves -> canonical paulmillr/noble-curves
        if path == "/repos/old-paul/noble-curves":
            return httpx.Response(
                200,
                json={
                    "full_name": "paulmillr/noble-curves",
                    "html_url": "https://github.com/paulmillr/noble-curves",
                },
            )
        if path.startswith("/repos/paulmillr/noble-curves/releases"):
            return httpx.Response(
                200,
                json=[
                    {"tag_name": "2.4.0", "published_at": "2026-05-10T00:00:00Z"},
                    {"tag_name": "1.0.0", "published_at": "2023-01-01T00:00:00Z"},
                ],
            )
        if path.startswith("/repos/paulmillr/noble-curves/contributors"):
            # Return 100 items on page 1 so max_contributor_pages=1 triggers truncation
            items = [{"login": f"dev-{i}", "contributions": 2} for i in range(100)]
            return httpx.Response(200, json=items)

        return httpx.Response(404, json={"error": "not found"})

    store = SnapshotStore(tmp_path, "syn-soft-m5", dataset_status=DatasetStatus.SYNTHETIC)
    client = SnapshotHttpClient(store, transport=httpx.MockTransport(handler))

    seed_pkgs = [
        {"name": "@noble/curves", "version": "2.4.0"},
        {"name": "@noble/curves", "version": "2.4.0"},  # duplicate observation deduplicated
        {"name": "orphan-pkg", "version": "1.0.0"},
        {"name": "ambiguous-pkg", "version": "latest"},  # version ambiguity rejected
    ]

    deps_res = ingest_deps_dev_packages(
        http_client=client,
        store=store,
        seed_packages=seed_pkgs,
        period_start=date(2025, 12, 1),
        period_end=date(2026, 12, 1),
        base_url="https://synthetic.example/depsdev",
    )

    # Ambiguous version + missing SOURCE_REPO on orphan-pkg both flagged in unresolved_mappings
    reasons = [m["reason"] for m in deps_res.unresolved_mappings]
    assert any("Ambiguous" in r for r in reasons)
    assert any("Missing credible GitHub SOURCE_REPO" in r for r in reasons)

    # Consumer DEPENDS_ON library direction check: @noble/curves@2.4.0 -> @noble/hashes@2.4.0
    assert len(deps_res.dependency_edges) == 1
    dep_edge = deps_res.dependency_edges[0]
    assert dep_edge.relation == EdgeRelation.DEPENDS_ON
    assert dep_edge.source_id == "package:npm:@noble/curves@2.4.0"
    assert dep_edge.target_id == "package:npm:@noble/hashes@2.4.0"

    gh_res = ingest_github_repositories(
        http_client=client,
        store=store,
        package_observations=deps_res.observations,
        period_start=date(2025, 12, 1),
        period_end=date(2026, 12, 1),
        base_url="https://synthetic.example",
        max_contributor_pages=1,
    )

    assert len(gh_res.repository_entities) == 1
    repo_ent = gh_res.repository_entities[0]
    assert repo_ent.id == "repository:github:paulmillr/noble-curves"
    assert "repository:github:old-paul/noble-curves" in repo_ent.aliases

    obs_by_id = {o.package_id: o for o in gh_res.updated_observations}
    curves_obs = obs_by_id["package:npm:@noble/curves@2.4.0"]
    assert curves_obs.repository_id == "repository:github:paulmillr/noble-curves"
    assert curves_obs.release_count == 1  # Only 2026-05-10 falls inside window
    assert curves_obs.contributor_count == 100
    assert curves_obs.release_capable_maintainers is None  # Explicitly unknown!
    assert curves_obs.data_completeness == DataCompleteness.SAMPLED  # Pagination truncated!

    orphan_obs = obs_by_id["package:npm:orphan-pkg@1.0.0"]
    assert orphan_obs.data_completeness == DataCompleteness.UNKNOWN
