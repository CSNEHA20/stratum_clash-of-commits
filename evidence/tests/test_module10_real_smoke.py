"""Module 10 real-data smoke, manual reconciliation, security scan, and 2x offline
reproducibility tests against the frozen `demo-v1` snapshot."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from evidence.config import EvidenceConfig
from evidence.export import load_bundle, verify_bundle_reproducibility_hash
from evidence.models import DatasetStatus, FundingInputStatus
from evidence.pipeline import run_pipeline
from evidence.snapshots import SnapshotStore
from evidence.trace import (
    EvidenceLookupIndex,
    get_claim_evidence,
    get_evidence,
    get_funding_input,
    get_grant_trace,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
SNAPSHOT_ID = "demo-v1"
SNAPSHOT_ROOT = REPO_ROOT / "data" / "snapshots" / SNAPSHOT_ID
PROCESSED_BUNDLE_PATH = REPO_ROOT / "data" / "processed" / SNAPSHOT_ID / "bundle.json"

SECRET_PATTERNS = [
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"Authorization", re.IGNORECASE),
    re.compile(r"PRIVATE_KEY", re.IGNORECASE),
]


@pytest.mark.skipif(
    not PROCESSED_BUNDLE_PATH.is_file(),
    reason="Real demo-v1 bundle not yet built",
)
def test_real_demo_v1_integrity_reconciliation_and_offline_reproducibility(tmp_path: Path) -> None:
    # 1. Validate frozen snapshot manifest & raw file SHA-256 digests
    store = SnapshotStore(REPO_ROOT / "data" / "snapshots", SNAPSHOT_ID)
    snap_summary = store.validate_snapshot()
    assert snap_summary["frozen"] is True
    assert snap_summary["verified_files"] >= 30

    # 2. Load exported real bundle & verify zero synthetic contamination or leaked secrets
    bundle = load_bundle(PROCESSED_BUNDLE_PATH)
    assert bundle.dataset_status == DatasetStatus.REAL
    assert verify_bundle_reproducibility_hash(bundle) is True

    manifest_text = (SNAPSHOT_ROOT / "manifest.json").read_text(encoding="utf-8")
    bundle_text = PROCESSED_BUNDLE_PATH.read_text(encoding="utf-8")
    for pat in SECRET_PATTERNS:
        assert not pat.search(manifest_text), f"Secret pattern {pat.pattern} found in manifest.json"
        assert not pat.search(bundle_text), f"Secret pattern {pat.pattern} found in bundle.json"

    assert "synthetic.example" not in bundle_text

    # 3. Verify every Evidence record resolves to its raw file with matching SHA-256
    idx = EvidenceLookupIndex(bundle)
    assert len(bundle.evidence_index) >= 30
    for ev in bundle.evidence_index:
        assert ev.dataset_status == DatasetStatus.REAL
        lookup = get_evidence(idx, ev.evidence_id, snapshot_root=SNAPSHOT_ROOT)
        assert lookup["status"] == "FOUND"
        assert lookup["raw_file_verified"] is True

    # 4. Manual reconciliation checks on real flagship traces & packages
    fin_ethers = get_funding_input(idx, "package:npm:ethers@6.17.0")["funding_input"]
    assert fin_ethers["known_attributed_amount"] == "100000"
    assert fin_ethers["value_low"] == "100000"
    assert fin_ethers["value_high"] == "125000"
    assert fin_ethers["status"] == FundingInputStatus.PARTIAL.value

    fin_hardhat = get_funding_input(idx, "package:npm:hardhat@2.22.17")["funding_input"]
    assert fin_hardhat["known_attributed_amount"] == "125000"
    assert fin_hardhat["value_low"] == "125000"
    assert fin_hardhat["value_high"] == "125000"
    assert fin_hardhat["status"] == FundingInputStatus.ATTRIBUTED.value

    fin_oz = get_funding_input(idx, "package:npm:@openzeppelin/contracts@5.6.1")["funding_input"]
    # OpenZeppelin S8 M11 25,000 OP verified once (unwrap + onward transfer NOT double-counted; M10 25,000 in-window award sets high=50000)
    assert fin_oz["known_attributed_amount"] == "25000"
    assert fin_oz["value_low"] == "25000"
    assert fin_oz["value_high"] == "50000"

    # Critical dependencies (@noble/curves, @noble/hashes) remain UNKNOWN (null, never 0!)
    for dep_pkg in ("package:npm:@noble/curves@2.4.0", "package:npm:@noble/hashes@2.4.0"):
        fin_dep = get_funding_input(idx, dep_pkg)["funding_input"]
        assert fin_dep["status"] == FundingInputStatus.UNKNOWN.value
        assert fin_dep["known_attributed_amount"] is None
        assert fin_dep["value_low"] is None
        assert fin_dep["value_high"] is None

    # Monorepo / multi-package recipients (viem, wagmi) flagged INSUFFICIENT_DATA without false split
    for mono_pkg in ("package:npm:viem@2.21.0", "package:npm:wagmi@2.14.11"):
        fin_mono = get_funding_input(idx, mono_pkg)["funding_input"]
        assert fin_mono["status"] == FundingInputStatus.INSUFFICIENT_DATA.value
        assert fin_mono["known_attributed_amount"] is None

    # Solhint real mismatched wallet recorded in conflicts
    assert any(
        c.get("conflict_type") == "UNVERIFIED_PAYOUT_RECIPIENT_WALLET" for c in bundle.conflicts
    )

    # Flagship OpenZeppelin S8/M11 grant trace resolves end-to-end
    oz_m11_grants = [
        g.grant_id
        for g in bundle.grants
        if g.recipient_id == "project:openzeppelin-contracts" and g.round_id.endswith("m11")
    ]
    assert len(oz_m11_grants) == 1
    oz_trace = get_grant_trace(idx, oz_m11_grants[0])
    assert oz_trace["status"] == "COMPLETE_TO_PROJECT"
    assert oz_trace["overall_path_confidence"] == "DOCUMENTED"

    # Claim evidence lookup resolves in one call
    oz_ledger_id = oz_trace["ledger_entries"][0]["attribution_id"]
    claim_ev = get_claim_evidence(idx, oz_ledger_id)
    assert claim_ev["status"] == "FOUND"
    assert len(claim_ev["evidence_records"]) >= 3

    # 5. Rebuild TWICE strictly offline (`offline=True`) and verify identical canonical SHA-256
    cfg = EvidenceConfig(
        snapshot_dir=REPO_ROOT / "data" / "snapshots",
        processed_dir=tmp_path / "processed",
        method_version="evidence-v1.0.0",
    )
    rebuild_1, _ = run_pipeline(
        registry_path=REPO_ROOT / "seed" / "registry.json",
        manifest_path=REPO_ROOT / "seed" / "source_manifest.json",
        snapshot_id=SNAPSHOT_ID,
        config=cfg,
        offline=True,
    )
    rebuild_2, _ = run_pipeline(
        registry_path=REPO_ROOT / "seed" / "registry.json",
        manifest_path=REPO_ROOT / "seed" / "source_manifest.json",
        snapshot_id=SNAPSHOT_ID,
        config=cfg,
        offline=True,
    )
    assert rebuild_1.reproducibility_sha256 == rebuild_2.reproducibility_sha256
    assert rebuild_1.reproducibility_sha256 == bundle.reproducibility_sha256
