"""Tests verifying real-v2 GitHub activity extraction and wiring into Sneha's risk engine."""

from __future__ import annotations

from pathlib import Path

from risk.activity_adapter import extract_activities_from_member1_snapshot
from risk.engine import evaluate_from_member1_risk_inputs

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_real_v2_activity_wiring_populates_concentration_and_keeps_unknown_funding() -> None:
    snap_dir = REPO_ROOT / "data" / "snapshots"
    risk_inputs = REPO_ROOT / "data" / "processed" / "real-v2" / "member2_risk_inputs.json"

    activities = extract_activities_from_member1_snapshot(
        snapshot_dir=snap_dir,
        snapshot_id="real-v2",
        member2_risk_inputs_path=risk_inputs,
    )
    assert len(activities) >= 15
    assert "package:npm:ethers" in activities
    assert activities["package:npm:ethers"].bus_factor_proxy is not None
    assert activities["package:npm:ethers"].concentration_r is not None
    assert activities["package:npm:ethers"].release_capable_maintainers is None

    _, _, risk_bundle, _ = evaluate_from_member1_risk_inputs(
        risk_inputs,
        activities_by_package=activities,
    )
    by_pkg = {r.package_id: r for r in risk_bundle.records}
    ethers_rec = by_pkg["package:npm:ethers"]
    assert ethers_rec.bus_factor_proxy is not None
    assert ethers_rec.maintenance_requirement_usd.value_low is not None
    # Unknown funding must NEVER become zero in observed real-v2 mode
    assert by_pkg["package:npm:@noble/curves"].attributed_funding_usd.value_low is None
    assert by_pkg["package:npm:@noble/curves"].excluded_from_ranking is True
