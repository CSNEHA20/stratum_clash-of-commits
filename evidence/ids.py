"""Canonical identifier builders and validators for STRATUM Member 1.

Agreed ID conventions (Contract v1 proposal):
- Wallet entity:       wallet:eip155:<chain_id>:<lowercase_0x_40_hex>
- Transaction entity:  transaction:eip155:<chain_id>:<lowercase_0x_64_hex>
- Transfer record:     transfer:eip155:<chain_id>:<lowercase_0x_64_hex>:<locator>
- Repository entity:   repository:github:<owner_lower>/<repo_lower>
- Package (versioned): package:<ecosystem>:<package_name>@<version>
- Package (family):    package:<ecosystem>:<package_name>
- Grant entity/record: grant:<program_slug>:<round_slug>:<grant_slug>
"""

from __future__ import annotations

import re

HEX_ADDRESS_RE = re.compile(r"^0x[0-9a-fA-F]{40}$")
HEX_HASH_RE = re.compile(r"^0x[0-9a-fA-F]{64}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
NPM_PACKAGE_NAME_RE = re.compile(r"^(?:@[a-z0-9-~][a-z0-9-._~]*/)?[a-z0-9-~][a-z0-9-._~]*$")
GITHUB_REPO_SLUG_RE = re.compile(r"^[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+$")
SAFE_LOCATOR_RE = re.compile(r"^[a-zA-Z0-9_.:-]+$")


def normalize_evm_address(address: str) -> str:
    """Validate an EVM 20-byte hex address and return lowercase 0x form."""
    if not isinstance(address, str) or not HEX_ADDRESS_RE.match(address):
        raise ValueError(f"Invalid EVM address (expected 0x + 40 hex chars): {address!r}")
    return address.lower()


def normalize_tx_hash(tx_hash: str) -> str:
    """Validate an EVM 32-byte transaction/block hash and return lowercase 0x form."""
    if not isinstance(tx_hash, str) or not HEX_HASH_RE.match(tx_hash):
        raise ValueError(f"Invalid 32-byte hex hash (expected 0x + 64 hex chars): {tx_hash!r}")
    return tx_hash.lower()


def make_wallet_id(chain_id: int, address: str) -> str:
    """Build deterministic chain-scoped wallet entity ID."""
    if not isinstance(chain_id, int) or isinstance(chain_id, bool) or chain_id <= 0:
        raise ValueError(f"chain_id must be a positive integer, got {chain_id!r}")
    norm_addr = normalize_evm_address(address)
    return f"wallet:eip155:{chain_id}:{norm_addr}"


def make_transaction_entity_id(chain_id: int, tx_hash: str) -> str:
    """Build deterministic chain-scoped transaction entity ID."""
    if not isinstance(chain_id, int) or isinstance(chain_id, bool) or chain_id <= 0:
        raise ValueError(f"chain_id must be a positive integer, got {chain_id!r}")
    norm_hash = normalize_tx_hash(tx_hash)
    return f"transaction:eip155:{chain_id}:{norm_hash}"


def make_transfer_id(chain_id: int, tx_hash: str, locator: str) -> str:
    """Build deterministic transfer ID using chain + tx_hash + event/trace locator."""
    if not isinstance(chain_id, int) or isinstance(chain_id, bool) or chain_id <= 0:
        raise ValueError(f"chain_id must be a positive integer, got {chain_id!r}")
    norm_hash = normalize_tx_hash(tx_hash)
    if not isinstance(locator, str) or not locator or not SAFE_LOCATOR_RE.match(locator):
        raise ValueError(
            f"Transfer locator must be non-empty alphanumeric/colon/dot/dash string, got {locator!r}"
        )
    return f"transfer:eip155:{chain_id}:{norm_hash}:{locator}"


def make_repository_id(owner_repo: str) -> str:
    """Build canonical GitHub repository entity ID."""
    if not isinstance(owner_repo, str) or not GITHUB_REPO_SLUG_RE.match(owner_repo):
        raise ValueError(f"Invalid GitHub owner/repo slug: {owner_repo!r}")
    return f"repository:github:{owner_repo.lower()}"


def make_package_id(ecosystem: str, name: str, version: str | None = None) -> str:
    """Build canonical ecosystem package ID (versioned or package-family)."""
    eco = ecosystem.strip().lower()
    if eco != "npm":
        # Hackathon scope is npm-first; allow explicit lowercase ecosystems if valid
        if not re.match(r"^[a-z0-9_-]+$", eco):
            raise ValueError(f"Invalid ecosystem identifier: {ecosystem!r}")
    if eco == "npm" and not NPM_PACKAGE_NAME_RE.match(name):
        raise ValueError(f"Invalid npm package name: {name!r}")
    if version is not None:
        ver = version.strip()
        if not ver or any(ch.isspace() for ch in ver):
            raise ValueError(f"Invalid package version: {version!r}")
        return f"package:{eco}:{name}@{ver}"
    return f"package:{eco}:{name}"


def make_grant_id(program_slug: str, round_slug: str, record_slug: str) -> str:
    """Build deterministic grant ID preserving distinct grant rounds and awards."""
    for label, part in (
        ("program_slug", program_slug),
        ("round_slug", round_slug),
        ("record_slug", record_slug),
    ):
        if not isinstance(part, str) or not part or not SAFE_LOCATOR_RE.match(part):
            raise ValueError(f"Invalid {label} in grant ID: {part!r}")
    return f"grant:{program_slug.lower()}:{round_slug.lower()}:{record_slug.lower()}"
