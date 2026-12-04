"""Module 7 tests: weakest-link label combinations, path propagation, verified tx with
unknown purpose, unpaid grant awards, missing ownership, and amount-similarity inference."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from evidence.funding_verification import verify_funding_links_and_build_edges
from evidence.ids import make_transfer_id, make_wallet_id
from evidence.models import (
    ConfidenceLevel,
    DatasetStatus,
    Edge,
    EdgeRelation,
    Evidence,
    ExecutionStatus,
    FundingLabel,
    Grant,
    GrantStatus,
    OwnershipLabel,
    SourceType,
    TransactionLabel,
    Transfer,
)
from evidence.provenance import (
    evaluate_financial_claim_confidence,
    propagate_path_confidence,
    select_attribution_candidates,
)
from evidence.wallet_verification import WalletOwnershipClaim


def test_all_label_combinations_and_weakest_link_path_propagation() -> None:
    # VERIFIED + VERIFIED + DOCUMENTED -> DOCUMENTED (since FundingLabel maxes at DOCUMENTED)
    assert (
        evaluate_financial_claim_confidence(
            TransactionLabel.ON_CHAIN_VERIFIED,
            OwnershipLabel.OWNERSHIP_VERIFIED,
            FundingLabel.DOCUMENTED,
        )
        == ConfidenceLevel.DOCUMENTED
    )
    # VERIFIED + DOCUMENTED + INFERRED -> INFERRED
    assert (
        evaluate_financial_claim_confidence(
            TransactionLabel.ON_CHAIN_VERIFIED,
            OwnershipLabel.DOCUMENTED,
            FundingLabel.INFERRED,
        )
        == ConfidenceLevel.INFERRED
    )
    # VERIFIED + DOCUMENTED + UNKNOWN -> UNKNOWN (verified transfer with unknown purpose!)
    assert (
        evaluate_financial_claim_confidence(
            TransactionLabel.ON_CHAIN_VERIFIED,
            OwnershipLabel.DOCUMENTED,
            FundingLabel.UNKNOWN,
        )
        == ConfidenceLevel.UNKNOWN
    )
    # UNVERIFIED + OWNERSHIP_VERIFIED + DOCUMENTED -> UNKNOWN (documented grant with unverified payout!)
    assert (
        evaluate_financial_claim_confidence(
            TransactionLabel.UNVERIFIED,
            OwnershipLabel.OWNERSHIP_VERIFIED,
            FundingLabel.DOCUMENTED,
        )
        == ConfidenceLevel.UNKNOWN
    )
    # N/A rejected on financial claim
    with pytest.raises(ValueError, match="cannot be NOT_APPLICABLE"):
        evaluate_financial_claim_confidence(
            TransactionLabel.ON_CHAIN_VERIFIED,
            OwnershipLabel.NOT_APPLICABLE,
            FundingLabel.DOCUMENTED,
        )

    now = datetime(2026, 7, 1, tzinfo=timezone.utc)
    tx_h = "0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    e_doc = Edge(
        edge_id="edge:1",
        source_id="a:1",
        target_id="b:1",
        relation=EdgeRelation.OWNS,
        transaction_label=TransactionLabel.NOT_APPLICABLE,
        ownership_label=OwnershipLabel.DOCUMENTED,
        funding_label=TransactionLabel.NOT_APPLICABLE.value,  # type: ignore[arg-type]
        evidence_url="https://synthetic.example/1",
        evidence_ids=["evidence:syn:1"],
        observed_at=now,
        method_version="v1",
        dataset_status=DatasetStatus.SYNTHETIC,
    )
    e_inf = Edge(
        edge_id="edge:2",
        source_id="b:1",
        target_id="c:1",
        relation=EdgeRelation.FUNDS,
        amount="100",
        currency="OP",
        transaction_label=TransactionLabel.ON_CHAIN_VERIFIED,
        ownership_label=OwnershipLabel.DOCUMENTED,
        funding_label=FundingLabel.INFERRED,
        tx_hash=tx_h,
        evidence_url="https://synthetic.example/2",
        evidence_ids=["evidence:syn:1"],
        observed_at=now,
        method_version="v1",
        dataset_status=DatasetStatus.SYNTHETIC,
    )
    assert propagate_path_confidence([]) == ConfidenceLevel.UNKNOWN
    assert propagate_path_confidence([e_doc, e_inf]) == ConfidenceLevel.INFERRED
    # Underlying edge labels remain preserved
    assert e_doc.overall_label == ConfidenceLevel.DOCUMENTED


def test_documented_path_amount_similarity_inferred_unpaid_award_and_unknown_transfer() -> None:
    now = datetime(2026, 2, 23, tzinfo=timezone.utc)
    disburser = "0x3f750de67a00e8606ac74c298e4f910c721e1e37"
    doc_wallet = "0xbc125d485ee2f414c84674085538118265d3f168"
    mystery_wallet = "0x69ecafbac149ab7b0d6af080289542c615e53021"
    random_wallet = "0x9999999999999999999999999999999999999999"
    blk_h = "0xaea27d48c389186d4035f5fcdcc22b8016b4c9cf77fd882f74a0a1bc48b12154"

    ev = Evidence(
        evidence_id="evidence:syn:ev1",
        source_url="https://synthetic.example/ev1",
        source_type=SourceType.SYNTHETIC_FIXTURE,
        snapshot_id="syn",
        raw_path="raw/ev1.json",
        raw_sha256="1" * 64,
        fetched_at=now,
        record_locator="$[0]",
        method_version="v1",
        dataset_status=DatasetStatus.SYNTHETIC,
    )

    grants = [
        # Grant 1: Documented recipient wallet + verified payout -> DOCUMENTED
        Grant(
            grant_id="grant:syn:s8:oz",
            program_id="grant_program:syn",
            round_id="s8",
            recipient_id="project:oz",
            awarded_amount="25000",
            currency="OP",
            status=GrantStatus.ALLOCATED,
            evidence_ids=[ev.evidence_id],
            dataset_status=DatasetStatus.SYNTHETIC,
        ),
        # Grant 2: Solhint-like case — exact 8471.83 payout goes to mystery_wallet (ownership UNKNOWN, funding INFERRED -> overall UNKNOWN)
        Grant(
            grant_id="grant:syn:s8:solhint",
            program_id="grant_program:syn",
            round_id="s8",
            recipient_id="project:solhint",
            awarded_amount="8471.83",
            currency="OP",
            status=GrantStatus.ALLOCATED,
            evidence_ids=[ev.evidence_id],
            dataset_status=DatasetStatus.SYNTHETIC,
        ),
        # Grant 3: Unpaid award (no transfer on-chain -> UNVERIFIED tx, award NOT converted to cash)
        Grant(
            grant_id="grant:syn:s8:unpaid",
            program_id="grant_program:syn",
            round_id="s8",
            recipient_id="project:unpaid",
            awarded_amount="11798.47",
            currency="OP",
            status=GrantStatus.ALLOCATED,
            evidence_ids=[ev.evidence_id],
            dataset_status=DatasetStatus.SYNTHETIC,
        ),
    ]

    tx1 = "0x1111111111111111111111111111111111111111111111111111111111111111"
    tx2 = "0x2222222222222222222222222222222222222222222222222222222222222222"
    tx3 = "0x3333333333333333333333333333333333333333333333333333333333333333"
    opx = "0x1828bff08bd244f7990eddcd9b19cc654b33cdb4"
    opx_asset = f"eip155:10/erc20:{opx}"

    transfers = [
        Transfer(
            transfer_id=make_transfer_id(10, tx1, "log:1"),
            chain_id=10,
            tx_hash=tx1,
            locator="log:1",
            event_index=1,
            asset_id=opx_asset,
            currency="OPx",
            token_contract=opx,
            from_address=disburser,
            to_address=doc_wallet,
            amount_raw=str(25000 * 10**18),
            decimals=18,
            amount="25000",
            block_number=100,
            block_hash=blk_h,
            timestamp=now,
            execution_status=ExecutionStatus.SUCCESS,
            transaction_label=TransactionLabel.ON_CHAIN_VERIFIED,
            evidence_ids=[ev.evidence_id],
            dataset_status=DatasetStatus.SYNTHETIC,
        ),
        Transfer(
            transfer_id=make_transfer_id(10, tx2, "log:2"),
            chain_id=10,
            tx_hash=tx2,
            locator="log:2",
            event_index=2,
            asset_id=opx_asset,
            currency="OPx",
            token_contract=opx,
            from_address=disburser,
            to_address=mystery_wallet,
            amount_raw=str(847183 * 10**16),
            decimals=18,
            amount="8471.83",
            block_number=101,
            block_hash=blk_h,
            timestamp=now,
            execution_status=ExecutionStatus.SUCCESS,
            transaction_label=TransactionLabel.ON_CHAIN_VERIFIED,
            evidence_ids=[ev.evidence_id],
            dataset_status=DatasetStatus.SYNTHETIC,
        ),
        # Unlinked transfer -> verified on-chain, unknown funding purpose -> overall UNKNOWN
        Transfer(
            transfer_id=make_transfer_id(10, tx3, "log:3"),
            chain_id=10,
            tx_hash=tx3,
            locator="log:3",
            event_index=3,
            asset_id=opx_asset,
            currency="OPx",
            token_contract=opx,
            from_address=doc_wallet,
            to_address=random_wallet,
            amount_raw=str(500 * 10**18),
            decimals=18,
            amount="500",
            block_number=102,
            block_hash=blk_h,
            timestamp=now,
            execution_status=ExecutionStatus.SUCCESS,
            transaction_label=TransactionLabel.ON_CHAIN_VERIFIED,
            evidence_ids=[ev.evidence_id],
            dataset_status=DatasetStatus.SYNTHETIC,
        ),
    ]

    wid_doc = make_wallet_id(10, doc_wallet)
    wallet_claims = {
        wid_doc: [
            WalletOwnershipClaim(
                claim_id="c1",
                wallet_id=wid_doc,
                chain_id=10,
                address=doc_wallet,
                owner_entity_id="project:oz",
                ownership_label=OwnershipLabel.DOCUMENTED,
                evidence_ids=[ev.evidence_id],
                evidence_url=ev.source_url,
                reason="Published Safe",
                observed_at=now,
                dataset_status=DatasetStatus.SYNTHETIC,
            )
        ]
    }

    out = verify_funding_links_and_build_edges(
        grants=grants,
        transfers=transfers,
        wallet_claims_by_id=wallet_claims,
        evidence_by_id={ev.evidence_id: ev},
        disburser_addresses={disburser},
        dataset_status=DatasetStatus.SYNTHETIC,
    )

    claims_by_grant = {c.grant_id: c for c in out.link_claims}
    # 1. Documented trail -> DOCUMENTED
    assert claims_by_grant["grant:syn:s8:oz"].overall_label == ConfidenceLevel.DOCUMENTED
    assert claims_by_grant["grant:syn:s8:oz"].paid_slice_amount == "25000"

    # 2. Amount similarity to undocumented wallet -> funding INFERRED, ownership UNKNOWN, overall UNKNOWN
    c_sol = claims_by_grant["grant:syn:s8:solhint"]
    assert c_sol.funding_label == FundingLabel.INFERRED
    assert c_sol.ownership_label == OwnershipLabel.UNKNOWN
    assert c_sol.overall_label == ConfidenceLevel.UNKNOWN

    # 3. Unpaid grant -> UNVERIFIED tx, paid_slice_amount=None (not converted to cash!)
    c_unpaid = claims_by_grant["grant:syn:s8:unpaid"]
    assert c_unpaid.transaction_label == TransactionLabel.UNVERIFIED
    assert c_unpaid.paid_slice_amount is None
    assert c_unpaid.overall_label == ConfidenceLevel.UNKNOWN

    # 4. Unlinked transfer edge has transaction=ON_CHAIN_VERIFIED, funding=UNKNOWN, overall=UNKNOWN
    tx_edges = {e.tx_hash: e for e in out.transfer_edges}
    assert tx_edges[tx3].transaction_label == TransactionLabel.ON_CHAIN_VERIFIED
    assert tx_edges[tx3].funding_label == FundingLabel.UNKNOWN
    assert tx_edges[tx3].overall_label == ConfidenceLevel.UNKNOWN

    # 5. Conservative vs generous candidates
    cons, gen = select_attribution_candidates(out.link_claims)
    assert [c.grant_id for c in cons] == ["grant:syn:s8:oz"]
    assert len(gen) == 3
