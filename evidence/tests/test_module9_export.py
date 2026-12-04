"""Module 9 tests: deterministic canonical export, reproducibility SHA-256 verification,
one-lookup evidence resolution, trace queries, and teammate payload exports."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from evidence.export import (
    export_consumer_artifacts,
    load_bundle,
    sort_and_canonicalize_bundle,
    verify_bundle_reproducibility_hash,
)
from evidence.models import EvidenceBundle
from evidence.trace import (
    EvidenceLookupIndex,
    get_claim_evidence,
    get_evidence,
    get_funding_input,
    get_grant_trace,
)

SYNTHETIC_BUNDLE_PATH = Path(__file__).parent / "fixtures" / "synthetic_bundle_v1.json"


def test_canonical_export_reproducibility_and_lookup_functions(tmp_path: Path) -> None:
    raw = json.loads(SYNTHETIC_BUNDLE_PATH.read_text(encoding="utf-8"))
    bundle_a = EvidenceBundle.model_validate(raw)

    # Reverse list orders before sorting to prove canonical sorting produces identical SHA-256
    shuffled = bundle_a.model_copy(
        update={
            "entities": list(reversed(bundle_a.entities)),
            "edges": list(reversed(bundle_a.edges)),
            "grants": list(reversed(bundle_a.grants)),
        }
    )
    canon_1 = sort_and_canonicalize_bundle(bundle_a)
    canon_2 = sort_and_canonicalize_bundle(shuffled)
    assert canon_1.reproducibility_sha256 is not None
    assert canon_1.reproducibility_sha256 == canon_2.reproducibility_sha256
    assert verify_bundle_reproducibility_hash(canon_1) is True

    out_bundle = tmp_path / "processed" / "syn-v1" / "bundle.json"
    exp_info = export_consumer_artifacts(
        canon_1,
        output_bundle_path=out_bundle,
        flagship_grant_id="grant:syn-retro:round-alpha:g-001",
    )
    assert (tmp_path / "processed" / "syn-v1" / "member2_risk_inputs.json").is_file()
    assert (tmp_path / "processed" / "syn-v1" / "member4_explorer_payload.json").is_file()
    assert (tmp_path / "processed" / "syn-v1" / "demo_trace.md").is_file()

    loaded = load_bundle(out_bundle)
    assert loaded.reproducibility_sha256 == exp_info["reproducibility_sha256"]

    # Tampering with exported bundle JSON must fail reproducibility hash verification on load
    tampered_dict = json.loads(out_bundle.read_text(encoding="utf-8"))
    tampered_dict["limitations"].append("silent post-publication edit")
    tampered_path = tmp_path / "tampered_bundle.json"
    tampered_path.write_text(json.dumps(tampered_dict), encoding="utf-8")
    with pytest.raises(ValueError, match="reproducibility_sha256 verification failed"):
        load_bundle(tampered_path)

    # Test all four local lookup functions + explicit not-found handling
    idx = EvidenceLookupIndex(loaded)

    ev_hit = get_evidence(idx, "evidence:syn:grant-csv-row-1")
    assert ev_hit["status"] == "FOUND"
    assert ev_hit["evidence"]["record_locator"] == "csv:row=1"
    assert get_evidence(idx, "evidence:does-not-exist")["status"] == "NOT_FOUND"

    edge_claim = get_claim_evidence(idx, "edge:funds:g-001-to-funded-sdk")
    assert edge_claim["status"] == "FOUND"
    assert edge_claim["labels"]["overall_label"] == "DOCUMENTED"
    assert len(edge_claim["evidence_records"]) == 3

    ledger_claim = get_claim_evidence(idx, "attribution:g-001:funded-sdk:op")
    assert ledger_claim["status"] == "FOUND"
    assert ledger_claim["confirmed_amount"] == "6000.00"
    assert get_claim_evidence(idx, "claim:missing")["status"] == "NOT_FOUND"

    fin_funded = get_funding_input(idx, "package:npm:@synthetic/funded-sdk@2.0.0")
    assert fin_funded["status"] == "FOUND"
    assert fin_funded["funding_input"]["known_attributed_amount"] == "6000.00"

    fin_unknown = get_funding_input(idx, "package:npm:@synthetic/untracked-core@1.2.0")
    assert fin_unknown["status"] == "FOUND"
    assert fin_unknown["funding_input"]["status"] == "UNKNOWN"
    assert fin_unknown["funding_input"]["known_attributed_amount"] is None
    assert get_funding_input(idx, "package:npm:missing@0.0.0")["status"] == "NOT_FOUND"

    tr_ok = get_grant_trace(idx, "grant:syn-retro:round-alpha:g-001")
    assert tr_ok["status"] == "COMPLETE_TO_PROJECT"
    assert tr_ok["overall_path_confidence"] == "DOCUMENTED"
    assert any(m["missing_hop"] == "contributor_payout_distribution" for m in tr_ok["missing_hops"])

    tr_incomplete = get_grant_trace(idx, "grant:syn-retro:round-alpha:g-002")
    assert tr_incomplete["status"] == "INCOMPLETE"
    assert tr_incomplete["overall_path_confidence"] == "UNKNOWN"
    assert get_grant_trace(idx, "grant:missing")["status"] == "NOT_FOUND"
