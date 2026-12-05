"""Module 3: Grant records connector for Optimism Retro Funding Season 8 DevTooling.

Responsibilities:
- Snapshot official grant round JSON/CSV files via Module 2 prior to normalization.
- Separate published `awarded_amount` from `paid_amount` (never copy award to paid).
- Preserve missing amounts as `None` (never `0`).
- Detect duplicate rows, malformed amounts, conflicting dates, and uncertain project mappings.
- Output normalized `Grant` records, `Evidence` pointers, funding-purpose source claims,
  excluded rows, and a review queue without inventing transfer verification claims.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from evidence.ids import make_grant_id
from evidence.models import (
    CurrencyCode,
    DatasetStatus,
    Evidence,
    FundingLabel,
    Grant,
    GrantStatus,
    SourceType,
)
from evidence.normalize import (
    parse_exact_decimal,
    parse_optional_utc_datetime,
    slugify,
)
from evidence.snapshots import FetchStatus, SnapshotHttpClient, SnapshotStore

CANONICAL_OP_ASSET_ID = "eip155:10/erc20:0x4200000000000000000000000000000000000042"

# Known S8 measurement period award timestamps (UTC end of period snapshot)
S8_PERIOD_AWARD_DATES: dict[str, str] = {
    "m7": "2025-09-01T00:00:00Z",
    "m8": "2025-10-01T00:00:00Z",
    "m9": "2025-11-01T00:00:00Z",
    "m10": "2025-12-01T00:00:00Z",
    "m11": "2026-01-08T21:15:58Z",
}


class GrantPurposeClaim(BaseModel):
    """Explicit funding-purpose source claim emitted by Module 3 for Module 7 verification."""

    model_config = ConfigDict(extra="forbid")

    claim_id: str
    grant_id: str
    program_id: str
    round_id: str
    recipient_entity_id: str | None = None
    project_ids: list[str] = Field(default_factory=list)
    op_atlas_id: str | None = None
    oso_project_id: str | None = None
    awarded_amount: str | None = None
    currency: CurrencyCode | None = None
    preliminary_funding_label: FundingLabel
    evidence_id: str
    source_url: str
    record_locator: str
    dataset_status: DatasetStatus = Field(default=DatasetStatus.REAL)


class GrantIngestionResult(BaseModel):
    """Structured output of Module 3 grant normalization."""

    model_config = ConfigDict(extra="forbid")

    grants: list[Grant] = Field(default_factory=list)
    evidence_records: list[Evidence] = Field(default_factory=list)
    purpose_claims: list[GrantPurposeClaim] = Field(default_factory=list)
    excluded_rows: list[dict[str, Any]] = Field(default_factory=list)
    review_queue: list[dict[str, Any]] = Field(default_factory=list)
    source_hashes: dict[str, str] = Field(default_factory=dict)
    stats: dict[str, Any] = Field(default_factory=dict)


def build_seed_atlas_to_project_map(seed_registry: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Extract explicit `op_atlas_id` and locator mappings from `seed/registry.json`."""
    by_atlas: dict[str, dict[str, Any]] = {}
    by_locator_idx: dict[str, list[str]] = {}

    for pkg in seed_registry.get("packages", []):
        loc = pkg.get("grant_round_locator")
        pid = pkg.get("project_id")
        if loc and pid and "#$[" in loc:
            idx_part = loc.split("#")[-1]
            by_locator_idx.setdefault(idx_part, [])
            if pid not in by_locator_idx[idx_part]:
                by_locator_idx[idx_part].append(pid)

    for tr in seed_registry.get("candidate_traces", []):
        grec = tr.get("grant_record", {})
        atlas_id = grec.get("op_atlas_id")
        loc = grec.get("record_locator")
        if atlas_id:
            pids = by_locator_idx.get(loc or "", [])
            by_atlas[atlas_id.lower()] = {
                "project_ids": pids,
                "oso_project_id": grec.get("oso_project_id"),
            }

    return {"by_atlas": by_atlas, "by_m11_locator": by_locator_idx}


