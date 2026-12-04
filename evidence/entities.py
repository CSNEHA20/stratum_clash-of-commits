"""Module 6b: Canonical entity resolution and ownership/development edge builder.

Rules enforced:
- Distinct projects or organizations are NEVER merged solely by display name or shared wallet.
- Same hex address on different chains yields distinct chain-scoped `wallet:eip155:<chain>:<addr>` entities.
- Every address observed in `transfers` receives a `wallet` entity; unattributed addresses get `UNKNOWN` ownership.
- Ambiguous grant-to-project or repo-to-package mappings are placed into `review_queue`.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from evidence.ids import make_wallet_id, normalize_evm_address
from evidence.models import (
    DatasetStatus,
    Edge,
    EdgeRelation,
    Entity,
    EntityType,
    FundingLabel,
    Grant,
    OwnershipLabel,
    PackageObservation,
    TransactionLabel,
    Transfer,
)
from evidence.normalize import slugify
from evidence.wallet_verification import WalletOwnershipClaim


class EntityResolutionResult(BaseModel):
    """Output of Module 6 canonical entity resolution."""

    model_config = ConfigDict(extra="forbid")

    entities: list[Entity] = Field(default_factory=list)
    ownership_edges: list[Edge] = Field(default_factory=list)
    wallet_claims_by_id: dict[str, list[WalletOwnershipClaim]] = Field(default_factory=dict)
    review_queue: list[dict[str, Any]] = Field(default_factory=list)
    conflicts: list[dict[str, Any]] = Field(default_factory=list)


def resolve_entities_and_ownership(
    *,
    seed_registry: dict[str, Any],
    grants: list[Grant],
    transfers: list[Transfer],
    existing_entities: list[Entity],
    package_observations: list[PackageObservation],
    ownership_claims: list[WalletOwnershipClaim],
    ownership_conflicts: list[dict[str, Any]] | None = None,
    method_version: str = "evidence-v1.0.0",
    dataset_status: DatasetStatus = DatasetStatus.REAL,
) -> EntityResolutionResult:
    """Build unified `Entity` registry and `owns` edges without false merges."""
    entities_by_id: dict[str, Entity] = {}
    review_queue: list[dict[str, Any]] = []
    conflicts: list[dict[str, Any]] = list(ownership_conflicts or [])

    def _upsert_entity(ent: Entity) -> None:
        if ent.id not in entities_by_id:
            entities_by_id[ent.id] = ent
            return
        cur = entities_by_id[ent.id]
        merged_aliases = list(cur.aliases)
        for al in ent.aliases:
            if al not in merged_aliases and al != cur.canonical_name:
                merged_aliases.append(al)
        merged_eids = list(cur.evidence_ids)
        for eid in ent.evidence_ids:
            if eid not in merged_eids:
                merged_eids.append(eid)
        entities_by_id[ent.id] = cur.model_copy(
            update={
                "aliases": merged_aliases,
                "evidence_ids": merged_eids,
                "repo_url": cur.repo_url or ent.repo_url,
            }
        )

    for ent in existing_entities:
        _upsert_entity(ent)

    # 1. Seed program, funder, and treasury entities
    sel_prog = seed_registry.get("selected_program") or {}
    prog_id = sel_prog.get("program_id", "grant_program:optimism-retro-funding")
    _upsert_entity(
        Entity(
            id="funder:optimism-collective",
            type=EntityType.FUNDER,
            canonical_name="Optimism Collective / Foundation",
            ecosystem="optimism",
            dataset_status=dataset_status,
        )
    )
    _upsert_entity(
        Entity(
            id=prog_id,
            type=EntityType.GRANT_PROGRAM,
            canonical_name="Optimism Retro Funding",
            ecosystem="optimism",
            dataset_status=dataset_status,
        )
    )
    _upsert_entity(
        Entity(
            id="treasury:optimism-retro-funding-s8-delivery",
            type=EntityType.TREASURY,
            canonical_name="Optimism Retro Funding S8 OPx Delivery Pool",
            ecosystem="optimism",
            dataset_status=dataset_status,
        )
    )

    # 2. Project entities from seed packages and wallets (never merged by display name!)
    project_names_seen: dict[str, list[str]] = {}
    for w in seed_registry.get("wallets", []):
        pid = w.get("owner_entity_id")
        pname = w.get("owner_name") or pid
        if pid and pid.startswith("project:"):
            _upsert_entity(
                Entity(
                    id=pid,
                    type=EntityType.PROJECT,
                    canonical_name=pname,
                    ecosystem="npm",
                    dataset_status=dataset_status,
                )
            )
            project_names_seen.setdefault(pname.lower(), []).append(pid)

    pkgs_per_project: dict[str, list[str]] = {}
    for pkg in seed_registry.get("packages", []):
        pid = pkg.get("project_id")
        if pid and pid.startswith("project:"):
            pkgs_per_project.setdefault(pid, []).append(pkg["package_id"])
            if pid not in entities_by_id:
                _upsert_entity(
                    Entity(
                        id=pid,
                        type=EntityType.PROJECT,
                        canonical_name=pid.split("project:", 1)[1],
                        ecosystem="npm",
                        dataset_status=dataset_status,
                    )
                )

    for pid, pkg_list in sorted(pkgs_per_project.items()):
        if len(pkg_list) > 1:
            review_queue.append(
                {
                    "project_id": pid,
                    "packages": pkg_list,
                    "reason": (
                        "Multi-package project; grant funding attaches to project_id and is NOT "
                        "automatically split across packages without documented shares."
                    ),
                }
            )

    # 3. Grant entities (each distinct grant award gets its own Entity node)
    grant_names_to_ids: dict[str, list[str]] = {}
    for gr in grants:
        _upsert_entity(
            Entity(
                id=gr.grant_id,
                type=EntityType.GRANT,
                canonical_name=f"{gr.recipient_name_raw or gr.grant_id} ({gr.round_id})",
                ecosystem="optimism",
                evidence_ids=list(gr.evidence_ids),
                dataset_status=dataset_status,
            )
        )
        if gr.recipient_name_raw:
            key_nm = gr.recipient_name_raw.strip().lower()
            grant_names_to_ids.setdefault(key_nm, [])
            if gr.recipient_id and gr.recipient_id not in grant_names_to_ids[key_nm]:
                grant_names_to_ids[key_nm].append(gr.recipient_id)

        if gr.recipient_id is None:
            review_queue.append(
                {
                    "grant_id": gr.grant_id,
                    "recipient_name_raw": gr.recipient_name_raw,
                    "reason": "Grant recipient could not be deterministically resolved to a seed project",
                }
            )

    for disp_nm, pids in grant_names_to_ids.items():
        if len(pids) > 1:
            review_queue.append(
                {
                    "display_name": disp_nm,
                    "distinct_entity_ids": pids,
                    "reason": "Common display name shared by distinct entity IDs; preserved separately without merging.",
                }
            )

    # 4. Wallet entities and `owns` edges from ownership_claims + observed transfers
    claims_by_wallet: dict[str, list[WalletOwnershipClaim]] = {}
    ownership_edges_by_id: dict[str, Edge] = {}

    for cl in ownership_claims:
        norm_addr = normalize_evm_address(cl.address)
        wid = make_wallet_id(cl.chain_id, norm_addr)
        claims_by_wallet.setdefault(wid, []).append(cl)
        aliases = [cl.address] if cl.address != norm_addr else []
        _upsert_entity(
            Entity(
                id=wid,
                type=EntityType.WALLET,
                canonical_name=f"Wallet {norm_addr[:10]}... (chain {cl.chain_id})",
                ecosystem="optimism" if cl.chain_id == 10 else f"eip155:{cl.chain_id}",
                aliases=aliases,
                chain_id=cl.chain_id,
                address=norm_addr,
                evidence_ids=list(cl.evidence_ids),
                dataset_status=dataset_status,
            )
        )

        if cl.owner_entity_id and cl.owner_entity_id in entities_by_id and cl.evidence_ids and cl.evidence_url:
            edge_id = f"edge:owns:{slugify(cl.owner_entity_id)}-to-{slugify(wid)}"
            flags: list[str] = []
            if cl.conflict_flag:
                flags.append("CONFLICTING_WALLET_CLAIM")
            if cl.effective_from or cl.effective_to:
                flags.append(
                    f"TIME_BOUNDED:{cl.effective_from or '*'}..{cl.effective_to or '*'}"
                )
            ownership_edges_by_id[edge_id] = Edge(
                edge_id=edge_id,
                source_id=cl.owner_entity_id,
                target_id=wid,
                relation=EdgeRelation.OWNS,
                transaction_label=TransactionLabel.NOT_APPLICABLE,
                ownership_label=cl.ownership_label,
                funding_label=FundingLabel.NOT_APPLICABLE,
                overall_label=None,  # Computed via weakest-link rule
                evidence_url=cl.evidence_url,
                evidence_ids=list(cl.evidence_ids),
                observed_at=cl.observed_at,
                flags=flags,
                label_explanations={"ownership": cl.reason},
                method_version=method_version,
                dataset_status=dataset_status,
            )

    # Ensure every sender/recipient address in `transfers` exists as a chain-scoped Wallet Entity
    for tr in transfers:
        for raw_addr in (tr.from_address, tr.to_address):
            norm_addr = normalize_evm_address(raw_addr)
            wid = make_wallet_id(tr.chain_id, norm_addr)
            if wid not in entities_by_id:
                _upsert_entity(
                    Entity(
                        id=wid,
                        type=EntityType.WALLET,
                        canonical_name=f"Unattributed Wallet {norm_addr[:10]}... (chain {tr.chain_id})",
                        ecosystem="optimism" if tr.chain_id == 10 else f"eip155:{tr.chain_id}",
                        chain_id=tr.chain_id,
                        address=norm_addr,
                        evidence_ids=list(tr.evidence_ids),
                        dataset_status=dataset_status,
                    )
                )
            if wid not in claims_by_wallet:
                claims_by_wallet[wid] = [
                    WalletOwnershipClaim(
                        claim_id=f"ownership:{wid}:unattributed:none",
                        wallet_id=wid,
                        chain_id=tr.chain_id,
                        address=norm_addr,
                        owner_entity_id=None,
                        ownership_label=OwnershipLabel.UNKNOWN,
                        evidence_ids=list(tr.evidence_ids),
                        evidence_url=None,
                        reason="Observed on-chain in transfer without ownership documentation (UNKNOWN)",
                        observed_at=tr.timestamp,
                        dataset_status=dataset_status,
                    )
                ]

    return EntityResolutionResult(
        entities=[entities_by_id[k] for k in sorted(entities_by_id.keys())],
        ownership_edges=[ownership_edges_by_id[k] for k in sorted(ownership_edges_by_id.keys())],
        wallet_claims_by_id=claims_by_wallet,
        review_queue=review_queue,
        conflicts=conflicts,
    )
