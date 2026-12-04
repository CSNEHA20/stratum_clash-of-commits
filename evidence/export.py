"""Module 9b: Deterministic canonical bundle serializer, SHA-256 integrity hashing,
and teammate-specific export views (Member 2 & Member 4)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import jsonschema

from evidence.attribution import ReconciliationAudit
from evidence.models import EvidenceBundle
from evidence.schema_export import build_all_schemas
from evidence.trace import EvidenceLookupIndex, get_grant_trace

INTEGRITY_DISCLAIMER = (
    "INTEGRITY NOTICE: reproducibility_sha256 proves only that canonical bundle bytes have not "
    "been altered since export. It does NOT prove factual accuracy; accuracy rests on the "
    "independent evidence records linked to each claim."
)


def sort_and_canonicalize_bundle(bundle: EvidenceBundle) -> EvidenceBundle:
    """Sort every collection by its stable primary ID and attach `reproducibility_sha256`."""
    sorted_conflicts = sorted(
        bundle.conflicts,
        key=lambda c: json.dumps(c, sort_keys=True, separators=(",", ":")),
    )
    normalized = bundle.model_copy(
        update={
            "reproducibility_sha256": None,
            "entities": sorted(bundle.entities, key=lambda x: x.id),
            "evidence_index": sorted(bundle.evidence_index, key=lambda x: x.evidence_id),
            "grants": sorted(bundle.grants, key=lambda x: x.grant_id),
            "transfers": sorted(bundle.transfers, key=lambda x: x.transfer_id),
            "edges": sorted(bundle.edges, key=lambda x: x.edge_id),
            "funding_ledger": sorted(bundle.funding_ledger, key=lambda x: x.attribution_id),
            "package_observations": sorted(bundle.package_observations, key=lambda x: x.package_id),
            "funding_inputs": sorted(bundle.funding_inputs, key=lambda x: x.package_id),
            "conflicts": sorted_conflicts,
            "limitations": list(bundle.limitations),
        }
    )

    payload_without_hash = normalized.model_dump(mode="json")
    payload_without_hash["reproducibility_sha256"] = None
    canonical_bytes = json.dumps(
        payload_without_hash, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    digest = hashlib.sha256(canonical_bytes).hexdigest()

    return normalized.model_copy(update={"reproducibility_sha256": digest})


def verify_bundle_reproducibility_hash(bundle: EvidenceBundle) -> bool:
    """Verify that `bundle.reproducibility_sha256` matches its canonical payload bytes."""
    if not bundle.reproducibility_sha256:
        return False
    recomputed = sort_and_canonicalize_bundle(bundle)
    return recomputed.reproducibility_sha256 == bundle.reproducibility_sha256


def load_bundle(path: Path | str) -> EvidenceBundle:
    """Load and validate a consumer-ready `EvidenceBundle` offline without credentials."""
    target = Path(path)
    raw = json.loads(target.read_text(encoding="utf-8"))
    bundle = EvidenceBundle.model_validate(raw)
    if bundle.reproducibility_sha256 is not None and not verify_bundle_reproducibility_hash(bundle):
        raise ValueError(
            f"Bundle reproducibility_sha256 verification failed for {target}: contents were modified"
        )
    return bundle


def render_demo_trace_markdown(trace_payload: dict[str, Any], bundle_sha256: str | None) -> str:
    """Render a human-readable markdown trace with clickable URLs and label breakdown."""
    grant = trace_payload.get("grant") or {}
    lines = [
        f"# STRATUM Demo Funding Trace — `{trace_payload.get('grant_id')}`",
        "",
        f"- **Dataset Status:** `{trace_payload.get('dataset_status')}`",
        f"- **Trace Status:** `{trace_payload.get('status')}`",
        f"- **Overall Path Confidence (Weakest-Link):** `{trace_payload.get('overall_path_confidence')}`",
        f"- **Awarded Amount:** `{grant.get('awarded_amount')} {grant.get('currency')}` (`status = {grant.get('status')}`)",
        f"- **Bundle Reproducibility SHA-256:** `{bundle_sha256}`",
        f"- **Disclaimer:** {INTEGRITY_DISCLAIMER}",
        "",
        "## 1. Confirmed On-Chain Transfers",
        "",
    ]
    for tr in trace_payload.get("confirmed_transfers", []):
        tx_h = tr["tx_hash"]
        lines.append(
            f"- **Transfer `{tr['transfer_id']}`:** `{tr['amount']} {tr['currency']}` "
            f"(`raw={tr['amount_raw']}`, `block={tr['block_number']}`) from `{tr['from_address']}` "
            f"to `{tr['to_address']}` — [Optimism Explorer](https://explorer.optimism.io/tx/{tx_h})"
        )
    if not trace_payload.get("confirmed_transfers"):
        lines.append("- *(None verified on-chain)*")

    lines.extend(["", "## 2. Wallet Ownership Claims", ""])
    for own in trace_payload.get("ownership_claims", []):
        lines.append(
            f"- **Edge `{own['edge_id']}`:** `{own['source_id']}` -> `{own['target_id']}` | "
            f"`ownership_label = {own['ownership_label']}` | Source: {own['evidence_url']}"
        )

    lines.extend(["", "## 3. Documented Funding Links", ""])
    for fl in trace_payload.get("documented_funding_links", []):
        lines.append(
            f"- **Edge `{fl['edge_id']}`:** `tx={fl['transaction_label']}`, "
            f"`ownership={fl['ownership_label']}`, `funding={fl['funding_label']}` -> "
            f"**`overall={fl['overall_label']}`** | Source: {fl['evidence_url']}"
        )

    lines.extend(["", "## 4. Attribution Ledger (Single Counting)", ""])
    for le in trace_payload.get("ledger_entries", []):
        lines.append(
            f"- **Ledger `{le['attribution_id']}`:** `confirmed={le['confirmed_amount']}`, "
            f"`interval=[{le['value_low']}, {le['value_high']}] {le['currency']}`, "
            f"`package_id={le['package_id']}`"
        )

    lines.extend(["", "## 5. Explicit Missing / Unverified Hops", ""])
    for mh in trace_payload.get("missing_hops", []):
        lines.append(f"- **`{mh['missing_hop']}`:** {mh['reason']}")

    return "\n".join(lines) + "\n"


def export_consumer_artifacts(
    bundle: EvidenceBundle,
    *,
    output_bundle_path: Path,
    audit: ReconciliationAudit | None = None,
    flagship_grant_id: str | None = None,
) -> dict[str, Any]:
    """Validate against JSON Schema, canonicalize, and write consumer-facing artifacts."""
    canonical_bundle = sort_and_canonicalize_bundle(bundle)

    # Populate trace_examples deterministically if flagship_grant_id (or paid ledger grant) exists
    idx = EvidenceLookupIndex(canonical_bundle)
    if flagship_grant_id or not canonical_bundle.trace_examples:
        target_grant_ids: list[str] = []
        if flagship_grant_id and flagship_grant_id in idx.grants_by_id:
            target_grant_ids.append(flagship_grant_id)
        for le in canonical_bundle.funding_ledger:
            if le.grant_id not in target_grant_ids and len(target_grant_ids) < 3:
                target_grant_ids.append(le.grant_id)
        traces = [get_grant_trace(idx, gid) for gid in target_grant_ids]
        canonical_bundle = sort_and_canonicalize_bundle(
            canonical_bundle.model_copy(update={"trace_examples": traces})
        )
    else:
        traces = list(canonical_bundle.trace_examples)

    raw_dict = canonical_bundle.model_dump(mode="json")

    # Validate exported dict against Draft 2020-12 JSON Schema
    schemas = build_all_schemas()
    jsonschema.validate(instance=raw_dict, schema=schemas["evidence_bundle"])

    out_dir = output_bundle_path.parent
    out_dir.mkdir(parents=True, exist_ok=True)

    bundle_text = json.dumps(raw_dict, indent=2, sort_keys=True) + "\n"
    output_bundle_path.write_text(bundle_text, encoding="utf-8")

    # Teammate view 1: Member 2 (Graph & Economic Risk Engine)
    m2_path = out_dir / "member2_risk_inputs.json"
    m2_payload = {
        "schema_version": canonical_bundle.schema_version,
        "method_version": canonical_bundle.method_version,
        "snapshot_id": canonical_bundle.snapshot_id,
        "as_of": canonical_bundle.as_of.isoformat(),
        "dataset_status": canonical_bundle.dataset_status.value,
        "currency_policy": canonical_bundle.currency_policy,
        "reproducibility_sha256": canonical_bundle.reproducibility_sha256,
        "package_observations": raw_dict["package_observations"],
        "funding_inputs": raw_dict["funding_inputs"],
        "entities": raw_dict["entities"],
        "edges": raw_dict["edges"],
    }
    m2_path.write_text(json.dumps(m2_payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    # Teammate view 2: Member 4 (API, Explorer & Verifiable Reports)
    m4_path = out_dir / "member4_explorer_payload.json"
    m4_payload = {
        "schema_version": canonical_bundle.schema_version,
        "method_version": canonical_bundle.method_version,
        "snapshot_id": canonical_bundle.snapshot_id,
        "as_of": canonical_bundle.as_of.isoformat(),
        "dataset_status": canonical_bundle.dataset_status.value,
        "reproducibility_sha256": canonical_bundle.reproducibility_sha256,
        "integrity_disclaimer": INTEGRITY_DISCLAIMER,
        "entities": raw_dict["entities"],
        "edges": raw_dict["edges"],
        "grants": raw_dict["grants"],
        "transfers": raw_dict["transfers"],
        "funding_ledger": raw_dict["funding_ledger"],
        "evidence_index": raw_dict["evidence_index"],
        "trace_examples": raw_dict["trace_examples"],
        "conflicts": raw_dict["conflicts"],
        "limitations": raw_dict["limitations"],
    }
    m4_path.write_text(json.dumps(m4_payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    written_files = [output_bundle_path, m2_path, m4_path]

    if audit is not None:
        audit_path = out_dir / "reconciliation_audit.json"
        audit_path.write_text(
            json.dumps(audit.model_dump(mode="json"), indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        written_files.append(audit_path)

    if traces:
        demo_md_path = out_dir / "demo_trace.md"
        demo_md_path.write_text(
            render_demo_trace_markdown(traces[0], canonical_bundle.reproducibility_sha256),
            encoding="utf-8",
        )
        written_files.append(demo_md_path)

    return {
        "bundle": canonical_bundle,
        "reproducibility_sha256": canonical_bundle.reproducibility_sha256,
        "written_files": [str(p.as_posix()) for p in written_files],
    }
