"""Phase 4 Unified FastAPI Backend for STRATUM.

Exposes all six STRATUM features (F1–F6), downloadable HTML/PDF reports with SHA-256
verification, health/readiness probes, and protected admin snapshot refresh.
"""

from __future__ import annotations

import os
import uuid
from typing import Any, Literal, Optional

from fastapi import FastAPI, Header, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field

from evidence.export import verify_bundle_reproducibility_hash
from evidence.trace import get_claim_evidence, get_evidence, get_grant_trace
from risk.mapper_adapter import (
    canonical_to_joel_id,
    joel_id_to_family_canonical,
    joel_id_to_versioned_canonical,
)
from simulation.allocator import optimize_capital_allocation
from simulation.models import AllocationCandidate, AllocationRequest, SimulationRequest
from simulation.simulator import run_maintainer_loss_simulation

from api.reports import (
    build_evidence_report,
    render_report_html,
    render_report_pdf,
    verify_report_fingerprint,
)
from api.sepolia import (
    SEPOLIA_CHAIN_ID,
    TESTNET_DISCLAIMER,
    SepoliaVerificationError,
    verify_sepolia_transaction,
)
from api.state import REPO_ROOT, StratumRuntimeState


class RiskEvaluateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    snapshot_id: str = Field(default="real-v2")
    hours_low: float = Field(default=80.0, gt=0)
    hours_high: float = Field(default=400.0, gt=0)
    hourly_rate_usd_low: float = Field(default=75.0, gt=0)
    hourly_rate_usd_high: float = Field(default=150.0, gt=0)
    depth_decay: float = Field(default=0.5, gt=0, le=1.0)
    op_usd_low: Optional[float] = Field(default=None, gt=0)
    op_usd_high: Optional[float] = Field(default=None, gt=0)


class SimulateApiRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    package_id: str = Field(min_length=1)
    snapshot_id: str = Field(default="real-v2")
    migration_hours_low: float = Field(default=16.0, gt=0)
    migration_hours_expected: float = Field(default=40.0, gt=0)
    migration_hours_high: float = Field(default=90.0, gt=0)
    hourly_rate_usd: float = Field(default=95.0, gt=0)
    horizon_years: float = Field(default=1.0, gt=0, le=10.0)
    hazard_rate_lambda: float = Field(default=0.25, gt=0, le=5.0)
    successor_annual_cost_usd: float = Field(default=60000.0, ge=0)
    fork_setup_hours: float = Field(default=120.0, gt=0)
    fork_annual_maintenance_usd: float = Field(default=85000.0, ge=0)
    monte_carlo_runs: int = Field(default=2000, ge=100, le=20000)
    seed: int = Field(default=42)
    override_affected_dependents: Optional[int] = Field(default=None, ge=0)


class AllocateApiRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    snapshot_id: str = Field(default="real-v2")
    budget_usd: float = Field(default=500000.0, gt=0)
    horizon_years: float = Field(default=1.0, gt=0, le=10.0)
    maintenance_reserve_min_usd: float = Field(default=35000.0, ge=0)
    planning_mode: Literal["observed_only", "hypothetical_planning"] = "observed_only"
    op_usd_scenario_rate: Optional[float] = Field(default=None, gt=0)
    default_kappa: float = Field(default=1.0, gt=0, le=10.0)
    default_lambda0: float = Field(default=0.25, gt=0, le=5.0)
    migration_hours_per_dependent: float = Field(default=40.0, gt=0)
    hourly_rate_usd: float = Field(default=95.0, gt=0)
    committee_proposal: Optional[dict[str, float]] = None
    seed: int = Field(default=42)


class GenerateReportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_id: str = Field(min_length=1)
    snapshot_id: str = Field(default="real-v2")
    include_simulation: bool = True
    simulation_seed: int = 42
    include_allocation: bool = False
    allocation_budget_usd: float = Field(default=250000.0, gt=0)
    allocation_planning_mode: Literal["observed_only", "hypothetical_planning"] = "observed_only"


class VerifyReportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    report: Optional[dict[str, Any]] = None
    report_id: Optional[str] = None
    expected_sha256: Optional[str] = None


class VerifySepoliaRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tx_hash: str = Field(min_length=10)
    project_id: Optional[str] = None
    project_name: Optional[str] = None
    source_flow: Literal["live_funding", "verify_transaction", "funding_advisor"] = "verify_transaction"


