"""Module 4: Blockchain connector for Optimism Blockscout v2 and JSON-RPC 2.0.

Captures all raw explorer and JSON-RPC responses via Module 2 (`SnapshotStore`),
extracts candidate ERC-20 transfers, and independently verifies each transfer
against Optimism JSON-RPC (`eth_chainId`, `eth_getTransactionByHash`,
`eth_getTransactionReceipt`, `eth_getBlockByNumber`).
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from evidence.ids import normalize_evm_address, normalize_tx_hash
from evidence.models import Evidence, SourceType, Transfer
from evidence.snapshots import FetchStatus, SnapshotHttpClient, SnapshotStore
from evidence.transaction_verification import (
    DEFAULT_OPTIMISM_ASSETS,
    CandidateTransfer,
    TransferVerificationOutcome,
    VerifiedAssetSpec,
    deduplicate_verified_transfers,
    verify_candidate_transfer_against_rpc,
)


class BlockchainIngestionResult(BaseModel):
    """Structured output of Module 4 ingestion and RPC verification."""

    model_config = ConfigDict(extra="forbid")

    verified_transfers: list[Transfer] = Field(default_factory=list)
    unverified_outcomes: list[dict[str, Any]] = Field(default_factory=list)
    evidence_records: list[Evidence] = Field(default_factory=list)


def _rpc_call(
    http_client: SnapshotHttpClient,
    store: SnapshotStore,
    rpc_url: str,
    method: str,
    params: list[Any],
    capture_suffix: str,
) -> tuple[Any | None, Evidence | None]:
    body = {"jsonrpc": "2.0", "method": method, "params": params, "id": 1}
    entry = http_client.fetch(
        rpc_url,
        source_type=SourceType.CHAIN_RPC,
        method="POST",
        headers={"Content-Type": "application/json"},
        json_body=body,
        capture_key=f"rpc_{method}_{capture_suffix}",
        file_ext=".json",
    )
    if entry.fetch_status != FetchStatus.SUCCESS:
        return None, None
    payload = store.read_json(entry.capture_key)
    if not isinstance(payload, dict) or payload.get("error") or "result" not in payload:
        return None, None
    ev = store.make_evidence(
        entry.capture_key,
        "$.result",
        evidence_slug=f"rpc-{method.lower()}",
    )
    return payload["result"], ev


def fetch_and_verify_tx_transfers(
    *,
    http_client: SnapshotHttpClient,
    store: SnapshotStore,
    blockscout_base_url: str,
    rpc_url: str,
    chain_id: int,
    tx_hashes: list[str],
    asset_registry: dict[tuple[int, str | None], VerifiedAssetSpec] | None = None,
) -> BlockchainIngestionResult:
    """Discover token transfers inside `tx_hashes` via Blockscout and verify each on RPC."""
    registry = asset_registry if asset_registry is not None else DEFAULT_OPTIMISM_ASSETS
    evidence_by_id: dict[str, Evidence] = {}
    verified_raw: list[Transfer] = []
    unverified: list[dict[str, Any]] = []

    chain_id_hex, chain_ev = _rpc_call(
        http_client, store, rpc_url, "eth_chainId", [], f"chain_{chain_id}"
    )
    if chain_ev:
        evidence_by_id[chain_ev.evidence_id] = chain_ev

    for raw_hash in tx_hashes:
        norm_tx = normalize_tx_hash(raw_hash)
        short_tx = norm_tx[2:18]

        # 1. Fetch Blockscout token-transfers list for this transaction
        explorer_url = f"{blockscout_base_url.rstrip('/')}/transactions/{norm_tx}/token-transfers"
        exp_entry = http_client.fetch(
            explorer_url,
            source_type=SourceType.BLOCK_EXPLORER,
            capture_key=f"blockscout_tx_transfers_{short_tx}",
            file_ext=".json",
        )
        candidates: list[CandidateTransfer] = []
        if exp_entry.fetch_status == FetchStatus.SUCCESS:
            exp_json = store.read_json(exp_entry.capture_key)
            items = exp_json.get("items", []) if isinstance(exp_json, dict) else []
            for idx, item in enumerate(items):
                tok = item.get("token") or {}
                tok_addr = tok.get("address_hash") or tok.get("address")
                log_idx_raw = item.get("log_index")
                if tok_addr is None or log_idx_raw is None:
                    continue
                log_idx = int(log_idx_raw)
                exp_ev = store.make_evidence(
                    exp_entry.capture_key,
                    f"$.items[{idx}]",
                    evidence_slug="blockscout-transfer",
                )
                evidence_by_id[exp_ev.evidence_id] = exp_ev
                candidates.append(
                    CandidateTransfer(
                        chain_id=chain_id,
                        tx_hash=norm_tx,
                        transfer_kind="erc20",
                        locator=f"log:{log_idx}",
                        event_index=log_idx,
                        token_contract=normalize_evm_address(tok_addr),
                        from_address=normalize_evm_address(item["from"]["hash"]),
                        to_address=normalize_evm_address(item["to"]["hash"]),
                        amount_raw=str(item["total"]["value"]),
                        explorer_evidence_id=exp_ev.evidence_id,
                    )
                )
        else:
            unverified.append(
                {
                    "tx_hash": norm_tx,
                    "reason": f"Explorer fetch failed: {exp_entry.fetch_status.value}",
                }
            )
            continue

        # 2. Fetch authoritative RPC tx, receipt, and block once per unique tx_hash
        rpc_tx, tx_ev = _rpc_call(
            http_client, store, rpc_url, "eth_getTransactionByHash", [norm_tx], short_tx
        )
        rpc_rcpt, rcpt_ev = _rpc_call(
            http_client, store, rpc_url, "eth_getTransactionReceipt", [norm_tx], short_tx
        )
        rpc_block: dict[str, Any] | None = None
        blk_ev: Evidence | None = None
        if isinstance(rpc_rcpt, dict) and rpc_rcpt.get("blockNumber"):
            blk_hex = rpc_rcpt["blockNumber"]
            rpc_block, blk_ev = _rpc_call(
                http_client,
                store,
                rpc_url,
                "eth_getBlockByNumber",
                [blk_hex, False],
                f"{chain_id}_{blk_hex}",
            )

        rpc_eids: list[str] = []
        for ev_item in (chain_ev, tx_ev, rcpt_ev, blk_ev):
            if ev_item is not None:
                evidence_by_id[ev_item.evidence_id] = ev_item
                rpc_eids.append(ev_item.evidence_id)

        # 3. Verify each candidate transfer log against RPC receipt & block
        for cand in candidates:
            outcome: TransferVerificationOutcome = verify_candidate_transfer_against_rpc(
                cand,
                rpc_chain_id_hex=chain_id_hex,
                rpc_tx=rpc_tx,
                rpc_receipt=rpc_rcpt,
                rpc_block=rpc_block,
                rpc_evidence_ids=rpc_eids,
                asset_registry=registry,
                dataset_status=store.manifest.dataset_status,
            )
            if outcome.verified and outcome.transfer is not None:
                verified_raw.append(outcome.transfer)
            else:
                unverified.append(
                    {
                        "tx_hash": norm_tx,
                        "locator": cand.locator,
                        "token_contract": cand.token_contract,
                        "reason": outcome.reason,
                    }
                )

    return BlockchainIngestionResult(
        verified_transfers=deduplicate_verified_transfers(verified_raw),
        unverified_outcomes=unverified,
        evidence_records=list(evidence_by_id.values()),
    )
