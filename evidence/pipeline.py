"""End-to-end Member 1 orchestration pipeline (live `fetch` and offline `build`/`export`)."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

from evidence.attribution import AttributionResult, build_attribution_ledger_and_inputs
from evidence.config import EvidenceConfig
from evidence.connectors.blockchain import fetch_and_verify_tx_transfers
from evidence.connectors.deps_dev import ingest_deps_dev_packages
from evidence.connectors.github_data import ingest_github_repositories
from evidence.connectors.grants import ingest_retro_funding_devtooling_json
from evidence.entities import resolve_entities_and_ownership
from evidence.export import export_consumer_artifacts, sort_and_canonicalize_bundle
from evidence.funding_verification import verify_funding_links_and_build_edges
from evidence.models import DatasetStatus, Edge, Evidence, EvidenceBundle
from evidence.snapshots import SnapshotHttpClient, SnapshotStore
from evidence.trace import EvidenceLookupIndex, get_grant_trace
from evidence.wallet_verification import ingest_seed_wallet_ownership

# Real S8 DevTooling `op_atlas_id` -> canonical `project:<slug>` mapping from `seed/registry.json`
SEED_ATLAS_TO_PROJECT: dict[str, str] = {
    "0x939241afa4c4b9e1dda6b8250baa8f04fa8b0debce738cfd324c0b18f9926d25": "project:openzeppelin-contracts",
    "0xa3d07f453f70d844196d89d79848aa2e70a0bd8b38bf0f493cba1547bb3bca5e": "project:ethers-js",
    "0x670a2982f6d7786b58a8399bcabc23246365b21e533a97945e055791fc235e64": "project:hardhat",
    "0x6bd057da522918a4675396313ae33a2f2788a1ceeb3bd7ae228015e3eb317a7d": "project:wevm",
    "0xc0615947773148cbc340b175fb9afc98dbb4e0acd31d018b1ee41a5538785abf": "project:wevm",
    "0x9151666888d0ca532a529be98a50d2eb992988117e202163f865fa9a27eb7149": "project:solady",
    "0x2bb095e1f297c71da8bd4ee15097abad3b99e299fe14cd6aa704df3f36d0ae22": "project:solidity-coverage",
    "0xfa7d950cfda2c634b052b6c07e75daaa95dd22ac1f220b6862cfd24221d4cabc": "project:solhint",
    "0xc6cac7cd3793888032cc8a9e5aef92550beeec2598f86f1ec6972ffd5b82a990": "project:prettier-solidity",
}

# Additional real transaction hashes for upstream funding, downstream treasury hops, and uncertain wallet cases
EXTRA_SEED_TX_HASHES: list[str] = [
    # Upstream 3.65M OP from Optimism Foundation Safe to S8 Delivery Safe 0x3f750de6...
    "0xb11f02c82a1aa10ea3d84f76f87f75a34a30ec8a77a406b4e8d7a497dd1b9a52",
    # Downstream onward transfer from OpenZeppelin Safe (demonstrates flow conservation & missing contributor hop)
    "0x5a756c5f9195e569737febff2563c75b68458c9c28b10a48060397c982f01a2f",
    # Real uncertain/mismatched payout wallet case: 8,471.83 OPx matching Solhint S8/M11 award
    "0xdeeb84a4b15e1211ca1567072ef845b2dedda0c4644723a6608fcca7b6ab693d",
]

DEFAULT_LIMITATIONS: list[str] = [
    "Dependency criticality inputs reflect published deps.dev metadata; newest unindexed npm versions exhibit indexing lag.",
    "GitHub contributor counts reflect public commit authors, not release-capable maintainers (release_capable_maintainers is null).",
    "Funding attribution covers documented Optimism Retro Funding S8 DevTooling records only; undisclosed external grants or private sponsorships remain UNKNOWN (null), never zero.",
    "Wallet ownership is DOCUMENTED via public OSS Directory / repository manifests (not EIP-191 signed attestations); Safe signer lists alone are never promoted to entity ownership.",
    "Multi-package monorepo recipients (e.g. wevm/viem and wevm/wagmi) retain project-level attribution and mark per-package coverage INSUFFICIENT_DATA unless explicit split shares exist.",
    "reproducibility_sha256 proves bundle byte integrity since export; it does NOT prove factual accuracy.",
]


def _collect_seed_tx_hashes(seed_registry: dict[str, Any]) -> list[str]:
    hashes: list[str] = []
    for tr in seed_registry.get("candidate_traces", []):
        for ptx in tr.get("payout_transactions", []):
            h = ptx.get("tx_hash")
            if h and h.lower() not in hashes:
                hashes.append(h.lower())
    for extra in EXTRA_SEED_TX_HASHES:
        if extra.lower() not in hashes:
            hashes.append(extra.lower())
    return hashes


def _collect_grant_endpoints(source_manifest: dict[str, Any]) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for src in source_manifest.get("sources", []):
        if src.get("source_id") == "src:optimism-retro-funding-repo":
            for ep in src.get("raw_endpoints", []):
                if ep.endswith("devtooling__results.json") and "/S8/" in ep:
                    parts = ep.split("/S8/", 1)[1].split("/", 1)
                    period = parts[0].lower()  # m7..m11
                    out.append((period, ep))
    return out


def run_pipeline(
    *,
    registry_path: Path,
    manifest_path: Path,
    snapshot_id: str,
    config: EvidenceConfig,
    offline: bool,
    freeze_after_fetch: bool = False,
) -> tuple[EvidenceBundle, AttributionResult]:
    """Execute full Member 1 ingestion/verification/attribution pipeline (live or offline)."""
    seed_registry = json.loads(registry_path.read_text(encoding="utf-8"))
    source_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    as_of = date.fromisoformat(seed_registry.get("as_of_date", config.as_of_date.isoformat()))
    period_start = date.fromisoformat(seed_registry.get("period_start", "2025-12-01"))
    period_end = date.fromisoformat(seed_registry.get("period_end", "2026-12-01"))
    dataset_status = DatasetStatus(seed_registry.get("dataset_status", "REAL"))
    method_version = config.method_version

    store = SnapshotStore(
        config.snapshot_dir,
        snapshot_id,
        method_version=method_version,
        dataset_status=dataset_status,
    )
    if store.manifest_path.is_file() and store.manifest.method_version != method_version:
        raise ValueError(
            f"Snapshot {snapshot_id} uses {store.manifest.method_version}; requested {method_version}"
        )
    if offline:
        store.validate_snapshot()

    http_client = SnapshotHttpClient(store, offline=offline)

    evidence_by_id: dict[str, Evidence] = {}
    all_grants = []
    all_conflicts: list[dict[str, Any]] = []

    # 1. Module 3: Ingest S8 DevTooling M7..M11 grant records for seeded projects
    for period_code, ep_url in _collect_grant_endpoints(source_manifest):
        g_res = ingest_retro_funding_devtooling_json(
            http_client=http_client,
            store=store,
            endpoint_url=ep_url,
            period_code=period_code,
            seed_project_lookup=SEED_ATLAS_TO_PROJECT,
            only_seed_projects=True,
        )
        all_grants.extend(g_res.grants)
        for ev in g_res.evidence_records:
            evidence_by_id[ev.evidence_id] = ev

    # 2. Module 4: Ingest & RPC-verify candidate payout transfers on Optimism (chain_id=10)
    rpc_url = (
        config.optimism_rpc_url.get_secret_value()
        if config.optimism_rpc_url
        else (config.rpc_url.get_secret_value() if config.rpc_url else "https://mainnet.optimism.io")
    )
    tx_hashes = _collect_seed_tx_hashes(seed_registry)
    bc_res = fetch_and_verify_tx_transfers(
        http_client=http_client,
        store=store,
        blockscout_base_url=config.blockscout_base_url,
        rpc_url=rpc_url,
        chain_id=10,
        tx_hashes=tx_hashes,
    )
    for ev in bc_res.evidence_records:
        evidence_by_id[ev.evidence_id] = ev

    # 3. Module 5: Ingest `deps.dev` and GitHub software metadata for all 20 seeded npm packages
    deps_res = ingest_deps_dev_packages(
        http_client=http_client,
        store=store,
        seed_packages=seed_registry.get("packages", []),
        period_start=period_start,
        period_end=period_end,
        method_version=method_version,
    )
    for ev in deps_res.evidence_records:
        evidence_by_id[ev.evidence_id] = ev

    gh_token = config.github_token.get_secret_value() if config.github_token else None
    gh_res = ingest_github_repositories(
        http_client=http_client,
        store=store,
        package_observations=deps_res.observations,
        period_start=period_start,
        period_end=period_end,
        github_token=gh_token,
        max_contributor_pages=1,
        method_version=method_version,
    )
    for ev in gh_res.evidence_records:
        evidence_by_id[ev.evidence_id] = ev

    # 4. Module 6: Wallet ownership verification & canonical entity resolution
    wallet_claims, w_evs, own_conflicts = ingest_seed_wallet_ownership(
        http_client=http_client,
        store=store,
        seed_wallets=seed_registry.get("wallets", []),
    )
    for ev in w_evs:
        evidence_by_id[ev.evidence_id] = ev
    all_conflicts.extend(own_conflicts)

    ent_res = resolve_entities_and_ownership(
        seed_registry=seed_registry,
        grants=all_grants,
        transfers=bc_res.verified_transfers,
        existing_entities=deps_res.package_entities + gh_res.repository_entities,
        package_observations=gh_res.updated_observations,
        ownership_claims=wallet_claims,
        ownership_conflicts=own_conflicts,
        method_version=method_version,
        dataset_status=dataset_status,
    )

    # 5. Module 7: Independent funding-purpose verification & provenance edges
    fv_res = verify_funding_links_and_build_edges(
        grants=all_grants,
        transfers=bc_res.verified_transfers,
        wallet_claims_by_id=ent_res.wallet_claims_by_id,
        evidence_by_id=evidence_by_id,
        disburser_addresses={"0x3f750de67a00e8606ac74c298e4f910c721e1e37"},
        method_version=method_version,
        dataset_status=dataset_status,
    )
    all_conflicts.extend(fv_res.conflicts)

    # 6. Module 8: Grant-level attribution ledger & Member 2 FundingInputs
    attr_res = build_attribution_ledger_and_inputs(
        grants=all_grants,
        transfers=bc_res.verified_transfers,
        link_claims=fv_res.link_claims,
        seed_packages=seed_registry.get("packages", []),
        as_of=as_of,
        period_start=period_start,
        period_end=period_end,
        allow_opx_op_equivalence=True,
        method_version=method_version,
        dataset_status=dataset_status,
    )

    if freeze_after_fetch and not offline and not store.manifest.frozen:
        store.freeze()

    all_edges: list[Edge] = (
        ent_res.ownership_edges
        + fv_res.transfer_edges
        + fv_res.funds_edges
        + deps_res.dependency_edges
        + gh_res.develops_edges
    )

    manifest_summary = store.validate_snapshot()
    source_completeness = {
        "grants_ingested": len(all_grants),
        "verified_transfers": len(bc_res.verified_transfers),
        "unverified_transfer_candidates": len(bc_res.unverified_outcomes),
        "seeded_packages": len(seed_registry.get("packages", [])),
        "package_observations": len(gh_res.updated_observations),
        "unresolved_repo_fetches": len(gh_res.unresolved_repos),
        "entity_review_queue_count": len(ent_res.review_queue),
    }

    raw_bundle = EvidenceBundle(
        schema_version="1.0.0",
        method_version=method_version,
        snapshot_id=snapshot_id,
        as_of=as_of,
        dataset_status=dataset_status,
        source_completeness=source_completeness,
        snapshot_manifest_summary=manifest_summary,
        entities=ent_res.entities,
        evidence_index=list(evidence_by_id.values()),
        grants=all_grants,
        transfers=bc_res.verified_transfers,
        edges=all_edges,
        funding_ledger=attr_res.funding_ledger,
        package_observations=gh_res.updated_observations,
        funding_inputs=attr_res.funding_inputs,
        conflicts=all_conflicts,
        limitations=DEFAULT_LIMITATIONS,
    )
    initial_sorted = sort_and_canonicalize_bundle(raw_bundle)
    idx = EvidenceLookupIndex(initial_sorted)
    trace_gids: list[str] = []
    # Put OpenZeppelin S8 M11 flagship trace first if present
    for g in initial_sorted.grants:
        if g.recipient_id == "project:openzeppelin-contracts" and g.round_id.endswith("m11"):
            trace_gids.append(g.grant_id)
    for le in initial_sorted.funding_ledger:
        if le.confirmed_amount is not None and le.grant_id not in trace_gids and len(trace_gids) < 3:
            trace_gids.append(le.grant_id)
    traces = [get_grant_trace(idx, gid) for gid in trace_gids]
    final_bundle = sort_and_canonicalize_bundle(
        initial_sorted.model_copy(update={"trace_examples": traces})
    )
    return final_bundle, attr_res
