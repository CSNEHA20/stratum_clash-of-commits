"""Module 4: Independent on-chain transaction and event execution verification.

Verifies candidate ERC-20, native, and internal transfers against raw JSON-RPC
transaction, receipt, and block responses. Never infers wallet ownership or
grant funding purpose. Keeps network gas fees strictly separate from value moved.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from evidence.ids import (
    make_transfer_id,
    normalize_evm_address,
    normalize_tx_hash,
)
from evidence.models import (
    DatasetStatus,
    ExecutionStatus,
    TransactionLabel,
    Transfer,
)
from evidence.normalize import parse_exact_decimal

# Keccak-256("Transfer(address,address,uint256)")
ERC20_TRANSFER_TOPIC0 = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"


class VerifiedAssetSpec(BaseModel):
    """Credible verified token/native asset metadata (never guessed from unverified symbols)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    chain_id: int
    token_contract: str | None  # None for native gas token
    symbol: str
    decimals: int = Field(ge=0, le=36)
    asset_id: str


DEFAULT_OPTIMISM_ASSETS: dict[tuple[int, str | None], VerifiedAssetSpec] = {
    (10, None): VerifiedAssetSpec(
        chain_id=10,
        token_contract=None,
        symbol="ETH",
        decimals=18,
        asset_id="eip155:10/slip44:60",
    ),
    (10, "0x4200000000000000000000000000000000000042"): VerifiedAssetSpec(
        chain_id=10,
        token_contract="0x4200000000000000000000000000000000000042",
        symbol="OP",
        decimals=18,
        asset_id="eip155:10/erc20:0x4200000000000000000000000000000000000042",
    ),
    (10, "0x1828bff08bd244f7990eddcd9b19cc654b33cdb4"): VerifiedAssetSpec(
        chain_id=10,
        token_contract="0x1828bff08bd244f7990eddcd9b19cc654b33cdb4",
        symbol="OPx",
        decimals=18,
        asset_id="eip155:10/erc20:0x1828bff08bd244f7990eddcd9b19cc654b33cdb4",
    ),
    (10, "0x0b2c639c533813f4aa9d7837caf62653d097ff85"): VerifiedAssetSpec(
        chain_id=10,
        token_contract="0x0b2c639c533813f4aa9d7837caf62653d097ff85",
        symbol="USDC",
        decimals=6,
        asset_id="eip155:10/erc20:0x0b2c639c533813f4aa9d7837caf62653d097ff85",
    ),
}


class CandidateTransfer(BaseModel):
    """Unverified candidate transfer discovered from grant records or block explorer."""

    model_config = ConfigDict(extra="forbid")

    chain_id: int = Field(gt=0)
    tx_hash: str
    transfer_kind: str = Field(description="'erc20' | 'native' | 'internal'")
    locator: str = Field(description="'log:<idx>' | 'native:top' | 'trace:<addr>'")
    event_index: int | None = None
    token_contract: str | None = None
    from_address: str
    to_address: str
    amount_raw: str
    explorer_evidence_id: str | None = None


class TransferVerificationOutcome(BaseModel):
    """Result of independent RPC verification for a single candidate transfer."""

    model_config = ConfigDict(extra="forbid")

    verified: bool
    transaction_label: TransactionLabel
    execution_status: ExecutionStatus
    reason: str
    network_fee_wei: str | None = None
    transfer: Transfer | None = None


def _decode_topic_address(topic_hex: str) -> str:
    clean = topic_hex.lower()
    if clean.startswith("0x"):
        clean = clean[2:]
    if len(clean) != 64:
        raise ValueError(f"Invalid 32-byte indexed address topic: {topic_hex!r}")
    return normalize_evm_address("0x" + clean[-40:])


def _hex_to_int(val: Any) -> int:
    if isinstance(val, int) and not isinstance(val, bool):
        return val
    if isinstance(val, str):
        s = val.strip().lower()
        return int(s, 16) if s.startswith("0x") else int(s, 10)
    raise ValueError(f"Expected hex or int value, got {val!r}")


