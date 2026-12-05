"""Adversarial checks for the v2 grant-to-transfer matcher."""

from datetime import datetime, timezone
from pathlib import Path

from evidence.export import load_bundle
from evidence.funding_verification import verify_funding_links_and_build_edges
from evidence.ids import make_wallet_id
from evidence.models import FundingLabel, OwnershipLabel
from evidence.wallet_verification import WalletOwnershipClaim


def test_explicit_partial_payout_and_fail_closed_filters():
    fixture = Path(__file__).parent / "fixtures/synthetic_bundle_v1.json"
    bundle = load_bundle(fixture)
    grant, transfer = bundle.grants[0], bundle.transfers[0]
    wallet_id = make_wallet_id(10, transfer.to_address)
    claim = WalletOwnershipClaim(
        claim_id="ownership:test", wallet_id=wallet_id, chain_id=10,
        address=transfer.to_address, owner_entity_id=grant.recipient_id,
        ownership_label=OwnershipLabel.DOCUMENTED, evidence_ids=grant.evidence_ids,
        reason="Fixture wallet reference", observed_at=datetime(2026, 7, 1, tzinfo=timezone.utc),
        dataset_status=bundle.dataset_status,
    )
    evidence = {ev.evidence_id: ev for ev in bundle.evidence_index}

    def check(g=grant, t=transfer, disbursers=None):
        return verify_funding_links_and_build_edges(
            grants=[g], transfers=[t], wallet_claims_by_id={wallet_id: [claim]},
            evidence_by_id=evidence,
            disburser_addresses={transfer.from_address} if disbursers is None else disbursers,
            method_version="evidence-v2.0.0", dataset_status=bundle.dataset_status,
        )

    assert check().link_claims[0].funding_label == FundingLabel.DOCUMENTED
    assert all(link.transfer_id is None for link in check(disbursers=set()).link_claims)
    assert all(link.transfer_id is None for link in check(g=grant.model_copy(update={"payout_tx_hashes": []})).link_claims)
    assert all(link.transfer_id is None for link in check(g=grant.model_copy(update={"asset_id": "eip155:10/erc20:0x0000000000000000000000000000000000000001"})).link_claims)
    assert all(link.transfer_id is None for link in check(g=grant.model_copy(update={"award_date": datetime(2026, 8, 1, tzinfo=timezone.utc)})).link_claims)
