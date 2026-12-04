"""Module 6 tests: EIP-191 signature verification, Safe signer cap, conflicting claims,
case normalization, cross-chain wallet separation, and common-name non-merging."""

from __future__ import annotations

from datetime import date, datetime, timezone

from eth_account import Account
from eth_account.messages import encode_defunct

from evidence.entities import resolve_entities_and_ownership
from evidence.models import (
    DatasetStatus,
    Entity,
    EntityType,
    Grant,
    GrantStatus,
    OwnershipLabel,
)
from evidence.wallet_verification import (
    detect_ownership_conflicts,
    evaluate_evidence_source_ownership,
    verify_signed_ownership_claim,
)


def test_signed_claim_safe_signer_cap_and_missing_source() -> None:
    # Ephemeral test-only key generated in memory (never a real wallet or chain tx)
    acct = Account.create("STRATUM_SYNTHETIC_UNIT_TEST_SEED")
    entity_id = "project:synthetic-alpha"
    msg_text = f"STRATUM ownership attestation for {entity_id} at 2026-12-01"
    signed = acct.sign_message(encode_defunct(text=msg_text))
    now = datetime(2026, 12, 1, tzinfo=timezone.utc)

    # 1. Valid signature referencing entity -> OWNERSHIP_VERIFIED
    ok_claim = verify_signed_ownership_claim(
        chain_id=10,
        expected_address=acct.address,
        expected_entity_id=entity_id,
        message_text=msg_text,
        signature_hex=signed.signature.hex(),
        evidence_id="evidence:syn:sig-1",
        evidence_url="https://synthetic.example/attestations/sig-1.json",
        observed_at=now,
        dataset_status=DatasetStatus.SYNTHETIC,
    )
    assert ok_claim.ownership_label == OwnershipLabel.OWNERSHIP_VERIFIED

    # 2. Signed message missing expected entity reference -> UNKNOWN
    wrong_ent = verify_signed_ownership_claim(
        chain_id=10,
        expected_address=acct.address,
        expected_entity_id="project:other-entity",
        message_text=msg_text,
        signature_hex=signed.signature.hex(),
        evidence_id="evidence:syn:sig-1",
        evidence_url="https://synthetic.example/attestations/sig-1.json",
        observed_at=now,
        dataset_status=DatasetStatus.SYNTHETIC,
    )
    assert wrong_ent.ownership_label == OwnershipLabel.UNKNOWN

    # 3. Safe signer list alone is capped at INFERRED (never DOCUMENTED or OWNERSHIP_VERIFIED)
    safe_claim = evaluate_evidence_source_ownership(
        chain_id=10,
        address=acct.address,
        owner_entity_id=entity_id,
        evidence_kind="safe_signer_list",
        raw_source_text=acct.address,
        evidence_id="evidence:syn:safe-1",
        evidence_url="https://synthetic.example/safe/owners.json",
        observed_at=now,
        dataset_status=DatasetStatus.SYNTHETIC,
    )
    assert safe_claim.ownership_label == OwnershipLabel.INFERRED

    # 4. Missing source -> UNKNOWN
    missing_claim = evaluate_evidence_source_ownership(
        chain_id=10,
        address=acct.address,
        owner_entity_id=entity_id,
        evidence_kind="none",
        raw_source_text=None,
        evidence_id=None,
        evidence_url=None,
        observed_at=now,
        dataset_status=DatasetStatus.SYNTHETIC,
    )
    assert missing_claim.ownership_label == OwnershipLabel.UNKNOWN


