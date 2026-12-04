"""Minimal CLI entry point for STRATUM Member 1 (Module 0 scaffold)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from evidence.config import EvidenceConfig
from evidence.models import EvidenceBundle
from evidence.schema_export import export_schemas

DEFAULT_SYNTHETIC_BUNDLE = Path("evidence/tests/fixtures/synthetic_bundle_v1.json")


def _cmd_config_check(args: argparse.Namespace) -> int:
    cfg = EvidenceConfig.from_env(dotenv_path=Path(args.dotenv) if args.dotenv else None)
    print(json.dumps(cfg.redacted_summary(), indent=2, sort_keys=True))
    return 0


def _cmd_export_schemas(args: argparse.Namespace) -> int:
    out_dir = Path(args.output_dir)
    written = export_schemas(out_dir)
    print(
        json.dumps(
            {
                "status": "OK",
                "output_dir": str(out_dir.as_posix()),
                "schemas_written": [p.name for p in written],
                "count": len(written),
            },
            indent=2,
        )
    )
    return 0


def _cmd_validate_fixtures(args: argparse.Namespace) -> int:
    bundle_path = Path(args.bundle)
    raw = json.loads(bundle_path.read_text(encoding="utf-8"))
    bundle = EvidenceBundle.model_validate(raw)
    print(
        json.dumps(
            {
                "status": "VALID",
                "bundle_path": str(bundle_path.as_posix()),
                "snapshot_id": bundle.snapshot_id,
                "dataset_status": bundle.dataset_status.value,
                "counts": {
                    "entities": len(bundle.entities),
                    "evidence_index": len(bundle.evidence_index),
                    "grants": len(bundle.grants),
                    "transfers": len(bundle.transfers),
                    "edges": len(bundle.edges),
                    "funding_ledger": len(bundle.funding_ledger),
                    "package_observations": len(bundle.package_observations),
                    "funding_inputs": len(bundle.funding_inputs),
                },
            },
            indent=2,
        )
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="evidence.cli",
        description="STRATUM Member 1 — Money Tracker & Evidence Verification CLI",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_cfg = sub.add_parser("config-check", help="Inspect environment configuration safely (redacted)")
    p_cfg.add_argument("--dotenv", default=".env", help="Optional .env file path")
    p_cfg.set_defaults(func=_cmd_config_check)

    p_schema = sub.add_parser("export-schemas", help="Export Contract v1 JSON Schemas")
    p_schema.add_argument("--output-dir", default="schemas/v1", help="Target schema directory")
    p_schema.set_defaults(func=_cmd_export_schemas)

    p_fix = sub.add_parser("validate-fixtures", help="Validate synthetic or real bundle JSON")
    p_fix.add_argument(
        "--bundle",
        default=str(DEFAULT_SYNTHETIC_BUNDLE),
        help="Path to bundle JSON file",
    )
    p_fix.set_defaults(func=_cmd_validate_fixtures)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
