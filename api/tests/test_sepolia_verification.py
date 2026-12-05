"""Focused backend tests for Ethereum Sepolia JSON-RPC verification, persistence, and guardrails."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from api.main import create_app

ACTUAL_SEPOLIA_TX = "0x00245136a21b68267ffecb93cccf3138367b1c77b9eea8e92709b4ca88623d1d"


def test_sepolia_live_rpc_verification_persistence_and_isolation(tmp_path: Path) -> None:
    db_url = f"sqlite:///{(tmp_path / 'sepolia_test.db').as_posix()}"
    app = create_app(database_url=db_url)
    client = TestClient(app)

    # 1. Invalid tx hash rejected with 422
    bad = client.post("/api/v1/sepolia/verify", json={"tx_hash": "0x12345notvalid"})
    assert bad.status_code == 422

    # 2. Verify actual user Sepolia transaction via live JSON-RPC
    res = client.post(
        "/api/v1/sepolia/verify",
        json={
            "tx_hash": ACTUAL_SEPOLIA_TX,
            "project_id": "package:npm:viem",
            "project_name": "viem",
            "source_flow": "verify_transaction",
        },
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["chain_id"] == 11155111
    assert data["chain_tx_id"] == f"ethereum-sepolia:11155111:{ACTUAL_SEPOLIA_TX}"
    assert data["tx_status"] == "CONFIRMED"
    assert data["label"] == "TESTNET_DEMO"
    assert data["is_real_project_funding"] is False
    assert data["ownership_verified"] is False
    assert data["value_wei"] == "10000000000000000"
    assert data["value_eth"] == "0.01"
    assert data["block_number"] == 12271646
    assert data["block_timestamp"] is not None
    assert data["confirmations"] >= 1
    assert int(data["gas_fee_wei"]) > 0
    assert len(data["evidence_sha256"]) == 64
    assert data["raw_evidence"]["transaction"]["hash"].lower() == ACTUAL_SEPOLIA_TX

    # 3. Persisted in database and retrievable
    listed = client.get("/api/v1/sepolia/transfers")
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["tx_hash"] == ACTUAL_SEPOLIA_TX

    # 4. Appears in Evidence Explorer under sepolia_testnet_demo with raw lookup
    ev_list = client.get("/api/v1/evidence", params={"snapshot_id": "real-v2", "source_type": "sepolia_testnet_demo"})
    assert ev_list.status_code == 200
    assert ev_list.json()["total"] == 1
    ev_id = ev_list.json()["items"][0]["evidence_id"]
    ev_detail = client.get(f"/api/v1/evidence/{ev_id}")
    assert ev_detail.status_code == 200
    assert ev_detail.json()["label"] == "TESTNET_DEMO"
    assert ev_detail.json()["raw_evidence"]["receipt"]["status"] == "0x1"

    # 5. Strictly isolated from Optimism real-v2 grants/transfers and observed_only funding rankings
    summary = client.get("/api/v1/summary", params={"snapshot_id": "real-v2"}).json()
    assert summary["grant_count"] == 45
    assert summary["transfer_count"] == 8
    assert summary["risk_excluded_count"] == 20

    alloc = client.post(
        "/api/v1/allocate",
        json={"snapshot_id": "real-v2", "budget_usd": 500000, "planning_mode": "observed_only"},
    ).json()
    assert len(alloc["recommendations"]) == 0
    assert len(alloc["excluded_candidates"]) == 20

    # 6. Appears in downloadable HTML and PDF reports as TESTNET_DEMO
    rep = client.post(
        "/api/v1/reports",
        json={"target_id": "package:npm:viem", "snapshot_id": "real-v2", "include_simulation": False},
    )
    assert rep.status_code == 200
    rid = rep.json()["report_id"]
    assert len(rep.json()["sepolia_testnet_transfers"]) == 1
    html_resp = client.get(f"/api/v1/reports/{rid}?format=html")
    assert html_resp.status_code == 200
    assert "TESTNET_DEMO" in html_resp.text and ACTUAL_SEPOLIA_TX in html_resp.text
    pdf_resp = client.get(f"/api/v1/reports/{rid}?format=pdf")
    assert pdf_resp.status_code == 200 and pdf_resp.content.startswith(b"%PDF")