def test_conflicting_ownership_cross_chain_case_normalization_and_common_names() -> None:
    now = datetime(2026, 12, 1, tzinfo=timezone.utc)
    mixed_case_addr = "0xAbCdEf0123456789AbCdEf0123456789AbCdEf01"

    # Two distinct projects claim the same wallet on Optimism (chain_id=10) in overlapping periods
    c1 = evaluate_evidence_source_ownership(
        chain_id=10,
        address=mixed_case_addr,
        owner_entity_id="project:org-one",
        evidence_kind="published_record",
        raw_source_text=f"wallet: {mixed_case_addr.lower()}",
        evidence_id="evidence:syn:doc-1",
        evidence_url="https://synthetic.example/org-one.yaml",
        observed_at=now,
        effective_from=date(2026, 1, 1),
        effective_to=date(2026, 12, 31),
        dataset_status=DatasetStatus.SYNTHETIC,
    )
    c2 = evaluate_evidence_source_ownership(
        chain_id=10,
        address=mixed_case_addr.lower(),
        owner_entity_id="project:org-two",
        evidence_kind="published_record",
        raw_source_text=f"wallet: {mixed_case_addr.upper()}",
        evidence_id="evidence:syn:doc-2",
        evidence_url="https://synthetic.example/org-two.yaml",
        observed_at=now,
        effective_from=date(2026, 6, 1),
        effective_to=date(2026, 12, 31),
        dataset_status=DatasetStatus.SYNTHETIC,
    )
    # Same hex address on Ethereum Mainnet (chain_id=1) is a distinct wallet entity!
    c_mainnet = evaluate_evidence_source_ownership(
        chain_id=1,
        address=mixed_case_addr,
        owner_entity_id="project:org-one",
        evidence_kind="published_record",
        raw_source_text=mixed_case_addr.lower(),
        evidence_id="evidence:syn:doc-1",
        evidence_url="https://synthetic.example/org-one.yaml",
        observed_at=now,
        dataset_status=DatasetStatus.SYNTHETIC,
    )

    resolved_claims, conflicts = detect_ownership_conflicts([c1, c2, c_mainnet])
    assert len(conflicts) == 1
    assert conflicts[0]["wallet_id"] == f"wallet:eip155:10:{mixed_case_addr.lower()}"

    # Overlapping claims on chain 10 degraded to INFERRED with conflict_flag=True; chain 1 unaffected
    by_cid = {c.claim_id: c for c in resolved_claims}
    assert by_cid[c1.claim_id].ownership_label == OwnershipLabel.INFERRED
    assert by_cid[c1.claim_id].conflict_flag is True
    assert by_cid[c_mainnet.claim_id].ownership_label == OwnershipLabel.DOCUMENTED

    # Two distinct projects sharing common display name "Shared Utils" must NOT be merged
    proj_a = Entity(
        id="project:org-one",
        type=EntityType.PROJECT,
        canonical_name="Shared Utils",
        ecosystem="npm",
        dataset_status=DatasetStatus.SYNTHETIC,
    )
    proj_b = Entity(
        id="project:org-two",
        type=EntityType.PROJECT,
        canonical_name="Shared Utils",
        ecosystem="npm",
        dataset_status=DatasetStatus.SYNTHETIC,
    )
    grants = [
        Grant(
            grant_id="grant:syn:r1:g1",
            program_id="grant_program:optimism-retro-funding",
            round_id="r1",
            recipient_id="project:org-one",
            recipient_name_raw="Shared Utils",
            awarded_amount="100",
            currency="OP",
            status=GrantStatus.ALLOCATED,
            evidence_ids=["evidence:syn:doc-1"],
            dataset_status=DatasetStatus.SYNTHETIC,
        ),
        Grant(
            grant_id="grant:syn:r1:g2",
            program_id="grant_program:optimism-retro-funding",
            round_id="r1",
            recipient_id="project:org-two",
            recipient_name_raw="Shared Utils",
            awarded_amount="200",
            currency="OP",
            status=GrantStatus.ALLOCATED,
            evidence_ids=["evidence:syn:doc-2"],
            dataset_status=DatasetStatus.SYNTHETIC,
        ),
    ]

    ent_res = resolve_entities_and_ownership(
        seed_registry={},
        grants=grants,
        transfers=[],
        existing_entities=[proj_a, proj_b],
        package_observations=[],
        ownership_claims=resolved_claims,
        ownership_conflicts=conflicts,
        dataset_status=DatasetStatus.SYNTHETIC,
    )
    ent_ids = {e.id for e in ent_res.entities}
    assert "project:org-one" in ent_ids
    assert "project:org-two" in ent_ids
    assert f"wallet:eip155:10:{mixed_case_addr.lower()}" in ent_ids
    assert f"wallet:eip155:1:{mixed_case_addr.lower()}" in ent_ids
    assert any("Common display name" in item["reason"] for item in ent_res.review_queue)
