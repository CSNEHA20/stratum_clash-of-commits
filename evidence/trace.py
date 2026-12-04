"""Module 9a: Evidence lookup index and grant-to-project money trace queries.

Implements the reusable local interface for Member 2 and Member 4:
- `get_evidence(bundle_or_index, evidence_id)`
- `get_claim_evidence(bundle_or_index, claim_id)`
- `get_funding_input(bundle_or_index, package_id)`
- `get_grant_trace(bundle_or_index, grant_id)`

Never fabricates missing hops or treats a transfer path alone as proof of funding purpose.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from evidence.ids import make_wallet_id
from evidence.models import (
    ConfidenceLevel,
    Edge,
    EdgeRelation,
    Entity,
    Evidence,
    EvidenceBundle,
    FundingInput,
    FundingLabel,
    FundingLedger,
    Grant,
    OwnershipLabel,
    TransactionLabel,
    Transfer,
)
from evidence.provenance import propagate_path_confidence
from evidence.snapshots import resolve_record_locator


class EvidenceLookupIndex:
    """In-memory O(1) index resolving claims and amounts back to raw `Evidence` records."""

    def __init__(self, bundle: EvidenceBundle) -> None:
        self.bundle = bundle
        self.entities_by_id: dict[str, Entity] = {e.id: e for e in bundle.entities}
        self.evidence_by_id: dict[str, Evidence] = {ev.evidence_id: ev for ev in bundle.evidence_index}
        self.grants_by_id: dict[str, Grant] = {g.grant_id: g for g in bundle.grants}
        self.transfers_by_id: dict[str, Transfer] = {t.transfer_id: t for t in bundle.transfers}
        self.edges_by_id: dict[str, Edge] = {ed.edge_id: ed for ed in bundle.edges}
        self.ledger_by_id: dict[str, FundingLedger] = {
            le.attribution_id: le for le in bundle.funding_ledger
        }
        self.funding_inputs_by_pkg: dict[str, FundingInput] = {
            fi.package_id: fi for fi in bundle.funding_inputs
        }

        self.funds_edges_by_grant: dict[str, list[Edge]] = {}
        self.owns_edges_by_wallet: dict[str, list[Edge]] = {}
        self.transfer_edges_by_tid: dict[str, list[Edge]] = {}
        self.develops_edges_by_pkg: dict[str, list[Edge]] = {}
        self.ledger_by_grant: dict[str, list[FundingLedger]] = {}

        for ed in bundle.edges:
            if ed.relation == EdgeRelation.FUNDS:
                self.funds_edges_by_grant.setdefault(ed.source_id, []).append(ed)
            elif ed.relation == EdgeRelation.OWNS:
                self.owns_edges_by_wallet.setdefault(ed.target_id, []).append(ed)
            elif ed.relation == EdgeRelation.TRANSFERS_TO:
                for tid in ed.transfer_ids:
                    self.transfer_edges_by_tid.setdefault(tid, []).append(ed)
            elif ed.relation == EdgeRelation.DEVELOPS:
                self.develops_edges_by_pkg.setdefault(ed.target_id, []).append(ed)

        for le in bundle.funding_ledger:
            self.ledger_by_grant.setdefault(le.grant_id, []).append(le)


def _as_index(bundle_or_index: EvidenceBundle | EvidenceLookupIndex) -> EvidenceLookupIndex:
    if isinstance(bundle_or_index, EvidenceLookupIndex):
        return bundle_or_index
    return EvidenceLookupIndex(bundle_or_index)


def get_evidence(
    bundle_or_index: EvidenceBundle | EvidenceLookupIndex,
    evidence_id: str,
    *,
    snapshot_root: Path | None = None,
) -> dict[str, Any]:
    """Return source URL, raw locator, snapshot SHA-256, and optional resolved raw row."""
    idx = _as_index(bundle_or_index)
    ev = idx.evidence_by_id.get(evidence_id)
    if ev is None:
        return {"status": "NOT_FOUND", "evidence_id": evidence_id, "evidence": None}

    raw_row: Any = None
    raw_file_verified = False
    if snapshot_root is not None:
        raw_file = Path(snapshot_root) / ev.raw_path
        if raw_file.is_file():
            import hashlib
            import json

            raw_bytes = raw_file.read_bytes()
            raw_file_verified = hashlib.sha256(raw_bytes).hexdigest() == ev.raw_sha256
            if ev.raw_path.endswith(".json") and ev.record_locator.startswith("$"):
                try:
                    raw_row = resolve_record_locator(
                        json.loads(raw_bytes.decode("utf-8")), ev.record_locator
                    )
                except Exception:
                    raw_row = None

    return {
        "status": "FOUND",
        "evidence_id": ev.evidence_id,
        "dataset_status": ev.dataset_status.value,
        "evidence": ev.model_dump(mode="json"),
        "raw_file_verified": raw_file_verified if snapshot_root is not None else None,
        "resolved_raw_record": raw_row,
    }


def get_claim_evidence(
    bundle_or_index: EvidenceBundle | EvidenceLookupIndex,
    claim_id: str,
) -> dict[str, Any]:
    """Resolve an `edge_id` or `attribution_id` to all contributing `Evidence` records in one lookup."""
    idx = _as_index(bundle_or_index)

    if claim_id in idx.edges_by_id:
        edge = idx.edges_by_id[claim_id]
        ev_records = [
            idx.evidence_by_id[eid].model_dump(mode="json")
            for eid in edge.evidence_ids
            if eid in idx.evidence_by_id
        ]
        return {
            "status": "FOUND",
            "claim_type": "edge",
            "claim_id": claim_id,
            "dataset_status": edge.dataset_status.value,
            "relation": edge.relation.value,
            "labels": {
                "transaction_label": edge.transaction_label.value,
                "ownership_label": edge.ownership_label.value,
                "funding_label": edge.funding_label.value,
                "overall_label": edge.overall_label.value if edge.overall_label else None,
            },
            "label_explanations": edge.label_explanations,
            "method_version": edge.method_version,
            "flags": edge.flags,
            "evidence_records": ev_records,
        }

    if claim_id in idx.ledger_by_id:
        le = idx.ledger_by_id[claim_id]
        ev_records = [
            idx.evidence_by_id[eid].model_dump(mode="json")
            for eid in le.evidence_ids
            if eid in idx.evidence_by_id
        ]
        return {
            "status": "FOUND",
            "claim_type": "funding_ledger",
            "claim_id": claim_id,
            "dataset_status": le.dataset_status.value,
            "confidence": le.confidence.value,
            "confirmed_amount": le.confirmed_amount,
            "value_low": le.value_low,
            "value_high": le.value_high,
            "currency": le.currency,
            "method_version": le.method_version,
            "flags": le.flags,
            "evidence_records": ev_records,
        }

    return {"status": "NOT_FOUND", "claim_id": claim_id, "evidence_records": []}


def get_funding_input(
    bundle_or_index: EvidenceBundle | EvidenceLookupIndex,
    package_id: str,
) -> dict[str, Any]:
    """Return Member 2 funding interval, status, ledger IDs, and evidence IDs for `package_id`."""
    idx = _as_index(bundle_or_index)
    fin = idx.funding_inputs_by_pkg.get(package_id)
    if fin is None:
        return {"status": "NOT_FOUND", "package_id": package_id, "funding_input": None}
    return {
        "status": "FOUND",
        "package_id": package_id,
        "dataset_status": fin.dataset_status.value,
        "funding_input": fin.model_dump(mode="json"),
        "evidence_records": [
            idx.evidence_by_id[eid].model_dump(mode="json")
            for eid in fin.evidence_ids
            if eid in idx.evidence_by_id
        ],
    }


def get_grant_trace(
    bundle_or_index: EvidenceBundle | EvidenceLookupIndex,
    grant_id: str,
) -> dict[str, Any]:
    """Reconstruct ordered grant -> transfer -> ownership -> project trace with explicit gaps."""
    idx = _as_index(bundle_or_index)
    grant = idx.grants_by_id.get(grant_id)
    if grant is None:
        return {"status": "NOT_FOUND", "grant_id": grant_id}

    funds_edges = idx.funds_edges_by_grant.get(grant_id, [])
    ledger_entries = idx.ledger_by_grant.get(grant_id, [])

    ordered_nodes: list[dict[str, Any]] = []
    seen_node_ids: set[str] = set()

    def _add_node(nid: str | None) -> None:
        if not nid or nid in seen_node_ids:
            return
        seen_node_ids.add(nid)
        ent = idx.entities_by_id.get(nid)
        if ent:
            ordered_nodes.append(ent.model_dump(mode="json"))
        else:
            ordered_nodes.append({"id": nid, "type": "external_ref"})

    _add_node(grant.program_id)
    _add_node(grant.grant_id)
    _add_node(grant.recipient_id)

    confirmed_transfers: list[dict[str, Any]] = []
    ownership_hops: list[dict[str, Any]] = []
    documented_funding_links: list[dict[str, Any]] = []
    inferred_hops: list[dict[str, Any]] = []
    missing_hops: list[dict[str, Any]] = []
    path_edges_for_propagation: list[Edge] = []
    supporting_eids: list[str] = list(grant.evidence_ids)

    if not grant.recipient_id:
        missing_hops.append(
            {
                "missing_hop": "grant_recipient_entity",
                "reason": "Grant recipient has not been resolved to a canonical project entity.",
            }
        )

    for fed in funds_edges:
        path_edges_for_propagation.append(fed)
        for eid in fed.evidence_ids:
            if eid not in supporting_eids:
                supporting_eids.append(eid)

        if fed.funding_label == FundingLabel.DOCUMENTED:
            documented_funding_links.append(fed.model_dump(mode="json"))
        elif fed.funding_label == FundingLabel.INFERRED:
            inferred_hops.append(fed.model_dump(mode="json"))

        if fed.transaction_label == TransactionLabel.UNVERIFIED or not fed.transfer_ids:
            missing_hops.append(
                {
                    "missing_hop": "on_chain_payout_transfer",
                    "edge_id": fed.edge_id,
                    "reason": "Grant award is documented, but no verified on-chain payout transfer is linked.",
                }
            )

        for tid in fed.transfer_ids:
            tr = idx.transfers_by_id.get(tid)
            if tr is not None:
                confirmed_transfers.append(tr.model_dump(mode="json"))
                from_wid = make_wallet_id(tr.chain_id, tr.from_address)
                to_wid = make_wallet_id(tr.chain_id, tr.to_address)
                _add_node(from_wid)
                _add_node(to_wid)
                for ted in idx.transfer_edges_by_tid.get(tid, []):
                    path_edges_for_propagation.append(ted)

                owns_list = idx.owns_edges_by_wallet.get(to_wid, [])
                if owns_list:
                    for oed in owns_list:
                        path_edges_for_propagation.append(oed)
                        if oed.ownership_label == OwnershipLabel.INFERRED:
                            inferred_hops.append(oed.model_dump(mode="json"))
                        else:
                            ownership_hops.append(oed.model_dump(mode="json"))
                else:
                    missing_hops.append(
                        {
                            "missing_hop": "recipient_wallet_ownership",
                            "wallet_id": to_wid,
                            "reason": "Payout transfer reached an address with UNKNOWN ownership.",
                        }
                    )

    # Always flag undocumented contributor-level distribution hop when stopping at funded project
    missing_hops.append(
        {
            "missing_hop": "contributor_payout_distribution",
            "reason": (
                "No public contributor-level payout schedule is documented; trace stops at funded "
                "project per STRATUM attribution rules (downstream treasury transfers are not assumed contributor pay)."
            ),
        }
    )

    for le in ledger_entries:
        if le.package_id:
            _add_node(le.package_id)

    overall_conf = (
        propagate_path_confidence(path_edges_for_propagation)
        if path_edges_for_propagation
        else ConfidenceLevel.UNKNOWN
    )
    trace_status = (
        "COMPLETE_TO_PROJECT"
        if (confirmed_transfers and documented_funding_links and ownership_hops)
        else "INCOMPLETE"
    )

    return {
        "status": trace_status,
        "grant_id": grant.grant_id,
        "dataset_status": grant.dataset_status.value,
        "grant": grant.model_dump(mode="json"),
        "overall_path_confidence": overall_conf.value,
        "nodes": ordered_nodes,
        "confirmed_transfers": confirmed_transfers,
        "ownership_claims": ownership_hops,
        "documented_funding_links": documented_funding_links,
        "inferred_hops": inferred_hops,
        "missing_hops": missing_hops,
        "ledger_entries": [le.model_dump(mode="json") for le in ledger_entries],
        "supporting_evidence_ids": supporting_eids,
        "supporting_evidence": [
            idx.evidence_by_id[eid].model_dump(mode="json")
            for eid in supporting_eids
            if eid in idx.evidence_by_id
        ],
    }
