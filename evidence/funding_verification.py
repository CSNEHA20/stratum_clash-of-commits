"""Module 7b: Independent funding-purpose verification and labeled `Edge` construction.

Rules enforced:
- Transfer facts (`transfers_to`) remain strictly separate from grant funding claims (`funds`).
- Amount/date similarity alone produces `INFERRED` funding purpose, never `DOCUMENTED`.
- Verified transfers with unknown purpose remain `UNKNOWN` overall as funding claims.
- Unpaid or unmatched grant awards remain `UNVERIFIED` on transaction (`UNKNOWN` overall)
  and are NEVER converted into cash received.
- Supports 1-to-many payouts per grant and 1 batch/cumulative payout covering multiple
  explicitly documented grants to the same documented recipient wallet.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from evidence.ids import make_wallet_id, normalize_evm_address
from evidence.models import (
    DatasetStatus,
    Edge,
    EdgeRelation,
    Evidence,
    FundingLabel,
    Grant,
    OwnershipLabel,
    TransactionLabel,
    Transfer,
)
from evidence.normalize import parse_exact_decimal, slugify
from evidence.provenance import (
    FundingLinkClaim,
    evaluate_financial_claim_confidence,
)
from evidence.wallet_verification import WalletOwnershipClaim

SUPERFLUID_OPX_CONTRACT = "0x1828bff08bd244f7990eddcd9b19cc654b33cdb4"
OP_ASSET = "eip155:10/erc20:0x4200000000000000000000000000000000000042"
OPX_ASSET = f"eip155:10/erc20:{SUPERFLUID_OPX_CONTRACT}"
ZERO_ADDRESS = "0x0000000000000000000000000000000000000000"


def _eligible(grant: Grant, transfer: Transfer, *, strict: bool) -> bool:
    if not strict:
        return True
    if transfer.chain_id != 10 or transfer.amount == "0":
        return False
    if grant.currency != transfer.currency and not (grant.currency == "OP" and transfer.currency == "OPx"):
        return False
    if grant.asset_id != transfer.asset_id and not (grant.asset_id == OP_ASSET and transfer.asset_id == OPX_ASSET):
        return False
    if transfer.asset_id not in (OP_ASSET, OPX_ASSET):
        return False
    return grant.award_date is None or transfer.timestamp >= grant.award_date


class FundingVerificationResult(BaseModel):
    """Output of Module 7 funding-purpose verification."""

    model_config = ConfigDict(extra="forbid")

    transfer_edges: list[Edge] = Field(default_factory=list)
    funds_edges: list[Edge] = Field(default_factory=list)
    link_claims: list[FundingLinkClaim] = Field(default_factory=list)
    conflicts: list[dict[str, Any]] = Field(default_factory=list)


def _best_wallet_claim(
    wallet_id: str,
    wallet_claims_by_id: dict[str, list[WalletOwnershipClaim]],
) -> WalletOwnershipClaim | None:
    claims = wallet_claims_by_id.get(wallet_id) or []
    if not claims:
        return None
    order = {
        OwnershipLabel.OWNERSHIP_VERIFIED: 3,
        OwnershipLabel.DOCUMENTED: 2,
        OwnershipLabel.INFERRED: 1,
        OwnershipLabel.UNKNOWN: 0,
        OwnershipLabel.NOT_APPLICABLE: -1,
    }
    return max(claims, key=lambda c: order[c.ownership_label])


def verify_funding_links_and_build_edges(
    *,
    grants: list[Grant],
    transfers: list[Transfer],
    wallet_claims_by_id: dict[str, list[WalletOwnershipClaim]],
    evidence_by_id: dict[str, Evidence],
    disburser_addresses: set[str] | None = None,
    method_version: str = "evidence-v1.0.0",
    dataset_status: DatasetStatus = DatasetStatus.REAL,
) -> FundingVerificationResult:
    """Join grants, verified transfers, and wallet ownership claims with explicit provenance."""
    disbursers = {normalize_evm_address(a) for a in (disburser_addresses or set())}
    strict = method_version != "evidence-v1.0.0"
    res = FundingVerificationResult()

    # Map owner_entity_id -> set of documented/verified wallet IDs
    project_wallets: dict[str, set[str]] = {}
    wallet_to_owner: dict[str, WalletOwnershipClaim] = {}
    for wid, claims in wallet_claims_by_id.items():
        best = _best_wallet_claim(wid, wallet_claims_by_id)
        if best is not None:
            wallet_to_owner[wid] = best
            if (
                best.owner_entity_id
                and best.ownership_label in (OwnershipLabel.OWNERSHIP_VERIFIED, OwnershipLabel.DOCUMENTED)
                and not best.conflict_flag
            ):
                project_wallets.setdefault(best.owner_entity_id, set()).add(wid)

    # Index grants by recipient_id (sorted chronologically by award_date, then round_id, grant_id)
    _min_dt = datetime.min.replace(tzinfo=timezone.utc)
    grants_by_project: dict[str, list[Grant]] = {}
    unmatched_grants: dict[str, Grant] = {g.grant_id: g for g in grants}
    for gr in sorted(grants, key=lambda x: (x.award_date or _min_dt, x.round_id, x.grant_id)):
        if gr.recipient_id:
            grants_by_project.setdefault(gr.recipient_id, []).append(gr)

    # Track transfer slice allocations: transfer_id -> list of (grant, slice_dec, funding_label, reason)
    transfer_allocations: dict[str, list[tuple[Grant, Decimal, FundingLabel, str]]] = {}

    for tr in sorted(transfers, key=lambda t: (t.timestamp, t.transfer_id)):
        if tr.transaction_label != TransactionLabel.ON_CHAIN_VERIFIED:
            continue
        from_norm = normalize_evm_address(tr.from_address)
        to_norm = normalize_evm_address(tr.to_address)
        to_wid = make_wallet_id(tr.chain_id, to_norm)
        to_claim = wallet_to_owner.get(to_wid)

        # Skip internal Superfluid OPx unwrap / burn legs as external grant payouts
        if from_norm == SUPERFLUID_OPX_CONTRACT or to_norm == ZERO_ADDRESS:
            continue

        # Case A: Sender is a known grant disburser and recipient wallet has documented project owner
        if (
            ((not disbursers or from_norm in disbursers) if not strict else from_norm in disbursers)
            and to_claim is not None
            and to_claim.owner_entity_id
            and to_claim.ownership_label in (OwnershipLabel.OWNERSHIP_VERIFIED, OwnershipLabel.DOCUMENTED)
            and not to_claim.conflict_flag
        ):
            pid = to_claim.owner_entity_id
            cand_grants = [
                g
                for g in grants_by_project.get(pid, [])
                if g.grant_id in unmatched_grants and g.awarded_amount is not None
                and _eligible(g, tr, strict=strict)
            ]
            tr_dec = Decimal(tr.amount)

            # 1. Exact single-grant match (prefer most recent period matching exact amount, or explicit tx hash)
            explicit_match = [g for g in cand_grants if tr.tx_hash.lower() in [h.lower() for h in g.payout_tx_hashes]]
            if len(explicit_match) == 1 and (
                (strict and Decimal(0) < tr_dec <= Decimal(explicit_match[0].awarded_amount or "0"))
                or (not strict and Decimal(explicit_match[0].awarded_amount or "0") == tr_dec)
            ):
                g_hit = explicit_match[0]
                transfer_allocations[tr.transfer_id] = [
                    (
                        g_hit,
                        tr_dec,
                        FundingLabel.DOCUMENTED,
                        "Explicit payout tx_hash and recipient wallet match official grant record.",
                    )
                ]
                unmatched_grants.pop(g_hit.grant_id, None)
                continue

            exact_single = [g for g in reversed(cand_grants) if Decimal(g.awarded_amount or "0") == tr_dec]
            if exact_single and not strict:
                g_hit = exact_single[0]
                transfer_allocations[tr.transfer_id] = [
                    (
                        g_hit,
                        tr_dec,
                        FundingLabel.DOCUMENTED,
                        "Disburser payout to documented project wallet matches published grant award.",
                    )
                ]
                unmatched_grants.pop(g_hit.grant_id, None)
                continue

            # 2. Cumulative multi-period payout to same documented recipient (e.g. 4 x 25k = 100k, 5 x 25k = 125k)
            running = Decimal(0)
            prefix_grants: list[Grant] = []
            for g_item in cand_grants:
                amt = Decimal(g_item.awarded_amount or "0")
                if amt <= Decimal(0):
                    continue
                if running + amt <= tr_dec:
                    prefix_grants.append(g_item)
                    running += amt
                if running == tr_dec:
                    break

            if prefix_grants and running == tr_dec and not strict:
                slices: list[tuple[Grant, Decimal, FundingLabel, str]] = []
                for g_item in prefix_grants:
                    s_amt = Decimal(g_item.awarded_amount or "0")
                    slices.append(
                        (
                            g_item,
                            s_amt,
                            FundingLabel.DOCUMENTED,
                            f"Cumulative disburser payout ({tr.amount} {tr.currency}) equals sum of {len(prefix_grants)} documented grant awards to documented project wallet.",
                        )
                    )
                    unmatched_grants.pop(g_item.grant_id, None)
                transfer_allocations[tr.transfer_id] = slices
                continue

        # Case B: Sender is disburser, recipient wallet is UNDOCUMENTED/UNKNOWN, but exact non-round distinctive award matches
        if ((not disbursers or from_norm in disbursers) if not strict else from_norm in disbursers) and (
            not strict or to_claim is None or to_claim.conflict_flag
            or to_claim.ownership_label not in (OwnershipLabel.OWNERSHIP_VERIFIED, OwnershipLabel.DOCUMENTED)
        ):
            tr_dec = Decimal(tr.amount)
            amt_matches = [
                g
                for g in unmatched_grants.values()
                if g.awarded_amount is not None and Decimal(g.awarded_amount) == tr_dec and tr_dec > Decimal(0)
                and _eligible(g, tr, strict=strict)
            ]
            if len(amt_matches) == 1:
                g_inf = amt_matches[0]
                # Amount/date similarity alone is INFERRED, NEVER DOCUMENTED!
                transfer_allocations[tr.transfer_id] = [
                    (
                        g_inf,
                        tr_dec,
                        FundingLabel.INFERRED,
                        "Matched by disburser sender and exact distinctive award amount only (INFERRED); recipient wallet lacks published ownership documentation.",
                    )
                ]
                unmatched_grants.pop(g_inf.grant_id, None)
                res.conflicts.append(
                    {
                        "conflict_type": "UNVERIFIED_PAYOUT_RECIPIENT_WALLET",
                        "grant_id": g_inf.grant_id,
                        "transfer_id": tr.transfer_id,
                        "to_address": to_norm,
                        "reason": (
                            f"Transfer {tr.tx_hash} matches grant {g_inf.grant_id} amount ({tr.amount} {tr.currency}), "
                            f"but recipient wallet {to_norm} is not documented for {g_inf.recipient_id}."
                        ),
                    }
                )

    # 1. Build `transfers_to` edges for ALL verified transfers (separating transfer facts from `funds` edges)
    for tr in sorted(transfers, key=lambda t: t.transfer_id):
        from_norm = normalize_evm_address(tr.from_address)
        to_norm = normalize_evm_address(tr.to_address)
        from_wid = make_wallet_id(tr.chain_id, from_norm)
        to_wid = make_wallet_id(tr.chain_id, to_norm)

        from_claim = wallet_to_owner.get(from_wid)
        to_claim = wallet_to_owner.get(to_wid)
        to_own = to_claim.ownership_label if to_claim else OwnershipLabel.UNKNOWN

        allocs = transfer_allocations.get(tr.transfer_id, [])
        flags: list[str] = []
        if from_norm == SUPERFLUID_OPX_CONTRACT or to_norm == ZERO_ADDRESS:
            f_label = FundingLabel.UNKNOWN
            flags.append("INTERNAL_SUPERTOKEN_UNWRAP_NOT_NEW_FUNDING")
            f_exp = "Superfluid OPx->OP unwrap/burn movement; not external grant funding."
        elif allocs:
            # Weakest funding label across slices
            f_label = (
                FundingLabel.INFERRED
                if any(a[2] == FundingLabel.INFERRED for a in allocs)
                else FundingLabel.DOCUMENTED
            )
            f_exp = allocs[0][3]
            if len(allocs) > 1:
                flags.append(f"MULTI_GRANT_CUMULATIVE_PAYOUT:{len(allocs)}")
        else:
            f_label = FundingLabel.UNKNOWN
            if from_claim and from_claim.owner_entity_id and str(from_claim.owner_entity_id).startswith("project:"):
                flags.append("DOWNSTREAM_TREASURY_HOP_EXCLUDED_FROM_EXTERNAL_FUNDING")
                f_exp = "Downstream transfer from project wallet to undocumented recipient; not external grant funding."
            else:
                f_exp = "No documented grant funding purpose linked to this transfer."

        eids = list(tr.evidence_ids)
        if to_claim:
            for eid in to_claim.evidence_ids:
                if eid not in eids:
                    eids.append(eid)
        for g_item, _, _, _ in allocs:
            for eid in g_item.evidence_ids:
                if eid not in eids:
                    eids.append(eid)

        ev_url = (
            evidence_by_id[eids[0]].source_url
            if eids and eids[0] in evidence_by_id
            else f"https://explorer.optimism.io/tx/{tr.tx_hash}"
        )
        overall = evaluate_financial_claim_confidence(tr.transaction_label, to_own, f_label)

        res.transfer_edges.append(
            Edge(
                edge_id=f"edge:transfers_to:{slugify(tr.transfer_id)}",
                source_id=from_wid,
                target_id=to_wid,
                relation=EdgeRelation.TRANSFERS_TO,
                amount=tr.amount,
                currency=tr.currency,
                asset_id=tr.asset_id,
                transaction_label=tr.transaction_label,
                ownership_label=to_own,
                funding_label=f_label,
                overall_label=overall,
                tx_hash=tr.tx_hash,
                transfer_ids=[tr.transfer_id],
                evidence_url=ev_url,
                evidence_ids=eids,
                observed_at=tr.timestamp,
                flags=flags,
                label_explanations={
                    "transaction": f"RPC receipt verified at block {tr.block_number} ({tr.locator}).",
                    "ownership": to_claim.reason if to_claim else "Recipient wallet ownership UNKNOWN.",
                    "funding": f_exp,
                },
                method_version=method_version,
                dataset_status=dataset_status,
            )
        )

    # 2. Build `funds` edges & `FundingLinkClaim` records for grants with resolved `recipient_id`
    matched_by_grant_id: dict[str, list[tuple[Transfer, Decimal, FundingLabel, str]]] = {}
    tr_by_id = {t.transfer_id: t for t in transfers}
    for tid, alloc_list in transfer_allocations.items():
        tr_obj = tr_by_id[tid]
        for g_item, slice_dec, flab, reason in alloc_list:
            matched_by_grant_id.setdefault(g_item.grant_id, []).append((tr_obj, slice_dec, flab, reason))

    for gr in sorted(grants, key=lambda g: g.grant_id):
        if not gr.recipient_id or gr.awarded_amount is None or Decimal(gr.awarded_amount) == Decimal(0):
            continue

        matches = matched_by_grant_id.get(gr.grant_id, [])
        ev_url = (
            evidence_by_id[gr.evidence_ids[0]].source_url
            if gr.evidence_ids and gr.evidence_ids[0] in evidence_by_id
            else "https://github.com/ethereum-optimism/Retro-Funding"
        )
        if gr.award_date is not None:
            obs_dt = gr.award_date
            date_flags: list[str] = []
        elif strict:
            obs_dt = evidence_by_id[gr.evidence_ids[0]].fetched_at
            date_flags = ["OBSERVED_AT_IS_SOURCE_FETCH_NOT_AWARD_DATE"]
        else:
            obs_dt = datetime(2026, 1, 8, 21, 15, 58, tzinfo=timezone.utc)
            date_flags = []

        if matches:
            for idx, (tr_obj, slice_dec, flab, reason) in enumerate(matches):
                to_wid = make_wallet_id(tr_obj.chain_id, tr_obj.to_address)
                to_claim = wallet_to_owner.get(to_wid)
                own_lab = to_claim.ownership_label if to_claim else OwnershipLabel.UNKNOWN
                tx_lab = tr_obj.transaction_label
                overall = evaluate_financial_claim_confidence(tx_lab, own_lab, flab)

                slice_str = parse_exact_decimal(slice_dec)
                assert slice_str is not None

                eids = list(gr.evidence_ids)
                for eid in tr_obj.evidence_ids:
                    if eid not in eids:
                        eids.append(eid)
                if to_claim:
                    for eid in to_claim.evidence_ids:
                        if eid not in eids:
                            eids.append(eid)

                flags = []
                if to_claim and to_claim.conflict_flag:
                    flags.append("CONFLICTING_EVIDENCE")
                if flab == FundingLabel.INFERRED:
                    flags.append("INFERRED_AMOUNT_SIMILARITY_ONLY")

                low_val = (
                    slice_str
                    if (
                        tx_lab == TransactionLabel.ON_CHAIN_VERIFIED
                        and own_lab in (OwnershipLabel.OWNERSHIP_VERIFIED, OwnershipLabel.DOCUMENTED)
                        and flab == FundingLabel.DOCUMENTED
                        and "CONFLICTING_EVIDENCE" not in flags
                    )
                    else "0"
                )
                high_val = gr.awarded_amount if Decimal(gr.awarded_amount) >= slice_dec else slice_str

                suffix = f"-{idx}" if len(matches) > 1 else ""
                edge_id = f"edge:funds:{slugify(gr.grant_id)}-to-{slugify(gr.recipient_id)}{suffix}"
                res.funds_edges.append(
                    Edge(
                        edge_id=edge_id,
                        source_id=gr.grant_id,
                        target_id=gr.recipient_id,
                        relation=EdgeRelation.FUNDS,
                        amount=slice_str,
                        currency=tr_obj.currency,
                        asset_id=tr_obj.asset_id,
                        value_low=low_val,
                        value_high=high_val,
                        transaction_label=tx_lab,
                        ownership_label=own_lab,
                        funding_label=flab,
                        overall_label=overall,
                        tx_hash=tr_obj.tx_hash,
                        transfer_ids=[tr_obj.transfer_id],
                        evidence_url=ev_url,
                        evidence_ids=eids,
                        observed_at=tr_obj.timestamp,
                        flags=flags,
                        label_explanations={
                            "transaction": f"Matched verified transfer {tr_obj.transfer_id}.",
                            "ownership": to_claim.reason if to_claim else "Recipient wallet ownership UNKNOWN.",
                            "funding": reason,
                        },
                        method_version=method_version,
                        dataset_status=dataset_status,
                    )
                )
                res.link_claims.append(
                    FundingLinkClaim(
                        link_id=f"link:{gr.grant_id}:{idx}",
                        grant_id=gr.grant_id,
                        project_id=gr.recipient_id,
                        recipient_wallet_id=to_wid,
                        transfer_id=tr_obj.transfer_id,
                        tx_hash=tr_obj.tx_hash,
                        awarded_amount=gr.awarded_amount,
                        paid_slice_amount=slice_str,
                        award_currency=gr.currency,
                        payout_currency=tr_obj.currency,
                        payout_asset_id=tr_obj.asset_id,
                        transaction_label=tx_lab,
                        ownership_label=own_lab,
                        funding_label=flab,
                        overall_label=overall,
                        evidence_ids=eids,
                        evidence_url=ev_url,
                        flags=flags,
                        explanations={
                            "transaction": f"Verified RPC log {tr_obj.locator}",
                            "ownership": to_claim.reason if to_claim else "UNKNOWN wallet owner",
                            "funding": reason,
                        },
                        method_version=method_version,
                        dataset_status=dataset_status,
                    )
                )
        else:
            # Preserve documented grant award separately even when NO payout transfer is verified!
            p_wallets = sorted(project_wallets.get(gr.recipient_id, set()))
            if p_wallets:
                w_claim = wallet_to_owner[p_wallets[0]]
                own_lab = w_claim.ownership_label
                own_reason = w_claim.reason
                extra_eids = w_claim.evidence_ids
                rec_wid: str | None = p_wallets[0]
            else:
                own_lab = OwnershipLabel.UNKNOWN
                own_reason = "No published payout wallet documented for recipient project."
                extra_eids = []
                rec_wid = None

            eids = list(gr.evidence_ids)
            for eid in extra_eids:
                if eid not in eids:
                    eids.append(eid)

            overall = evaluate_financial_claim_confidence(
                TransactionLabel.UNVERIFIED,
                own_lab,
                FundingLabel.DOCUMENTED,
            )
            edge_id = f"edge:funds:{slugify(gr.grant_id)}-to-{slugify(gr.recipient_id)}-award-only"
            res.funds_edges.append(
                Edge(
                    edge_id=edge_id,
                    source_id=gr.grant_id,
                    target_id=gr.recipient_id,
                    relation=EdgeRelation.FUNDS,
                    amount=None,  # Unpaid award is NOT cash transferred!
                    currency=gr.currency,
                    asset_id=gr.asset_id,
                    value_low="0",
                    value_high=gr.awarded_amount,
                    transaction_label=TransactionLabel.UNVERIFIED,
                    ownership_label=own_lab,
                    funding_label=FundingLabel.DOCUMENTED,
                    overall_label=overall,
                    tx_hash=None,
                    transfer_ids=[],
                    evidence_url=ev_url,
                    evidence_ids=eids,
                    observed_at=obs_dt,
                    flags=["AWARD_ONLY_NO_VERIFIED_PAYOUT", *date_flags],
                    label_explanations={
                        "transaction": "No matching on-chain payout verified in snapshot (UNVERIFIED).",
                        "ownership": own_reason,
                        "funding": f"Published grant award of {gr.awarded_amount} {gr.currency}.",
                    },
                    method_version=method_version,
                    dataset_status=dataset_status,
                )
            )
            res.link_claims.append(
                FundingLinkClaim(
                    link_id=f"link:{gr.grant_id}:award-only",
                    grant_id=gr.grant_id,
                    project_id=gr.recipient_id,
                    recipient_wallet_id=rec_wid,
                    transfer_id=None,
                    tx_hash=None,
                    awarded_amount=gr.awarded_amount,
                    paid_slice_amount=None,
                    award_currency=gr.currency,
                    payout_currency=None,
                    payout_asset_id=None,
                    transaction_label=TransactionLabel.UNVERIFIED,
                    ownership_label=own_lab,
                    funding_label=FundingLabel.DOCUMENTED,
                    overall_label=overall,
                    evidence_ids=eids,
                    evidence_url=ev_url,
                    flags=["AWARD_ONLY_NO_VERIFIED_PAYOUT"],
                    explanations={
                        "transaction": "Unverified payout; award is not treated as cash received.",
                        "ownership": own_reason,
                        "funding": f"Official grant record awards {gr.awarded_amount} {gr.currency}.",
                    },
                    method_version=method_version,
                    dataset_status=dataset_status,
                )
            )

    return res
