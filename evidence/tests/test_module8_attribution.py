"""Module 8 known-answer and conservation tests:
1. $100 entering and $60 passing onward -> $100 funded (never $160).
2. $40 / $60 split of $100 transfer -> sums to $100.
3. $110 attributed from $100 transfer -> raises FlowConservationError.
4. Duplicate input claims -> totals unchanged.
5. Two independent grants -> remain separate in ledger and sum cleanly.
6. Unknown funding -> stays null (never 0).
7. Currencies never sum silently (OP + USDC -> MULTI_CURRENCY_NO_FX_SUM).
8. Out-of-period payouts -> excluded.
9. Inferred-only allocations -> do not enter confirmed_amount.
"""

from __future__ import annotations

from datetime import date, datetime, timezone

import pytest

from evidence.attribution import (
    FlowConservationError,
    build_attribution_ledger_and_inputs,
)
from evidence.ids import make_transfer_id
from evidence.models import (
    ConfidenceLevel,
    DatasetStatus,
    ExecutionStatus,
    FundingInputStatus,
    FundingLabel,
    Grant,
    GrantStatus,
    OwnershipLabel,
    TransactionLabel,
    Transfer,
)
from evidence.provenance import FundingLinkClaim

OP_TOKEN = "0x4200000000000000000000000000000000000042"
OP_ASSET = f"eip155:10/erc20:{OP_TOKEN}"
USDC_TOKEN = "0x0b2c639c533813f4aa9d7837caf62653d097ff85"
USDC_ASSET = f"eip155:10/erc20:{USDC_TOKEN}"
BLK_HASH = "0x9999999999999999999999999999999999999999999999999999999999999999"


def _mk_tx(
    idx: int,
    amount: str,
    ts: datetime,
    currency: str = "OP",
    token: str = OP_TOKEN,
    asset: str = OP_ASSET,
    decimals: int = 18,
) -> Transfer:
    tx_h = "0x" + str(idx).zfill(64)
    raw = str(int(float(amount) * (10**decimals)))
    return Transfer(
        transfer_id=make_transfer_id(10, tx_h, "log:0"),
        chain_id=10,
        tx_hash=tx_h,
        locator="log:0",
        event_index=0,
        asset_id=asset,
        currency=currency,
        token_contract=token,
        from_address="0x1111111111111111111111111111111111111111",
        to_address="0x2222222222222222222222222222222222222222",
        amount_raw=raw,
        decimals=decimals,
        amount=amount,
        block_number=100 + idx,
        block_hash=BLK_HASH,
        timestamp=ts,
        execution_status=ExecutionStatus.SUCCESS,
        transaction_label=TransactionLabel.ON_CHAIN_VERIFIED,
        evidence_ids=["evidence:syn:1"],
        dataset_status=DatasetStatus.SYNTHETIC,
    )


def _mk_grant(gid: str, pid: str, amount: str, currency: str = "OP") -> Grant:
    return Grant(
        grant_id=gid,
        program_id="grant_program:syn",
        round_id="r1",
        recipient_id=pid,
        project_ids=[pid],
        awarded_amount=amount,
        currency=currency,
        status=GrantStatus.ALLOCATED,
        award_date=datetime(2026, 6, 1, tzinfo=timezone.utc),
        evidence_ids=["evidence:syn:1"],
        dataset_status=DatasetStatus.SYNTHETIC,
    )


