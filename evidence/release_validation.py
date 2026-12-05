"""Fail-closed checks for publishing real-source consumer artifacts."""

from __future__ import annotations

import json
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

from evidence.export import load_bundle, verify_bundle_reproducibility_hash
from evidence.models import DatasetStatus, EvidenceBundle, SourceType, TransactionLabel
from evidence.snapshots import SnapshotStore


class ReleaseValidationError(ValueError):
    pass


def validate_real_release(bundle: EvidenceBundle, snapshot_root: Path, processed_dir: Path) -> dict[str, object]:
    """Check source bytes, record provenance, and consumer consistency before release."""
    if bundle.dataset_status != DatasetStatus.REAL or not verify_bundle_reproducibility_hash(bundle):
        raise ReleaseValidationError("REAL bundle with valid canonical hash required")
    for name in ("entities", "evidence_index", "grants", "transfers", "edges", "funding_ledger", "package_observations", "funding_inputs"):
        for record in getattr(bundle, name):
            if record.dataset_status != DatasetStatus.REAL:
                raise ReleaseValidationError(f"Synthetic record in {name}")
    store = SnapshotStore(snapshot_root.parent, bundle.snapshot_id)
    summary = store.validate_snapshot()
    if not store.manifest.frozen or store.manifest.dataset_status != DatasetStatus.REAL:
        raise ReleaseValidationError("Frozen REAL raw snapshot required")
    if store.manifest.method_version != bundle.method_version:
        raise ReleaseValidationError("Snapshot and bundle method versions differ")
    for ev in bundle.evidence_index:
        path = PurePosixPath(ev.raw_path.replace("\\", "/"))
        if path.is_absolute() or ".." in path.parts or "fixtures" in path.parts or "tests" in path.parts:
            raise ReleaseValidationError(f"Unsafe evidence path: {ev.evidence_id}")
        url = urlsplit(ev.source_url)
        if url.scheme != "https" or not url.hostname or "synthetic" in url.hostname.lower():
            raise ReleaseValidationError(f"Unsupported evidence URL: {ev.evidence_id}")
        if ev.source_type == SourceType.SYNTHETIC_FIXTURE:
            raise ReleaseValidationError(f"Fixture evidence: {ev.evidence_id}")
        if ev.snapshot_id != bundle.snapshot_id:
            raise ReleaseValidationError(f"Wrong snapshot evidence: {ev.evidence_id}")
        matches = [entry for entry in store.manifest.entries.values()
                   if entry.raw_rel_path == ev.raw_path and entry.raw_sha256 == ev.raw_sha256
                   and entry.source_url == ev.source_url and entry.source_type == ev.source_type]
        if len(matches) != 1:
            raise ReleaseValidationError(f"Missing raw capture pointer: {ev.evidence_id}")
    for transfer in bundle.transfers:
        source_types = {next(ev.source_type for ev in bundle.evidence_index if ev.evidence_id == eid)
                        for eid in transfer.evidence_ids}
        if (transfer.chain_id != 10 or transfer.timestamp.date() > bundle.as_of
                or transfer.transaction_label != TransactionLabel.ON_CHAIN_VERIFIED
                or not {SourceType.CHAIN_RPC, SourceType.BLOCK_EXPLORER}.issubset(source_types)):
            raise ReleaseValidationError(f"Unsupported transfer: {transfer.transfer_id}")
    expected = {
        "member2_risk_inputs.json": ("package_observations", "funding_inputs", "entities", "edges"),
        "member4_explorer_payload.json": ("entities", "edges", "grants", "transfers", "funding_ledger", "evidence_index"),
    }
    raw = bundle.model_dump(mode="json")
    for name, fields in expected.items():
        payload = json.loads((processed_dir / name).read_text(encoding="utf-8"))
        for key in ("snapshot_id", "schema_version", "method_version", "dataset_status", "reproducibility_sha256", *fields):
            if payload.get(key) != raw.get(key):
                raise ReleaseValidationError(f"{name} disagrees with canonical bundle: {key}")
    return {"snapshot_id": bundle.snapshot_id, **summary, "evidence_records": len(bundle.evidence_index)}


def validate_real_release_paths(bundle_path: Path, snapshot_root: Path) -> dict[str, object]:
    bundle = load_bundle(bundle_path)
    return validate_real_release(bundle, snapshot_root, bundle_path.parent)
