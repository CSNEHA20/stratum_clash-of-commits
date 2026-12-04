"""Deterministic JSON export writers and Member 3/4 integration payloads."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from risk.graph.builder import DependencyGraph, export_graph_json
from risk.schemas import BlastRadiusReport, RiskExportBundle


def _dump_json(path: Path, data: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8")
    return path


def build_member3_simulation_inputs(bundle: RiskExportBundle) -> dict[str, Any]:
    """Build Member 3 handoff payload (unique dependent IDs and risk intervals)."""
    return {
        "schema_version": bundle.schema_version,
        "method_version": bundle.method_version,
        "snapshot_id": bundle.snapshot_id,
        "as_of": bundle.as_of.isoformat(),
        "is_synthetic": bundle.is_synthetic,
        "export_sha256": bundle.export_sha256,
        "packages": [
            {
                "package_id": rec.package_id,
                "repo_id": rec.repo_id,
                "affected_package_ids": rec.affected_package_ids,
                "total_unique_dependents": rec.total_unique_dependents,
                "criticality": rec.criticality.model_dump(mode="json"),
                "bus_factor_proxy": rec.bus_factor_proxy,
                "maintenance_requirement_usd": rec.maintenance_requirement_usd.model_dump(mode="json"),
                "attributed_funding_usd": rec.attributed_funding_usd.model_dump(mode="json"),
                "funding_coverage": rec.funding_coverage.model_dump(mode="json"),
                "funding_gap_usd": rec.funding_gap_usd.model_dump(mode="json"),
                "scenario_exposure": rec.scenario_exposure.model_dump(mode="json")
                if rec.scenario_exposure
                else None,
                "excluded_from_ranking": rec.excluded_from_ranking,
                "exclusion_reasons": rec.exclusion_reasons,
                "inputs_hash": rec.inputs_hash,
            }
            for rec in sorted(bundle.records, key=lambda r: r.package_id)
        ],
    }


def write_risk_outputs(
    *,
    output_dir: Path,
    dep_graph: DependencyGraph,
    bundle: RiskExportBundle,
    blast_reports: dict[str, BlastRadiusReport],
) -> dict[str, Path]:
    """Write deterministic graph, risk, blast-radius, and Member 3/4 handoff files."""
    graph_path = _dump_json(output_dir / "dependency_graph.json", export_graph_json(dep_graph))
    risk_path = _dump_json(output_dir / "risk_records.json", bundle.model_dump(mode="json"))
    blast_path = _dump_json(
        output_dir / "blast_radius.json",
        {
            "snapshot_id": bundle.snapshot_id,
            "is_synthetic": bundle.is_synthetic,
            "reports": {k: blast_reports[k].model_dump(mode="json") for k in sorted(blast_reports)},
        },
    )
    m3_path = _dump_json(output_dir / "member3_simulation_inputs.json", build_member3_simulation_inputs(bundle))
    return {
        "dependency_graph": graph_path,
        "risk_records": risk_path,
        "blast_radius": blast_path,
        "member3_simulation_inputs": m3_path,
    }
