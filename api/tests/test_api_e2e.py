"""End-to-end tests for STRATUM unified FastAPI backend (Phase 4 & Phase 6)."""

from __future__ import annotations

import copy
from pathlib import Path

from fastapi.testclient import TestClient

from api.main import create_app


def test_unified_fastapi_all_six_features_and_reports(tmp_path: Path, monkeypatch) -> None:
    db_url = f"sqlite:///{(tmp_path / 'test_stratum.db').as_posix()}"
    monkeypatch.setenv("STRATUM_ADMIN_TOKEN", "test-secret-admin-token")
    app = create_app(database_url=db_url)
    client = TestClient(app)

    # 1. Health, Readiness, Summary, Snapshots
    assert client.get("/api/v1/health").json()["status"] == "ok"
    r_ready = client.get("/api/v1/ready").json()
    assert r_ready["status"] == "ready"
    assert r_ready["database_ok"] is True
    assert r_ready["joel_mapper_loaded"] is True

    r_sum = client.get("/api/v1/summary").json()
    assert r_sum["snapshot_id"] == "real-v2"
    assert r_sum["grant_count"] == 45
    assert r_sum["transfer_count"] == 8
    assert r_sum["dependency_mapper"]["node_count"] == 558

    # 2. F1 Money Tracker: Grants, Transfers, Traces, Projects
    grants = client.get("/api/v1/grants?search=ethers").json()
    assert grants["total"] >= 1
    gid = grants["items"][0]["grant_id"]
    trace = client.get(f"/api/v1/traces/{gid}").json()
    assert trace["grant_id"] == gid

    transfers = client.get("/api/v1/transfers").json()
    assert transfers["total"] == 8
    assert transfers["items"][0]["explorer_url"].startswith("https://explorer.optimism.io/tx/0x")

    # 3. F2 Evidence Verification & Bundle Fingerprint
    ev_list = client.get("/api/v1/evidence?limit=5").json()
    assert ev_list["total"] == 178
    ev_id = ev_list["items"][0]["evidence_id"]
    ev_detail = client.get(f"/api/v1/evidence/{ev_id}").json()
    assert ev_detail["status"] == "FOUND"
    assert ev_detail["raw_file_verified"] is True

    vb = client.post("/api/v1/evidence/verify-bundle").json()
    assert vb["integrity_valid"] is True

    # 4. F3 Dependency Mapper (Joel 558-node graph + Criticality + Blast Radius + Repos)
    graph = client.get("/api/v1/dependencies/graph?source=joel&max_nodes=40").json()
    assert graph["total_nodes_in_snapshot"] == 558
    assert graph["returned_nodes"] <= 40
    assert len(graph["elements"]["edges"]) > 0

    crit = client.get("/api/v1/dependencies/criticality?limit=10").json()
    assert crit["total"] == 558
    assert crit["items"][0]["criticality_score"] == 1.0

    blast = client.get("/api/v1/dependencies/blast-radius?package_id=package:npm:@noble/hashes@1.8.0").json()
    assert blast["source"] == "joel_occurrence_aware"
    assert blast["total_affected_identities"] > 0

    # 5. F4 Funding Gap Detector & Dynamic Risk Evaluation
    pkgs = client.get("/api/v1/packages").json()
    assert pkgs["total"] == 20
    eval_risk = client.post(
        "/api/v1/risk/evaluate",
        json={"snapshot_id": "real-v2", "hours_low": 100, "hours_high": 300, "hourly_rate_usd_low": 80, "hourly_rate_usd_high": 140},
    ).json()
    assert len(eval_risk["records"]) == 20

    # 6. F5 Failure Simulator (deterministic seeded Monte Carlo)
    sim1 = client.post(
        "/api/v1/simulate",
        json={"package_id": "package:npm:@noble/hashes", "seed": 77, "monte_carlo_runs": 500},
    ).json()
    sim2 = client.post(
        "/api/v1/simulate",
        json={"package_id": "package:npm:@noble/hashes", "seed": 77, "monte_carlo_runs": 500},
    ).json()
    assert sim1["alternatives"] == sim2["alternatives"]
    assert sim1["is_scenario"] is True
    assert len(sim1["alternatives"]) == 4

    # 7. F6 Funding Advisor (strict observed_only excludes unknown; hypothetical_planning allocates)
    alloc_obs = client.post(
        "/api/v1/allocate",
        json={"budget_usd": 250000, "planning_mode": "observed_only"},
    ).json()
    assert len(alloc_obs["recommendations"]) == 0
    assert len(alloc_obs["excluded_candidates"]) == 20

    alloc_hypo = client.post(
        "/api/v1/allocate",
        json={"budget_usd": 250000, "maintenance_reserve_min_usd": 25000, "planning_mode": "hypothetical_planning"},
    ).json()
    assert len(alloc_hypo["recommendations"]) > 0
    assert alloc_hypo["total_allocated_usd"] + alloc_hypo["reserve_allocated_usd"] <= 250000.01

    # 8. Phase 6: Report Generation (JSON, HTML, PDF) + Tamper Verification
    rep = client.post(
        "/api/v1/reports",
        json={"target_id": "package:npm:ethers", "include_simulation": True, "include_allocation": True, "allocation_planning_mode": "hypothetical_planning"},
    ).json()
    rid = rep["report_id"]
    sha = rep["canonical_sha256"]
    assert len(sha) == 64

    html_resp = client.get(f"/api/v1/reports/{rid}?format=html")
    assert html_resp.status_code == 200
    assert "STRATUM Economic Intelligence Report" in html_resp.text

    pdf_resp = client.get(f"/api/v1/reports/{rid}?format=pdf")
    assert pdf_resp.status_code == 200
    assert pdf_resp.content.startswith(b"%PDF")

    ver_ok = client.post("/api/v1/reports/verify", json={"report_id": rid, "expected_sha256": sha}).json()
    assert ver_ok["valid"] is True

    tampered = copy.deepcopy(rep)
    tampered["target_name"] = "TAMPERED"
    ver_bad = client.post("/api/v1/reports/verify", json={"report": tampered}).json()
    assert ver_bad["valid"] is False

    # 9. Admin Refresh Auth Protection
    assert client.post("/api/v1/admin/refresh").status_code == 401
    assert client.post("/api/v1/admin/refresh", headers={"X-Admin-Token": "test-secret-admin-token"}).status_code == 200
