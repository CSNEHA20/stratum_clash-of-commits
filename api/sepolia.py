"""Independent Ethereum Sepolia JSON-RPC transaction verification for STRATUM.

All Sepolia transfers are explicitly labelled TESTNET_DEMO and kept strictly separate
from historical Optimism funding records, USD coverage, and observed funding rankings.
Never trusts frontend-supplied transaction details.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

import httpx

SEPOLIA_CHAIN_ID = 11155111
SEPOLIA_CHAIN_NAME = "ethereum-sepolia"
SEPOLIA_EXPLORER_BASE = "https://sepolia.etherscan.io/tx/"
TX_HASH_RE = re.compile(r"^0x[0-9a-fA-F]{64}$")

DEFAULT_SEPOLIA_RPCS = (
    "https://ethereum-sepolia-rpc.publicnode.com",
    "https://sepolia.gateway.tenderly.co",
    "https://1rpc.io/sepolia",
    "https://sepolia.drpc.org",
)

TESTNET_DISCLAIMER = (
    "TESTNET_DEMO ONLY: This transaction occurred on Ethereum Sepolia Testnet (Chain ID 11155111) "
    "using test ETH with zero monetary value. It is NOT evidence of real open-source project funding, "
    "does NOT establish verified recipient ownership, and is excluded from historical Optimism funding, "
    "USD coverage, and observed funding rankings."
)


class SepoliaVerificationError(Exception):
    """Raised when Sepolia RPC verification fails or returns an invalid transaction."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


def get_sepolia_rpc_urls() -> list[str]:
    configured = os.environ.get("SEPOLIA_RPC_URL", "").strip()
    urls: list[str] = []
    if configured:
        for part in configured.split(","):
            u = part.strip()
            if u and u not in urls:
                urls.append(u)
    for fallback in DEFAULT_SEPOLIA_RPCS:
        if fallback not in urls:
            urls.append(fallback)
    return urls


def _hex_to_int(val: str | int | None) -> int:
    if val is None:
        return 0
    if isinstance(val, int):
        return val
    s = str(val).strip()
    if not s:
        return 0
    return int(s, 16) if s.startswith("0x") or s.startswith("0X") else int(s)


def _rpc_call(client: httpx.Client, url: str, method: str, params: list[Any], req_id: int) -> Any:
    resp = client.post(
        url,
        json={"jsonrpc": "2.0", "id": req_id, "method": method, "params": params},
        headers={"Content-Type": "application/json"},
    )
    resp.raise_for_status()
    payload = resp.json()
    if "error" in payload and payload["error"] is not None:
        raise SepoliaVerificationError(f"RPC error on {method}: {payload['error']}", status_code=502)
    return payload.get("result")


