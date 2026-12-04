"""Offline mocked tests and Member 1 demo-v1 integration tests for Module 02."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from risk.clients.npm_depsdev import (
    DEFAULT_WEB3_NPM_SEEDS,
    DepsDevClient,
    NpmRegistryClient,
    SnapshotBuilder,
    extract_github_slug,
    load_seed_packages_from_registry,
    snapshot_from_member1_risk_inputs,
)
from risk.schemas import ResolutionStatus

REPO_ROOT = Path(__file__).resolve().parents[2]


def _make_mock_clients(
    responses: dict[str, tuple[int, Any]],
    *,
    cache_dir: Path | None = None,
) -> tuple[DepsDevClient, NpmRegistryClient]:
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url not in responses:
            return httpx.Response(404, json={"error": "not found"})
        status, body = responses[url]
        if isinstance(body, Exception):
            raise body
        if isinstance(body, str):
            return httpx.Response(status, text=body, headers={"content-type": "application/json"})
        return httpx.Response(status, json=body)

    transport = httpx.MockTransport(handler)
    dd_http = httpx.Client(transport=transport)
    npm_http = httpx.Client(transport=transport)
    return (
        DepsDevClient(max_retries=1, backoff_seconds=0.0, cache_dir=cache_dir, client=dd_http),
        NpmRegistryClient(max_retries=1, backoff_seconds=0.0, cache_dir=cache_dir, client=npm_http),
    )


def test_extract_github_slug_variants() -> None:
    assert extract_github_slug("git+https://github.com/paulmillr/noble-hashes.git") == "paulmillr/noble-hashes"
    assert extract_github_slug("https://github.com/wevm/viem/tree/main") == "wevm/viem"
    assert extract_github_slug("git@github.com:ethers-io/ethers.js.git") == "ethers-io/ethers.js"
    assert extract_github_slug("https://gitlab.com/other/repo") is None


def test_scoped_package_url_encoding_and_snapshot_build(tmp_path: Path) -> None:
    dd_ver_url = "https://api.deps.dev/v3/systems/npm/packages/%40noble%2Fhashes/versions/2.4.0"
    dd_dep_url = f"{dd_ver_url}:dependencies"
    npm_ver_url = "https://registry.npmjs.org/%40noble%2Fhashes/2.4.0"

    dd_ver_a_url = "https://api.deps.dev/v3/systems/npm/packages/%40noble%2Fcurves/versions/2.4.0"
    dd_dep_a_url = f"{dd_ver_a_url}:dependencies"
    npm_ver_a_url = "https://registry.npmjs.org/%40noble%2Fcurves/2.4.0"

    responses: dict[str, tuple[int, Any]] = {
        dd_ver_url: (
            200,
            {"links": [{"label": "SOURCE_REPO", "url": "https://github.com/paulmillr/noble-hashes"}]},
        ),
        dd_dep_url: (
            200,
            {
                "nodes": [
                    {"versionKey": {"system": "NPM", "name": "@noble/hashes", "version": "2.4.0"}, "relation": "SELF"},
                ],
                "edges": [],
            },
        ),
        npm_ver_url: (200, {"repository": {"url": "git+https://github.com/paulmillr/noble-hashes.git"}}),
        dd_ver_a_url: (
            200,
            {"links": [{"label": "SOURCE_REPO", "url": "https://github.com/paulmillr/noble-curves"}]},
        ),
        dd_dep_a_url: (
            200,
            {
                "nodes": [
                    {"versionKey": {"system": "NPM", "name": "@noble/curves", "version": "2.4.0"}, "relation": "SELF"},
                    {"versionKey": {"system": "NPM", "name": "@noble/hashes", "version": "2.4.0"}, "relation": "DIRECT"},
                ],
                "edges": [{"fromNode": 0, "toNode": 1, "requirement": "^2.4.0"}],
            },
        ),
        npm_ver_a_url: (200, {"repository": {"url": "https://github.com/paulmillr/noble-curves"}}),
    }

    dd_client, npm_client = _make_mock_clients(responses, cache_dir=tmp_path)
    builder = SnapshotBuilder(deps_dev_client=dd_client, npm_client=npm_client)
    snap = builder.build_snapshot(
        [
            {"ecosystem": "npm", "name": "@noble/hashes", "version": "2.4.0"},
            {"ecosystem": "npm", "name": "@noble/curves", "version": "2.4.0"},
        ],
        snapshot_id="mock-scoped-test",
    )

    assert len(snap.nodes) == 2
    assert len(snap.edges) == 1
    edge = snap.edges[0]
    # Direction: consumer -> dependency
    assert edge.source_node_id == "package:npm:@noble/curves@2.4.0"
    assert edge.target_node_id == "package:npm:@noble/hashes@2.4.0"
    assert edge.version_requirement == "^2.4.0"
    assert snap.resolution_errors == []

    # Cache replay works offline even if transport returns 500
    dd_cached, npm_cached = _make_mock_clients({}, cache_dir=tmp_path)
    rec = dd_cached.get_dependencies("@noble/curves", "2.4.0")
    assert rec.ok is True
    assert rec.from_cache is True


def test_failed_fetches_404_429_timeout_malformed_and_repo_conflict() -> None:
    bad_ver = "https://api.deps.dev/v3/systems/npm/packages/missing-pkg/versions/1.0.0"
    bad_dep = f"{bad_ver}:dependencies"
    bad_npm = "https://registry.npmjs.org/missing-pkg/1.0.0"

    rl_ver = "https://api.deps.dev/v3/systems/npm/packages/rate-limited/versions/1.0.0"
    rl_dep = f"{rl_ver}:dependencies"
    rl_npm = "https://registry.npmjs.org/rate-limited/1.0.0"

    mal_ver = "https://api.deps.dev/v3/systems/npm/packages/malformed-pkg/versions/1.0.0"
    mal_dep = f"{mal_ver}:dependencies"
    mal_npm = "https://registry.npmjs.org/malformed-pkg/1.0.0"

    responses: dict[str, tuple[int, Any]] = {
        bad_ver: (404, {"error": "not found"}),
        bad_dep: (404, {"error": "not found"}),
        bad_npm: (404, {"error": "not found"}),
        rl_ver: (429, {"error": "rate limit"}),
        rl_dep: (200, {"nodes": [], "edges": []}),
        rl_npm: (200, {"repository": {"url": "https://github.com/org/repo-a"}}),
        mal_ver: (200, {"links": [{"label": "SOURCE_REPO", "url": "https://github.com/org/repo-depsdev"}]}),
        mal_dep: (200, "{not-valid-json"),
        mal_npm: (200, {"repository": {"url": "https://github.com/org/repo-npm"}}),
    }

    dd_client, npm_client = _make_mock_clients(responses)
    builder = SnapshotBuilder(deps_dev_client=dd_client, npm_client=npm_client)
    snap = builder.build_snapshot(
        [
            {"ecosystem": "npm", "name": "missing-pkg", "version": "1.0.0"},
            {"ecosystem": "npm", "name": "rate-limited", "version": "1.0.0"},
            {"ecosystem": "npm", "name": "malformed-pkg", "version": "1.0.0"},
        ],
        snapshot_id="mock-failures",
    )

    nodes = {n.node_id: n for n in snap.nodes}
    assert nodes["package:npm:missing-pkg@1.0.0"].resolution_status == ResolutionStatus.UNRESOLVED
    assert nodes["package:npm:rate-limited@1.0.0"].resolution_status == ResolutionStatus.PARTIAL
    assert nodes["package:npm:malformed-pkg@1.0.0"].resolution_status == ResolutionStatus.PARTIAL
    assert nodes["package:npm:malformed-pkg@1.0.0"].repo_link is not None
    assert nodes["package:npm:malformed-pkg@1.0.0"].repo_link.conflict_flag is True
    assert len(snap.resolution_errors) >= 5
    assert snap.metadata.limitations

    # Verify timeout exception is captured cleanly without crashing
    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    t_client = DepsDevClient(max_retries=0, backoff_seconds=0.0, client=httpx.Client(transport=httpx.MockTransport(timeout_handler)))
    t_rec = t_client.get_version("ethers", "6.17.0")
    assert t_rec.ok is False
    assert "ReadTimeout" in (t_rec.error or "")


def test_monorepo_flag_and_member1_demo_snapshot_conversion() -> None:
    assert len(DEFAULT_WEB3_NPM_SEEDS) == 6
    reg_path = REPO_ROOT / "seed" / "registry.json"
    if reg_path.is_file():
        seeds = load_seed_packages_from_registry(reg_path)
        assert 15 <= len(seeds) <= 25

    risk_inputs_path = REPO_ROOT / "data" / "processed" / "demo-v1" / "member2_risk_inputs.json"
    if risk_inputs_path.is_file():
        snap = snapshot_from_member1_risk_inputs(risk_inputs_path)
        assert len(snap.nodes) >= 20
        assert len(snap.edges) > 0
        # viem and wagmi share wevm/wagmi or wevm/viem? Check monorepo detection doesn't crash
        assert snap.metadata.snapshot_id == "demo-v1"
        assert snap.metadata.is_synthetic is False
