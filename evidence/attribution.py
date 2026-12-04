"""Module 8: Deterministic grant-level attribution ledger and flow conservation.

Implements STRATUM Attribution Rules 1–5 (§7):
- Rule 1: Attribute at the grant level once, never at downstream treasury hops or unwraps.
- Rule 2: Flow conservation — attributed slices from any transfer cannot exceed `transfer.amount`.
- Rule 3: Source hierarchy — preserve conflicts explicitly without silent max/min shortcuts.
- Rule 4: Documented shares first; undocumented multi-project splits are flagged scenarios only,
  never confirmed funding. Multi-package projects are not split across packages without evidence.
- Rule 5: Ledger slice ownership — prevents double counting across grants, projects, and packages.
"""

from __future__ import annotations

import hashlib
import json
from datetime import date
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from evidence.models import (
    CONFIDENCE_RANK,
    RANK_TO_CONFIDENCE,
    ConfidenceLevel,
    DatasetStatus,
    FundingInput,
    FundingInputStatus,
    FundingLabel,
    FundingLedger,
    Grant,
    OwnershipLabel,
    TransactionLabel,
    Transfer,
)
from evidence.normalize import parse_exact_decimal, slugify
from evidence.provenance import FundingLinkClaim

CANONICAL_OP_ASSET_ID = "eip155:10/erc20:0x4200000000000000000000000000000000000042"
SUPERFLUID_OPX_ASSET_ID = "eip155:10/erc20:0x1828bff08bd244f7990eddcd9b19cc654b33cdb4"


class FlowConservationError(Exception):
    """Raised when attributed slices exceed the underlying verified transfer amount."""


class ReconciliationAudit(BaseModel):
    """Human-readable audit of included, excluded, and disputed attribution records."""

    model_config = ConfigDict(extra="forbid")

    included_records: list[dict[str, Any]] = Field(default_factory=list)
    excluded_records: list[dict[str, Any]] = Field(default_factory=list)
    disputed_records: list[dict[str, Any]] = Field(default_factory=list)


class AttributionResult(BaseModel):
    """Complete output of Module 8 attribution and Member 2 `FundingInput` generation."""

    model_config = ConfigDict(extra="forbid")

    funding_ledger: list[FundingLedger] = Field(default_factory=list)
    funding_inputs: list[FundingInput] = Field(default_factory=list)
    audit: ReconciliationAudit = Field(default_factory=ReconciliationAudit)