def canonical_sha256(obj: Any) -> str:
    raw = json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def verify_sepolia_transaction(
    tx_hash: str,
    *,
    project_id: str | None = None,
    project_name: str | None = None,
    source_flow: str = "verify_transaction",
    rpc_url: str | None = None,
    timeout: float = 15.0,
) -> dict[str, Any]:
    """Independently verify an Ethereum Sepolia transaction via JSON-RPC."""
    clean_hash = tx_hash.strip()
    if not TX_HASH_RE.match(clean_hash):
        raise SepoliaVerificationError(
            "Invalid transaction hash format. Expected 0x followed by 64 hexadecimal characters.",
            status_code=422,
        )
    norm_hash = clean_hash.lower()
    urls = [rpc_url.strip()] if rpc_url and rpc_url.strip() else get_sepolia_rpc_urls()

    last_err: Exception | None = None
    for url in urls:
        try:
            with httpx.Client(timeout=timeout) as client:
                chain_id_hex = _rpc_call(client, url, "eth_chainId", [], 1)
                chain_id = _hex_to_int(chain_id_hex)
                if chain_id != SEPOLIA_CHAIN_ID:
                    raise SepoliaVerificationError(
                        f"RPC endpoint {url} returned chain ID {chain_id}, expected Ethereum Sepolia ({SEPOLIA_CHAIN_ID}).",
                        status_code=502,
                    )

                tx = _rpc_call(client, url, "eth_getTransactionByHash", [norm_hash], 2)
                if not tx:
                    raise SepoliaVerificationError(
                        f"Transaction {norm_hash} was not found on Ethereum Sepolia ({url}).",
                        status_code=404,
                    )

                receipt = _rpc_call(client, url, "eth_getTransactionReceipt", [norm_hash], 3)
                latest_block_hex = _rpc_call(client, url, "eth_blockNumber", [], 4)
                latest_block = _hex_to_int(latest_block_hex)

                block_number: int | None = None
                block_timestamp_iso: str | None = None
                block_header_summary: dict[str, Any] | None = None
                tx_status = "PENDING"
                gas_used = 0
                effective_gas_price_wei = _hex_to_int(tx.get("gasPrice"))
                confirmations = 0

                if receipt is not None:
                    block_number = _hex_to_int(receipt.get("blockNumber"))
                    status_int = _hex_to_int(receipt.get("status"))
                    tx_status = "CONFIRMED" if status_int == 1 else "FAILED_REVERTED"
                    gas_used = _hex_to_int(receipt.get("gasUsed"))
                    if receipt.get("effectiveGasPrice") is not None:
                        effective_gas_price_wei = _hex_to_int(receipt.get("effectiveGasPrice"))
                    if block_number and latest_block >= block_number:
                        confirmations = latest_block - block_number + 1

                    block = _rpc_call(client, url, "eth_getBlockByNumber", [hex(block_number), False], 5)
                    if block:
                        ts_int = _hex_to_int(block.get("timestamp"))
                        if ts_int > 0:
                            block_timestamp_iso = datetime.fromtimestamp(ts_int, tz=timezone.utc).isoformat()
                        block_header_summary = {
                            "number": block.get("number"),
                            "hash": block.get("hash"),
                            "timestamp": block.get("timestamp"),
                        }

                value_wei = _hex_to_int(tx.get("value"))
                value_eth = str((Decimal(value_wei) / Decimal(10**18)).normalize())
                if "E" in value_eth or "e" in value_eth:
                    value_eth = format(Decimal(value_wei) / Decimal(10**18), "f").rstrip("0").rstrip(".") or "0"

                gas_fee_wei = gas_used * effective_gas_price_wei
                gas_fee_eth = format(Decimal(gas_fee_wei) / Decimal(10**18), "f").rstrip("0").rstrip(".") or "0"

                raw_evidence = {
                    "rpc_endpoint": url,
                    "eth_chainId": chain_id_hex,
                    "eth_blockNumber": latest_block_hex,
                    "transaction": tx,
                    "receipt": receipt,
                    "block": block_header_summary,
                }
                evidence_sha256 = canonical_sha256(raw_evidence)
                verified_at = datetime.now(timezone.utc).isoformat()
                chain_tx_id = f"{SEPOLIA_CHAIN_NAME}:{SEPOLIA_CHAIN_ID}:{norm_hash}"
                evidence_id = f"evidence:sepolia:{SEPOLIA_CHAIN_ID}:{norm_hash}"

                return {
                    "chain_tx_id": chain_tx_id,
                    "evidence_id": evidence_id,
                    "tx_hash": norm_hash,
                    "chain": SEPOLIA_CHAIN_NAME,
                    "chain_id": SEPOLIA_CHAIN_ID,
                    "currency": "SepoliaETH",
                    "label": "TESTNET_DEMO",
                    "tx_status": tx_status,
                    "tx_confidence": "ON_CHAIN_RPC_VERIFIED" if tx_status == "CONFIRMED" else tx_status,
                    "ownership_confidence": "UNVERIFIED_TESTNET_DEMO",
                    "funding_confidence": "EXCLUDED_TESTNET_DEMO",
                    "is_real_project_funding": False,
                    "ownership_verified": False,
                    "from_address": str(tx.get("from") or "").lower(),
                    "to_address": str(tx.get("to") or "").lower() if tx.get("to") else None,
                    "value_wei": str(value_wei),
                    "value_eth": value_eth,
                    "block_number": block_number,
                    "block_timestamp": block_timestamp_iso,
                    "latest_block_number": latest_block,
                    "confirmations": confirmations,
                    "gas_used": gas_used,
                    "effective_gas_price_wei": str(effective_gas_price_wei),
                    "gas_fee_wei": str(gas_fee_wei),
                    "gas_fee_eth": gas_fee_eth,
                    "project_id": project_id,
                    "project_name": project_name,
                    "source_flow": source_flow,
                    "explorer_url": f"{SEPOLIA_EXPLORER_BASE}{norm_hash}",
                    "rpc_endpoint": url,
                    "evidence_sha256": evidence_sha256,
                    "verified_at": verified_at,
                    "disclaimer": TESTNET_DISCLAIMER,
                    "raw_evidence": raw_evidence,
                }
        except SepoliaVerificationError:
            raise
        except Exception as exc:
            last_err = exc
            continue

    raise SepoliaVerificationError(
        f"Unable to verify transaction {norm_hash} across Sepolia RPC endpoints: {last_err}",
        status_code=502,
    )
