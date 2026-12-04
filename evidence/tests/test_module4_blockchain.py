"""Module 4 tests: RPC receipt verification, multi-log txs, spoof tokens, and error handling."""

from __future__ import annotations

import copy
from pathlib import Path

from evidence.models import DatasetStatus, ExecutionStatus, TransactionLabel
from evidence.transaction_verification import (
    DEFAULT_OPTIMISM_ASSETS,
    ERC20_TRANSFER_TOPIC0,
    CandidateTransfer,
    deduplicate_verified_transfers,
    verify_candidate_transfer_against_rpc,
)

TX_HASH = "0x3db9aca4e1a52769da53f7f3cfa25dd128d39a5e9c078fb5ba9ef647b0815f31"
BLK_HASH = "0xac17a09cdf7eff4ace2b335d75538d7c87c3ecb4d679beca9d8ef0450f06186a"
FROM_OPX = "0x1828bff08bd244f7990eddcd9b19cc654b33cdb4"
TO_SAFE = "0xbc125d485ee2f414c84674085538118265d3f168"
ZERO_ADDR = "0x0000000000000000000000000000000000000000"
OP_TOKEN = "0x4200000000000000000000000000000000000042"
OPX_TOKEN = "0x1828bff08bd244f7990eddcd9b19cc654b33cdb4"


def _pad_topic_addr(addr: str) -> str:
    return "0x" + ("0" * 24) + addr.lower()[2:]


def _pad_uint256(val: int) -> str:
    return "0x" + hex(val)[2:].zfill(64)


def _sample_rpc_bundle() -> tuple[str, dict, dict, dict]:
    raw_25k = 25000 * (10**18)
    rpc_tx = {
        "hash": TX_HASH,
        "from": "0xc4e7263dd870a29f1cfe438d1a7db48547b16888",
        "to": TO_SAFE,
        "value": "0x0",
        "gasPrice": "0x3b9aca00",
    }
    rpc_receipt = {
        "transactionHash": TX_HASH,
        "blockNumber": hex(148258125),
        "blockHash": BLK_HASH,
        "status": "0x1",
        "gasUsed": hex(210000),
        "effectiveGasPrice": hex(1_000_000),
        "logs": [
            {
                "logIndex": hex(100),
                "address": OPX_TOKEN,
                "topics": [
                    ERC20_TRANSFER_TOPIC0,
                    _pad_topic_addr(TO_SAFE),
                    _pad_topic_addr(ZERO_ADDR),
                ],
                "data": _pad_uint256(raw_25k),
            },
            {
                "logIndex": hex(101),
                "address": OP_TOKEN,
                "topics": [
                    ERC20_TRANSFER_TOPIC0,
                    _pad_topic_addr(FROM_OPX),
                    _pad_topic_addr(TO_SAFE),
                ],
                "data": _pad_uint256(raw_25k),
            },
        ],
    }
    rpc_block = {
        "number": hex(148258125),
        "hash": BLK_HASH,
        "timestamp": hex(1772115027),  # 2026-02-26T14:10:27Z
    }
    return "0xa", rpc_tx, rpc_receipt, rpc_block


def test_multiple_logs_in_single_tx_and_deduplication() -> None:
    chain_hex, rpc_tx, rpc_rcpt, rpc_blk = _sample_rpc_bundle()
    raw_25k_str = str(25000 * (10**18))

    cand_burn = CandidateTransfer(
        chain_id=10,
        tx_hash=TX_HASH,
        transfer_kind="erc20",
        locator="log:100",
        event_index=100,
        token_contract=OPX_TOKEN,
        from_address=TO_SAFE,
        to_address=ZERO_ADDR,
        amount_raw=raw_25k_str,
    )
    cand_unwrap = CandidateTransfer(
        chain_id=10,
        tx_hash=TX_HASH,
        transfer_kind="erc20",
        locator="log:101",
        event_index=101,
        token_contract=OP_TOKEN,
        from_address=FROM_OPX,
        to_address=TO_SAFE,
        amount_raw=raw_25k_str,
    )

    out1 = verify_candidate_transfer_against_rpc(
        cand_burn,
        rpc_chain_id_hex=chain_hex,
        rpc_tx=rpc_tx,
        rpc_receipt=rpc_rcpt,
        rpc_block=rpc_blk,
        rpc_evidence_ids=["evidence:syn:rpc-1"],
        dataset_status=DatasetStatus.SYNTHETIC,
    )
    out2 = verify_candidate_transfer_against_rpc(
        cand_unwrap,
        rpc_chain_id_hex=chain_hex,
        rpc_tx=rpc_tx,
        rpc_receipt=rpc_rcpt,
        rpc_block=rpc_blk,
        rpc_evidence_ids=["evidence:syn:rpc-1"],
        dataset_status=DatasetStatus.SYNTHETIC,
    )
    assert out1.verified is True and out1.transfer is not None
    assert out2.verified is True and out2.transfer is not None
    assert out1.transfer.transfer_id != out2.transfer.transfer_id
    assert out2.transfer.amount == "25000"
    assert out2.network_fee_wei == str(210000 * 1_000_000)  # Fee kept separate!

    # Duplicate log input deduplicates cleanly by (chain_id, tx_hash, locator)
    deduped = deduplicate_verified_transfers([out1.transfer, out2.transfer, out2.transfer])
    assert len(deduped) == 2