def _compute_inputs_hash(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def _normalize_accounting_unit(
    currency: str | None,
    asset_id: str | None,
    allow_opx_op_equivalence: bool,
) -> tuple[str, str, bool]:
    """Normalize 1:1 OP-backed Superfluid OPx to OP accounting unit ONLY when enabled and flagged."""
    cur = (currency or "OP").strip()
    aid = asset_id or CANONICAL_OP_ASSET_ID
    if allow_opx_op_equivalence and (cur == "OPx" or aid.lower() == SUPERFLUID_OPX_ASSET_ID):
        return "OP", CANONICAL_OP_ASSET_ID, True
    return cur, aid, False


def build_attribution_ledger_and_inputs(
    *,
    grants: list[Grant],
    transfers: list[Transfer],
    link_claims: list[FundingLinkClaim],
    seed_packages: list[dict[str, Any]],
    as_of: date,
    period_start: date,
    period_end: date,
    documented_project_shares: dict[tuple[str, str], str] | None = None,
    allow_opx_op_equivalence: bool = True,
    method_version: str = "evidence-v1.0.0",
    dataset_status: DatasetStatus = DatasetStatus.REAL,
) -> AttributionResult:
    """Compute grant-level `FundingLedger`, verify flow conservation, and emit `FundingInput`s."""
    if period_start > period_end:
        raise ValueError("period_start must be <= period_end")

    grants_by_id = {g.grant_id: g for g in grants}
    transfers_by_id = {t.transfer_id: t for t in transfers}
    shares_map = documented_project_shares or {}
    audit = ReconciliationAudit()

    # Map project_id -> list of recipient package_ids in seed
    recipient_pkgs_by_project: dict[str, list[str]] = {}
    for pkg in seed_packages:
        pid = pkg.get("project_id")
        if pid and pkg.get("is_grant_recipient"):
            if pkg["package_id"] not in recipient_pkgs_by_project.setdefault(pid, []):
                recipient_pkgs_by_project[pid].append(pkg["package_id"])

    # 1. Deduplicate identical input claims deterministically
    deduped_claims: list[FundingLinkClaim] = []
    seen_claim_fingerprints: set[tuple[str, str, str | None, str | None, str | None]] = set()
    for cl in sorted(link_claims, key=lambda c: (c.grant_id, c.project_id, c.transfer_id or "", c.link_id)):
        fp = (cl.grant_id, cl.project_id, cl.transfer_id, cl.paid_slice_amount, cl.awarded_amount)
        if fp in seen_claim_fingerprints:
            audit.excluded_records.append(
                {
                    "link_id": cl.link_id,
                    "grant_id": cl.grant_id,
                    "reason": "DUPLICATE_CLAIM_DEDUPLICATED",
                }
            )
            continue
        seen_claim_fingerprints.add(fp)
        deduped_claims.append(cl)

    # 2. Exclude internal conversions / downstream hops and out-of-period transfers/awards
    eligible_claims: list[FundingLinkClaim] = []
    for cl in deduped_claims:
        if cl.is_internal_conversion_or_hop:
            audit.excluded_records.append(
                {
                    "link_id": cl.link_id,
                    "grant_id": cl.grant_id,
                    "reason": "INTERNAL_CONVERSION_OR_TREASURY_HOP_NOT_NEW_FUNDING",
                }
            )
            continue

        # Period check: use transfer timestamp if paid, else grant award_date
        obs_date: date | None = None
        if cl.transfer_id and cl.transfer_id in transfers_by_id:
            obs_date = transfers_by_id[cl.transfer_id].timestamp.date()
        elif cl.grant_id in grants_by_id and grants_by_id[cl.grant_id].award_date is not None:
            award_dt = grants_by_id[cl.grant_id].award_date
            assert award_dt is not None
            obs_date = award_dt.date()

        if obs_date is not None and not (period_start <= obs_date <= period_end):
            audit.excluded_records.append(
                {
                    "link_id": cl.link_id,
                    "grant_id": cl.grant_id,
                    "observed_date": obs_date.isoformat(),
                    "reason": f"OUT_OF_PERIOD ({obs_date.isoformat()} outside {period_start}..{period_end})",
                }
            )
            continue

        eligible_claims.append(cl)

    # 3. Enforce Rule 2 & Rule 5: Flow conservation per transfer_id!
    slices_by_transfer: dict[str, Decimal] = {}
    for cl in eligible_claims:
        if cl.transfer_id is not None and cl.paid_slice_amount is not None:
            if cl.transfer_id not in transfers_by_id:
                raise FlowConservationError(
                    f"Claim {cl.link_id!r} references missing transfer_id {cl.transfer_id!r}"
                )
            slice_dec = Decimal(cl.paid_slice_amount)
            slices_by_transfer[cl.transfer_id] = (
                slices_by_transfer.get(cl.transfer_id, Decimal(0)) + slice_dec
            )

    for tid, total_allocated in slices_by_transfer.items():
        tr_amt = Decimal(transfers_by_id[tid].amount)
        if total_allocated > tr_amt:
            raise FlowConservationError(
                f"Over-attribution on transfer {tid}: attributed slices sum to {total_allocated}, "
                f"which exceeds on-chain transfer amount {tr_amt}"
            )

    # 4. Group eligible claims by (grant_id, project_id, accounting_currency) -> build FundingLedger
    grouped: dict[tuple[str, str, str], list[FundingLinkClaim]] = {}
    for cl in eligible_claims:
        raw_cur = cl.payout_currency or cl.award_currency or "OP"
        raw_aid = cl.payout_asset_id or CANONICAL_OP_ASSET_ID
        norm_cur, _, _ = _normalize_accounting_unit(raw_cur, raw_aid, allow_opx_op_equivalence)
        grouped.setdefault((cl.grant_id, cl.project_id, norm_cur), []).append(cl)

    ledger_entries: list[FundingLedger] = []

    for (grant_id, project_id, norm_cur), c_list in sorted(grouped.items()):
        gr = grants_by_id.get(grant_id)
        multi_projects = gr.project_ids if (gr and len(gr.project_ids) > 1) else [project_id]

        confirmed_dec = Decimal(0)
        inferred_dec = Decimal(0)
        generous_dec = Decimal(0)
        has_confirmed = False
        has_inferred = False
        tids: list[str] = []
        eids: list[str] = []
        flags: list[str] = []
        ranks: list[int] = []

        # Check multi-project split rule (Rule 4)
        share_factor = Decimal(1)
        undocumented_multi_project = False
        if len(multi_projects) > 1:
            doc_share_str = shares_map.get((grant_id, project_id))
            if doc_share_str is not None:
                share_factor = Decimal(doc_share_str)
                flags.append(f"DOCUMENTED_PROJECT_SHARE:{doc_share_str}")
            else:
                undocumented_multi_project = True
                share_factor = Decimal(1) / Decimal(len(multi_projects))
                flags.append("UNDOCUMENTED_EQUAL_SPLIT_SCENARIO")

        # Determine package_id only when project maps 1:1 to a single grant-recipient package
        proj_rec_pkgs = recipient_pkgs_by_project.get(project_id, [])
        if len(proj_rec_pkgs) == 1:
            pkg_id_for_ledger: str | None = proj_rec_pkgs[0]
        else:
            pkg_id_for_ledger = None
            if len(proj_rec_pkgs) > 1:
                flags.append("PROJECT_ONLY_ATTRIBUTION_MULTI_PACKAGE_UNSPLIT")

        norm_asset_id = CANONICAL_OP_ASSET_ID
        for cl in c_list:
            raw_cur = cl.payout_currency or cl.award_currency or norm_cur
            raw_aid = cl.payout_asset_id or CANONICAL_OP_ASSET_ID
            _, norm_aid, used_opx_equiv = _normalize_accounting_unit(
                raw_cur, raw_aid, allow_opx_op_equivalence
            )
            norm_asset_id = norm_aid
            if used_opx_equiv and "SUPERFLUID_OPX_1TO1_OP_BACKED" not in flags:
                flags.append("SUPERFLUID_OPX_1TO1_OP_BACKED")
            for f in cl.flags:
                if f not in flags:
                    flags.append(f)
            if cl.transfer_id and cl.transfer_id not in tids:
                tids.append(cl.transfer_id)
            for eid in cl.evidence_ids:
                if eid not in eids:
                    eids.append(eid)
            ranks.append(CONFIDENCE_RANK[cl.overall_label])

            is_strictly_confirmed = (
                cl.transaction_label == TransactionLabel.ON_CHAIN_VERIFIED
                and cl.ownership_label in (OwnershipLabel.OWNERSHIP_VERIFIED, OwnershipLabel.DOCUMENTED)
                and cl.funding_label == FundingLabel.DOCUMENTED
                and cl.paid_slice_amount is not None
                and "CONFLICTING_EVIDENCE" not in cl.flags
                and not undocumented_multi_project
            )

            if is_strictly_confirmed:
                assert cl.paid_slice_amount is not None
                amt = Decimal(cl.paid_slice_amount) * share_factor
                # Cap confirmed amount by documented grant award if grant specifies smaller earmarked share
                if gr and gr.awarded_amount is not None:
                    cap = Decimal(gr.awarded_amount) * share_factor
                    if amt > cap:
                        amt = cap
                        if "CAPPED_AT_DOCUMENTED_GRANT_ALLOCATION" not in flags:
                            flags.append("CAPPED_AT_DOCUMENTED_GRANT_ALLOCATION")
                confirmed_dec += amt
                generous_dec += amt
                has_confirmed = True
            else:
                raw_candidate = cl.paid_slice_amount or cl.awarded_amount
                if raw_candidate is not None:
                    cand_amt = Decimal(raw_candidate) * share_factor
                    inferred_dec += cand_amt
                    generous_dec += cand_amt
                    has_inferred = True
                if "CONFLICTING_EVIDENCE" in cl.flags or cl.funding_label == FundingLabel.INFERRED:
                    audit.disputed_records.append(
                        {
                            "grant_id": grant_id,
                            "project_id": project_id,
                            "link_id": cl.link_id,
                            "flags": cl.flags,
                            "reason": "Uncertain ownership, inferred funding purpose, or conflicting evidence; excluded from confirmed totals.",
                        }
                    )

        conf_str = parse_exact_decimal(confirmed_dec) if has_confirmed else None
        inf_str = parse_exact_decimal(inferred_dec) if has_inferred else None
        low_str = parse_exact_decimal(confirmed_dec) if has_confirmed else "0"
        high_str = parse_exact_decimal(generous_dec)

        min_conf = RANK_TO_CONFIDENCE[min(ranks)] if ranks else ConfidenceLevel.UNKNOWN
        attr_id = f"attribution:{slugify(grant_id)}:{slugify(project_id)}:{norm_cur.lower()}"

        entry = FundingLedger(
            attribution_id=attr_id,
            grant_id=grant_id,
            project_id=project_id,
            package_id=pkg_id_for_ledger,
            asset_id=norm_asset_id,
            currency=norm_cur,
            period_start=period_start,
            period_end=period_end,
            confirmed_amount=conf_str,
            inferred_amount=inf_str,
            value_low=low_str,
            value_high=high_str,
            transfer_ids=tids,
            evidence_ids=eids,
            confidence=min_conf,
            flags=flags,
            method_version=method_version,
            dataset_status=dataset_status,
        )
        ledger_entries.append(entry)
        audit.included_records.append(
            {
                "attribution_id": attr_id,
                "grant_id": grant_id,
                "project_id": project_id,
                "package_id": pkg_id_for_ledger,
                "currency": norm_cur,
                "confirmed_amount": conf_str,
                "value_low": low_str,
                "value_high": high_str,
                "confidence": min_conf.value,
            }
        )

    # 5. Build Member 2 `FundingInput` records per seeded package (never summing distinct currencies!)
    ledger_by_pkg: dict[str, list[FundingLedger]] = {}
    ledger_by_proj: dict[str, list[FundingLedger]] = {}
    for le in ledger_entries:
        ledger_by_proj.setdefault(le.project_id, []).append(le)
        if le.package_id:
            ledger_by_pkg.setdefault(le.package_id, []).append(le)

    funding_inputs: list[FundingInput] = []
    for pkg in sorted(seed_packages, key=lambda p: p["package_id"]):
        pkg_id = pkg["package_id"]
        proj_id = pkg.get("project_id")
        is_recipient = bool(pkg.get("is_grant_recipient"))

        # Dependency-only packages do NOT inherit recipient project funding!
        if not is_recipient:
            h_in = _compute_inputs_hash(
                {
                    "package_id": pkg_id,
                    "period": [period_start.isoformat(), period_end.isoformat()],
                    "status": "UNKNOWN",
                    "method_version": method_version,
                }
            )
            funding_inputs.append(
                FundingInput(
                    package_id=pkg_id,
                    period_start=period_start,
                    period_end=period_end,
                    as_of=as_of,
                    currency=None,
                    asset_id=None,
                    value_low=None,
                    value_high=None,
                    known_attributed_amount=None,
                    status=FundingInputStatus.UNKNOWN,
                    confidence=ConfidenceLevel.UNKNOWN,
                    evidence_ids=[],
                    ledger_ids=[],
                    flags=["NO_PUBLIC_GRANT_RECORDS_UNKNOWN_NOT_ZERO"],
                    method_version=method_version,
                    inputs_hash=h_in,
                    dataset_status=dataset_status,
                )
            )
            continue

        direct_ledgers = ledger_by_pkg.get(pkg_id, [])
        proj_ledgers = ledger_by_proj.get(proj_id or "", [])

        # Multi-package monorepo recipient where package-level split is unknown -> INSUFFICIENT_DATA
        if not direct_ledgers and proj_ledgers:
            eids_mp: list[str] = []
            lids_mp = [le.attribution_id for le in proj_ledgers]
            for le in proj_ledgers:
                for eid in le.evidence_ids:
                    if eid not in eids_mp:
                        eids_mp.append(eid)
            h_mp = _compute_inputs_hash(
                {
                    "package_id": pkg_id,
                    "ledger_ids": sorted(lids_mp),
                    "status": "INSUFFICIENT_DATA",
                    "method_version": method_version,
                }
            )
            funding_inputs.append(
                FundingInput(
                    package_id=pkg_id,
                    period_start=period_start,
                    period_end=period_end,
                    as_of=as_of,
                    currency=proj_ledgers[0].currency,
                    asset_id=proj_ledgers[0].asset_id,
                    value_low="0",
                    value_high=None,
                    known_attributed_amount=None,
                    status=FundingInputStatus.INSUFFICIENT_DATA,
                    confidence=ConfidenceLevel.INFERRED,
                    evidence_ids=eids_mp,
                    ledger_ids=lids_mp,
                    flags=["MONOREPO_PACKAGE_SPLIT_UNKNOWN_EXCLUDED_FROM_NUMERICAL_COVERAGE"],
                    method_version=method_version,
                    inputs_hash=h_mp,
                    dataset_status=dataset_status,
                )
            )
            continue

        if not direct_ledgers:
            h_unk = _compute_inputs_hash(
                {
                    "package_id": pkg_id,
                    "status": "UNKNOWN",
                    "method_version": method_version,
                }
            )
            funding_inputs.append(
                FundingInput(
                    package_id=pkg_id,
                    period_start=period_start,
                    period_end=period_end,
                    as_of=as_of,
                    currency=None,
                    asset_id=None,
                    value_low=None,
                    value_high=None,
                    known_attributed_amount=None,
                    status=FundingInputStatus.UNKNOWN,
                    confidence=ConfidenceLevel.UNKNOWN,
                    evidence_ids=[],
                    ledger_ids=[],
                    flags=["RECIPIENT_MISSING_ELIGIBLE_LEDGER_RECORDS"],
                    method_version=method_version,
                    inputs_hash=h_unk,
                    dataset_status=dataset_status,
                )
            )
            continue

        # Check currency homogeneity (NEVER sum distinct currencies silently!)
        distinct_currencies = sorted({le.currency for le in direct_ledgers})
        all_eids: list[str] = []
        all_lids = [le.attribution_id for le in direct_ledgers]
        for le in direct_ledgers:
            for eid in le.evidence_ids:
                if eid not in all_eids:
                    all_eids.append(eid)

        if len(distinct_currencies) > 1:
            h_mc = _compute_inputs_hash(
                {
                    "package_id": pkg_id,
                    "currencies": distinct_currencies,
                    "ledger_ids": sorted(all_lids),
                    "method_version": method_version,
                }
            )
            funding_inputs.append(
                FundingInput(
                    package_id=pkg_id,
                    period_start=period_start,
                    period_end=period_end,
                    as_of=as_of,
                    currency=None,
                    asset_id=None,
                    value_low=None,
                    value_high=None,
                    known_attributed_amount=None,
                    status=FundingInputStatus.INSUFFICIENT_DATA,
                    confidence=ConfidenceLevel.INFERRED,
                    evidence_ids=all_eids,
                    ledger_ids=all_lids,
                    flags=[f"MULTI_CURRENCY_NO_FX_SUM:{','.join(distinct_currencies)}"],
                    method_version=method_version,
                    inputs_hash=h_mc,
                    dataset_status=dataset_status,
                )
            )
            continue

        cur = distinct_currencies[0]
        aid = direct_ledgers[0].asset_id
        total_low = sum((Decimal(le.value_low or "0") for le in direct_ledgers), Decimal(0))
        any_open_high = any(le.value_high is None for le in direct_ledgers)
        total_high = (
            None
            if any_open_high
            else sum((Decimal(le.value_high or "0") for le in direct_ledgers), Decimal(0))
        )
        has_any_conf = any(le.confirmed_amount is not None for le in direct_ledgers)
        total_conf = (
            sum((Decimal(le.confirmed_amount or "0") for le in direct_ledgers), Decimal(0))
            if has_any_conf
            else None
        )

        low_s = parse_exact_decimal(total_low)
        high_s = parse_exact_decimal(total_high) if total_high is not None else None
        conf_s = parse_exact_decimal(total_conf) if total_conf is not None else None

        if any("CONFLICTING_EVIDENCE" in le.flags for le in direct_ledgers):
            fin_status = FundingInputStatus.CONFLICTING
        elif conf_s is not None and high_s is not None and Decimal(conf_s) == Decimal(high_s):
            fin_status = FundingInputStatus.ATTRIBUTED
        elif conf_s is not None:
            fin_status = FundingInputStatus.PARTIAL
        else:
            fin_status = FundingInputStatus.INSUFFICIENT_DATA

        min_rank = min(CONFIDENCE_RANK[le.confidence] for le in direct_ledgers)
        overall_conf = RANK_TO_CONFIDENCE[min_rank]

        fin_flags: list[str] = []
        for le in direct_ledgers:
            for fl in le.flags:
                if fl not in fin_flags:
                    fin_flags.append(fl)

        h_ok = _compute_inputs_hash(
            {
                "package_id": pkg_id,
                "currency": cur,
                "value_low": low_s,
                "value_high": high_s,
                "known_attributed_amount": conf_s,
                "ledger_ids": sorted(all_lids),
                "method_version": method_version,
            }
        )
        funding_inputs.append(
            FundingInput(
                package_id=pkg_id,
                period_start=period_start,
                period_end=period_end,
                as_of=as_of,
                currency=cur,
                asset_id=aid,
                value_low=low_s,
                value_high=high_s,
                known_attributed_amount=conf_s,
                status=fin_status,
                confidence=overall_conf,
                evidence_ids=all_eids,
                ledger_ids=all_lids,
                flags=fin_flags,
                method_version=method_version,
                inputs_hash=h_ok,
                dataset_status=dataset_status,
            )
        )

    return AttributionResult(
        funding_ledger=ledger_entries,
        funding_inputs=funding_inputs,
        audit=audit,
    )
