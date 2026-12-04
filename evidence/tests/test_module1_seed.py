"""Module 1 structural and policy validation tests for real seed artifacts."""

from __future__ import annotations

import json
from pathlib import Path

from evidence.ids import (
    HEX_ADDRESS_RE,
    HEX_HASH_RE,
    make_package_id,
    make_wallet_id,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
SEED_REGISTRY_PATH = REPO_ROOT / "seed" / "registry.json"
SOURCE_MANIFEST_PATH = REPO_ROOT / "seed" / "source_manifest.json"
SOURCES_DOC_PATH = REPO_ROOT / "docs" / "member1_sources.md"


def test_seed_source_manifest_structure_and_real_urls() -> None:
    manifest = json.loads(SOURCE_MANIFEST_PATH.read_text(encoding="utf-8"))
    assert manifest["dataset_status"] == "REAL"
    assert manifest["as_of_date"] == "2026-12-01"
    assert manifest["selected_grant_round"]["chain_id"] == 10
    assert len(manifest["sources"]) >= 5

    for src in manifest["sources"]:
        assert src["base_url"].startswith("https://")
        assert ".example" not in src["base_url"]
        assert src["license_verified"] is True
        for ep in src["raw_endpoints"]:
            assert ep.startswith("https://")
            assert "synthetic.example" not in ep


def test_seed_registry_targets_ids_and_non_inheritance_rules() -> None:
    reg = json.loads(SEED_REGISTRY_PATH.read_text(encoding="utf-8"))
    assert reg["dataset_status"] == "REAL"
    assert reg["ecosystem"] == "npm"

    wallets = reg["wallets"]
    documented_wallets = [
        w for w in wallets if w["preliminary_ownership_label"] == "DOCUMENTED"
    ]
    # Acceptance target: 5–10 documented wallets
    assert 5 <= len(documented_wallets) <= 10

    seen_wallet_ids: set[str] = set()
    for w in wallets:
        assert HEX_ADDRESS_RE.match(w["address"])
        expected_wid = make_wallet_id(w["chain_id"], w["address"])
        assert w["wallet_id"] == expected_wid
        assert expected_wid not in seen_wallet_ids
        seen_wallet_ids.add(expected_wid)
        assert w["evidence_url"].startswith("https://")
        assert "synthetic.example" not in w["evidence_url"]

    packages = reg["packages"]
    # Acceptance target: 15–25 npm packages
    assert 15 <= len(packages) <= 25

    recipients = [p for p in packages if p["is_grant_recipient"]]
    deps_only = [p for p in packages if not p["is_grant_recipient"]]
    assert len(recipients) >= 5
    assert len(deps_only) >= 5

    seen_pkg_ids: set[str] = set()
    for pkg in packages:
        expected_pid = make_package_id("npm", pkg["name"], pkg["version"])
        assert pkg["package_id"] == expected_pid
        assert expected_pid not in seen_pkg_ids
        seen_pkg_ids.add(expected_pid)
        # Dependencies must NEVER inherit grant recipient funding automatically
        assert pkg["inherits_upstream_grant_funding"] is False
        if not pkg["is_grant_recipient"]:
            assert pkg["grant_round_locator"] is None

    # Candidate trace verification checks
    traces = reg["candidate_traces"]
    assert len(traces) >= 1
    primary = [t for t in traces if t["is_primary_flagship"]]
    assert len(primary) == 1
    for tr in traces:
        assert tr["grant_record"]["source_url"].startswith("https://")
        assert len(tr["payout_transactions"]) >= 1
        for ptx in tr["payout_transactions"]:
            assert HEX_HASH_RE.match(ptx["tx_hash"])
            assert HEX_HASH_RE.match(ptx["block_hash"])
            assert HEX_ADDRESS_RE.match(ptx["from_address"])
            assert HEX_ADDRESS_RE.match(ptx["to_address"])
        assert tr["missing_contributor_hop"]["documented"] is False
        assert "STOP_AT_FUNDED_PROJECT" in tr["missing_contributor_hop"]["treatment"]

    assert SOURCES_DOC_PATH.is_file()
    doc_text = SOURCES_DOC_PATH.read_text(encoding="utf-8")
    assert "0x0ae206bd0c01f27c30b3d82b60a75af91f8ddc27b245134b7261a8d814da5cda" in doc_text
