from pathlib import Path

import pytest

from evidence.export import load_bundle, sort_and_canonicalize_bundle
from evidence.config import EvidenceConfig
from evidence.models import DatasetStatus
from evidence.pipeline import run_pipeline
from evidence.release_validation import ReleaseValidationError, validate_real_release

ROOT = Path(__file__).resolve().parents[2]
PROCESSED = ROOT / "data/processed/demo-v1"
SNAPSHOT = ROOT / "data/snapshots/demo-v1"


def test_frozen_baseline_and_consumer_exports_agree():
    bundle = load_bundle(PROCESSED / "bundle.json")
    result = validate_real_release(bundle, SNAPSHOT, PROCESSED)
    assert result["verified_files"] == 127


def test_synthetic_record_and_missing_evidence_rejected():
    bundle = load_bundle(PROCESSED / "bundle.json")
    bad_grant = bundle.grants[0].model_copy(update={"dataset_status": DatasetStatus.SYNTHETIC})
    contaminated = sort_and_canonicalize_bundle(bundle.model_copy(update={"grants": [bad_grant, *bundle.grants[1:]]}))
    with pytest.raises(ReleaseValidationError, match="Synthetic record"):
        validate_real_release(contaminated, SNAPSHOT, PROCESSED)

    bad_evidence = bundle.evidence_index[0].model_copy(update={"raw_sha256": "0" * 64})
    broken = sort_and_canonicalize_bundle(bundle.model_copy(update={"evidence_index": [bad_evidence, *bundle.evidence_index[1:]]}))
    with pytest.raises(ReleaseValidationError, match="Missing raw capture pointer"):
        validate_real_release(broken, SNAPSHOT, PROCESSED)


def test_real_v2_offline_replay_matches_published_bundle(tmp_path):
    published = load_bundle(ROOT / "data/processed/real-v2/bundle.json")
    config = EvidenceConfig(
        snapshot_dir=ROOT / "data/snapshots",
        processed_dir=tmp_path,
        method_version="evidence-v2.0.0",
    )
    hashes = []
    for _ in range(2):
        rebuilt, _ = run_pipeline(
            registry_path=ROOT / "seed/registry.json",
            manifest_path=ROOT / "seed/source_manifest.json",
            snapshot_id="real-v2", config=config, offline=True,
        )
        hashes.append(rebuilt.reproducibility_sha256)
    assert hashes == [published.reproducibility_sha256] * 2
