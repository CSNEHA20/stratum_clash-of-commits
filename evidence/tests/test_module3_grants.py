"""Module 3 tests: grant ingestion, award-vs-paid separation, malformed rows, and dedup."""

from __future__ import annotations

from pathlib import Path

import httpx

from evidence.connectors.grants import ingest_retro_funding_devtooling_json
from evidence.models import DatasetStatus, GrantStatus
from evidence.snapshots import SnapshotHttpClient, SnapshotStore


def test_grant_ingestion_award_vs_paid_and_messy_rows(tmp_path: Path) -> None:
    synthetic_rows = [
        # 0: Valid seed recipient (awarded 25000.0 OP; no paid_amount in source -> ALLOCATED, paid_amount=None)
        {
            "oso_project_id": "qG8wMwZc0z2iMNGmqEbE0yJCaHgGkvQgKL7w5NNjr2E=",
            "op_atlas_id": "0x939241afa4c4b9e1dda6b8250baa8f04fa8b0debce738cfd324c0b18f9926d25",
            "display_name": "OpenZeppelin Contracts",
            "is_eligible": True,
            "op_reward": 25000.0,
            "round_id": "8",
        },
        # 1: Duplicate row for same op_atlas_id in same round -> excluded, never double counted
        {
            "oso_project_id": "qG8wMwZc0z2iMNGmqEbE0yJCaHgGkvQgKL7w5NNjr2E=",
            "op_atlas_id": "0x939241afa4c4b9e1dda6b8250baa8f04fa8b0debce738cfd324c0b18f9926d25",
            "display_name": "OpenZeppelin Contracts Duplicate",
            "is_eligible": True,
            "op_reward": 25000.0,
        },
        # 2: Missing amount -> stays None (UNKNOWN), never inferred as "0"
        {
            "oso_project_id": "missingAmtOso=",
            "op_atlas_id": "0x1111111111111111111111111111111111111111111111111111111111111111",
            "display_name": "Null Reward Tool",
            "is_eligible": True,
            "op_reward": None,
        },
        # 3: Explicit partial payment in another currency (USDC) + conflicting dates
        {
            "oso_project_id": "usdcToolOso=",
            "op_atlas_id": "0x2222222222222222222222222222222222222222222222222222222222222222",
            "display_name": "Partial USDC Grant",
            "is_eligible": True,
            "op_reward": "5000.50",
            "paid_amount": "2000.25",
            "currency": "USDC",
            "asset_id": "eip155:10/erc20:0x0b2c639c533813f4aa9d7837caf62653d097ff85",
            "award_date": "2026-03-01T00:00:00Z",
            "payment_date": "2026-02-01T00:00:00Z",
        },
        # 4: Missing recipient IDs -> excluded
        {
            "oso_project_id": "",
            "op_atlas_id": "",
            "display_name": "Ghost Row",
            "op_reward": 100.0,
        },
        # 5: Malformed negative amount -> excluded
        {
            "oso_project_id": "badAmt=",
            "op_atlas_id": "0x3333333333333333333333333333333333333333333333333333333333333333",
            "display_name": "Negative Grant",
            "op_reward": "-500",
        },
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=synthetic_rows)

    store = SnapshotStore(tmp_path, "syn-grants-m3", dataset_status=DatasetStatus.SYNTHETIC)
    client = SnapshotHttpClient(store, transport=httpx.MockTransport(handler))

    lookup = {
        "0x939241afa4c4b9e1dda6b8250baa8f04fa8b0debce738cfd324c0b18f9926d25": "project:openzeppelin-contracts"
    }
    res = ingest_retro_funding_devtooling_json(
        http_client=client,
        store=store,
        endpoint_url="https://synthetic.example/retro/s8/m11/devtooling__results.json",
        period_code="m11",
        seed_project_lookup=lookup,
    )

    # 3 valid grants (rows 0, 2, 3); 3 excluded rows (duplicate row 1, ghost row 4, malformed row 5)
    assert len(res.grants) == 3
    assert len(res.excluded_rows) == 3

    g_oz = res.grants[0]
    assert g_oz.recipient_id == "project:openzeppelin-contracts"
    assert g_oz.awarded_amount == "25000"
    assert g_oz.paid_amount is None  # Never copied from awarded_amount!
    assert g_oz.status == GrantStatus.ALLOCATED
    assert g_oz.currency == "OP"

    g_null = res.grants[1]
    assert g_null.awarded_amount is None  # Never converted to "0"!
    assert g_null.paid_amount is None
    assert g_null.currency is None
    assert g_null.status == GrantStatus.UNKNOWN

    g_partial = res.grants[2]
    assert g_partial.awarded_amount == "5000.5"
    assert g_partial.paid_amount == "2000.25"
    assert g_partial.currency == "USDC"
    assert g_partial.status == GrantStatus.PARTIALLY_PAID

    # Conflicting dates + 2 unmapped project_ids appear in review_queue
    reasons = [item["reason"] for item in res.review_queue]
    assert any("Conflicting dates" in r for r in reasons)
    assert sum("Unmapped project_id" in r for r in reasons) == 2

    # Purpose claims created only for positive documented awards (rows 0 and 3), zero transfer claims created
    assert len(res.purpose_claims) == 2
