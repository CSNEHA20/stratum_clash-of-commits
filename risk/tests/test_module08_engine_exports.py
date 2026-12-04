"""Offline tests for Module 08 risk composition, scenario exposure, exports, and CLI."""

from __future__ import annotations

import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from risk.cli import main as cli_main
from risk.engine import compose_risk_bundle
from risk.export import write_risk_outputs
from risk.graph.builder import build_dependency_graph
from risk.schemas import (
    ActivityObservation,
    DataStatus,
    RiskModelAssumptions,
    ScenarioExposureInput,
)
from risk.tests.fixtures.loader import load_funding_fixture, load_graph_fixture

AS_OF = datetime(2026, 1, 1, tzinfo=timezone.utc)
WIN_START = AS_OF - timedelta(days=365)
REPO_ROOT = Path(__file__).resolve().parents[2]


def test_composition_priority_intervals_exclusions_and_determinism(tmp_path: Path) -> None:
    snap = load_graph_fixture("synthetic_diamond_graph.json")
    funding = load_funding_fixture()
    assumptions = RiskModelAssumptions(
        assumption_id="syn-assump-1",
        hours_low=150.0,
        hours_high=250.0,
        hourly_rate_usd_low=100.0,
        hourly_rate_usd_high=100.0,
        rationale="Synthetic $15k-$25k test requirement",
    )
    activities = {
        "package:npm:pkg-d": ActivityObservation(
            package_id="package:npm:pkg-d",
            repo_id="repository:github:example/pkg-d",
            window_start=WIN_START,
            window_end=AS_OF,
            merged_pr_events=10,
            bus_factor_proxy=2,
            concentration_r=0.5,
            completeness=DataStatus.OBSERVED,
        )
    }
    exposures = {
        "package:npm:pkg-d": ScenarioExposureInput(
            package_id="package:npm:pkg-d",
            hazard_rate_lambda=0.2,
            horizon_years=1.0,
            migration_cost_usd_low=10000.0,
            migration_cost_usd_high=20000.0,
            rationale="Synthetic scenario test",
        )
    }

    t1 = datetime(2026, 1, 2, tzinfo=timezone.utc)
    t2 = datetime(2026, 1, 3, tzinfo=timezone.utc)

    bundle1, blasts1 = compose_risk_bundle(
        snapshot=snap,
        activities_by_package=activities,
        funding_batch=funding,
        assumptions=assumptions,
        scenario_exposures=exposures,
        generated_at=t1,
    )
    bundle2, _ = compose_risk_bundle(
        snapshot=snap,
        activities_by_package=activities,
        funding_batch=funding,
        assumptions=assumptions,
        scenario_exposures=exposures,
        generated_at=t2,
    )
    # Deterministic export hash ignores generation timestamp
    assert bundle1.export_sha256 == bundle2.export_sha256
    assert bundle1.is_synthetic is True

    by_pkg = {r.package_id: r for r in bundle1.records}
    d_rec = by_pkg["package:npm:pkg-d"]
    # C = 1.0, R = 0.5, K = [0.16, 0.40] => Priority = [1*0.5*(1-0.40), 1*0.5*(1-0.16)] = [0.30, 0.42]
    assert d_rec.excluded_from_ranking is False
    assert d_rec.priority is not None
    assert d_rec.priority.value_low == pytest.approx(0.30)
    assert d_rec.priority.value_high == pytest.approx(0.42)

    # Scenario exposure: P_fail = 1 - exp(-0.2)
    expected_p = 1.0 - math.exp(-0.2)
    assert d_rec.scenario_exposure is not None
    assert d_rec.scenario_exposure.p_fail == pytest.approx(expected_p)
    assert d_rec.scenario_exposure.exposure_usd.value_low == pytest.approx(round(expected_p * 10000.0, 2))
    assert d_rec.scenario_exposure.exposure_usd.value_high == pytest.approx(round(expected_p * 20000.0, 2))

    # Unknown funding (pkg-c) must be excluded with reasons, never ranked low-risk
    c_rec = by_pkg["package:npm:pkg-c"]
    assert c_rec.excluded_from_ranking is True
    assert c_rec.priority is None
    assert c_rec.exclusion_reasons
    assert c_rec.scenario_exposure is not None
    assert d_rec.affected_package_ids == [
        "package:npm:pkg-a",
        "package:npm:pkg-b",
        "package:npm:pkg-c",
        "package:npm:pkg-e",
    ]

    # Write exports cleanly
    written = write_risk_outputs(
        output_dir=tmp_path,
        dep_graph=build_dependency_graph(snap),
        bundle=bundle1,
        blast_reports=blasts1,
    )
    assert all(p.is_file() for p in written.values())
    m3_data = json.loads(written["member3_simulation_inputs"].read_text(encoding="utf-8"))
    assert len(m3_data["packages"]) == 6


def test_cli_runs_on_member1_demo_v1(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    m1_path = REPO_ROOT / "data" / "processed" / "demo-v1" / "member2_risk_inputs.json"
    if not m1_path.is_file():
        pytest.skip("demo-v1 member2_risk_inputs.json not present")

    rc = cli_main(["run", "--risk-inputs", str(m1_path), "--output-dir", str(tmp_path)])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["snapshot_id"] == "demo-v1"
    assert out["candidate_package_count"] == 20
    assert (tmp_path / "risk_records.json").is_file()
    assert (tmp_path / "dependency_graph.json").is_file()

    rc2 = cli_main(["blast-radius", "--risk-inputs", str(m1_path), "--package", "package:npm:@noble/hashes"])
    assert rc2 == 0
    blast_out = json.loads(capsys.readouterr().out)
    assert blast_out["target_package_id"] == "package:npm:@noble/hashes"