def test_treasury_hop_single_counting_and_duplicate_idempotency() -> None:
    in_win = datetime(2026, 7, 1, tzinfo=timezone.utc)
    tx_100 = _mk_tx(1, "100", in_win)
    tx_60_hop = _mk_tx(2, "60", in_win)
    g_a = _mk_grant("grant:syn:r1:a", "project:x", "100")

    claim_grant = FundingLinkClaim(
        link_id="link:a:1",
        grant_id=g_a.grant_id,
        project_id="project:x",
        transfer_id=tx_100.transfer_id,
        tx_hash=tx_100.tx_hash,
        awarded_amount="100",
        paid_slice_amount="100",
        award_currency="OP",
        payout_currency="OP",
        payout_asset_id=OP_ASSET,
        transaction_label=TransactionLabel.ON_CHAIN_VERIFIED,
        ownership_label=OwnershipLabel.DOCUMENTED,
        funding_label=FundingLabel.DOCUMENTED,
        overall_label=ConfidenceLevel.DOCUMENTED,
        evidence_ids=["evidence:syn:1"],
        evidence_url="https://synthetic.example/1",
        dataset_status=DatasetStatus.SYNTHETIC,
    )
    claim_hop = claim_grant.model_copy(
        update={
            "link_id": "link:a:hop",
            "transfer_id": tx_60_hop.transfer_id,
            "tx_hash": tx_60_hop.tx_hash,
            "paid_slice_amount": "60",
            "is_internal_conversion_or_hop": True,
        }
    )

    seed_pkgs = [
        {
            "package_id": "package:npm:pkg-x@1.0.0",
            "project_id": "project:x",
            "is_grant_recipient": True,
        },
        {
            "package_id": "package:npm:dep-unknown@1.0.0",
            "project_id": None,
            "is_grant_recipient": False,
        },
    ]

    # Pass claim_grant TWICE (duplicate input) + downstream $60 hop -> total must stay 100, never 160 or 200!
    res = build_attribution_ledger_and_inputs(
        grants=[g_a],
        transfers=[tx_100, tx_60_hop],
        link_claims=[claim_grant, claim_grant, claim_hop],
        seed_packages=seed_pkgs,
        as_of=date(2026, 12, 1),
        period_start=date(2025, 12, 1),
        period_end=date(2026, 12, 1),
        dataset_status=DatasetStatus.SYNTHETIC,
    )
    assert len(res.funding_ledger) == 1
    assert res.funding_ledger[0].confirmed_amount == "100"

    fin_by_pkg = {f.package_id: f for f in res.funding_inputs}
    assert fin_by_pkg["package:npm:pkg-x@1.0.0"].known_attributed_amount == "100"
    # Unknown funding stays strictly None (never "0")
    assert fin_by_pkg["package:npm:dep-unknown@1.0.0"].status == FundingInputStatus.UNKNOWN
    assert fin_by_pkg["package:npm:dep-unknown@1.0.0"].known_attributed_amount is None


def test_split_40_60_sums_to_100_and_over_attribution_110_fails() -> None:
    in_win = datetime(2026, 7, 1, tzinfo=timezone.utc)
    tx_batch_100 = _mk_tx(3, "100", in_win)
    g1 = _mk_grant("grant:syn:r1:g1", "project:p1", "40")
    g2 = _mk_grant("grant:syn:r1:g2", "project:p2", "60")

    c40 = FundingLinkClaim(
        link_id="link:40",
        grant_id=g1.grant_id,
        project_id="project:p1",
        transfer_id=tx_batch_100.transfer_id,
        tx_hash=tx_batch_100.tx_hash,
        awarded_amount="40",
        paid_slice_amount="40",
        award_currency="OP",
        payout_currency="OP",
        payout_asset_id=OP_ASSET,
        transaction_label=TransactionLabel.ON_CHAIN_VERIFIED,
        ownership_label=OwnershipLabel.DOCUMENTED,
        funding_label=FundingLabel.DOCUMENTED,
        overall_label=ConfidenceLevel.DOCUMENTED,
        evidence_ids=["evidence:syn:1"],
        evidence_url="https://synthetic.example/1",
        dataset_status=DatasetStatus.SYNTHETIC,
    )
    c60 = c40.model_copy(
        update={
            "link_id": "link:60",
            "grant_id": g2.grant_id,
            "project_id": "project:p2",
            "awarded_amount": "60",
            "paid_slice_amount": "60",
        }
    )

    res = build_attribution_ledger_and_inputs(
        grants=[g1, g2],
        transfers=[tx_batch_100],
        link_claims=[c40, c60],
        seed_packages=[],
        as_of=date(2026, 12, 1),
        period_start=date(2025, 12, 1),
        period_end=date(2026, 12, 1),
        dataset_status=DatasetStatus.SYNTHETIC,
    )
    by_proj = {le.project_id: le.confirmed_amount for le in res.funding_ledger}
    assert by_proj == {"project:p1": "40", "project:p2": "60"}

    # Over-attributing $50 + $60 = $110 from a $100 transfer MUST fail loudly!
    c50_bad = c40.model_copy(update={"link_id": "link:50-bad", "paid_slice_amount": "50"})
    with pytest.raises(FlowConservationError, match="Over-attribution"):
        build_attribution_ledger_and_inputs(
            grants=[g1, g2],
            transfers=[tx_batch_100],
            link_claims=[c50_bad, c60],
            seed_packages=[],
            as_of=date(2026, 12, 1),
            period_start=date(2025, 12, 1),
            period_end=date(2026, 12, 1),
            dataset_status=DatasetStatus.SYNTHETIC,
        )


