"""Unified thread-safe application state loader combining:
- Member 1 frozen real snapshots (`real-v2` primary, `demo-v1` historical v1 reference)
- Member 2 Sneha economic risk engine wired with real GitHub activity observations
- Joel's 558-node / 1,609-edge occurrence-aware dependency mapper (`snapshot-20261204T151000Z`)
- SQLAlchemy persistence (`StratumDatabase`)
"""

from __future__ import annotations

import json
import os
import tempfile
import threading
from pathlib import Path
from typing import Any

from evidence.export import load_bundle
from evidence.models import EvidenceBundle
from evidence.release_validation import validate_real_release_paths
from evidence.trace import EvidenceLookupIndex, get_claim_evidence, get_evidence, get_grant_trace
from risk.activity_adapter import extract_activities_from_member1_snapshot
from risk.engine import evaluate_from_member1_risk_inputs
from risk.graph.builder import export_graph_json
from risk.mapper_adapter import (
    canonical_to_joel_id,
    ensure_joel_snapshot_extracted,
    joel_id_to_family_canonical,
    joel_id_to_versioned_canonical,
    load_joel_snapshot_as_graph_snapshot,
)
from risk.schemas import RiskModelAssumptions

from api.db import StratumDatabase

REPO_ROOT = Path(__file__).resolve().parents[1]
JOEL_TAR_PATH = REPO_ROOT / "risk" / "data" / "bundles" / "snapshot-20261204T151000Z.tar.gz"
JOEL_SNAP_DIR = (
    Path(tempfile.gettempdir()) / "stratum_snapshots" / "snapshot-20261204T151000Z"
    if os.environ.get("VERCEL")
    else REPO_ROOT / "risk" / "data" / "snapshots" / "snapshot-20261204T151000Z"
)


