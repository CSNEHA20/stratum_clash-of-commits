"""CLI entry point (`stratum-risk`) for Member 2 dependency and risk exports."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Optional

from risk.clients.npm_depsdev import snapshot_from_member1_risk_inputs
from risk.engine import evaluate_from_member1_risk_inputs
from risk.export import write_risk_outputs
from risk.graph.builder import build_dependency_graph
from risk.graph.criticality import compute_blast_radius


def _parse_fx_pairs(pairs: list[str]) -> dict[str, tuple[float, float]]:
    rates: dict[str, tuple[float, float]] = {}
    for raw in pairs:
        if "=" not in raw or "," not in raw:
            raise ValueError(f"Expected CCY=low,high FX specification, got {raw!r}")
        ccy, bounds = raw.split("=", 1)
        low_s, high_s = bounds.split(",", 1)
        rates[ccy.strip()] = (float(low_s), float(high_s))
    return rates


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="stratum-risk", description="STRATUM Member 2 Risk & Graph CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    run_p = sub.add_parser("run", help="Run risk pipeline from Member 1 member2_risk_inputs.json")
    run_p.add_argument("--risk-inputs", type=Path, required=True, help="Path to member2_risk_inputs.json")
    run_p.add_argument("--output-dir", type=Path, required=True, help="Directory for JSON exports")
    run_p.add_argument(
        "--fx",
        action="append",
        default=[],
        help="Optional explicit FX rate bounds to USD, e.g. --fx OP=1.5,2.0",
    )

    blast_p = sub.add_parser("blast-radius", help="Inspect blast radius for one canonical package ID")
    blast_p.add_argument("--risk-inputs", type=Path, required=True, help="Path to member2_risk_inputs.json")
    blast_p.add_argument("--package", required=True, help="Canonical package ID, e.g. package:npm:@noble/hashes")
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "run":
        fx = _parse_fx_pairs(args.fx) if args.fx else None
        _, dep_graph, bundle, blasts = evaluate_from_member1_risk_inputs(
            args.risk_inputs,
            fx_rates_to_usd=fx,
        )
        written = write_risk_outputs(
            output_dir=args.output_dir,
            dep_graph=dep_graph,
            bundle=bundle,
            blast_reports=blasts,
        )
        summary = {
            "snapshot_id": bundle.snapshot_id,
            "is_synthetic": bundle.is_synthetic,
            "candidate_package_count": bundle.candidate_package_count,
            "excluded_count": len(bundle.excluded_packages),
            "export_sha256": bundle.export_sha256,
            "files": {k: str(v) for k, v in written.items()},
        }
        print(json.dumps(summary, indent=2))
        return 0

    if args.command == "blast-radius":
        snapshot = snapshot_from_member1_risk_inputs(args.risk_inputs)
        dep_graph = build_dependency_graph(snapshot)
        report = compute_blast_radius(dep_graph, args.package)
        print(report.model_dump_json(indent=2))
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
