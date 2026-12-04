"""Offline hand-computed tests for Module 07 Funding Gap Detector."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

from risk.funding.coverage import evaluate_funding_coverage, load_member1_funding_batch
from risk.schemas import (
    DataStatus,
    FundingBatch,
    FundingCompleteness,
    FundingSnapshotAdapter,
    Member1FundingInput,
    NonNegativeInterval,
)
from risk.tests.fixtures.loader import load_funding_fixture

WIN_START = datetime(2025, 1, 1, tzinfo=timezone.utc)
WIN_END = datetime(2025, 12, 31, 23, 59, 59, tzinfo=timezone.utc)
REPO_ROOT = Path(__file__).resolve().parents[2]


def _req(low: float | None, high: float | None) -> NonNegativeInterval:
    return NonNegativeInterval(
        value_low=low,
        value_high=high,
        status=DataStatus.SCENARIO if low is not None else DataStatus.UNKNOWN,
        unit="USD",
    )


def test_complete_funding_4k_6k_vs_15k_25k_exact_bounds() -> None:
    batch = load_funding_fixture()
    adapter = FundingSnapshotAdapter.from_batch(batch)
    res = evaluate_funding_coverage(
        "package:npm:pkg-d",
        funding_adapter=adapter,
        maintenance_requirement_usd=_req(15000.0, 25000.0),
    )
    assert res.passes_completeness_gate is True
    assert res.funding_coverage.value_low == pytest.approx(0.16)
    assert res.funding_coverage.value_high == pytest.approx(0.40)
    assert res.funding_gap_usd.value_low == pytest.approx(9000.0)
    assert res.funding_gap_usd.value_high == pytest.approx(21000.0)


def test_funding_above_requirement_exceeds_one_without_capping() -> None:
    rec = Member1FundingInput(
        attribution_id="attr-overfunded",
        canonical_project_id="project:over",
        package_ids=["package:npm:over"],
        window_start=WIN_START,
        window_end=WIN_END,
        attributed_funding_usd=NonNegativeInterval(
            value_low=30000.0, value_high=40000.0, status=DataStatus.OBSERVED, unit="USD"
        ),
        completeness=FundingCompleteness.COMPLETE,
        allocation_share_documented=True,
        is_synthetic=True,
    )
    adapter = FundingSnapshotAdapter.from_batch(
        FundingBatch(batch_id="over", is_synthetic=True, records=[rec])
    )
    res = evaluate_funding_coverage(
        "package:npm:over",
        funding_adapter=adapter,
        maintenance_requirement_usd=_req(15000.0, 25000.0),
    )
    assert res.funding_coverage.value_low == pytest.approx(1.20)
    assert res.funding_coverage.value_high == pytest.approx(40000.0 / 15000.0)
    assert res.funding_gap_usd.value_low == 0.0
    assert res.funding_gap_usd.value_high == 0.0


def test_confirmed_zero_unknown_partial_missing_and_zero_denominator() -> None:
    adapter = FundingSnapshotAdapter.from_batch(load_funding_fixture())
    req = _req(15000.0, 25000.0)

    # Confirmed zero
    zero_res = evaluate_funding_coverage(
        "package:npm:pkg-f", funding_adapter=adapter, maintenance_requirement_usd=req
    )
    assert zero_res.passes_completeness_gate is True
    assert zero_res.funding_coverage.value_low == 0.0
    assert zero_res.funding_coverage.value_high == 0.0
    assert zero_res.funding_coverage.status == DataStatus.CONFIRMED_ZERO
    assert zero_res.funding_gap_usd.value_low == 15000.0
    assert zero_res.funding_gap_usd.value_high == 25000.0

    # Unknown
    unk_res = evaluate_funding_coverage(
        "package:npm:pkg-c", funding_adapter=adapter, maintenance_requirement_usd=req
    )
    assert unk_res.passes_completeness_gate is False
    assert unk_res.attributed_funding_usd.value_low is None
    assert unk_res.funding_coverage.value_low is None
    assert unk_res.funding_gap_usd.value_low is None

    # Partial: lower bound preserved, coverage/gap null
    part_res = evaluate_funding_coverage(
        "package:npm:pkg-b", funding_adapter=adapter, maintenance_requirement_usd=req
    )
    assert part_res.passes_completeness_gate is False
    assert part_res.attributed_funding_usd.value_low == pytest.approx(2500.0)
    assert part_res.attributed_funding_usd.value_high is None
    assert part_res.funding_coverage.value_low is None
    assert part_res.funding_gap_usd.value_low is None

    # Missing mapping
    missing_res = evaluate_funding_coverage(
        "package:npm:not-in-mapping", funding_adapter=adapter, maintenance_requirement_usd=req
    )
    assert missing_res.passes_completeness_gate is False
    assert missing_res.attributed_funding_usd.status == DataStatus.UNKNOWN

    # Zero/missing denominator
    zero_denom = evaluate_funding_coverage(
        "package:npm:pkg-d",
        funding_adapter=adapter,
        maintenance_requirement_usd=_req(0.0, 0.0),
    )
    assert zero_denom.passes_completeness_gate is False
    assert zero_denom.funding_coverage.value_low is None


def test_currency_mismatch_and_member1_demo_v1_loader() -> None:
    op_rec = Member1FundingInput(
        attribution_id="attr-op-1",
        canonical_project_id="project:hardhat",
        package_ids=["package:npm:hardhat"],
        window_start=WIN_START,
        window_end=WIN_END,
        currency="OP",
        attributed_funding_usd=NonNegativeInterval(
            value_low=10000.0, value_high=10000.0, status=DataStatus.OBSERVED, unit="OP"
        ),
        completeness=FundingCompleteness.COMPLETE,
        allocation_share_documented=True,
        is_synthetic=True,
    )
    adapter = FundingSnapshotAdapter.from_batch(
        FundingBatch(batch_id="op-test", is_synthetic=True, records=[op_rec])
    )
    # Without FX table -> rejected cleanly
    no_fx = evaluate_funding_coverage(
        "package:npm:hardhat",
        funding_adapter=adapter,
        maintenance_requirement_usd=_req(10000.0, 20000.0),
    )
    assert no_fx.passes_completeness_gate is False
    assert no_fx.funding_coverage.value_low is None

    # With explicit FX bounds -> converted & evaluated
    with_fx = evaluate_funding_coverage(
        "package:npm:hardhat",
        funding_adapter=adapter,
        maintenance_requirement_usd=_req(10000.0, 20000.0),
        fx_rates_to_usd={"OP": (1.5, 2.0)},
    )
    assert with_fx.passes_completeness_gate is True
    assert with_fx.attributed_funding_usd.value_low == pytest.approx(15000.0)
    assert with_fx.attributed_funding_usd.value_high == pytest.approx(20000.0)

    # Real Member 1 demo-v1 export loads cleanly
    m1_path = REPO_ROOT / "data" / "processed" / "demo-v1" / "member2_risk_inputs.json"
    if m1_path.is_file():
        batch = load_member1_funding_batch(m1_path)
        assert len(batch.records) == 20