class StratumRuntimeState:
    """Thread-safe container holding validated real snapshots and derived risk/graph indices."""

    def __init__(self, database_url: str | None = None) -> None:
        self._lock = threading.RLock()
        self.db = StratumDatabase(database_url=database_url)
        self.bundles: dict[str, EvidenceBundle] = {}
        self.indices: dict[str, EvidenceLookupIndex] = {}
        self.validations: dict[str, dict[str, Any]] = {}
        self.activities: dict[str, dict[str, Any]] = {}
        self.risk_records: dict[str, list[dict[str, Any]]] = {}
        self.risk_excluded_counts: dict[str, int] = {}
        self.blasts: dict[str, dict[str, dict[str, Any]]] = {}
        self.member2_graphs: dict[str, dict[str, Any]] = {}
        self.joel_snapshot_dir: Path | None = None
        self.joel_meta: dict[str, Any] = {}
        self.joel_nodes: list[dict[str, Any]] = []
        self.joel_edges: list[dict[str, Any]] = []
        self.joel_criticality: dict[str, Any] = {}
        self.joel_blast_radius: dict[str, Any] = {}
        self.joel_repo_mappings: dict[str, Any] = {}
        self.joel_global_counts: dict[str, Any] = {}
        self.joel_cytoscape: dict[str, Any] = {}
        self.reload()

    def _load_member1_snapshot(self, snapshot_id: str) -> None:
        bundle_path = REPO_ROOT / "data" / "processed" / snapshot_id / "bundle.json"
        snap_root = REPO_ROOT / "data" / "snapshots" / snapshot_id
        risk_inputs_path = REPO_ROOT / "data" / "processed" / snapshot_id / "member2_risk_inputs.json"
        if not bundle_path.is_file():
            return

        validation = validate_real_release_paths(bundle_path, snap_root)
        bundle = load_bundle(bundle_path)
        idx = EvidenceLookupIndex(bundle)

        activities = extract_activities_from_member1_snapshot(
            snapshot_dir=REPO_ROOT / "data" / "snapshots",
            snapshot_id=snapshot_id,
            member2_risk_inputs_path=risk_inputs_path,
        )
        _, dep_graph, risk_bundle, blast_reports = evaluate_from_member1_risk_inputs(
            risk_inputs_path,
            activities_by_package=activities,
        )

        ev_map = {e.evidence_id: e for e in bundle.evidence_index}
        pkg_rows = [r.model_dump(mode="json") for r in risk_bundle.records]
        for row in pkg_rows:
            for ref in row.get("evidence_refs", []):
                observed = ev_map.get(ref.get("ref_id"))
                if observed:
                    ref["source_url"] = observed.source_url
                    ref["fetched_at"] = observed.fetched_at.isoformat()
                    ref["response_hash"] = observed.raw_sha256

        self.bundles[snapshot_id] = bundle
        self.indices[snapshot_id] = idx
        self.validations[snapshot_id] = validation
        self.activities[snapshot_id] = activities
        self.risk_records[snapshot_id] = pkg_rows
        self.risk_excluded_counts[snapshot_id] = len(risk_bundle.excluded_packages)
        self.blasts[snapshot_id] = {k: v.model_dump(mode="json") for k, v in blast_reports.items()}
        self.member2_graphs[snapshot_id] = export_graph_json(dep_graph)

        self.db.upsert_snapshot(
            snapshot_id=snapshot_id,
            dataset_status=bundle.dataset_status.value,
            method_version=bundle.method_version,
            bundle_sha256=bundle.reproducibility_sha256 or "",
            summary={
                "as_of": bundle.as_of.isoformat(),
                "grants": len(bundle.grants),
                "transfers": len(bundle.transfers),
                "packages": len(pkg_rows),
                "evidence": len(bundle.evidence_index),
                "failed_captures": validation["non_success_entries"],
            },
        )

    def _load_joel_mapper_snapshot(self) -> None:
        if not JOEL_TAR_PATH.is_file():
            return
        snap_dir = ensure_joel_snapshot_extracted(JOEL_TAR_PATH, JOEL_SNAP_DIR)
        self.joel_snapshot_dir = snap_dir
        _, meta = load_joel_snapshot_as_graph_snapshot(snap_dir)
        self.joel_meta = meta

        nodes_doc = json.loads((snap_dir / "nodes.json").read_text(encoding="utf-8"))
        edges_doc = json.loads((snap_dir / "edges.json").read_text(encoding="utf-8"))
        self.joel_nodes = nodes_doc["nodes"] if isinstance(nodes_doc, dict) else nodes_doc
        self.joel_edges = edges_doc["edges"] if isinstance(edges_doc, dict) else edges_doc

        for attr, fname in (
            ("joel_criticality", "criticality.json"),
            ("joel_blast_radius", "blast_radius.json"),
            ("joel_repo_mappings", "package_repository_mapping.json"),
            ("joel_global_counts", "global_counts.json"),
            ("joel_cytoscape", "cytoscape_elements.json"),
        ):
            fpath = snap_dir / fname
            if fpath.is_file():
                setattr(self, attr, json.loads(fpath.read_text(encoding="utf-8")))

        self.db.upsert_snapshot(
            snapshot_id=meta["snapshot_id"],
            dataset_status="REAL",
            method_version=str(meta.get("method_version", "dep-mapper-v0.2.0")),
            bundle_sha256=self.joel_meta.get("snapshot_hash", "0" * 64)[:64],
            summary={
                "nodes": meta["node_count"],
                "root_context_edges": meta["root_context_edge_count"],
                "unique_edges": meta["unique_scoped_edge_count"],
                "evidence_count": meta["evidence_count"],
            },
        )

    def reload(self) -> dict[str, Any]:
        with self._lock:
            for sid in ("real-v2", "demo-v1"):
                self._load_member1_snapshot(sid)
            self._load_joel_mapper_snapshot()
            return {
                "loaded_member1_snapshots": sorted(self.bundles.keys()),
                "joel_snapshot_id": self.joel_meta.get("snapshot_id"),
            }

    def get_bundle(self, snapshot_id: str = "real-v2") -> EvidenceBundle:
        if snapshot_id not in self.bundles:
            raise KeyError(f"Unknown snapshot_id: {snapshot_id!r}")
        return self.bundles[snapshot_id]

    def evaluate_custom_risk(
        self,
        *,
        snapshot_id: str = "real-v2",
        hours_low: float = 80.0,
        hours_high: float = 400.0,
        hourly_rate_usd_low: float = 75.0,
        hourly_rate_usd_high: float = 150.0,
        depth_decay: float = 0.5,
        fx_rates_to_usd: dict[str, tuple[float, float]] | None = None,
    ) -> dict[str, Any]:
        risk_inputs_path = REPO_ROOT / "data" / "processed" / snapshot_id / "member2_risk_inputs.json"
        assumptions = RiskModelAssumptions(
            assumption_id="user-interactive-scenario",
            depth_decay=depth_decay,
            hours_low=hours_low,
            hours_high=hours_high,
            hourly_rate_usd_low=hourly_rate_usd_low,
            hourly_rate_usd_high=hourly_rate_usd_high,
            rationale="User-configured interactive scenario parameters via STRATUM API.",
            is_scenario=True,
        )
        _, _, risk_bundle, _ = evaluate_from_member1_risk_inputs(
            risk_inputs_path,
            activities_by_package=self.activities.get(snapshot_id),
            assumptions=assumptions,
            fx_rates_to_usd=fx_rates_to_usd,
        )
        return risk_bundle.model_dump(mode="json")

    def get_summary(self, snapshot_id: str = "real-v2") -> dict[str, Any]:
        bundle = self.get_bundle(snapshot_id)
        validation = self.validations[snapshot_id]
        return {
            "snapshot_id": bundle.snapshot_id,
            "as_of": bundle.as_of.isoformat(),
            "method_version": bundle.method_version,
            "dataset_status": bundle.dataset_status.value,
            "reproducibility_sha256": bundle.reproducibility_sha256,
            "grant_count": len(bundle.grants),
            "transfer_count": len(bundle.transfers),
            "package_count": len(self.risk_records[snapshot_id]),
            "evidence_count": len(bundle.evidence_index),
            "edge_count": len(bundle.edges),
            "conflict_count": len(bundle.conflicts),
            "failed_captures": validation["non_success_entries"],
            "risk_excluded_count": self.risk_excluded_counts[snapshot_id],
            "source_completeness": bundle.source_completeness,
            "limitations": bundle.limitations,
            "dependency_mapper": {
                "snapshot_id": self.joel_meta.get("snapshot_id"),
                "node_count": self.joel_meta.get("node_count", 0),
                "root_context_edge_count": self.joel_meta.get("root_context_edge_count", 0),
                "unique_scoped_edge_count": self.joel_meta.get("unique_scoped_edge_count", 0),
                "evidence_count": self.joel_meta.get("evidence_count", 0),
                "scope_disclaimer": self.joel_meta.get("scope_disclaimer"),
            },
        }
