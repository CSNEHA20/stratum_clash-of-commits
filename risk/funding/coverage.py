"""Funding Gap Detector (§6D) consuming Member 1's deduplicated attributions.

Rules enforced:
- Never double-count duplicate attribution IDs or unsplit multi-package grants.
- Never convert unknown funding to zero.
- Reject unapproved currency/period mismatches without an explicit FX table.
- Coverage is never capped at 1.0; insufficient/partial records fail the
  completeness gate cleanly with null coverage/gap bounds.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from evidence.models import ConfidenceLevel, FundingInput
from risk.schemas import (
    DataStatus,
    EvidenceRef,
    FundingBatch,
    FundingCompleteness,
    FundingSnapshotAdapter,
    Member1FundingInput,
    NonNegativeInterval,
)


class FundingCoverageResult(BaseModel):
    """Funding coverage and USD funding gap intervals for one package."""

    model_config = ConfigDict(extra="forbid")

    package_id: str
    attributed_funding_usd: NonNegativeInterval
    funding_coverage: NonNegativeInterval
    funding_gap_usd: NonNegativeInterval
    passes_completeness_gate: bool
    attribution_ids: list[str] = Field(default_factory=list)
    evidence_refs: list[EvidenceRef] = Field(default_factory=list)
    weakest_evidence_label: ConfidenceLevel = ConfidenceLevel.UNKNOWN
    limitations: list[str] = Field(default_factory=list)


_LABEL_ORDER = {
    ConfidenceLevel.UNKNOWN: 0,
    ConfidenceLevel.INFERRED: 1,
    ConfidenceLevel.DOCUMENTED: 2,
    ConfidenceLevel.VERIFIED: 3,
}


def load_member1_funding_batch(
    risk_inputs_path: Path,
    *,
    fx_rates_to_usd: Optional[dict[str, tuple[float, float]]] = None,
) -> FundingBatch:
    """Load Member 1's `member2_risk_inputs.json` into a deduplicated `FundingBatch`."""
    payload = json.loads(risk_inputs_path.read_text(encoding="utf-8"))
    records = [
        Member1FundingInput.from_core_funding_input(
            FundingInput.model_validate(item),
            fx_rates_to_usd=fx_rates_to_usd,
        )
        for item in payload.get("funding_inputs", [])
    ]
    return FundingBatch(
        batch_id=payload.get("snapshot_id", "member1-export"),
        is_synthetic=(payload.get("dataset_status") == "SYNTHETIC"),
        records=records,
    )


def _min_confidence(refs: list[EvidenceRef], default: ConfidenceLevel) -> ConfidenceLevel:
    if not refs:
        return default
    return min((r.evidence_label for r in refs), key=lambda c: _LABEL_ORDER[c])