def test_independent_grants_out_of_period_inferred_only_and_multi_currency_guard() -> None:
    in_win = datetime(2026, 8, 1, tzinfo=timezone.utc)
    out_win = datetime(2024, 1, 1, tzinfo=timezone.utc)

    tx_g1 = _mk_tx(10, "250", in_win, currency="OP")
    tx_g2 = _mk_tx(11, "150", in_win, currency="OP")
    tx_old = _mk_tx(12, "999", out_win, currency="OP")
    tx_inf = _mk_tx(13, "80", in_win, currency="OP")
    tx_usdc = _mk_tx(
        14, "500", in_win, currency="USDC", token=USDC_TOKEN, asset=USDC_ASSET, decimals=6
    )

    g1 = _mk_grant("grant:syn:r1:ind1", "project:dual", "250")
    g2 = _mk_grant("grant:syn:r1:ind2", "project:dual", "150")
    g_old = _mk_grant("grant:syn:r0:old", "project:dual", "999")
    g_inf = _mk_grant("grant:syn:r1:inf", "project:inf-proj", "80")
    g_mix_op = _mk_grant("grant:syn:r1:mix-op", "project:mix", "250", currency="OP")
    g_mix_usdc = _mk_grant("grant:syn:r1:mix-usdc", "project:mix", "500", currency="USDC")

    def _cl(lid: str, g: Grant, tx: Transfer, flab: FundingLabel = FundingLabel.DOCUMENTED) -> FundingLinkClaim:
        overall = (
            ConfidenceLevel.DOCUMENTED if flab == FundingLabel.DOCUMENTED else ConfidenceLevel.INFERRED
        )
        return FundingLinkClaim(
            link_id=lid,
            grant_id=g.grant_id,
            project_id=g.recipient_id or "",
            transfer_id=tx.transfer_id,
            tx_hash=tx.tx_hash,
            awarded_amount=g.awarded_amount,
            paid_slice_amount=tx.amount,
            award_currency=g.currency,
            payout_currency=tx.currency,
            payout_asset_id=tx.asset_id,
            transaction_label=TransactionLabel.ON_CHAIN_VERIFIED,
            ownership_label=OwnershipLabel.DOCUMENTED,
            funding_label=flab,
            overall_label=overall,
            evidence_ids=["evidence:syn:1"],
            evidence_url="https://synthetic.example/1",
            dataset_status=DatasetStatus.SYNTHETIC,
        )

    seed_pkgs = [
        {
            "package_id": "package:npm:dual@1.0.0",
            "project_id": "project:dual",
            "is_grant_recipient": True,
        },
        {
            "package_id": "package:npm:inf@1.0.0",
            "project_id": "project:inf-proj",
            "is_grant_recipient": True,
        },
        {
            "package_id": "package:npm:mix@1.0.0",
            "project_id": "project:mix",
            "is_grant_recipient": True,
        },
    ]

    tx_mop = _mk_tx(20, "250", in_win, currency="OP")

    res = build_attribution_ledger_and_inputs(
        grants=[g1, g2, g_old, g_inf, g_mix_op, g_mix_usdc],
        transfers=[tx_g1, tx_g2, tx_old, tx_inf, tx_mop, tx_usdc],
        link_claims=[
            _cl("l1", g1, tx_g1),
            _cl("l2", g2, tx_g2),
            _cl("l_old", g_old, tx_old),
            _cl("l_inf", g_inf, tx_inf, flab=FundingLabel.INFERRED),
            _cl("l_mop", g_mix_op, tx_mop),
            _cl("l_musdc", g_mix_usdc, tx_usdc),
        ],
        seed_packages=seed_pkgs,
        as_of=date(2026, 12, 1),
        period_start=date(2025, 12, 1),
        period_end=date(2026, 12, 1),
        dataset_status=DatasetStatus.SYNTHETIC,
    )

    # 1. Two independent grants to project:dual stay separate in ledger and sum to 400 in FundingInput
    dual_ledgers = [le for le in res.funding_ledger if le.project_id == "project:dual"]
    assert len(dual_ledgers) == 2
    fin_by_pkg = {f.package_id: f for f in res.funding_inputs}
    assert fin_by_pkg["package:npm:dual@1.0.0"].known_attributed_amount == "400"

    # 2. Out-of-period 999 OP excluded
    assert any("OUT_OF_PERIOD" in r["reason"] for r in res.audit.excluded_records)

    # 3. Inferred-only allocation does NOT enter confirmed_amount
    inf_ledger = next(le for le in res.funding_ledger if le.project_id == "project:inf-proj")
    assert inf_ledger.confirmed_amount is None
    assert inf_ledger.inferred_amount == "80"
    assert fin_by_pkg["package:npm:inf@1.0.0"].known_attributed_amount is None

    # 4. Mixed OP + USDC never sums silently
    mix_fin = fin_by_pkg["package:npm:mix@1.0.0"]
    assert mix_fin.status == FundingInputStatus.INSUFFICIENT_DATA
    assert mix_fin.known_attributed_amount is None
    assert any("MULTI_CURRENCY_NO_FX_SUM:OP,USDC" in fl for fl in mix_fin.flags)