def create_app(database_url: str | None = None) -> FastAPI:
    app = FastAPI(
        title="STRATUM Economic Intelligence API",
        version="1.0.0",
        description=(
            "Unified backend for STRATUM PS-BLK-03: Money Tracker (F1), Evidence Verification (F2), "
            "Dependency Mapper (F3), Funding Gap Detector (F4), Failure Simulator (F5), "
            "Funding Advisor (F6), and Verifiable Evidence Reports."
        ),
    )

    cors_raw = os.environ.get("STRATUM_CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
    cors_origins = [o.strip() for o in cors_raw.split(",") if o.strip()]
    allow_all = "*" in cors_origins
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"] if allow_all else cors_origins,
        allow_credentials=not allow_all,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    state = StratumRuntimeState(database_url=database_url)
    app.state.stratum = state

    # --- Health & Readiness ---
    @app.get("/api/v1/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", "service": "stratum-api", "version": "1.0.0"}

    @app.get("/api/v1/ready")
    def ready() -> dict[str, Any]:
        db_ok = state.db.health_check()
        return {
            "status": "ready" if (db_ok and "real-v2" in state.bundles) else "degraded",
            "database_ok": db_ok,
            "snapshots_loaded": sorted(state.bundles.keys()),
            "joel_mapper_loaded": bool(state.joel_meta),
        }

    # --- Summary & Snapshots ---
    @app.get("/api/v1/summary")
    @app.get("/api/summary")
    def summary(snapshot_id: str = Query(default="real-v2")) -> dict[str, Any]:
        try:
            return state.get_summary(snapshot_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/v1/snapshots")
    def list_snapshots() -> dict[str, Any]:
        return {
            "snapshots": state.db.list_snapshots(),
            "active_default": "real-v2",
            "dependency_mapper_snapshot": state.joel_meta,
        }

    # --- F1: Money Tracker (Grants, Transfers, Traces, Projects) ---
    @app.get("/api/v1/grants")
    @app.get("/api/grants")
    def list_grants(
        snapshot_id: str = Query(default="real-v2"),
        search: str = Query(default=""),
        round_id: str = Query(default=""),
        limit: int = Query(default=100, ge=1, le=500),
        offset: int = Query(default=0, ge=0),
    ) -> dict[str, Any]:
        bundle = state.get_bundle(snapshot_id)
        ev_map = {e.evidence_id: e for e in bundle.evidence_index}
        q = search.strip().lower()
        rows = []
        for g in bundle.grants:
            if round_id and g.round_id != round_id:
                continue
            src = ev_map.get(g.evidence_ids[0]) if g.evidence_ids else None
            row = {
                "grant_id": g.grant_id,
                "program_id": g.program_id,
                "round_id": g.round_id,
                "recipient_id": g.recipient_id,
                "recipient": g.recipient_name_raw or g.recipient_id,
                "awarded_amount": g.awarded_amount,
                "paid_amount": g.paid_amount,
                "currency": g.currency,
                "status": g.status.value,
                "award_date": g.award_date.isoformat() if g.award_date else None,
                "payout_tx_hashes": g.payout_tx_hashes,
                "evidence_ids": g.evidence_ids,
                "source_url": src.source_url if src else None,
                "source_locator": src.record_locator if src else None,
            }
            if q and q not in (f"{row['grant_id']} {row['recipient']} {row['round_id']}").lower():
                continue
            rows.append(row)
        return {"total": len(rows), "items": rows[offset : offset + limit], "snapshot_id": snapshot_id}

    @app.get("/api/v1/transfers")
    @app.get("/api/transfers")
    def list_transfers(
        snapshot_id: str = Query(default="real-v2"),
        search: str = Query(default=""),
        currency: str = Query(default=""),
    ) -> dict[str, Any]:
        bundle = state.get_bundle(snapshot_id)
        q = search.strip().lower()
        rows = []
        for t in bundle.transfers:
            if currency and t.currency.lower() != currency.lower():
                continue
            d = t.model_dump(mode="json")
            d["explorer_url"] = f"https://explorer.optimism.io/tx/{t.tx_hash}"
            if q and q not in (f"{t.tx_hash} {t.from_address} {t.to_address} {t.currency}").lower():
                continue
            rows.append(d)
        return {"total": len(rows), "items": rows, "snapshot_id": snapshot_id}

    @app.get("/api/v1/traces")
    def list_traces(snapshot_id: str = Query(default="real-v2")) -> dict[str, Any]:
        bundle = state.get_bundle(snapshot_id)
        return {
            "snapshot_id": snapshot_id,
            "count": len(bundle.trace_examples),
            "traces": bundle.trace_examples,
            "edges": [e.model_dump(mode="json") for e in bundle.edges if e.relation.value in ("funds", "transfers_to", "owns")],
        }

    @app.get("/api/v1/traces/{grant_id:path}")
    def get_trace(grant_id: str, snapshot_id: str = Query(default="real-v2")) -> dict[str, Any]:
        idx = state.indices.get(snapshot_id)
        if idx is None:
            raise HTTPException(status_code=404, detail="Snapshot not found")
        res = get_grant_trace(idx, grant_id)
        if res.get("status") == "NOT_FOUND":
            raise HTTPException(status_code=404, detail=f"Grant {grant_id!r} not found")
        return res

    @app.get("/api/v1/projects")
    def list_projects(snapshot_id: str = Query(default="real-v2")) -> dict[str, Any]:
        bundle = state.get_bundle(snapshot_id)
        projects = [e.model_dump(mode="json") for e in bundle.entities if e.type.value == "project"]
        for p in projects:
            pid = p["id"]
            p["grants_count"] = sum(1 for g in bundle.grants if g.recipient_id == pid)
            p["ledger_entries"] = [
                le.model_dump(mode="json") for le in bundle.funding_ledger if le.project_id == pid
            ]
        return {"total": len(projects), "items": projects, "snapshot_id": snapshot_id}

    # --- F2: Evidence Verification ---
    @app.get("/api/v1/evidence")
    def list_evidence(
        snapshot_id: str = Query(default="real-v2"),
        source_type: str = Query(default=""),
        search: str = Query(default=""),
        limit: int = Query(default=100, ge=1, le=500),
        offset: int = Query(default=0, ge=0),
    ) -> dict[str, Any]:
        bundle = state.get_bundle(snapshot_id)
        q = search.strip().lower()
        rows = []
        for ev in bundle.evidence_index:
            if source_type and ev.source_type.value != source_type:
                continue
            d = ev.model_dump(mode="json")
            if q and q not in f"{ev.evidence_id} {ev.source_url} {ev.record_locator}".lower():
                continue
            rows.append(d)

        # Include persisted Sepolia TESTNET_DEMO evidence records (strictly labelled, separate from Optimism)
        for st in state.db.list_sepolia_transfers(limit=100):
            if source_type and source_type != "sepolia_testnet_demo":
                continue
            ev_row = {
                "evidence_id": st["evidence_id"],
                "source_type": "sepolia_testnet_demo",
                "source_url": st["explorer_url"],
                "retrieved_at": st["verified_at"],
                "raw_file_path": f"db://stratum_sepolia_testnet_transfers/{st['chain_tx_id']}",
                "sha256": st["evidence_sha256"],
                "raw_sha256": st["evidence_sha256"],
                "record_locator": f"TESTNET_DEMO · Sepolia Block {st.get('block_number')} · {st.get('value_eth')} SepoliaETH",
                "label": "TESTNET_DEMO",
                "notes": TESTNET_DISCLAIMER,
            }
            if q and q not in f"{ev_row['evidence_id']} {ev_row['source_url']} {ev_row['record_locator']} {st.get('project_name') or ''}".lower():
                continue
            rows.append(ev_row)

        return {
            "total": len(rows),
            "items": rows[offset : offset + limit],
            "snapshot_id": snapshot_id,
            "conflicts": bundle.conflicts,
            "integrity_notice": "SHA-256 hashes prove byte integrity relative to the frozen snapshot, never factual accuracy.",
        }

    @app.get("/api/v1/evidence/claim/{claim_id:path}")
    def lookup_claim_evidence(claim_id: str, snapshot_id: str = Query(default="real-v2")) -> dict[str, Any]:
        idx = state.indices.get(snapshot_id)
        if idx is None:
            raise HTTPException(status_code=404, detail="Snapshot not found")
        res = get_claim_evidence(idx, claim_id)
        if res.get("status") == "NOT_FOUND":
            raise HTTPException(status_code=404, detail=f"Claim {claim_id!r} not found")
        return res

    @app.get("/api/v1/evidence/{evidence_id:path}")
    def lookup_evidence(evidence_id: str, snapshot_id: str = Query(default="real-v2")) -> dict[str, Any]:
        if evidence_id.startswith("evidence:sepolia:"):
            tx_hash = evidence_id.split(":")[-1]
            rec = state.db.get_sepolia_transfer(tx_hash)
            if rec is None:
                raise HTTPException(status_code=404, detail=f"Sepolia evidence {evidence_id!r} not found")
            return {
                "status": "FOUND",
                "label": "TESTNET_DEMO",
                "evidence_id": rec["evidence_id"],
                "chain_tx_id": rec["chain_tx_id"],
                "evidence_sha256": rec["evidence_sha256"],
                "disclaimer": rec["disclaimer"],
                "verified_record": {k: v for k, v in rec.items() if k != "raw_evidence"},
                "raw_evidence": rec.get("raw_evidence"),
            }
        idx = state.indices.get(snapshot_id)
        if idx is None:
            raise HTTPException(status_code=404, detail="Snapshot not found")
        snap_root = REPO_ROOT / "data" / "snapshots" / snapshot_id
        res = get_evidence(idx, evidence_id, snapshot_root=snap_root if snap_root.is_dir() else None)
        if res.get("status") == "NOT_FOUND":
            raise HTTPException(status_code=404, detail=f"Evidence {evidence_id!r} not found")
        return res

    @app.post("/api/v1/evidence/verify-bundle")
    def verify_bundle(snapshot_id: str = Query(default="real-v2")) -> dict[str, Any]:
        bundle = state.get_bundle(snapshot_id)
        ok = verify_bundle_reproducibility_hash(bundle)
        return {
            "snapshot_id": snapshot_id,
            "reproducibility_sha256": bundle.reproducibility_sha256,
            "integrity_valid": ok,
            "verified_raw_files": state.validations[snapshot_id]["verified_files"],
            "integrity_notice": "A valid SHA-256 proves byte integrity since export; it does NOT prove factual accuracy.",
        }

    # --- F3: Dependency Mapper (Joel's 558-node occurrence-aware graph + Sneha's graph) ---
    @app.get("/api/v1/dependencies/graph")
    @app.get("/api/graph")
    def get_dependency_graph(
        source: Literal["joel", "member1"] = Query(default="joel"),
        snapshot_id: str = Query(default="real-v2"),
        search: str = Query(default=""),
        root_id: str = Query(default=""),
        max_nodes: int = Query(default=120, ge=10, le=600),
    ) -> dict[str, Any]:
        if source == "member1" or not state.joel_nodes:
            return {
                "source": "member1",
                "snapshot_id": snapshot_id,
                **state.member2_graphs[snapshot_id],
            }

        q = search.strip().lower()
        edges = state.joel_edges
        if root_id:
            joel_root = canonical_to_joel_id(root_id) if root_id.startswith("package:") else root_id
            edges = [e for e in edges if e.get("root_id") == joel_root]

        node_by_id = {n["id"]: n for n in state.joel_nodes}
        crit_by_id = {
            p["entity_id"]: p
            for p in state.joel_criticality.get("packages", [])
            if p.get("entity_id")
        }
        selected_ids: set[str] = set()
        if q:
            for n in state.joel_nodes:
                if q in n["id"].lower() or q in n.get("canonical_name", "").lower():
                    selected_ids.add(n["id"])
            # Include 1-hop neighbors of matched nodes
            neighbors: set[str] = set()
            for e in edges:
                if e["source_id"] in selected_ids or e["target_id"] in selected_ids:
                    neighbors.add(e["source_id"])
                    neighbors.add(e["target_id"])
            selected_ids |= neighbors
        elif root_id:
            for e in edges:
                selected_ids.add(e["source_id"])
                selected_ids.add(e["target_id"])
        else:
            # Top seeds + highest criticality nodes up to max_nodes
            ranked = sorted(
                state.joel_nodes,
                key=lambda n: (
                    0 if n.get("is_seed") else 1,
                    -(crit_by_id.get(n["id"], {}).get("normalized_criticality") or 0.0),
                    n["id"],
                ),
            )
            selected_ids = {n["id"] for n in ranked[:max_nodes]}

        if len(selected_ids) > max_nodes:
            ranked_sel = sorted(
                [node_by_id[i] for i in selected_ids if i in node_by_id],
                key=lambda n: (
                    0 if n.get("is_seed") else 1,
                    -(crit_by_id.get(n["id"], {}).get("normalized_criticality") or 0.0),
                ),
            )
            selected_ids = {n["id"] for n in ranked_sel[:max_nodes]}

        cy_nodes = []
        for nid in sorted(selected_ids):
            n = node_by_id.get(nid)
            if not n:
                continue
            cinfo = crit_by_id.get(nid, {})
            cy_nodes.append(
                {
                    "data": {
                        "id": joel_id_to_versioned_canonical(nid),
                        "joel_id": nid,
                        "label": f"{n['canonical_name']}@{n['version']}",
                        "name": n["canonical_name"],
                        "version": n["version"],
                        "is_seed": bool(n.get("is_seed")),
                        "resolution_tier": n.get("resolution_tier"),
                        "occurrences": n.get("installation_occurrences_count", 1),
                        "criticality_score": cinfo.get("normalized_criticality"),
                        "depth_weighted_dependents": cinfo.get("weighted_dependent_count"),
                        "repository": (n.get("repository") or {}).get("normalized_url"),
                    }
                }
            )

        seen_pairs: set[tuple[str, str, str]] = set()
        cy_edges = []
        for e in edges:
            if e["source_id"] in selected_ids and e["target_id"] in selected_ids:
                src_c = joel_id_to_versioned_canonical(e["source_id"])
                tgt_c = joel_id_to_versioned_canonical(e["target_id"])
                dtype = str(e.get("dependency_type", "REGULAR"))
                pair = (src_c, tgt_c, dtype)
                if pair in seen_pairs:
                    continue
                seen_pairs.add(pair)
                cy_edges.append(
                    {
                        "data": {
                            "id": f"{src_c}->{tgt_c}:{dtype}",
                            "source": src_c,
                            "target": tgt_c,
                            "dependency_type": dtype,
                            "requirement": e.get("requirement"),
                            "root_id": e.get("root_id"),
                        }
                    }
                )

        return {
            "source": "joel",
            "snapshot_id": state.joel_meta.get("snapshot_id"),
            "scope_disclaimer": state.joel_meta.get("scope_disclaimer"),
            "total_nodes_in_snapshot": state.joel_meta.get("node_count"),
            "total_root_context_edges": state.joel_meta.get("root_context_edge_count"),
            "returned_nodes": len(cy_nodes),
            "returned_edges": len(cy_edges),
            "elements": {"nodes": cy_nodes, "edges": cy_edges},
        }

    @app.get("/api/v1/dependencies/criticality")
    def get_criticality(
        search: str = Query(default=""),
        limit: int = Query(default=50, ge=1, le=600),
    ) -> dict[str, Any]:
        q = search.strip().lower()
        pkgs = state.joel_criticality.get("packages", [])
        gc_by_id = {
            r.get("entity_id") or r.get("package_id"): r.get("dependent_count")
            for r in state.joel_global_counts.get("records", [])
            if isinstance(r, dict) and (r.get("entity_id") or r.get("package_id"))
        }
        items = []
        for p in pkgs:
            pid = p["entity_id"]
            if q and q not in pid.lower():
                continue
            items.append(
                {
                    **p,
                    "package_id": pid,
                    "criticality_score": p.get("normalized_criticality"),
                    "canonical_package_id": joel_id_to_versioned_canonical(pid),
                    "family_package_id": joel_id_to_family_canonical(pid),
                    "global_v3alpha_dependent_count": gc_by_id.get(pid),
                }
            )
        items.sort(key=lambda r: (-(r.get("criticality_score") or 0.0), r["package_id"]))
        return {
            "snapshot_id": state.joel_meta.get("snapshot_id"),
            "d_max": state.joel_criticality.get("d_max"),
            "scope_disclaimer": state.joel_meta.get("scope_disclaimer"),
            "total": len(items),
            "items": items[:limit],
        }

    @app.get("/api/v1/dependencies/blast-radius")
    @app.get("/api/blast-radius")
    def get_blast_radius(
        package_id: str = Query(alias="package_id", default=""),
        id_fallback: str = Query(alias="id", default=""),
        snapshot_id: str = Query(default="real-v2"),
    ) -> dict[str, Any]:
        target = package_id or id_fallback
        if not target:
            raise HTTPException(status_code=400, detail="Query parameter 'package_id' or 'id' is required")

        # Try Joel's occurrence-aware blast radius first (supports npm:name@ver or package:npm:name@ver)
        joel_id = canonical_to_joel_id(target) if target.startswith("package:") else target
        for item in state.joel_blast_radius.get("targets", []):
            tid = item.get("target_entity_id", "")
            if tid == joel_id or (tid and joel_id_to_family_canonical(tid) == target):
                return {
                    "source": "joel_occurrence_aware",
                    "snapshot_id": state.joel_meta.get("snapshot_id"),
                    "total_affected_identities": item.get("unique_total_dependent_count", 0),
                    **item,
                }

        # Fallback to Sneha's Member 2 blast radius
        fam_id = joel_id_to_family_canonical(target) if ":" in target else target
        if fam_id in state.blasts.get(snapshot_id, {}):
            return {
                "source": "member2_risk",
                "snapshot_id": snapshot_id,
                **state.blasts[snapshot_id][fam_id],
            }
        raise HTTPException(status_code=404, detail=f"No blast radius found for {target!r}")

    @app.get("/api/v1/dependencies/repositories")
    def get_repositories(search: str = Query(default=""), limit: int = Query(default=100, ge=1, le=600)) -> dict[str, Any]:
        q = search.strip().lower()
        mappings = state.joel_repo_mappings.get("mappings", [])
        filtered = [m for m in mappings if not q or q in str(m.get("package_id", "")).lower() or q in str(m.get("normalized_url", "")).lower()]
        return {
            "snapshot_id": state.joel_meta.get("snapshot_id"),
            "total": len(filtered),
            "items": filtered[:limit],
        }

    # --- F4: Packages, Economic Risk & Funding Gap Detector ---
    @app.get("/api/v1/packages")
    @app.get("/api/packages")
    def list_packages(
        snapshot_id: str = Query(default="real-v2"),
        search: str = Query(default=""),
        excluded_only: Optional[bool] = Query(default=None),
    ) -> dict[str, Any]:
        rows = state.risk_records.get(snapshot_id, [])
        q = search.strip().lower()
        filtered = []
        for r in rows:
            if excluded_only is not None and bool(r.get("excluded_from_ranking")) != excluded_only:
                continue
            if q and q not in r["package_id"].lower():
                continue
            filtered.append(r)
        return {"total": len(filtered), "items": filtered, "snapshot_id": snapshot_id}

    @app.get("/api/v1/packages/{package_id:path}")
    def get_package_detail(package_id: str, snapshot_id: str = Query(default="real-v2")) -> dict[str, Any]:
        fam = joel_id_to_family_canonical(package_id) if ":" in package_id else package_id
        for r in state.risk_records.get(snapshot_id, []):
            if r["package_id"] == package_id or r["package_id"] == fam:
                return {
                    "snapshot_id": snapshot_id,
                    "risk_record": r,
                    "blast_radius": state.blasts.get(snapshot_id, {}).get(r["package_id"]),
                }
        raise HTTPException(status_code=404, detail=f"Package {package_id!r} not found in {snapshot_id!r}")

    @app.get("/api/v1/risk")
    def get_risk(snapshot_id: str = Query(default="real-v2")) -> dict[str, Any]:
        return {
            "snapshot_id": snapshot_id,
            "excluded_count": state.risk_excluded_counts.get(snapshot_id, 0),
            "records": state.risk_records.get(snapshot_id, []),
        }

    @app.post("/api/v1/risk/evaluate")
    def evaluate_risk(req: RiskEvaluateRequest) -> dict[str, Any]:
        fx: dict[str, tuple[float, float]] | None = None
        if req.op_usd_low is not None and req.op_usd_high is not None:
            if req.op_usd_low > req.op_usd_high:
                raise HTTPException(status_code=422, detail="op_usd_low must be <= op_usd_high")
            fx = {"OP": (req.op_usd_low, req.op_usd_high), "OPx": (req.op_usd_low, req.op_usd_high)}
        return state.evaluate_custom_risk(
            snapshot_id=req.snapshot_id,
            hours_low=req.hours_low,
            hours_high=req.hours_high,
            hourly_rate_usd_low=req.hourly_rate_usd_low,
            hourly_rate_usd_high=req.hourly_rate_usd_high,
            depth_decay=req.depth_decay,
            fx_rates_to_usd=fx,
        )

    # --- F5: Failure Simulator ---
    @app.post("/api/v1/simulate")
    def run_simulation(req: SimulateApiRequest) -> dict[str, Any]:
        fam = joel_id_to_family_canonical(req.package_id) if ":" in req.package_id else req.package_id
        # Pull real affected dependents from Joel's 558-node blast radius or Sneha's blast radius
        affected_ids: list[str] = []
        direct_cnt = 0
        trans_cnt = 0

        joel_id = canonical_to_joel_id(req.package_id) if req.package_id.startswith("package:") else req.package_id
        for item in state.joel_blast_radius.get("targets", []):
            tid = item.get("target_entity_id", "")
            if tid == joel_id or (tid and joel_id_to_family_canonical(tid) == fam):
                affected_ids = [
                    joel_id_to_versioned_canonical(x["entity_id"] if isinstance(x, dict) else str(x))
                    for x in item.get("affected_identities", [])
                ]
                direct_cnt = int(item.get("direct_dependent_count", 0))
                trans_cnt = int(item.get("indirect_only_dependent_count", 0))
                break

        if not affected_ids and fam in state.blasts.get(req.snapshot_id, {}):
            b = state.blasts[req.snapshot_id][fam]
            affected_ids = [d["package_id"] for d in b.get("dependents", [])]
            direct_cnt = sum(1 for d in b.get("dependents", []) if d.get("min_depth") == 1)
            trans_cnt = max(0, len(affected_ids) - direct_cnt)

        affected_count = (
            req.override_affected_dependents
            if req.override_affected_dependents is not None
            else len(affected_ids)
        )

        # Lookup real current funding (remains None if UNKNOWN — never treated as 0!)
        current_funding: float | None = None
        for r in state.risk_records.get(req.snapshot_id, []):
            if r["package_id"] == fam:
                af = r.get("attributed_funding_usd") or {}
                if af.get("value_low") is not None:
                    current_funding = float(af["value_low"])
                break

        sim_req = SimulationRequest(
            package_id=req.package_id,
            canonical_name=req.package_id.replace("package:npm:", ""),
            affected_dependents_count=affected_count,
            direct_dependents_count=direct_cnt if req.override_affected_dependents is None else affected_count,
            transitive_dependents_count=trans_cnt if req.override_affected_dependents is None else 0,
            affected_package_ids=affected_ids,
            current_annual_funding_usd=current_funding,
            migration_hours_low=req.migration_hours_low,
            migration_hours_expected=req.migration_hours_expected,
            migration_hours_high=req.migration_hours_high,
            hourly_rate_usd=req.hourly_rate_usd,
            horizon_years=req.horizon_years,
            hazard_rate_lambda=req.hazard_rate_lambda,
            successor_annual_cost_usd=req.successor_annual_cost_usd,
            fork_setup_hours=req.fork_setup_hours,
            fork_annual_maintenance_usd=req.fork_annual_maintenance_usd,
            monte_carlo_runs=req.monte_carlo_runs,
            seed=req.seed,
            snapshot_id=req.snapshot_id,
        )
        result = run_maintainer_loss_simulation(sim_req).model_dump(mode="json")
        run_id = f"sim-{req.seed}-{uuid.uuid4().hex[:8]}"
        state.db.save_simulation_run(run_id, result)
        result["run_id"] = run_id
        return result

    # --- F6: Capital Allocation Advisor ---
    @app.post("/api/v1/allocate")
    def run_allocation(req: AllocateApiRequest) -> dict[str, Any]:
        records = state.risk_records.get(req.snapshot_id, [])
        bundle = state.get_bundle(req.snapshot_id)
        fin_by_fam: dict[str, dict[str, Any]] = {}
        for fi in bundle.funding_inputs:
            fam = joel_id_to_family_canonical(fi.package_id)
            fin_by_fam[fam] = fi.model_dump(mode="json")

        # Lookup Joel blast counts by family for realistic migration exposure
        joel_dep_counts: dict[str, int] = {}
        for item in state.joel_blast_radius.get("targets", []):
            tid = item.get("target_entity_id", "")
            if not tid:
                continue
            fam = joel_id_to_family_canonical(tid)
            joel_dep_counts[fam] = max(
                joel_dep_counts.get(fam, 0),
                int(item.get("unique_total_dependent_count", 0)),
            )

        candidates: list[AllocationCandidate] = []
        for rec in records:
            pid = rec["package_id"]
            m_usd = rec.get("maintenance_requirement_usd") or {}
            m_low = m_usd.get("value_low")
            m_high = m_usd.get("value_high")
            m_mid = round((float(m_low) + float(m_high)) / 2.0, 2) if (m_low is not None and m_high is not None) else None

            dep_count = max(
                joel_dep_counts.get(pid, 0),
                int(rec.get("total_unique_dependents") or 0),
                1,
            )
            mig_cost = round(dep_count * req.migration_hours_per_dependent * req.hourly_rate_usd, 2)

            # Determine current funding A_i without ever fabricating observed data
            current_funding: float | None = None
            is_hypo = False
            fi = fin_by_fam.get(pid)
            if fi and fi.get("known_attributed_amount") is not None and req.op_usd_scenario_rate is not None:
                current_funding = round(float(fi["known_attributed_amount"]) * req.op_usd_scenario_rate, 2)
                is_hypo = True
            elif req.planning_mode == "hypothetical_planning":
                # Explicitly labelled hypothetical planning baseline (0 observed funding assumed for planning simulation only)
                current_funding = 0.0
                is_hypo = True

            bus = rec.get("bus_factor_proxy")
            lam0 = min(1.5, req.default_lambda0 * (1.5 if bus == 1 else 1.0))

            candidates.append(
                AllocationCandidate(
                    package_id=pid,
                    canonical_name=pid.replace("package:npm:", ""),
                    maintenance_requirement_usd=m_mid,
                    current_funding_usd=current_funding,
                    migration_cost_usd=mig_cost,
                    base_hazard_lambda0=lam0,
                    responsiveness_kappa=req.default_kappa,
                    criticality=(rec.get("criticality") or {}).get("value_low"),
                    bus_factor_proxy=bus,
                    is_hypothetical_funding=is_hypo,
                    evidence_ids=[e.get("ref_id") for e in rec.get("evidence_refs", []) if e.get("ref_id")][:5],
                )
            )

        alloc_req = AllocationRequest(
            budget_usd=req.budget_usd,
            horizon_years=req.horizon_years,
            maintenance_reserve_min_usd=req.maintenance_reserve_min_usd,
            planning_mode=req.planning_mode,
            candidates=candidates,
            committee_proposal=req.committee_proposal,
            snapshot_id=req.snapshot_id,
            seed=req.seed,
        )
        result = optimize_capital_allocation(alloc_req).model_dump(mode="json")
        run_id = f"alloc-{req.seed}-{uuid.uuid4().hex[:8]}"
        state.db.save_allocation_run(run_id, result)
        result["run_id"] = run_id
        return result

    # --- Phase 6: Reports & Fingerprint Verification ---
    @app.post("/api/v1/reports")
    def create_report(req: GenerateReportRequest) -> dict[str, Any]:
        bundle = state.get_bundle(req.snapshot_id)
        fam = joel_id_to_family_canonical(req.target_id) if ":" in req.target_id else req.target_id
        risk_rec = next((r for r in state.risk_records[req.snapshot_id] if r["package_id"] == fam or r["package_id"] == req.target_id), None)
        if risk_rec is None:
            raise HTTPException(status_code=404, detail=f"Target {req.target_id!r} not found in {req.snapshot_id!r}")

        matching_fi = next(
            (fi for fi in bundle.funding_inputs if joel_id_to_family_canonical(fi.package_id) == fam),
            None,
        )
        ev_map = {e.evidence_id: e.model_dump(mode="json") for e in bundle.evidence_index}
        citations = []
        seen_eids: set[str] = set()
        for ref in risk_rec.get("evidence_refs", []):
            eid = ref.get("ref_id")
            if eid and eid in ev_map and eid not in seen_eids:
                seen_eids.add(eid)
                citations.append(ev_map[eid])
        if matching_fi:
            for eid in matching_fi.evidence_ids:
                if eid in ev_map and eid not in seen_eids:
                    seen_eids.add(eid)
                    citations.append(ev_map[eid])

        sim_out = None
        if req.include_simulation:
            sim_out = run_simulation(
                SimulateApiRequest(
                    package_id=risk_rec["package_id"],
                    snapshot_id=req.snapshot_id,
                    seed=req.simulation_seed,
                )
            )

        alloc_out = None
        if req.include_allocation:
            alloc_out = run_allocation(
                AllocateApiRequest(
                    snapshot_id=req.snapshot_id,
                    budget_usd=req.allocation_budget_usd,
                    planning_mode=req.allocation_planning_mode,
                )
            )

        m_req = risk_rec.get("maintenance_requirement_usd") or {}
        m_str = (
            f"${m_req['value_low']:,.0f}–${m_req['value_high']:,.0f} USD/yr"
            if m_req.get("value_low") is not None
            else "Unknown"
        )
        cov = risk_rec.get("funding_coverage") or {}
        cov_str = (
            f"{cov['value_low']:.2f}–{cov['value_high']:.2f}"
            if cov.get("value_low") is not None
            else "Unknown / Insufficient Data"
        )

        # Attach persisted Sepolia TESTNET_DEMO transfers separately (never mixed into real Optimism funding)
        sepolia_txs = [
            {k: v for k, v in st.items() if k != "raw_evidence"}
            for st in state.db.list_sepolia_transfers(limit=25)
        ]

        report = build_evidence_report(
            target_id=risk_rec["package_id"],
            target_name=risk_rec["package_id"].replace("package:npm:", ""),
            snapshot_id=req.snapshot_id,
            dataset_status=bundle.dataset_status.value,
            method_versions={
                "evidence": bundle.method_version,
                "risk": "risk-v1",
                "dependency_mapper": str(state.joel_meta.get("method_version", "dep-mapper-v0.2.0")),
                "simulation": "simulation-v1.0.0",
                "allocation": "allocation-v1.0.0",
            },
            funding_history={
                "grant_count": len(bundle.grants),
                "transfer_count": len(bundle.transfers),
                "known_attributed_amount": matching_fi.known_attributed_amount if matching_fi else None,
                "funding_status": matching_fi.status.value if matching_fi else "UNKNOWN",
            },
            criticality_and_blast={
                "criticality": (risk_rec.get("criticality") or {}).get("value_low"),
                "observed_dependents": risk_rec.get("total_unique_dependents"),
                "global_dependent_count": None,
            },
            maintenance_and_gaps={
                "bus_factor_proxy": risk_rec.get("bus_factor_proxy"),
                "concentration_r": risk_rec.get("concentration_r"),
                "maintenance_requirement_usd": m_str,
                "funding_coverage": cov_str,
                "ranking_status": (
                    "Excluded: " + "; ".join(risk_rec.get("exclusion_reasons") or [])
                    if risk_rec.get("excluded_from_ranking")
                    else "Eligible"
                ),
            },
            simulation_result=sim_out,
            allocation_result=alloc_out,
            evidence_citations=citations,
            sepolia_testnet_transfers=sepolia_txs,
            limitations=bundle.limitations,
        )
        state.db.save_report(report)
        return report

    @app.get("/api/v1/reports")
    def list_reports() -> dict[str, Any]:
        return {"items": state.db.list_reports()}

    @app.get("/api/v1/reports/{report_id}")
    def download_report(
        report_id: str,
        format: Literal["json", "html", "pdf"] = Query(default="json"),
    ) -> Any:
        report = state.db.get_report(report_id)
        if report is None:
            raise HTTPException(status_code=404, detail=f"Report {report_id!r} not found")
        if format == "html":
            return Response(
                content=render_report_html(report),
                media_type="text/html; charset=utf-8",
                headers={"Content-Disposition": f'inline; filename="{report_id}.html"'},
            )
        if format == "pdf":
            pdf_bytes = render_report_pdf(report)
            return Response(
                content=pdf_bytes,
                media_type="application/pdf",
                headers={"Content-Disposition": f'attachment; filename="{report_id}.pdf"'},
            )
        return report

    @app.post("/api/v1/reports/verify")
    def verify_report(req: VerifyReportRequest) -> dict[str, Any]:
        payload = req.report
        if payload is None and req.report_id:
            payload = state.db.get_report(req.report_id)
            if payload is None:
                raise HTTPException(status_code=404, detail=f"Report {req.report_id!r} not found")
        if payload is None:
            raise HTTPException(status_code=400, detail="Provide either 'report' JSON payload or 'report_id'")
        return verify_report_fingerprint(payload, expected_sha256=req.expected_sha256)

    # --- Ethereum Sepolia Testnet Verification & Persistence (TESTNET_DEMO ONLY) ---
    @app.post("/api/v1/sepolia/verify")
    def verify_sepolia_tx(req: VerifySepoliaRequest) -> dict[str, Any]:
        try:
            record = verify_sepolia_transaction(
                req.tx_hash,
                project_id=req.project_id,
                project_name=req.project_name,
                source_flow=req.source_flow,
            )
        except SepoliaVerificationError as exc:
            raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
        state.db.save_sepolia_transfer(record)
        return record

    @app.get("/api/v1/sepolia/transfers")
    def list_sepolia_transfers(
        project_id: Optional[str] = Query(default=None),
        limit: int = Query(default=100, ge=1, le=500),
    ) -> dict[str, Any]:
        rows = state.db.list_sepolia_transfers(limit=limit, project_id=project_id)
        sanitized = [{k: v for k, v in r.items() if k != "raw_evidence"} for r in rows]
        return {
            "chain": "ethereum-sepolia",
            "chain_id": SEPOLIA_CHAIN_ID,
            "label": "TESTNET_DEMO",
            "disclaimer": TESTNET_DISCLAIMER,
            "total": len(sanitized),
            "items": sanitized,
        }

    @app.get("/api/v1/sepolia/transfers/{tx_hash}")
    def get_sepolia_transfer(tx_hash: str) -> dict[str, Any]:
        rec = state.db.get_sepolia_transfer(tx_hash)
        if rec is None:
            raise HTTPException(status_code=404, detail=f"Sepolia transfer {tx_hash!r} not found")
        return rec

    # --- Protected Admin Refresh ---
    @app.post("/api/v1/admin/refresh")
    def admin_refresh(x_admin_token: Optional[str] = Header(default=None)) -> dict[str, Any]:
        expected = os.environ.get("STRATUM_ADMIN_TOKEN", "").strip()
        if not expected:
            raise HTTPException(
                status_code=403,
                detail="Admin refresh is disabled until STRATUM_ADMIN_TOKEN is configured.",
            )
        if x_admin_token != expected:
            raise HTTPException(status_code=401, detail="Invalid or missing X-Admin-Token header")
        reloaded = state.reload()
        return {"status": "reloaded", **reloaded}

    return app


app = create_app()