def evaluate_funding_coverage(
    package_id: str,
    *,
    funding_adapter: FundingSnapshotAdapter,
    maintenance_requirement_usd: NonNegativeInterval,
    target_window_start: Optional[datetime] = None,
    target_window_end: Optional[datetime] = None,
    fx_rates_to_usd: Optional[dict[str, tuple[float, float]]] = None,
) -> FundingCoverageResult:
    """Compute funding coverage K and USD gap intervals per §6D."""
    records = funding_adapter.get_for_package(package_id)

    if not records:
        limits = [f"No explicit Member 1 funding mapping found for '{package_id}'; unknown is not zero."]
        return FundingCoverageResult(
            package_id=package_id,
            attributed_funding_usd=NonNegativeInterval(
                value_low=None, value_high=None, status=DataStatus.UNKNOWN, unit="USD", limitations=limits
            ),
            funding_coverage=NonNegativeInterval(
                value_low=None, value_high=None, status=DataStatus.INSUFFICIENT_DATA, limitations=limits
            ),
            funding_gap_usd=NonNegativeInterval(
                value_low=None, value_high=None, status=DataStatus.INSUFFICIENT_DATA, unit="USD", limitations=limits
            ),
            passes_completeness_gate=False,
            weakest_evidence_label=ConfidenceLevel.UNKNOWN,
            limitations=limits,
        )

    # Deduplicate by attribution_id and reject undocumented multi-package sharing
    seen_attr_ids: set[str] = set()
    unique_records: list[Member1FundingInput] = []
    for rec in records:
        if rec.attribution_id in seen_attr_ids:
            raise ValueError(f"Duplicate attribution_id '{rec.attribution_id}' passed for '{package_id}'")
        seen_attr_ids.add(rec.attribution_id)
        unique_records.append(rec)

    all_refs: list[EvidenceRef] = []
    limits: list[str] = []
    for rec in unique_records:
        all_refs.extend(rec.evidence_refs)
        limits.extend(rec.limitations)

    weakest = _min_confidence(all_refs, ConfidenceLevel.UNKNOWN)

    # Reject undocumented multi-package grant splits
    for rec in unique_records:
        if len(rec.package_ids) > 1 and not rec.allocation_share_documented:
            limits.append(
                f"Attribution '{rec.attribution_id}' spans multiple packages {rec.package_ids} without documented share; "
                "cannot assign full project grant to a single package."
            )
            return FundingCoverageResult(
                package_id=package_id,
                attributed_funding_usd=NonNegativeInterval(
                    value_low=None, value_high=None, status=DataStatus.INSUFFICIENT_DATA, unit="USD", limitations=limits
                ),
                funding_coverage=NonNegativeInterval(
                    value_low=None, value_high=None, status=DataStatus.INSUFFICIENT_DATA, limitations=limits
                ),
                funding_gap_usd=NonNegativeInterval(
                    value_low=None, value_high=None, status=DataStatus.INSUFFICIENT_DATA, unit="USD", limitations=limits
                ),
                passes_completeness_gate=False,
                attribution_ids=sorted(seen_attr_ids),
                evidence_refs=all_refs,
                weakest_evidence_label=weakest,
                limitations=list(dict.fromkeys(limits)),
            )

    # Validate period compatibility if target window supplied
    if target_window_start is not None and target_window_end is not None:
        for rec in unique_records:
            if rec.window_end < target_window_start or rec.window_start > target_window_end:
                limits.append(
                    f"Funding record '{rec.attribution_id}' period ({rec.window_start.date()}..{rec.window_end.date()}) "
                    f"is incompatible with maintenance period ({target_window_start.date()}..{target_window_end.date()})."
                )
                return FundingCoverageResult(
                    package_id=package_id,
                    attributed_funding_usd=NonNegativeInterval(
                        value_low=None, value_high=None, status=DataStatus.INSUFFICIENT_DATA, unit="USD", limitations=limits
                    ),
                    funding_coverage=NonNegativeInterval(
                        value_low=None, value_high=None, status=DataStatus.INSUFFICIENT_DATA, limitations=limits
                    ),
                    funding_gap_usd=NonNegativeInterval(
                        value_low=None, value_high=None, status=DataStatus.INSUFFICIENT_DATA, unit="USD", limitations=limits
                    ),
                    passes_completeness_gate=False,
                    attribution_ids=sorted(seen_attr_ids),
                    evidence_refs=all_refs,
                    weakest_evidence_label=weakest,
                    limitations=list(dict.fromkeys(limits)),
                )

    # Check completeness states and currency compatibility across records
    has_unknown = any(r.completeness == FundingCompleteness.UNKNOWN for r in unique_records)
    has_partial = any(r.completeness == FundingCompleteness.PARTIAL for r in unique_records)
    all_confirmed_zero = all(r.completeness == FundingCompleteness.CONFIRMED_ZERO for r in unique_records)

    sum_low = 0.0
    sum_high: Optional[float] = 0.0
    for rec in unique_records:
        if rec.completeness == FundingCompleteness.UNKNOWN:
            continue
        low = rec.attributed_funding_usd.value_low
        high = rec.attributed_funding_usd.value_high

        if rec.currency != "USD":
            if fx_rates_to_usd and rec.currency in fx_rates_to_usd:
                fx_low, fx_high = fx_rates_to_usd[rec.currency]
                if fx_low <= 0 or fx_high <= 0 or fx_low > fx_high:
                    raise ValueError(f"Invalid FX bounds for {rec.currency}")
                low = low * fx_low if low is not None else None
                high = high * fx_high if high is not None else None
                limits.append(f"Converted {rec.currency} to USD via approved FX interval [{fx_low}, {fx_high}].")
            else:
                limits.append(
                    f"Currency '{rec.currency}' on '{rec.attribution_id}' cannot be summed into USD without an approved FX table."
                )
                return FundingCoverageResult(
                    package_id=package_id,
                    attributed_funding_usd=NonNegativeInterval(
                        value_low=None,
                        value_high=None,
                        status=DataStatus.INSUFFICIENT_DATA,
                        unit=rec.currency,
                        limitations=list(dict.fromkeys(limits)),
                    ),
                    funding_coverage=NonNegativeInterval(
                        value_low=None, value_high=None, status=DataStatus.INSUFFICIENT_DATA, limitations=limits
                    ),
                    funding_gap_usd=NonNegativeInterval(
                        value_low=None, value_high=None, status=DataStatus.INSUFFICIENT_DATA, unit="USD", limitations=limits
                    ),
                    passes_completeness_gate=False,
                    attribution_ids=sorted(seen_attr_ids),
                    evidence_refs=all_refs,
                    weakest_evidence_label=weakest,
                    limitations=list(dict.fromkeys(limits)),
                )

        if low is not None:
            sum_low += low
        if high is None or sum_high is None:
            sum_high = None
        else:
            sum_high += high

    if has_unknown and not has_partial and all(r.completeness == FundingCompleteness.UNKNOWN for r in unique_records):
        limits.append("Funding is unknown (null); never converted to zero.")
        return FundingCoverageResult(
            package_id=package_id,
            attributed_funding_usd=NonNegativeInterval(
                value_low=None, value_high=None, status=DataStatus.UNKNOWN, unit="USD", limitations=list(dict.fromkeys(limits))
            ),
            funding_coverage=NonNegativeInterval(
                value_low=None, value_high=None, status=DataStatus.INSUFFICIENT_DATA, limitations=list(dict.fromkeys(limits))
            ),
            funding_gap_usd=NonNegativeInterval(
                value_low=None, value_high=None, status=DataStatus.INSUFFICIENT_DATA, unit="USD", limitations=list(dict.fromkeys(limits))
            ),
            passes_completeness_gate=False,
            attribution_ids=sorted(seen_attr_ids),
            evidence_refs=all_refs,
            weakest_evidence_label=weakest,
            limitations=list(dict.fromkeys(limits)),
        )

    if has_partial or has_unknown or sum_high is None:
        limits.append(
            "Funding records are partial/incomplete; known lower bound is preserved separately while coverage and gap remain null."
        )
        return FundingCoverageResult(
            package_id=package_id,
            attributed_funding_usd=NonNegativeInterval(
                value_low=round(sum_low, 2),
                value_high=None,
                status=DataStatus.PARTIAL,
                unit="USD",
                limitations=list(dict.fromkeys(limits)),
            ),
            funding_coverage=NonNegativeInterval(
                value_low=None, value_high=None, status=DataStatus.INSUFFICIENT_DATA, limitations=list(dict.fromkeys(limits))
            ),
            funding_gap_usd=NonNegativeInterval(
                value_low=None, value_high=None, status=DataStatus.INSUFFICIENT_DATA, unit="USD", limitations=list(dict.fromkeys(limits))
            ),
            passes_completeness_gate=False,
            attribution_ids=sorted(seen_attr_ids),
            evidence_refs=all_refs,
            weakest_evidence_label=weakest,
            limitations=list(dict.fromkeys(limits)),
        )

    # Funding bounds [a_low, a_high] pass completeness gate
    a_low = round(sum_low, 2)
    a_high = round(sum_high, 2)
    funding_status = DataStatus.CONFIRMED_ZERO if all_confirmed_zero else DataStatus.OBSERVED
    if all_confirmed_zero:
        limits.append("Confirmed zero applies strictly within the documented scope; does not prove globally unfunded.")

    funding_interval = NonNegativeInterval(
        value_low=a_low,
        value_high=a_high,
        status=funding_status,
        unit="USD",
        limitations=list(dict.fromkeys(limits)),
    )

    m_low = maintenance_requirement_usd.value_low
    m_high = maintenance_requirement_usd.value_high
    if m_low is None or m_high is None or m_low <= 0 or m_high <= 0:
        limits.append("Valid positive maintenance requirement bounds are required to compute funding coverage and gap.")
        return FundingCoverageResult(
            package_id=package_id,
            attributed_funding_usd=funding_interval,
            funding_coverage=NonNegativeInterval(
                value_low=None, value_high=None, status=DataStatus.INSUFFICIENT_DATA, limitations=list(dict.fromkeys(limits))
            ),
            funding_gap_usd=NonNegativeInterval(
                value_low=None, value_high=None, status=DataStatus.INSUFFICIENT_DATA, unit="USD", limitations=list(dict.fromkeys(limits))
            ),
            passes_completeness_gate=False,
            attribution_ids=sorted(seen_attr_ids),
            evidence_refs=all_refs,
            weakest_evidence_label=weakest,
            limitations=list(dict.fromkeys(limits)),
        )

    k_low = round(a_low / m_high, 12)
    k_high = round(a_high / m_low, 12)
    gap_low = round(max(0.0, m_low - a_high), 2)
    gap_high = round(max(0.0, m_high - a_low), 2)

    out_status = DataStatus.CONFIRMED_ZERO if all_confirmed_zero else (
        DataStatus.SCENARIO if maintenance_requirement_usd.status == DataStatus.SCENARIO else DataStatus.OBSERVED
    )
    return FundingCoverageResult(
        package_id=package_id,
        attributed_funding_usd=funding_interval,
        funding_coverage=NonNegativeInterval(
            value_low=k_low,
            value_high=k_high,
            status=out_status,
            unit="ratio",
            limitations=list(dict.fromkeys(limits)),
        ),
        funding_gap_usd=NonNegativeInterval(
            value_low=gap_low,
            value_high=gap_high,
            status=out_status,
            unit="USD",
            limitations=list(dict.fromkeys(limits)),
        ),
        passes_completeness_gate=True,
        attribution_ids=sorted(seen_attr_ids),
        evidence_refs=all_refs,
        weakest_evidence_label=weakest,
        limitations=list(dict.fromkeys(limits)),
    )