def test_failed_receipt_wrong_chain_wrong_fields_missing_decimals_and_unavailable_rpc() -> None:
    chain_hex, rpc_tx, rpc_rcpt, rpc_blk = _sample_rpc_bundle()
    base_cand = CandidateTransfer(
        chain_id=10,
        tx_hash=TX_HASH,
        transfer_kind="erc20",
        locator="log:101",
        event_index=101,
        token_contract=OP_TOKEN,
        from_address=FROM_OPX,
        to_address=TO_SAFE,
        amount_raw=str(25000 * (10**18)),
    )

    # 1. Unavailable RPC
    res_unavail = verify_candidate_transfer_against_rpc(
        base_cand,
        rpc_chain_id_hex=None,
        rpc_tx=None,
        rpc_receipt=None,
        rpc_block=None,
        rpc_evidence_ids=[],
        dataset_status=DatasetStatus.SYNTHETIC,
    )
    assert not res_unavail.verified
    assert res_unavail.transaction_label == TransactionLabel.UNVERIFIED

    # 2. Wrong chain ID (0x1 Ethereum instead of 0xa Optimism)
    res_chain = verify_candidate_transfer_against_rpc(
        base_cand,
        rpc_chain_id_hex="0x1",
        rpc_tx=rpc_tx,
        rpc_receipt=rpc_rcpt,
        rpc_block=rpc_blk,
        rpc_evidence_ids=["evidence:syn:rpc"],
        dataset_status=DatasetStatus.SYNTHETIC,
    )
    assert not res_chain.verified
    assert "Chain ID mismatch" in res_chain.reason

    # 3. Reverted receipt (status = 0x0)
    rev_rcpt = copy.deepcopy(rpc_rcpt)
    rev_rcpt["status"] = "0x0"
    res_rev = verify_candidate_transfer_against_rpc(
        base_cand,
        rpc_chain_id_hex=chain_hex,
        rpc_tx=rpc_tx,
        rpc_receipt=rev_rcpt,
        rpc_block=rpc_blk,
        rpc_evidence_ids=["evidence:syn:rpc"],
        dataset_status=DatasetStatus.SYNTHETIC,
    )
    assert not res_rev.verified
    assert res_rev.execution_status == ExecutionStatus.REVERTED

    # 4. Wrong recipient / wrong amount
    wrong_amt_cand = base_cand.model_copy(update={"amount_raw": "999"})
    res_amt = verify_candidate_transfer_against_rpc(
        wrong_amt_cand,
        rpc_chain_id_hex=chain_hex,
        rpc_tx=rpc_tx,
        rpc_receipt=rpc_rcpt,
        rpc_block=rpc_blk,
        rpc_evidence_ids=["evidence:syn:rpc"],
        dataset_status=DatasetStatus.SYNTHETIC,
    )
    assert not res_amt.verified
    assert "Transfer event mismatch" in res_amt.reason

    # 5. Missing decimals / spoof token contract (e.g. Unicode phishing token)
    spoof_cand = base_cand.model_copy(
        update={"token_contract": "0xdeaddeaddeaddeaddeaddeaddeaddeaddeaddead"}
    )
    res_spoof = verify_candidate_transfer_against_rpc(
        spoof_cand,
        rpc_chain_id_hex=chain_hex,
        rpc_tx=rpc_tx,
        rpc_receipt=rpc_rcpt,
        rpc_block=rpc_blk,
        rpc_evidence_ids=["evidence:syn:rpc"],
        asset_registry=DEFAULT_OPTIMISM_ASSETS,
        dataset_status=DatasetStatus.SYNTHETIC,
    )
    assert not res_spoof.verified
    assert "Unsupported or unverified token contract" in res_spoof.reason

    # 6. Unsupported internal call must NOT promote top-level tx value
    internal_cand = base_cand.model_copy(
        update={"transfer_kind": "internal", "locator": "trace:0.1", "token_contract": None}
    )
    res_internal = verify_candidate_transfer_against_rpc(
        internal_cand,
        rpc_chain_id_hex=chain_hex,
        rpc_tx=rpc_tx,
        rpc_receipt=rpc_rcpt,
        rpc_block=rpc_blk,
        rpc_evidence_ids=["evidence:syn:rpc"],
        dataset_status=DatasetStatus.SYNTHETIC,
    )
    assert not res_internal.verified
    assert "UNSUPPORTED_INTERNAL_CALL_NO_TRACE_PROOF" in res_internal.reason