def verify_candidate_transfer_against_rpc(
    candidate: CandidateTransfer,
    *,
    rpc_chain_id_hex: str | None,
    rpc_tx: dict[str, Any] | None,
    rpc_receipt: dict[str, Any] | None,
    rpc_block: dict[str, Any] | None,
    rpc_evidence_ids: list[str],
    asset_registry: dict[tuple[int, str | None], VerifiedAssetSpec] | None = None,
    dataset_status: DatasetStatus = DatasetStatus.REAL,
) -> TransferVerificationOutcome:
    """Verify a candidate transfer against raw RPC `tx`, `receipt`, and `block` objects."""
    registry = asset_registry if asset_registry is not None else DEFAULT_OPTIMISM_ASSETS
    norm_tx = normalize_tx_hash(candidate.tx_hash)
    norm_from = normalize_evm_address(candidate.from_address)
    norm_to = normalize_evm_address(candidate.to_address)
    norm_token = normalize_evm_address(candidate.token_contract) if candidate.token_contract else None

    all_evidence_ids: list[str] = []
    if candidate.explorer_evidence_id:
        all_evidence_ids.append(candidate.explorer_evidence_id)
    for eid in rpc_evidence_ids:
        if eid not in all_evidence_ids:
            all_evidence_ids.append(eid)

    # 1. Check RPC availability
    if not rpc_chain_id_hex or not rpc_tx or not rpc_receipt or not rpc_block:
        return TransferVerificationOutcome(
            verified=False,
            transaction_label=TransactionLabel.UNVERIFIED,
            execution_status=ExecutionStatus.UNVERIFIED,
            reason="RPC unavailable or missing chainId/tx/receipt/block response",
        )

    # 2. Check chain identity
    observed_chain_id = _hex_to_int(rpc_chain_id_hex)
    if observed_chain_id != candidate.chain_id:
        return TransferVerificationOutcome(
            verified=False,
            transaction_label=TransactionLabel.UNVERIFIED,
            execution_status=ExecutionStatus.UNVERIFIED,
            reason=f"Chain ID mismatch: expected {candidate.chain_id}, RPC returned {observed_chain_id}",
        )

    # 3. Check tx hash and block linkage
    rcpt_tx_hash = normalize_tx_hash(rpc_receipt.get("transactionHash", ""))
    tx_obj_hash = normalize_tx_hash(rpc_tx.get("hash", ""))
    if rcpt_tx_hash != norm_tx or tx_obj_hash != norm_tx:
        return TransferVerificationOutcome(
            verified=False,
            transaction_label=TransactionLabel.UNVERIFIED,
            execution_status=ExecutionStatus.UNVERIFIED,
            reason="Transaction hash mismatch between candidate, tx, and receipt",
        )

    block_num = _hex_to_int(rpc_receipt["blockNumber"])
    block_hash = normalize_tx_hash(rpc_receipt["blockHash"])
    header_block_hash = normalize_tx_hash(rpc_block.get("hash", ""))
    if block_hash != header_block_hash or _hex_to_int(rpc_block.get("number", "0x0")) != block_num:
        return TransferVerificationOutcome(
            verified=False,
            transaction_label=TransactionLabel.UNVERIFIED,
            execution_status=ExecutionStatus.UNVERIFIED,
            reason="Block hash or number mismatch between receipt and block header",
        )

    block_ts = datetime.fromtimestamp(_hex_to_int(rpc_block["timestamp"]), tz=timezone.utc)

    # Compute gas fee separately so network fees never enter funding amounts
    gas_used = _hex_to_int(rpc_receipt.get("gasUsed", "0x0"))
    eff_price = _hex_to_int(rpc_receipt.get("effectiveGasPrice", rpc_tx.get("gasPrice", "0x0")))
    fee_wei = str(gas_used * eff_price)

    # 4. Check execution status
    status_int = _hex_to_int(rpc_receipt.get("status", "0x0"))
    if status_int != 1:
        return TransferVerificationOutcome(
            verified=False,
            transaction_label=TransactionLabel.UNVERIFIED,
            execution_status=ExecutionStatus.REVERTED,
            reason="Transaction receipt status is 0x0 (reverted)",
            network_fee_wei=fee_wei,
        )

    # 5. Check asset decimals registry (reject unverified / spoof tokens!)
    asset_spec = registry.get((candidate.chain_id, norm_token))
    if asset_spec is None:
        return TransferVerificationOutcome(
            verified=False,
            transaction_label=TransactionLabel.UNVERIFIED,
            execution_status=ExecutionStatus.UNVERIFIED,
            reason=f"Unsupported or unverified token contract for chain {candidate.chain_id}: {norm_token!r}",
            network_fee_wei=fee_wei,
        )

    # 6. Branch by transfer kind
    kind = candidate.transfer_kind.lower()
    if kind == "internal":
        # Internal EVM calls require trace proof; never promote top-level tx.value!
        return TransferVerificationOutcome(
            verified=False,
            transaction_label=TransactionLabel.UNVERIFIED,
            execution_status=ExecutionStatus.UNVERIFIED,
            reason="UNSUPPORTED_INTERNAL_CALL_NO_TRACE_PROOF: internal trace verification source not enabled",
            network_fee_wei=fee_wei,
        )

    if kind == "native":
        if norm_token is not None or candidate.locator != "native:top":
            return TransferVerificationOutcome(
                verified=False,
                transaction_label=TransactionLabel.UNVERIFIED,
                execution_status=ExecutionStatus.UNVERIFIED,
                reason="Native transfer requires token_contract=None and locator='native:top'",
                network_fee_wei=fee_wei,
            )
        tx_from = normalize_evm_address(rpc_tx.get("from", ""))
        tx_to_raw = rpc_tx.get("to")
        tx_to = normalize_evm_address(tx_to_raw) if tx_to_raw else ""
        tx_val = str(_hex_to_int(rpc_tx.get("value", "0x0")))
        if tx_from != norm_from or tx_to != norm_to or tx_val != candidate.amount_raw:
            return TransferVerificationOutcome(
                verified=False,
                transaction_label=TransactionLabel.UNVERIFIED,
                execution_status=ExecutionStatus.UNVERIFIED,
                reason=(
                    f"Native tx mismatch: expected ({norm_from}->{norm_to}, {candidate.amount_raw}), "
                    f"got ({tx_from}->{tx_to}, {tx_val})"
                ),
                network_fee_wei=fee_wei,
            )

    elif kind == "erc20":
        if norm_token is None or candidate.event_index is None:
            return TransferVerificationOutcome(
                verified=False,
                transaction_label=TransactionLabel.UNVERIFIED,
                execution_status=ExecutionStatus.UNVERIFIED,
                reason="ERC-20 transfer requires token_contract and event_index",
                network_fee_wei=fee_wei,
            )
        matched_log: dict[str, Any] | None = None
        for log_entry in rpc_receipt.get("logs", []):
            if _hex_to_int(log_entry.get("logIndex", "-1")) == candidate.event_index:
                matched_log = log_entry
                break

        if matched_log is None:
            return TransferVerificationOutcome(
                verified=False,
                transaction_label=TransactionLabel.UNVERIFIED,
                execution_status=ExecutionStatus.UNVERIFIED,
                reason=f"No log with logIndex={candidate.event_index} found in RPC receipt",
                network_fee_wei=fee_wei,
            )

        log_addr = normalize_evm_address(matched_log.get("address", ""))
        topics = [t.lower() for t in matched_log.get("topics", [])]
        if log_addr != norm_token:
            return TransferVerificationOutcome(
                verified=False,
                transaction_label=TransactionLabel.UNVERIFIED,
                execution_status=ExecutionStatus.UNVERIFIED,
                reason=f"ERC-20 log contract mismatch: expected {norm_token}, got {log_addr}",
                network_fee_wei=fee_wei,
            )
        if len(topics) < 3 or topics[0] != ERC20_TRANSFER_TOPIC0:
            return TransferVerificationOutcome(
                verified=False,
                transaction_label=TransactionLabel.UNVERIFIED,
                execution_status=ExecutionStatus.UNVERIFIED,
                reason="Receipt log is not a valid ERC-20 Transfer(address,address,uint256) event",
                network_fee_wei=fee_wei,
            )

        log_from = _decode_topic_address(topics[1])
        log_to = _decode_topic_address(topics[2])
        log_amount_raw = str(_hex_to_int(matched_log.get("data", "0x0")))
        if log_from != norm_from or log_to != norm_to or log_amount_raw != candidate.amount_raw:
            return TransferVerificationOutcome(
                verified=False,
                transaction_label=TransactionLabel.UNVERIFIED,
                execution_status=ExecutionStatus.UNVERIFIED,
                reason=(
                    f"ERC-20 Transfer event mismatch: expected ({norm_from}->{norm_to}, {candidate.amount_raw}), "
                    f"got ({log_from}->{log_to}, {log_amount_raw})"
                ),
                network_fee_wei=fee_wei,
            )
    else:
        return TransferVerificationOutcome(
            verified=False,
            transaction_label=TransactionLabel.UNVERIFIED,
            execution_status=ExecutionStatus.UNVERIFIED,
            reason=f"Unsupported transfer_kind: {candidate.transfer_kind!r}",
            network_fee_wei=fee_wei,
        )

    human_amount = parse_exact_decimal(
        Decimal(candidate.amount_raw) / (Decimal(10) ** asset_spec.decimals)
    )
    assert human_amount is not None

    transfer = Transfer(
        transfer_id=make_transfer_id(candidate.chain_id, norm_tx, candidate.locator),
        chain_id=candidate.chain_id,
        tx_hash=norm_tx,
        locator=candidate.locator,
        event_index=candidate.event_index,
        asset_id=asset_spec.asset_id,
        currency=asset_spec.symbol,
        token_contract=norm_token,
        from_address=norm_from,
        to_address=norm_to,
        amount_raw=candidate.amount_raw,
        decimals=asset_spec.decimals,
        amount=human_amount,
        block_number=block_num,
        block_hash=block_hash,
        timestamp=block_ts,
        execution_status=ExecutionStatus.SUCCESS,
        transaction_label=TransactionLabel.ON_CHAIN_VERIFIED,
        evidence_ids=all_evidence_ids,
        dataset_status=dataset_status,
    )
    return TransferVerificationOutcome(
        verified=True,
        transaction_label=TransactionLabel.ON_CHAIN_VERIFIED,
        execution_status=ExecutionStatus.SUCCESS,
        reason="Matched chainId, block header, successful receipt, and Transfer event/value",
        network_fee_wei=fee_wei,
        transfer=transfer,
    )


def deduplicate_verified_transfers(transfers: list[Transfer]) -> list[Transfer]:
    """Deduplicate verified transfers strictly by `(chain_id, tx_hash_lower, locator)`."""
    by_key: dict[tuple[int, str, str], Transfer] = {}
    for tr in transfers:
        key = (tr.chain_id, tr.tx_hash.lower(), tr.locator)
        if key not in by_key:
            by_key[key] = tr
        else:
            existing = by_key[key]
            merged_eids = list(existing.evidence_ids)
            for eid in tr.evidence_ids:
                if eid not in merged_eids:
                    merged_eids.append(eid)
            by_key[key] = existing.model_copy(update={"evidence_ids": merged_eids})
    return [by_key[k] for k in sorted(by_key.keys())]