def ingest_retro_funding_devtooling_json(
    *,
    http_client: SnapshotHttpClient,
    store: SnapshotStore,
    endpoint_url: str,
    period_code: str,
    program_id: str = "grant_program:optimism-retro-funding",
    program_slug: str = "optimism-retro-funding",
    seed_project_lookup: dict[str, str] | None = None,
    only_seed_projects: bool = False,
) -> GrantIngestionResult:
    """Snapshot and normalize one Optimism Retro Funding `devtooling__results.json` file.

    `seed_project_lookup` maps lowercase `op_atlas_id` -> canonical `project:<slug>`.
    """
    result = GrantIngestionResult()
    p_code = period_code.lower().strip()
    round_slug = f"s8-{p_code}"
    round_id = f"s8-devtooling-{p_code}"
    # v1 used period anchors as award dates. New exports leave unsourced dates null.
    default_award_dt = (
        parse_optional_utc_datetime(S8_PERIOD_AWARD_DATES.get(p_code))
        if store.manifest.method_version == "evidence-v1.0.0" else None
    )

    entry = http_client.fetch(
        endpoint_url,
        source_type=SourceType.GRANT_REGISTRY,
        file_ext=".json",
    )
    if entry.fetch_status != FetchStatus.SUCCESS or not entry.raw_sha256:
        result.excluded_rows.append(
            {
                "endpoint_url": endpoint_url,
                "reason": f"Fetch failed: {entry.fetch_status.value} ({entry.error_reason})",
            }
        )
        result.stats = {"fetched": False, "error": entry.error_reason}
        return result

    result.source_hashes[endpoint_url] = entry.raw_sha256
    raw_rows = store.read_json(entry.capture_key)
    if not isinstance(raw_rows, list):
        raise ValueError(f"Expected JSON array in {endpoint_url}, got {type(raw_rows).__name__}")

    seen_keys: set[tuple[str, str]] = set()
    lookup = {k.lower(): v for k, v in (seed_project_lookup or {}).items()}
    evidence_by_id: dict[str, Evidence] = {}

    completeness_counts = {
        "total_rows": len(raw_rows),
        "with_awarded_amount": 0,
        "with_paid_amount": 0,
        "with_resolved_project": 0,
    }

    for idx, row in enumerate(raw_rows):
        locator = f"$[{idx}]"
        if not isinstance(row, dict):
            result.excluded_rows.append({"locator": locator, "reason": "Row is not a JSON object"})
            continue

        atlas_raw = (row.get("op_atlas_id") or "").strip()
        oso_id = (row.get("oso_project_id") or "").strip() or None
        display_name = (row.get("display_name") or "").strip()

        if not atlas_raw and not oso_id:
            result.excluded_rows.append(
                {"locator": locator, "display_name": display_name, "reason": "Missing recipient IDs"}
            )
            continue

        atlas_norm = atlas_raw.lower()
        if only_seed_projects and atlas_norm not in lookup:
            continue

        dedup_key = (round_id, atlas_norm or (oso_id or ""))
        if dedup_key in seen_keys:
            result.excluded_rows.append(
                {
                    "locator": locator,
                    "op_atlas_id": atlas_raw,
                    "reason": f"Duplicate grant row in round {round_id}",
                }
            )
            continue
        seen_keys.add(dedup_key)

        # Parse award and optional explicit paid amount separately (never infer paid from award!)
        try:
            awarded_str = parse_exact_decimal(row.get("op_reward"))
        except ValueError as exc:
            result.excluded_rows.append(
                {
                    "locator": locator,
                    "op_atlas_id": atlas_raw,
                    "reason": f"Malformed op_reward: {exc}",
                }
            )
            continue

        paid_str: str | None = None
        if "paid_amount" in row and row.get("paid_amount") is not None:
            try:
                paid_str = parse_exact_decimal(row.get("paid_amount"))
            except ValueError as exc:
                result.excluded_rows.append(
                    {
                        "locator": locator,
                        "op_atlas_id": atlas_raw,
                        "reason": f"Malformed paid_amount: {exc}",
                    }
                )
                continue

        # Validate currency (default OP for Retro Funding S8; preserve explicit currency if present)
        raw_currency = (row.get("currency") or "OP").strip().upper()
        currency: str | None = raw_currency if (awarded_str is not None or paid_str is not None) else None
        asset_id = CANONICAL_OP_ASSET_ID if currency == "OP" else row.get("asset_id")

        # Parse optional dates & detect date conflicts (payment_date before award_date)
        award_dt = parse_optional_utc_datetime(row.get("award_date")) or default_award_dt
        payment_dt = parse_optional_utc_datetime(row.get("payment_date"))
        if award_dt and payment_dt and payment_dt < award_dt:
            result.review_queue.append(
                {
                    "locator": locator,
                    "op_atlas_id": atlas_raw,
                    "reason": f"Conflicting dates: payment_date ({payment_dt.isoformat()}) precedes award_date ({award_dt.isoformat()})",
                }
            )

        # Determine GrantStatus without equating award to payment
        is_eligible = row.get("is_eligible")
        if awarded_str is None:
            status = GrantStatus.UNKNOWN
        elif paid_str is not None:
            paid_dec = Decimal(paid_str)
            award_dec = Decimal(awarded_str)
            if paid_dec == Decimal(0):
                status = GrantStatus.ALLOCATED if award_dec > Decimal(0) else GrantStatus.APPROVED
            elif paid_dec < award_dec:
                status = GrantStatus.PARTIALLY_PAID
            else:
                status = GrantStatus.PAID
        else:
            if Decimal(awarded_str) > Decimal(0):
                status = GrantStatus.ALLOCATED
            elif is_eligible is True:
                status = GrantStatus.APPROVED
            else:
                status = GrantStatus.PENDING

        resolved_project_id = lookup.get(atlas_norm)
        project_ids = [resolved_project_id] if resolved_project_id else []
        if not resolved_project_id:
            result.review_queue.append(
                {
                    "locator": locator,
                    "op_atlas_id": atlas_raw,
                    "display_name": display_name,
                    "reason": "Unmapped project_id; requires entity resolution in Module 6",
                }
            )

        rec_slug = slugify(display_name)[:28] + "-" + (atlas_norm[2:10] if atlas_norm.startswith("0x") else slugify(oso_id or "id")[:8])
        grant_id = make_grant_id(program_slug, round_slug, rec_slug)

        ev = store.make_evidence(
            entry.capture_key,
            locator,
            observed_at=award_dt,
            evidence_slug=f"grant-{round_slug}",
        )
        evidence_by_id[ev.evidence_id] = ev

        payout_hashes: list[str] = []
        for raw_h in row.get("payout_tx_hashes") or []:
            if isinstance(raw_h, str) and raw_h.strip() and raw_h.strip() not in payout_hashes:
                payout_hashes.append(raw_h.strip().lower())

        grant = Grant(
            grant_id=grant_id,
            program_id=program_id,
            round_id=round_id,
            recipient_id=resolved_project_id,
            recipient_name_raw=display_name or None,
            recipient_address_raw=row.get("recipient_address") or None,
            project_ids=project_ids,
            awarded_amount=awarded_str,
            paid_amount=paid_str,
            currency=currency,
            asset_id=asset_id,
            status=status,
            award_date=award_dt,
            payment_date=payment_dt,
            payout_tx_hashes=payout_hashes,
            evidence_ids=[ev.evidence_id],
            dataset_status=store.manifest.dataset_status,
        )
        result.grants.append(grant)

        if awarded_str is not None:
            completeness_counts["with_awarded_amount"] += 1
        if paid_str is not None:
            completeness_counts["with_paid_amount"] += 1
        if resolved_project_id is not None:
            completeness_counts["with_resolved_project"] += 1

        if awarded_str is not None and Decimal(awarded_str) > Decimal(0):
            result.purpose_claims.append(
                GrantPurposeClaim(
                    claim_id=f"purpose:{grant_id}",
                    grant_id=grant_id,
                    program_id=program_id,
                    round_id=round_id,
                    recipient_entity_id=resolved_project_id,
                    project_ids=project_ids,
                    op_atlas_id=atlas_raw or None,
                    oso_project_id=oso_id,
                    awarded_amount=awarded_str,
                    currency=currency,
                    preliminary_funding_label=FundingLabel.DOCUMENTED,
                    evidence_id=ev.evidence_id,
                    source_url=ev.source_url,
                    record_locator=locator,
                    dataset_status=store.manifest.dataset_status,
                )
            )

    result.evidence_records = list(evidence_by_id.values())
    result.stats = {
        "round_id": round_id,
        "normalized_grants": len(result.grants),
        "purpose_claims": len(result.purpose_claims),
        "excluded_rows": len(result.excluded_rows),
        "review_queue": len(result.review_queue),
        "completeness": completeness_counts,
    }
    return result
