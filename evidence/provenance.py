"""Module 7a: Weakest-link confidence propagation and conservative/generous candidate selection.

Pure functions implementing STRATUM Engine 2 (§5):
- Every financial claim has three independent labels: transaction, ownership, and funding purpose.
- Applicable labels map to `UNKNOWN < INFERRED < DOCUMENTED < VERIFIED`.
- Multi-edge path confidence equals the weakest relevant edge in the path without overwriting
  individual edge labels.
- No artificial probability percentages are invented.
"""

from __future__ import annotations

from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict, Field

from evidence.models import (
    CONFIDENCE_RANK,
    RANK_TO_CONFIDENCE,
    ConfidenceLevel,
    DatasetStatus,
    Edge,
    EdgeRelation,
    FundingLabel,
    OwnershipLabel,
    TransactionLabel,
    compute_weakest_link_confidence,
)


class FundingLinkClaim(BaseModel):
    """Structured join linking a `Grant`, optional `Transfer` slice, and recipient `Project`."""

    model_config = ConfigDict(extra="forbid")

    link_id: str
    grant_id: str
    project_id: str
    recipient_wallet_id: str | None = None
    transfer_id: str | None = None
    tx_hash: str | None = None
    awarded_amount: str | None = None
    paid_slice_amount: str | None = Field(
        default=None,
        description="Verified on-chain transfer slice supporting this grant; null when unpaid/unverified",
    )
    award_currency: str | None = None
    payout_currency: str | None = None
    payout_asset_id: str | None = None
    transaction_label: TransactionLabel
    ownership_label: OwnershipLabel
    funding_label: FundingLabel
    overall_label: ConfidenceLevel
    is_internal_conversion_or_hop: bool = False
    evidence_ids: list[str] = Field(min_length=1)
    evidence_url: str
    flags: list[str] = Field(default_factory=list)
    explanations: dict[str, str] = Field(default_factory=dict)
    method_version: str = Field(default="evidence-v1.0.0")
    dataset_status: DatasetStatus = Field(default=DatasetStatus.REAL)


def evaluate_financial_claim_confidence(
    transaction_label: TransactionLabel,
    ownership_label: OwnershipLabel,
    funding_label: FundingLabel,
) -> ConfidenceLevel:
    """Pure weakest-link evaluator rejecting `NOT_APPLICABLE` on financial claims."""
    if (
        transaction_label == TransactionLabel.NOT_APPLICABLE
        or ownership_label == OwnershipLabel.NOT_APPLICABLE
        or funding_label == FundingLabel.NOT_APPLICABLE
    ):
        raise ValueError("Financial claim dimensions cannot be NOT_APPLICABLE")
    return compute_weakest_link_confidence(transaction_label, ownership_label, funding_label)


def propagate_path_confidence(edges: Sequence[Edge]) -> ConfidenceLevel:
    """Propagate confidence across a multi-edge path using the weakest relevant edge.

    Underlying `Edge` instances remain untouched. Empty or broken paths return `UNKNOWN`.
    """
    if not edges:
        return ConfidenceLevel.UNKNOWN

    ranks: list[int] = []
    for edge in edges:
        level = edge.overall_label or compute_weakest_link_confidence(
            edge.transaction_label,
            edge.ownership_label,
            edge.funding_label,
            edge.source_confidence,
        )
        ranks.append(CONFIDENCE_RANK[level])

    return RANK_TO_CONFIDENCE[min(ranks)]


def select_attribution_candidates(
    claims: Sequence[FundingLinkClaim],
) -> tuple[list[FundingLinkClaim], list[FundingLinkClaim]]:
    """Partition `FundingLinkClaim` items into `(conservative, generous)` candidates.

    - **Conservative**: strictly `ON_CHAIN_VERIFIED` cash transfer + `DOCUMENTED`/`OWNERSHIP_VERIFIED`
      recipient wallet + `DOCUMENTED` funding purpose, excluding internal treasury hops/unwraps.
    - **Generous**: conservative claims PLUS `INFERRED` payout/ownership matches OR documented grant
      awards whose on-chain payout is not yet matched, still excluding internal treasury hops.
    """
    conservative: list[FundingLinkClaim] = []
    generous: list[FundingLinkClaim] = []

    for cl in claims:
        if cl.is_internal_conversion_or_hop:
            continue

        is_conservative = (
            cl.transaction_label == TransactionLabel.ON_CHAIN_VERIFIED
            and cl.ownership_label in (OwnershipLabel.OWNERSHIP_VERIFIED, OwnershipLabel.DOCUMENTED)
            and cl.funding_label == FundingLabel.DOCUMENTED
            and cl.paid_slice_amount is not None
            and "CONFLICTING_EVIDENCE" not in cl.flags
        )
        if is_conservative:
            conservative.append(cl)
            generous.append(cl)
            continue

        is_generous = (
            cl.funding_label in (FundingLabel.DOCUMENTED, FundingLabel.INFERRED)
            and (cl.paid_slice_amount is not None or cl.awarded_amount is not None)
        )
        if is_generous:
            generous.append(cl)

    return conservative, generous
