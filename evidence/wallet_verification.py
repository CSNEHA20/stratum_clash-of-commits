"""Module 6a: Independent wallet ownership verification.

Rules enforced:
- EIP-191 cryptographic signature referencing the entity -> `OWNERSHIP_VERIFIED`.
- Published address in official docs / governance / OSS Directory YAML -> `DOCUMENTED`.
- Safe multisig signer list alone, explorer labels, or heuristic clustering -> `INFERRED` (never `DOCUMENTED` or `OWNERSHIP_VERIFIED`).
- Missing source or failed proof -> `UNKNOWN`.
- Conflicting ownership claims over overlapping dates are flagged and never silently merged.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

from eth_account import Account
from eth_account.messages import encode_defunct
from pydantic import BaseModel, ConfigDict, Field

from evidence.ids import make_wallet_id, normalize_evm_address
from evidence.models import DatasetStatus, Evidence, OwnershipLabel, SourceType
from evidence.snapshots import FetchStatus, SnapshotHttpClient, SnapshotStore


class WalletOwnershipClaim(BaseModel):
    """Evaluated ownership claim linking an `Entity` to a chain-scoped wallet."""

    model_config = ConfigDict(extra="forbid")

    claim_id: str
    wallet_id: str
    chain_id: int = Field(gt=0)
    address: str
    owner_entity_id: str | None = None
    ownership_label: OwnershipLabel
    evidence_ids: list[str] = Field(default_factory=list)
    evidence_url: str | None = None
    effective_from: date | None = None
    effective_to: date | None = None
    reason: str
    reviewer: str | None = None
    observed_at: datetime
    conflict_flag: bool = False
    dataset_status: DatasetStatus = Field(default=DatasetStatus.REAL)


def verify_signed_ownership_claim(
    *,
    chain_id: int,
    expected_address: str,
    expected_entity_id: str,
    message_text: str,
    signature_hex: str,
    evidence_id: str,
    evidence_url: str,
    observed_at: datetime,
    effective_from: date | None = None,
    effective_to: date | None = None,
    dataset_status: DatasetStatus = DatasetStatus.REAL,
) -> WalletOwnershipClaim:
    """Verify an existing EIP-191 signed message without requesting private keys."""
    norm_addr = normalize_evm_address(expected_address)
    wid = make_wallet_id(chain_id, norm_addr)
    claim_id = f"ownership:{wid}:{expected_entity_id}:signed"

    if expected_entity_id not in message_text:
        return WalletOwnershipClaim(
            claim_id=claim_id,
            wallet_id=wid,
            chain_id=chain_id,
            address=norm_addr,
            owner_entity_id=expected_entity_id,
            ownership_label=OwnershipLabel.UNKNOWN,
            evidence_ids=[evidence_id],
            evidence_url=evidence_url,
            effective_from=effective_from,
            effective_to=effective_to,
            reason=f"Signed message does not reference expected entity {expected_entity_id!r}",
            observed_at=observed_at,
            dataset_status=dataset_status,
        )

    try:
        msg = encode_defunct(text=message_text)
        recovered = Account.recover_message(msg, signature=signature_hex)
        norm_rec = normalize_evm_address(recovered)
    except Exception as exc:
        return WalletOwnershipClaim(
            claim_id=claim_id,
            wallet_id=wid,
            chain_id=chain_id,
            address=norm_addr,
            owner_entity_id=expected_entity_id,
            ownership_label=OwnershipLabel.UNKNOWN,
            evidence_ids=[evidence_id],
            evidence_url=evidence_url,
            effective_from=effective_from,
            effective_to=effective_to,
            reason=f"Invalid cryptographic signature: {exc}",
            observed_at=observed_at,
            dataset_status=dataset_status,
        )

    if norm_rec != norm_addr:
        return WalletOwnershipClaim(
            claim_id=claim_id,
            wallet_id=wid,
            chain_id=chain_id,
            address=norm_addr,
            owner_entity_id=expected_entity_id,
            ownership_label=OwnershipLabel.UNKNOWN,
            evidence_ids=[evidence_id],
            evidence_url=evidence_url,
            effective_from=effective_from,
            effective_to=effective_to,
            reason=f"Signature recovered {norm_rec}, which mismatches expected {norm_addr}",
            observed_at=observed_at,
            dataset_status=dataset_status,
        )

    return WalletOwnershipClaim(
        claim_id=claim_id,
        wallet_id=wid,
        chain_id=chain_id,
        address=norm_addr,
        owner_entity_id=expected_entity_id,
        ownership_label=OwnershipLabel.OWNERSHIP_VERIFIED,
        evidence_ids=[evidence_id],
        evidence_url=evidence_url,
        effective_from=effective_from,
        effective_to=effective_to,
        reason="Verified EIP-191 signature matching address and referencing canonical entity ID",
        observed_at=observed_at,
        dataset_status=dataset_status,
    )


def evaluate_evidence_source_ownership(
    *,
    chain_id: int,
    address: str,
    owner_entity_id: str | None,
    evidence_kind: str,
    raw_source_text: str | None,
    evidence_id: str | None,
    evidence_url: str | None,
    observed_at: datetime,
    effective_from: date | None = None,
    effective_to: date | None = None,
    reviewer: str | None = None,
    dataset_status: DatasetStatus = DatasetStatus.REAL,
) -> WalletOwnershipClaim:
    """Evaluate non-signed ownership claims according to STRATUM §8 hierarchy.

    `evidence_kind`:
      - `'published_record'` (official repo, governance doc, or OSS Directory YAML) -> `DOCUMENTED` if address present in raw text
      - `'safe_signer_list'` -> capped at `INFERRED` (Safe signer list alone does NOT prove entity ownership)
      - `'explorer_label'` or `'heuristic'` or `'custodial_flow'` -> capped at `INFERRED`
      - `'none'` -> `UNKNOWN`
    """
    norm_addr = normalize_evm_address(address)
    wid = make_wallet_id(chain_id, norm_addr)
    owner_slug = owner_entity_id or "unattributed"
    claim_id = f"ownership:{wid}:{owner_slug}:{evidence_kind}"
    eids = [evidence_id] if evidence_id else []

    if not owner_entity_id or not evidence_id or not evidence_url or evidence_kind == "none":
        return WalletOwnershipClaim(
            claim_id=claim_id,
            wallet_id=wid,
            chain_id=chain_id,
            address=norm_addr,
            owner_entity_id=owner_entity_id,
            ownership_label=OwnershipLabel.UNKNOWN,
            evidence_ids=eids,
            evidence_url=evidence_url,
            effective_from=effective_from,
            effective_to=effective_to,
            reason="Missing ownership source or unattributed address",
            reviewer=reviewer,
            observed_at=observed_at,
            dataset_status=dataset_status,
        )

    if evidence_kind == "published_record":
        if not raw_source_text or norm_addr not in raw_source_text.lower():
            return WalletOwnershipClaim(
                claim_id=claim_id,
                wallet_id=wid,
                chain_id=chain_id,
                address=norm_addr,
                owner_entity_id=owner_entity_id,
                ownership_label=OwnershipLabel.UNKNOWN,
                evidence_ids=eids,
                evidence_url=evidence_url,
                effective_from=effective_from,
                effective_to=effective_to,
                reason=f"Address {norm_addr} was not found in captured published source",
                reviewer=reviewer,
                observed_at=observed_at,
                dataset_status=dataset_status,
            )
        return WalletOwnershipClaim(
            claim_id=claim_id,
            wallet_id=wid,
            chain_id=chain_id,
            address=norm_addr,
            owner_entity_id=owner_entity_id,
            ownership_label=OwnershipLabel.DOCUMENTED,
            evidence_ids=eids,
            evidence_url=evidence_url,
            effective_from=effective_from,
            effective_to=effective_to,
            reason="Address matched in captured public project/governance registry record",
            reviewer=reviewer,
            observed_at=observed_at,
            dataset_status=dataset_status,
        )

    if evidence_kind in ("safe_signer_list", "explorer_label", "heuristic", "custodial_flow"):
        return WalletOwnershipClaim(
            claim_id=claim_id,
            wallet_id=wid,
            chain_id=chain_id,
            address=norm_addr,
            owner_entity_id=owner_entity_id,
            ownership_label=OwnershipLabel.INFERRED,
            evidence_ids=eids,
            evidence_url=evidence_url,
            effective_from=effective_from,
            effective_to=effective_to,
            reason=(
                f"Ownership capped at INFERRED ({evidence_kind}); Safe signer lists, explorer labels, "
                "and custodial flows do not establish legal/canonical entity ownership alone"
            ),
            reviewer=reviewer,
            observed_at=observed_at,
            dataset_status=dataset_status,
        )

    raise ValueError(f"Unsupported ownership evidence_kind: {evidence_kind!r}")


def _periods_overlap(
    start_a: date | None,
    end_a: date | None,
    start_b: date | None,
    end_b: date | None,
) -> bool:
    s_a = start_a or date.min
    e_a = end_a or date.max
    s_b = start_b or date.min
    e_b = end_b or date.max
    return s_a <= e_b and s_b <= e_a


def detect_ownership_conflicts(
    claims: list[WalletOwnershipClaim],
) -> tuple[list[WalletOwnershipClaim], list[dict[str, Any]]]:
    """Detect reused/conflicting wallet claims across distinct entities in overlapping periods."""
    by_wallet: dict[str, list[WalletOwnershipClaim]] = {}
    for cl in claims:
        by_wallet.setdefault(cl.wallet_id, []).append(cl)

    updated: list[WalletOwnershipClaim] = []
    conflicts: list[dict[str, Any]] = []

    for wid, w_claims in sorted(by_wallet.items()):
        flagged_ids: set[str] = set()
        for i in range(len(w_claims)):
            for j in range(i + 1, len(w_claims)):
                ca, cb = w_claims[i], w_claims[j]
                if (
                    ca.owner_entity_id
                    and cb.owner_entity_id
                    and ca.owner_entity_id != cb.owner_entity_id
                    and _periods_overlap(
                        ca.effective_from, ca.effective_to, cb.effective_from, cb.effective_to
                    )
                ):
                    flagged_ids.add(ca.claim_id)
                    flagged_ids.add(cb.claim_id)
                    conflicts.append(
                        {
                            "conflict_type": "WALLET_OWNERSHIP_DISPUTE",
                            "wallet_id": wid,
                            "entities": sorted([ca.owner_entity_id, cb.owner_entity_id]),
                            "reason": (
                                f"Distinct entities {ca.owner_entity_id!r} and {cb.owner_entity_id!r} "
                                f"claim wallet {wid} during overlapping periods; never merged automatically."
                            ),
                        }
                    )

        for cl in w_claims:
            if cl.claim_id in flagged_ids:
                # Downgrade conflicting ownership claim to INFERRED/UNKNOWN and set conflict_flag
                degraded = (
                    OwnershipLabel.INFERRED
                    if cl.ownership_label in (OwnershipLabel.OWNERSHIP_VERIFIED, OwnershipLabel.DOCUMENTED)
                    else cl.ownership_label
                )
                updated.append(
                    cl.model_copy(
                        update={
                            "ownership_label": degraded,
                            "conflict_flag": True,
                            "reason": f"[CONFLICTING_WALLET_REUSE] {cl.reason}",
                        }
                    )
                )
            else:
                updated.append(cl)

    return updated, conflicts


def ingest_seed_wallet_ownership(
    *,
    http_client: SnapshotHttpClient,
    store: SnapshotStore,
    seed_wallets: list[dict[str, Any]],
) -> tuple[list[WalletOwnershipClaim], list[Evidence], list[dict[str, Any]]]:
    """Snapshot seed wallet ownership URLs via Module 2 and verify each claim."""
    raw_claims: list[WalletOwnershipClaim] = []
    evidence_by_id: dict[str, Evidence] = {}

    for w in seed_wallets:
        chain_id = int(w["chain_id"])
        addr = normalize_evm_address(w["address"])
        owner_id = w.get("owner_entity_id")
        prelim = w.get("preliminary_ownership_label", "UNKNOWN")
        ev_url = w["evidence_url"]
        locator = w.get("record_locator", "$")

        is_yaml = ev_url.endswith(".yaml") or ev_url.endswith(".yml")
        src_type = SourceType.GRANT_REGISTRY if is_yaml else SourceType.BLOCK_EXPLORER
        entry = http_client.fetch(
            ev_url,
            source_type=src_type,
            file_ext=".yaml" if is_yaml else ".json",
        )
        if entry.fetch_status != FetchStatus.SUCCESS:
            raw_claims.append(
                evaluate_evidence_source_ownership(
                    chain_id=chain_id,
                    address=addr,
                    owner_entity_id=owner_id,
                    evidence_kind="none",
                    raw_source_text=None,
                    evidence_id=None,
                    evidence_url=ev_url,
                    observed_at=datetime.now(timezone.utc),
                    dataset_status=store.manifest.dataset_status,
                )
            )
            continue

        raw_text = store.read_bytes(entry.capture_key).decode("utf-8", errors="replace")
        ev = store.make_evidence(
            entry.capture_key,
            locator,
            observed_at=entry.fetched_at,
            evidence_slug="wallet-ownership",
        )
        evidence_by_id[ev.evidence_id] = ev

        kind = "published_record" if prelim == "DOCUMENTED" else "custodial_flow"
        claim = evaluate_evidence_source_ownership(
            chain_id=chain_id,
            address=addr,
            owner_entity_id=owner_id,
            evidence_kind=kind,
            raw_source_text=raw_text,
            evidence_id=ev.evidence_id,
            evidence_url=ev.source_url,
            observed_at=entry.fetched_at,
            reviewer="member1-automated-check",
            dataset_status=store.manifest.dataset_status,
        )
        raw_claims.append(claim)

    final_claims, conflicts = detect_ownership_conflicts(raw_claims)
    return final_claims, list(evidence_by_id.values()), conflicts
