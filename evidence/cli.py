"""Full CLI interface for STRATUM Member 1 (`evidence.cli`).

Implements all commands specified in `STRATUM_Member_1_Modular_Execution_Plan.md` §16:
- `fetch`             : Live acquisition from official public sources + freeze snapshot
- `validate-snapshot` : Verify manifest and recalculate SHA-256 of every stored raw file
- `build`             : Rebuild normalized records (supports `--offline` with zero network I/O)
- `export`            : Export canonical `bundle.json` + Member 2 & Member 4 payloads
- `trace`             : Inspect full trace and labels for a `grant_id`
- `evidence`          : Resolve an `evidence_id` (or claim ID via `--claim-id`) to raw source rows
- `config-check`      : Redacted environment diagnostics
- `export-schemas`    : Export Draft 2020-12 JSON Schemas
- `validate-fixtures` : Validate any `bundle.json` against `EvidenceBundle`
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from evidence.config import EvidenceConfig
from evidence.export import export_consumer_artifacts, load_bundle
from evidence.models import EvidenceBundle
from evidence.pipeline import run_pipeline
from evidence.release_validation import validate_real_release_paths
from evidence.schema_export import export_schemas
from evidence.snapshots import SnapshotStore
from evidence.trace import get_claim_evidence, get_evidence, get_grant_trace

DEFAULT_SYNTHETIC_BUNDLE = Path("evidence/tests/fixtures/synthetic_bundle_v1.json")
DEFAULT_REGISTRY = Path("seed/registry.json")
DEFAULT_MANIFEST = Path("seed/source_manifest.json")


def _default_bundle_path(cfg: EvidenceConfig, snapshot_id: str) -> Path:
    return cfg.processed_dir / snapshot_id / "bundle.json"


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
    bundle = load_bundle(bundle_path)
    print(
        json.dumps(
            {
                "status": "VALID",
                "bundle_path": str(bundle_path.as_posix()),
                "snapshot_id": bundle.snapshot_id,
                "dataset_status": bundle.dataset_status.value,
                "reproducibility_sha256": bundle.reproducibility_sha256,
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


def _cmd_fetch(args: argparse.Namespace) -> int:
    cfg = EvidenceConfig.from_env(dotenv_path=Path(args.dotenv) if args.dotenv else None)
    bundle, attr_res = run_pipeline(
        registry_path=Path(args.registry),
        manifest_path=Path(args.manifest),
        snapshot_id=args.snapshot_id,
        config=cfg,
        offline=False,
        freeze_after_fetch=not args.no_freeze,
    )
    out_path = _default_bundle_path(cfg, args.snapshot_id)
    exported = export_consumer_artifacts(bundle, output_bundle_path=out_path, audit=attr_res.audit)
    print(
        json.dumps(
            {
                "status": "FETCHED_AND_EXPORTED",
                "snapshot_id": args.snapshot_id,
                "reproducibility_sha256": exported["reproducibility_sha256"],
                "written_files": exported["written_files"],
                "source_completeness": bundle.source_completeness,
            },
            indent=2,
        )
    )
    return 0


def _cmd_validate_snapshot(args: argparse.Namespace) -> int:
    cfg = EvidenceConfig.from_env(dotenv_path=Path(args.dotenv) if args.dotenv else None)
    store = SnapshotStore(cfg.snapshot_dir, args.snapshot_id)
    summary = store.validate_snapshot()
    print(json.dumps({"status": "SNAPSHOT_VALID", **summary}, indent=2, sort_keys=True))
    return 0


def _cmd_validate_release(args: argparse.Namespace) -> int:
    cfg = EvidenceConfig.from_env(dotenv_path=Path(args.dotenv) if args.dotenv else None)
    bundle_path = Path(args.bundle) if args.bundle else _default_bundle_path(cfg, args.snapshot_id)
    result = validate_real_release_paths(bundle_path, cfg.snapshot_dir / args.snapshot_id)
    print(json.dumps({"status": "REAL_RELEASE_VALID", **result}, indent=2, sort_keys=True))
    return 0


def _cmd_build(args: argparse.Namespace) -> int:
    cfg = EvidenceConfig.from_env(dotenv_path=Path(args.dotenv) if args.dotenv else None)
    bundle, attr_res = run_pipeline(
        registry_path=Path(args.registry),
        manifest_path=Path(args.manifest),
        snapshot_id=args.snapshot_id,
        config=cfg,
        offline=bool(args.offline),
        freeze_after_fetch=False,
    )
    out_path = Path(args.output) if args.output else _default_bundle_path(cfg, args.snapshot_id)
    exported = export_consumer_artifacts(bundle, output_bundle_path=out_path, audit=attr_res.audit)
    print(
        json.dumps(
            {
                "status": "BUILT",
                "offline": bool(args.offline),
                "snapshot_id": args.snapshot_id,
                "reproducibility_sha256": exported["reproducibility_sha256"],
                "output": str(out_path.as_posix()),
            },
            indent=2,
        )
    )
    return 0


def _cmd_export(args: argparse.Namespace) -> int:
    cfg = EvidenceConfig.from_env(dotenv_path=Path(args.dotenv) if args.dotenv else None)
    bundle, attr_res = run_pipeline(
        registry_path=Path(args.registry),
        manifest_path=Path(args.manifest),
        snapshot_id=args.snapshot_id,
        config=cfg,
        offline=True,
        freeze_after_fetch=False,
    )
    out_path = Path(args.output)
    exported = export_consumer_artifacts(bundle, output_bundle_path=out_path, audit=attr_res.audit)
    print(
        json.dumps(
            {
                "status": "EXPORTED",
                "snapshot_id": args.snapshot_id,
                "reproducibility_sha256": exported["reproducibility_sha256"],
                "written_files": exported["written_files"],
            },
            indent=2,
        )
    )
    return 0


def _cmd_trace(args: argparse.Namespace) -> int:
    cfg = EvidenceConfig.from_env(dotenv_path=Path(args.dotenv) if args.dotenv else None)
    bpath = Path(args.bundle) if args.bundle else _default_bundle_path(cfg, args.snapshot_id)
    bundle = load_bundle(bpath)
    result = get_grant_trace(bundle, args.grant_id)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["status"] != "NOT_FOUND" else 1


def _cmd_evidence(args: argparse.Namespace) -> int:
    cfg = EvidenceConfig.from_env(dotenv_path=Path(args.dotenv) if args.dotenv else None)
    bpath = Path(args.bundle) if args.bundle else _default_bundle_path(cfg, args.snapshot_id)
    bundle = load_bundle(bpath)
    if args.claim_id:
        result = get_claim_evidence(bundle, args.claim_id)
    else:
        snap_root = cfg.snapshot_dir / args.snapshot_id
        result = get_evidence(
            bundle,
            args.evidence_id,
            snapshot_root=snap_root if snap_root.is_dir() else None,
        )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["status"] == "FOUND" else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="evidence.cli",
        description="STRATUM Member 1 — Money Tracker & Evidence Verification CLI",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_cfg = sub.add_parser("config-check", help="Inspect environment configuration safely (redacted)")
    p_cfg.add_argument("--dotenv", default=".env")
    p_cfg.set_defaults(func=_cmd_config_check)

    p_schema = sub.add_parser("export-schemas", help="Export Contract v1 JSON Schemas")
    p_schema.add_argument("--output-dir", default="schemas/v1")
    p_schema.set_defaults(func=_cmd_export_schemas)

    p_fix = sub.add_parser("validate-fixtures", help="Validate synthetic or real bundle JSON")
    p_fix.add_argument("--bundle", default=str(DEFAULT_SYNTHETIC_BUNDLE))
    p_fix.set_defaults(func=_cmd_validate_fixtures)

    p_fetch = sub.add_parser("fetch", help="Acquire raw snapshot from public sources and build bundle")
    p_fetch.add_argument("--registry", default=str(DEFAULT_REGISTRY))
    p_fetch.add_argument("--manifest", default=str(DEFAULT_MANIFEST))
    p_fetch.add_argument("--snapshot-id", required=True)
    p_fetch.add_argument("--no-freeze", action="store_true")
    p_fetch.add_argument("--dotenv", default=".env")
    p_fetch.set_defaults(func=_cmd_fetch)

    p_val = sub.add_parser("validate-snapshot", help="Verify snapshot manifest and raw SHA-256 digests")
    p_val.add_argument("--snapshot-id", required=True)
    p_val.add_argument("--dotenv", default=".env")
    p_val.set_defaults(func=_cmd_validate_snapshot)

    p_release = sub.add_parser("validate-release", help="Validate frozen real-source consumer exports")
    p_release.add_argument("--snapshot-id", required=True)
    p_release.add_argument("--bundle", default=None)
    p_release.add_argument("--dotenv", default=".env")
    p_release.set_defaults(func=_cmd_validate_release)

    p_build = sub.add_parser("build", help="Rebuild bundle from snapshot (supports --offline)")
    p_build.add_argument("--snapshot-id", required=True)
    p_build.add_argument("--offline", action="store_true")
    p_build.add_argument("--registry", default=str(DEFAULT_REGISTRY))
    p_build.add_argument("--manifest", default=str(DEFAULT_MANIFEST))
    p_build.add_argument("--output", default=None)
    p_build.add_argument("--dotenv", default=".env")
    p_build.set_defaults(func=_cmd_build)

    p_exp = sub.add_parser("export", help="Export canonical bundle and teammate payloads offline")
    p_exp.add_argument("--snapshot-id", required=True)
    p_exp.add_argument("--output", required=True)
    p_exp.add_argument("--registry", default=str(DEFAULT_REGISTRY))
    p_exp.add_argument("--manifest", default=str(DEFAULT_MANIFEST))
    p_exp.add_argument("--dotenv", default=".env")
    p_exp.set_defaults(func=_cmd_export)

    p_tr = sub.add_parser("trace", help="Query grant funding trace from exported bundle")
    p_tr.add_argument("--snapshot-id", required=True)
    p_tr.add_argument("--grant-id", required=True)
    p_tr.add_argument("--bundle", default=None)
    p_tr.add_argument("--dotenv", default=".env")
    p_tr.set_defaults(func=_cmd_trace)

    p_ev = sub.add_parser("evidence", help="Lookup raw evidence record or claim provenance")
    p_ev.add_argument("--snapshot-id", required=True)
    p_ev.add_argument("--evidence-id", default="")
    p_ev.add_argument("--claim-id", default="")
    p_ev.add_argument("--bundle", default=None)
    p_ev.add_argument("--dotenv", default=".env")
    p_ev.set_defaults(func=_cmd_evidence)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
