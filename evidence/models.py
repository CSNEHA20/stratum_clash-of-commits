"""STRATUM Shared & Member 1 Data Contracts (v1 Proposal).

Preserves the baseline contracts (`Entity`, `Edge`, `Metric`, `Allocation`) from
`STRATUM_PS03_Project_Plan.md` §14 while adding the proposed Member 1 contracts
(`Evidence`, `Grant`, `Transfer`, `FundingLedger`, `PackageObservation`,
`FundingInput`, `EvidenceBundle`) from `STRATUM_Member_1_Modular_Execution_Plan.md`.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from enum import Enum
from typing import Annotated, Any

from pydantic import (
     AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    model_validator,
)

from evidence.ids import (
    HEX_ADDRESS_RE,
    HEX_HASH_RE,
    SHA256_RE,
    normalize_evm_address,
    normalize_tx_hash,
)

DECIMAL_STR_RE = re.compile(r"^\d+(?:\.\d+)?$")
UINT_STR_RE = re.compile(r"^\d+$")
CURRENCY_RE = re.compile(r"^[A-Z][A-Za-z0-9]{1,11}$")
SYNTHETIC_URL_PREFIXES = (
    "https://synthetic.example/",
    "http://synthetic.example/",
    "synthetic://",
)
FORBIDDEN_REAL_URL_TOKENS = (
    ".example",
    ".invalid",
    ".localhost",
    "://localhost",
    "://127.0.0.1",
    "synthetic://",
)


def _require_decimal_string(value: Any) -> str:
    """Enforce exact non-negative decimal strings; reject binary floats and ints."""
    if not isinstance(value, str):
        raise ValueError(
            f"Money fields must be decimal strings (never float/int); got {type(value).__name__}: {value!r}"
        )
    if not DECIMAL_STR_RE.match(value):
        raise ValueError(
            f"Invalid non-negative decimal string (no signs, exponents, commas, or symbols): {value!r}"
        )
    try:
        parsed = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError(f"Unparseable decimal string: {value!r}") from exc
    if parsed.is_nan() or parsed.is_infinite() or parsed < Decimal(0):
        raise ValueError(f"Decimal amount must be finite and non-negative: {value!r}")
    return value


def _require_uint_string(value: Any) -> str:
    """Enforce exact non-negative integer strings for smallest chain units."""
    if not isinstance(value, str) or not UINT_STR_RE.match(value):
        raise ValueError(
            f"Smallest-unit raw amount must be a base-10 non-negative integer string; got {value!r}"
        )
    return value


def _require_currency_code(value: Any) -> str:
    """Enforce ASCII currency or token symbol (e.g. OP, OPx, ETH, USDC, USD)."""
    if not isinstance(value, str) or not CURRENCY_RE.match(value):
        raise ValueError(
            f"Currency must be 2-12 ASCII alphanumeric chars starting with A-Z (e.g. OP, OPx, ETH, USDC); got {value!r}"
        )
    return value


def _require_sha256_hex(value: Any) -> str:
    """Enforce lowercase 64-character SHA-256 hex digest."""
    if not isinstance(value, str) or not SHA256_RE.match(value):
        raise ValueError(f"Expected lowercase 64-char SHA-256 hex digest; got {value!r}")
    return value


def _require_utc_datetime(value: Any) -> datetime:
    """Require timezone-aware datetime normalized to UTC; reject naive datetimes."""
    if isinstance(value, str):
        normalized = value.replace("Z", "+00:00") if value.endswith("Z") else value
        try:
            dt = datetime.fromisoformat(normalized)
        except ValueError as exc:
            raise ValueError(f"Invalid ISO-8601 datetime: {value!r}") from exc
    elif isinstance(value, datetime):
        dt = value
    else:
        raise ValueError(f"Expected ISO-8601 datetime string or datetime; got {value!r}")

    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError(f"Datetime must include explicit timezone (UTC required): {value!r}")
    return dt.astimezone(timezone.utc)


DecimalStr = Annotated[str, BeforeValidator(_require_decimal_string)]
UIntStr = Annotated[str, BeforeValidator(_require_uint_string)]
CurrencyCode = Annotated[str, BeforeValidator(_require_currency_code)]
Sha256Hex = Annotated[str, AfterValidator(_require_sha256_hex)]
UtcDatetime = Annotated[datetime, BeforeValidator(_require_utc_datetime)]


class DatasetStatus(str, Enum):
    SYNTHETIC = "SYNTHETIC"
    REAL = "REAL"


class EntityType(str, Enum):
    """Baseline §5 entity types plus `project` proposal for multi-package recipients."""

    FUNDER = "funder"
    GRANT_PROGRAM = "grant_program"
    GRANT = "grant"
    TREASURY = "treasury"
    WALLET = "wallet"
    TRANSACTION = "transaction"
    REPOSITORY = "repository"
    PACKAGE = "package"
    MAINTAINER = "maintainer"
    DEPENDENT = "dependent"
    PROJECT = "project"  # Proposed v1 addition: separates recipient project from npm packages


class EdgeRelation(str, Enum):
    """Baseline §5 edge types."""

    FUNDS = "funds"
    TRANSFERS_TO = "transfers_to"
    OWNS = "owns"
    MAINTAINS = "maintains"
    DEPENDS_ON = "depends_on"
    DEVELOPS = "develops"


class TransactionLabel(str, Enum):
    """Dimension 1: On-chain transaction execution verification.

    Note: Legacy baseline §14 alias `VERIFIED` is normalized to `ON_CHAIN_VERIFIED`
    with an explicit migration flag rather than silently changing semantics.
    """

    ON_CHAIN_VERIFIED = "ON_CHAIN_VERIFIED"
    UNVERIFIED = "UNVERIFIED"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class OwnershipLabel(str, Enum):
    """Dimension 2: Wallet / entity ownership verification."""

    OWNERSHIP_VERIFIED = "OWNERSHIP_VERIFIED"
    DOCUMENTED = "DOCUMENTED"
    INFERRED = "INFERRED"
    UNKNOWN = "UNKNOWN"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class FundingLabel(str, Enum):
    """Dimension 3: Funding-purpose link verification."""

    DOCUMENTED = "DOCUMENTED"
    INFERRED = "INFERRED"
    UNKNOWN = "UNKNOWN"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class ConfidenceLevel(str, Enum):
    """Normalized weakest-link confidence order: UNKNOWN < INFERRED < DOCUMENTED < VERIFIED."""

    UNKNOWN = "UNKNOWN"
    INFERRED = "INFERRED"
    DOCUMENTED = "DOCUMENTED"
    VERIFIED = "VERIFIED"


CONFIDENCE_RANK: dict[ConfidenceLevel, int] = {
    ConfidenceLevel.UNKNOWN: 0,
    ConfidenceLevel.INFERRED: 1,
    ConfidenceLevel.DOCUMENTED: 2,
    ConfidenceLevel.VERIFIED: 3,
}
RANK_TO_CONFIDENCE: dict[int, ConfidenceLevel] = {v: k for k, v in CONFIDENCE_RANK.items()}


def map_transaction_confidence(label: TransactionLabel) -> ConfidenceLevel | None:
    if label == TransactionLabel.ON_CHAIN_VERIFIED:
        return ConfidenceLevel.VERIFIED
    if label == TransactionLabel.UNVERIFIED:
        return ConfidenceLevel.UNKNOWN
    return None


def map_ownership_confidence(label: OwnershipLabel) -> ConfidenceLevel | None:
    if label == OwnershipLabel.OWNERSHIP_VERIFIED:
        return ConfidenceLevel.VERIFIED
    if label == OwnershipLabel.DOCUMENTED:
        return ConfidenceLevel.DOCUMENTED
    if label == OwnershipLabel.INFERRED:
        return ConfidenceLevel.INFERRED
    if label == OwnershipLabel.UNKNOWN:
        return ConfidenceLevel.UNKNOWN
    return None


def map_funding_confidence(label: FundingLabel) -> ConfidenceLevel | None:
    if label == FundingLabel.DOCUMENTED:
        return ConfidenceLevel.DOCUMENTED
    if label == FundingLabel.INFERRED:
        return ConfidenceLevel.INFERRED
    if label == FundingLabel.UNKNOWN:
        return ConfidenceLevel.UNKNOWN
    return None


def compute_weakest_link_confidence(
    transaction_label: TransactionLabel,
    ownership_label: OwnershipLabel,
    funding_label: FundingLabel,
    source_confidence: ConfidenceLevel | None = None,
) -> ConfidenceLevel:
    """Compute overall confidence as the minimum of all applicable dimensions."""
    applicable: list[ConfidenceLevel] = []
    for mapped in (
        map_transaction_confidence(transaction_label),
        map_ownership_confidence(ownership_label),
        map_funding_confidence(funding_label),
    ):
        if mapped is not None:
            applicable.append(mapped)
    if source_confidence is not None:
        applicable.append(source_confidence)
    if not applicable:
        raise ValueError(
            "Cannot compute overall_label: at least one verification dimension or source_confidence must apply"
        )
    min_rank = min(CONFIDENCE_RANK[level] for level in applicable)
    return RANK_TO_CONFIDENCE[min_rank]


class SourceType(str, Enum):
    GRANT_REGISTRY = "grant_registry"
    BLOCK_EXPLORER = "block_explorer"
    CHAIN_RPC = "chain_rpc"
    GITHUB_API = "github_api"
    DEPS_DEV_API = "deps_dev_api"
    GOVERNANCE_FORUM = "governance_forum"
    OFFICIAL_WEBSITE = "official_website"
    SIGNED_MESSAGE = "signed_message"
    SAFE_MULTISIG = "safe_multisig"
    SYNTHETIC_FIXTURE = "synthetic_fixture"


class GrantStatus(str, Enum):
    APPROVED = "APPROVED"
    ALLOCATED = "ALLOCATED"
    PAID = "PAID"
    PARTIALLY_PAID = "PARTIALLY_PAID"
    PENDING = "PENDING"
    UNKNOWN = "UNKNOWN"


class ExecutionStatus(str, Enum):
    SUCCESS = "SUCCESS"
    REVERTED = "REVERTED"
    UNVERIFIED = "UNVERIFIED"


class DataCompleteness(str, Enum):
    COMPLETE = "COMPLETE"
    PARTIAL = "PARTIAL"
    SAMPLED = "SAMPLED"
    UNKNOWN = "UNKNOWN"


class FundingInputStatus(str, Enum):
    ATTRIBUTED = "ATTRIBUTED"
    PARTIAL = "PARTIAL"
    UNKNOWN = "UNKNOWN"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    CONFLICTING = "CONFLICTING"


class Entity(BaseModel):
    """Shared Contract v1: Knowledge graph node."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=3)
    type: EntityType
    canonical_name: str = Field(min_length=1)
    ecosystem: str = Field(min_length=1, description="e.g. 'npm', 'optimism', 'ethereum', 'global'")
    aliases: list[str] = Field(default_factory=list)
    chain_id: int | None = Field(default=None, gt=0)
    address: str | None = Field(default=None)
    repo_url: str | None = Field(default=None)
    package_name: str | None = Field(default=None)
    package_version: str | None = Field(default=None)
    evidence_ids: list[str] = Field(default_factory=list)
    dataset_status: DatasetStatus = Field(default=DatasetStatus.REAL)

    @model_validator(mode="after")
    def _validate_entity_fields(self) -> Entity:
        if self.type == EntityType.WALLET:
            if self.chain_id is None or self.address is None:
                raise ValueError("Wallet Entity requires both chain_id and address")
            norm_addr = normalize_evm_address(self.address)
            expected_id = f"wallet:eip155:{self.chain_id}:{norm_addr}"
            if self.id != expected_id:
                raise ValueError(
                    f"Wallet Entity id must follow '{expected_id}', got {self.id!r}"
                )
        elif self.address is not None:
            if not HEX_ADDRESS_RE.match(self.address):
                raise ValueError(f"Invalid EVM address on Entity: {self.address!r}")
        if self.type == EntityType.PACKAGE and not self.package_name:
            raise ValueError("Package Entity requires package_name")
        return self


class Evidence(BaseModel):
    """Member 1 Contract v1: Immutable raw evidence pointer."""

    model_config = ConfigDict(extra="forbid")

    evidence_id: str = Field(min_length=3)
    source_url: str = Field(min_length=8)
    source_type: SourceType
    snapshot_id: str = Field(min_length=1)
    raw_path: str = Field(min_length=1)
    raw_sha256: Sha256Hex
    fetched_at: UtcDatetime
    record_locator: str = Field(min_length=1, description="JSON pointer, CSV row key, or log index")
    observed_at: UtcDatetime | None = None
    method_version: str = Field(min_length=1)
    dataset_status: DatasetStatus = Field(default=DatasetStatus.REAL)

    @model_validator(mode="after")
    def _validate_evidence_url_isolation(self) -> Evidence:
        lower_url = self.source_url.lower()
        if self.dataset_status == DatasetStatus.SYNTHETIC:
            if not lower_url.startswith(SYNTHETIC_URL_PREFIXES):
                raise ValueError(
                    "SYNTHETIC Evidence must use 'https://synthetic.example/...' or 'synthetic://...' "
                    f"to prevent confusion with real sources; got {self.source_url!r}"
                )
        else:
            if not lower_url.startswith("https://"):
                raise ValueError(f"REAL Evidence source_url must use https://; got {self.source_url!r}")
            for token in FORBIDDEN_REAL_URL_TOKENS:
                if token in lower_url:
                    raise ValueError(
                        f"REAL Evidence cannot reference synthetic/local domain token {token!r}: {self.source_url!r}"
                    )
            if self.source_type == SourceType.SYNTHETIC_FIXTURE:
                raise ValueError("REAL Evidence cannot have source_type='synthetic_fixture'")
        return self


class Grant(BaseModel):
    """Member 1 Contract v1: Normalized public grant award record (separate from payouts)."""

    model_config = ConfigDict(extra="forbid")

    grant_id: str = Field(min_length=3)
    program_id: str = Field(min_length=3)
    round_id: str = Field(min_length=1)
    recipient_id: str | None = Field(
        default=None, description="Resolved recipient entity ID; null if unresolved"
    )
    recipient_name_raw: str | None = None
    recipient_address_raw: str | None = None
    project_ids: list[str] = Field(default_factory=list)
    awarded_amount: DecimalStr | None = Field(
        default=None, description="Published grant award; null if unknown, never inferred as 0"
    )
    paid_amount: DecimalStr | None = Field(
        default=None, description="Explicitly documented paid amount; never copied from awarded_amount"
    )
    currency: CurrencyCode | None = Field(default=None)
    asset_id: str | None = Field(default=None, description="CAIP-19 or ISO-4217 asset identifier")
    status: GrantStatus
    award_date: UtcDatetime | None = None
    payment_date: UtcDatetime | None = None
    payout_tx_hashes: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(min_length=1)
    dataset_status: DatasetStatus = Field(default=DatasetStatus.REAL)

    @model_validator(mode="after")
    def _validate_grant_amounts(self) -> Grant:
        if (self.awarded_amount is not None or self.paid_amount is not None) and self.currency is None:
            raise ValueError("Grant currency is required whenever awarded_amount or paid_amount is set")
        for h in self.payout_tx_hashes:
            normalize_tx_hash(h)
        return self


class Transfer(BaseModel):
    """Member 1 Contract v1: On-chain value movement fact between two addresses."""

    model_config = ConfigDict(extra="forbid")

    transfer_id: str = Field(min_length=3)
    chain_id: int = Field(gt=0)
    tx_hash: str
    locator: str = Field(min_length=1, description="e.g. 'log:0', 'native:top', 'trace:0.1'")
    event_index: int | None = Field(default=None, ge=0)
    asset_id: str = Field(min_length=3, description="CAIP-19 native or ERC-20 token identifier")
    currency: CurrencyCode
    token_contract: str | None = None
    from_address: str
    to_address: str
    amount_raw: UIntStr
    decimals: int = Field(ge=0, le=36)
    amount: DecimalStr
    block_number: int = Field(ge=0)
    block_hash: str
    timestamp: UtcDatetime
    execution_status: ExecutionStatus
    transaction_label: TransactionLabel = Field(default=TransactionLabel.UNVERIFIED)
    evidence_ids: list[str] = Field(min_length=1)
    dataset_status: DatasetStatus = Field(default=DatasetStatus.REAL)

    @model_validator(mode="before")
    @classmethod
    def _normalize_legacy_tx_label(cls, data: Any) -> Any:
        if isinstance(data, dict) and data.get("transaction_label") == "VERIFIED":
            copied = dict(data)
            copied["transaction_label"] = TransactionLabel.ON_CHAIN_VERIFIED.value
            return copied
        return data

    @model_validator(mode="after")
    def _validate_transfer_integrity(self) -> Transfer:
        norm_tx = normalize_tx_hash(self.tx_hash)
        normalize_tx_hash(self.block_hash)
        normalize_evm_address(self.from_address)
        normalize_evm_address(self.to_address)
        if self.token_contract is not None:
            normalize_evm_address(self.token_contract)

        expected_id = f"transfer:eip155:{self.chain_id}:{norm_tx}:{self.locator}"
        if self.transfer_id != expected_id:
            raise ValueError(
                f"Transfer.transfer_id must match canonical '{expected_id}', got {self.transfer_id!r}"
            )

        expected_amount = Decimal(self.amount_raw) / (Decimal(10) ** self.decimals)
        if Decimal(self.amount) != expected_amount:
            raise ValueError(
                f"Transfer.amount ({self.amount}) does not equal amount_raw / 10^decimals ({expected_amount})"
            )

        if self.transaction_label == TransactionLabel.NOT_APPLICABLE:
            raise ValueError("Transfer.transaction_label cannot be NOT_APPLICABLE")
        if (
            self.transaction_label == TransactionLabel.ON_CHAIN_VERIFIED
            and self.execution_status != ExecutionStatus.SUCCESS
        ):
            raise ValueError(
                "Transfer cannot be ON_CHAIN_VERIFIED unless execution_status == 'SUCCESS'"
            )
        return self


class Edge(BaseModel):
    """Shared Contract v1: Labeled directed edge with separated verification dimensions."""

    model_config = ConfigDict(extra="forbid")

    edge_id: str = Field(min_length=3)
    source_id: str = Field(min_length=3)
    target_id: str = Field(min_length=3)
    relation: EdgeRelation
    amount: DecimalStr | None = None
    currency: CurrencyCode | None = None
    asset_id: str | None = None
    value_low: DecimalStr | None = None
    value_high: DecimalStr | None = None
    transaction_label: TransactionLabel
    ownership_label: OwnershipLabel
    funding_label: FundingLabel
    source_confidence: ConfidenceLevel | None = Field(
        default=None,
        description="Applicable source confidence for non-financial edges (depends_on, maintains, develops)",
    )
    overall_label: ConfidenceLevel | None = None
    tx_hash: str | None = None
    transfer_ids: list[str] = Field(default_factory=list)
    evidence_url: str = Field(min_length=8)
    evidence_ids: list[str] = Field(min_length=1)
    observed_at: UtcDatetime
    flags: list[str] = Field(default_factory=list)
    label_explanations: dict[str, str] = Field(default_factory=dict)
    method_version: str = Field(min_length=1)
    dataset_status: DatasetStatus = Field(default=DatasetStatus.REAL)

    @model_validator(mode="before")
    @classmethod
    def _handle_legacy_verified_alias(cls, data: Any) -> Any:
        if isinstance(data, dict) and data.get("transaction_label") == "VERIFIED":
            copied = dict(data)
            copied["transaction_label"] = TransactionLabel.ON_CHAIN_VERIFIED.value
            existing_flags = list(copied.get("flags") or [])
            migration_flag = "LEGACY_ALIAS_NORMALIZED:transaction_label:VERIFIED->ON_CHAIN_VERIFIED"
            if migration_flag not in existing_flags:
                existing_flags.append(migration_flag)
            copied["flags"] = existing_flags
            return copied
        return data

    @model_validator(mode="after")
    def _validate_edge_semantics(self) -> Edge:
        # 1. Baseline §14 non-negotiable rule: ON_CHAIN_VERIFIED requires valid tx_hash
        if self.transaction_label == TransactionLabel.ON_CHAIN_VERIFIED:
            if not self.tx_hash:
                raise ValueError(
                    "Edge with transaction_label='ON_CHAIN_VERIFIED' (or 'VERIFIED') requires a non-null tx_hash"
                )
            normalize_tx_hash(self.tx_hash)
        elif self.tx_hash is not None:
            normalize_tx_hash(self.tx_hash)

        # 2. Applicability rules: financial edges may NEVER use NOT_APPLICABLE
        if self.relation in (EdgeRelation.FUNDS, EdgeRelation.TRANSFERS_TO):
            if (
                self.transaction_label == TransactionLabel.NOT_APPLICABLE
                or self.ownership_label == OwnershipLabel.NOT_APPLICABLE
                or self.funding_label == FundingLabel.NOT_APPLICABLE
            ):
                raise ValueError(
                    f"Financial edge ({self.relation.value}) cannot mark transaction, ownership, or funding label as NOT_APPLICABLE"
                )
        elif self.relation == EdgeRelation.OWNS:
            if self.ownership_label == OwnershipLabel.NOT_APPLICABLE:
                raise ValueError("Ownership edge ('owns') cannot mark ownership_label as NOT_APPLICABLE")

        # 3. Currency & interval consistency
        if (
            self.amount is not None or self.value_low is not None or self.value_high is not None
        ) and self.currency is None:
            raise ValueError("Edge currency is required when amount, value_low, or value_high is non-null")
        if self.value_low is not None and self.value_high is not None:
            if Decimal(self.value_low) > Decimal(self.value_high):
                raise ValueError(
                    f"Invalid Edge interval: value_low ({self.value_low}) > value_high ({self.value_high})"
                )

        # 4. Weakest-link propagation enforcement
        computed = compute_weakest_link_confidence(
            self.transaction_label,
            self.ownership_label,
            self.funding_label,
            self.source_confidence,
        )
        if self.overall_label is None:
            self.overall_label = computed
        elif self.overall_label != computed:
            raise ValueError(
                f"Edge overall_label ({self.overall_label.value}) violates weakest-link rule; "
                f"expected {computed.value}"
            )
        return self


class FundingLedger(BaseModel):
    """Member 1 Contract v1: Grant-level attribution entry enforcing single counting."""

    model_config = ConfigDict(extra="forbid")

    attribution_id: str = Field(min_length=3)
    grant_id: str = Field(min_length=3)
    project_id: str = Field(min_length=3)
    package_id: str | None = Field(
        default=None, description="Null when grant is attributable only at project/repo level"
    )
    asset_id: str = Field(min_length=3)
    currency: CurrencyCode
    period_start: date
    period_end: date
    confirmed_amount: DecimalStr | None = None
    inferred_amount: DecimalStr | None = None
    value_low: DecimalStr | None = None
    value_high: DecimalStr | None = None
    transfer_ids: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(min_length=1)
    confidence: ConfidenceLevel
    flags: list[str] = Field(default_factory=list)
    method_version: str = Field(min_length=1)
    dataset_status: DatasetStatus = Field(default=DatasetStatus.REAL)

    @model_validator(mode="after")
    def _validate_ledger_bounds(self) -> FundingLedger:
        if self.period_start > self.period_end:
            raise ValueError("FundingLedger period_start must be <= period_end")
        if self.value_low is not None and self.value_high is not None:
            if Decimal(self.value_low) > Decimal(self.value_high):
                raise ValueError(
                    f"Invalid FundingLedger interval: value_low ({self.value_low}) > value_high ({self.value_high})"
                )
        return self


class DependencyObservation(BaseModel):
    """Versioned dependency relationship observed from deps.dev or package manifest."""

    model_config = ConfigDict(extra="forbid")

    target_package_id: str = Field(min_length=3)
    version_requirement: str | None = None
    is_direct: bool = True
    scope: str = Field(default="runtime", description="e.g. runtime, dev, peer, optional")


class PackageObservation(BaseModel):
    """Member 1 Contract v1: Software package, dependency, and contributor facts for Member 2."""

    model_config = ConfigDict(extra="forbid")

    package_id: str = Field(min_length=3)
    ecosystem: str = Field(default="npm")
    name: str = Field(min_length=1)
    version: str = Field(min_length=1)
    repository_id: str | None = None
    dependency_edges: list[DependencyObservation] = Field(default_factory=list)
    dependent_count: int | None = Field(default=None, ge=0)
    contributor_count: int | None = Field(default=None, ge=0)
    commit_count: int | None = Field(default=None, ge=0)
    release_count: int | None = Field(default=None, ge=0)
    release_capable_maintainers: int | None = Field(
        default=None,
        ge=0,
        description="Null when public GitHub endpoints do not expose release/merge permissions",
    )
    observed_period_start: date | None = None
    observed_period_end: date | None = None
    observed_at: UtcDatetime
    evidence_ids: list[str] = Field(min_length=1)
    data_completeness: DataCompleteness
    notes: list[str] = Field(default_factory=list)
    dataset_status: DatasetStatus = Field(default=DatasetStatus.REAL)

    @model_validator(mode="after")
    def _validate_package_period(self) -> PackageObservation:
        if (
            self.observed_period_start is not None
            and self.observed_period_end is not None
            and self.observed_period_start > self.observed_period_end
        ):
            raise ValueError("PackageObservation observed_period_start must be <= observed_period_end")
        return self


class FundingInput(BaseModel):
    """Member 1 Contract v1: Trailing-12-month attributable funding input for Member 2."""

    model_config = ConfigDict(extra="forbid")

    package_id: str = Field(min_length=3)
    period_start: date
    period_end: date
    as_of: date
    currency: CurrencyCode | None = None
    asset_id: str | None = None
    value_low: DecimalStr | None = None
    value_high: DecimalStr | None = None
    known_attributed_amount: DecimalStr | None = None
    status: FundingInputStatus
    confidence: ConfidenceLevel
    evidence_ids: list[str] = Field(default_factory=list)
    ledger_ids: list[str] = Field(default_factory=list)
    flags: list[str] = Field(default_factory=list)
    method_version: str = Field(min_length=1)
    inputs_hash: Sha256Hex
    dataset_status: DatasetStatus = Field(default=DatasetStatus.REAL)

    @model_validator(mode="after")
    def _validate_funding_input_semantics(self) -> FundingInput:
        if self.period_start > self.period_end:
            raise ValueError("FundingInput period_start must be <= period_end")

        # Baseline §3.4 & §14 rule: Unknown funding is null, NEVER zero
        if self.status == FundingInputStatus.UNKNOWN:
            if (
                self.known_attributed_amount is not None
                or self.value_low is not None
                or self.value_high is not None
            ):
                raise ValueError(
                    "FundingInput with status='UNKNOWN' must have null known_attributed_amount, "
                    "value_low, and value_high (unknown funding is null, never zero)"
                )
        else:
            if not self.evidence_ids:
                raise ValueError(
                    f"FundingInput with status={self.status.value!r} requires at least one evidence_id"
                )

        has_amount = any(
            v is not None for v in (self.value_low, self.value_high, self.known_attributed_amount)
        )
        if has_amount and self.currency is None:
            raise ValueError("FundingInput currency is required when any funding bound/amount is non-null")

        if self.value_low is not None and self.value_high is not None:
            if Decimal(self.value_low) > Decimal(self.value_high):
                raise ValueError(
                    f"Invalid FundingInput interval: value_low ({self.value_low}) > value_high ({self.value_high})"
                )
        if self.known_attributed_amount is not None:
            amt = Decimal(self.known_attributed_amount)
            if self.value_low is not None and Decimal(self.value_low) > amt:
                raise ValueError("FundingInput value_low cannot exceed known_attributed_amount")
            if self.value_high is not None and amt > Decimal(self.value_high):
                raise ValueError("FundingInput known_attributed_amount cannot exceed value_high")
        return self


class Metric(BaseModel):
    """Shared Contract v1 Reference (Owned by Member 2; Member 1 does not emit Metrics)."""

    model_config = ConfigDict(extra="forbid")

    entity_id: str = Field(min_length=3)
    component_name: str = Field(min_length=1)
    value_low: DecimalStr
    value_high: DecimalStr
    method_version: str = Field(min_length=1)
    inputs_hash: Sha256Hex
    computed_at: UtcDatetime

    @model_validator(mode="after")
    def _validate_metric_interval(self) -> Metric:
        if Decimal(self.value_low) > Decimal(self.value_high):
            raise ValueError(
                f"Metric value_low ({self.value_low}) cannot exceed value_high ({self.value_high})"
            )
        return self


class Allocation(BaseModel):
    """Shared Contract v1 Reference (Owned by Member 3; Member 1 does not emit Allocations)."""

    model_config = ConfigDict(extra="forbid")

    run_id: str = Field(min_length=1)
    budget: DecimalStr
    currency: CurrencyCode = Field(default="USD")
    project_id: str = Field(min_length=3)
    amount: DecimalStr
    modeled_loss_before: DecimalStr
    modeled_loss_after: DecimalStr
    seed: int
    method_version: str = Field(min_length=1)


class EvidenceBundle(BaseModel):
    """Consumer-ready versioned evidence bundle with collision and FK validation."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = Field(default="1.0.0")
    method_version: str = Field(min_length=1)
    snapshot_id: str = Field(min_length=1)
    as_of: date
    dataset_status: DatasetStatus
    currency_policy: str = Field(
        default="PER_ASSET_NO_SILENT_FX (OPx redeemable 1:1 to OP explicitly flagged; ETH/USDC/USD never summed without FX table)"
    )
    source_completeness: dict[str, Any] = Field(default_factory=dict)
    snapshot_manifest_summary: dict[str, Any] = Field(default_factory=dict)
    reproducibility_sha256: Sha256Hex | None = Field(
        default=None,
        description="SHA-256 integrity fingerprint of canonical sorted bundle bytes (excluding this field). Proves integrity since export, NOT factual accuracy.",
    )
    entities: list[Entity] = Field(default_factory=list)
    evidence_index: list[Evidence] = Field(default_factory=list)
    grants: list[Grant] = Field(default_factory=list)
    transfers: list[Transfer] = Field(default_factory=list)
    edges: list[Edge] = Field(default_factory=list)
    funding_ledger: list[FundingLedger] = Field(default_factory=list)
    package_observations: list[PackageObservation] = Field(default_factory=list)
    funding_inputs: list[FundingInput] = Field(default_factory=list)
    trace_examples: list[dict[str, Any]] = Field(default_factory=list)
    conflicts: list[dict[str, Any]] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_bundle_integrity(self) -> EvidenceBundle:
        def _check_unique(items: list[Any], attr: str, label: str) -> set[str]:
            seen: set[str] = set()
            for item in items:
                ident = getattr(item, attr)
                if ident in seen:
                    raise ValueError(f"Duplicate {label} ID collision detected: {ident!r}")
                seen.add(ident)
            return seen

        entity_ids = _check_unique(self.entities, "id", "Entity")
        evidence_ids = _check_unique(self.evidence_index, "evidence_id", "Evidence")
        grant_ids = _check_unique(self.grants, "grant_id", "Grant")
        transfer_ids = _check_unique(self.transfers, "transfer_id", "Transfer")
        _check_unique(self.edges, "edge_id", "Edge")
        ledger_ids = _check_unique(self.funding_ledger, "attribution_id", "FundingLedger")
        _check_unique(self.package_observations, "package_id", "PackageObservation")
        _check_unique(self.funding_inputs, "package_id", "FundingInput")

        # Natural-key collision checks on wallets and transfers
        wallet_keys: set[tuple[int, str]] = set()
        for ent in self.entities:
            if ent.dataset_status != self.dataset_status:
                raise ValueError(
                    f"Entity {ent.id!r} dataset_status ({ent.dataset_status.value}) "
                    f"mismatches bundle dataset_status ({self.dataset_status.value})"
                )
            if ent.chain_id is not None and ent.address is not None:
                wkey = (ent.chain_id, ent.address.lower())
                if wkey in wallet_keys:
                    raise ValueError(f"Wallet natural-key collision for chain/address: {wkey}")
                wallet_keys.add(wkey)
            for eid in ent.evidence_ids:
                if eid not in evidence_ids:
                    raise ValueError(f"Entity {ent.id!r} references missing evidence_id {eid!r}")

        for ev in self.evidence_index:
            if ev.dataset_status != self.dataset_status:
                raise ValueError(
                    f"Evidence {ev.evidence_id!r} dataset_status mismatches bundle ({self.dataset_status.value})"
                )

        for grant in self.grants:
            if grant.dataset_status != self.dataset_status:
                raise ValueError(f"Grant {grant.grant_id!r} dataset_status mismatches bundle")
            for eid in grant.evidence_ids:
                if eid not in evidence_ids:
                    raise ValueError(f"Grant {grant.grant_id!r} references missing evidence_id {eid!r}")
            if grant.recipient_id is not None and grant.recipient_id not in entity_ids:
                raise ValueError(
                    f"Grant {grant.grant_id!r} references missing recipient_id {grant.recipient_id!r}"
                )

        tx_locators: set[tuple[int, str, str]] = set()
        for tr in self.transfers:
            if tr.dataset_status != self.dataset_status:
                raise ValueError(f"Transfer {tr.transfer_id!r} dataset_status mismatches bundle")
            tkey = (tr.chain_id, tr.tx_hash.lower(), tr.locator)
            if tkey in tx_locators:
                raise ValueError(f"Transfer natural-key collision: {tkey}")
            tx_locators.add(tkey)
            for eid in tr.evidence_ids:
                if eid not in evidence_ids:
                    raise ValueError(
                        f"Transfer {tr.transfer_id!r} references missing evidence_id {eid!r}"
                    )

        valid_nodes = entity_ids | grant_ids
        for edge in self.edges:
            if edge.dataset_status != self.dataset_status:
                raise ValueError(f"Edge {edge.edge_id!r} dataset_status mismatches bundle")
            if edge.source_id not in valid_nodes:
                raise ValueError(f"Edge {edge.edge_id!r} references missing source_id {edge.source_id!r}")
            if edge.target_id not in valid_nodes:
                raise ValueError(f"Edge {edge.edge_id!r} references missing target_id {edge.target_id!r}")
            for eid in edge.evidence_ids:
                if eid not in evidence_ids:
                    raise ValueError(f"Edge {edge.edge_id!r} references missing evidence_id {eid!r}")
            for tid in edge.transfer_ids:
                if tid not in transfer_ids:
                    raise ValueError(f"Edge {edge.edge_id!r} references missing transfer_id {tid!r}")

        for entry in self.funding_ledger:
            if entry.dataset_status != self.dataset_status:
                raise ValueError(
                    f"FundingLedger {entry.attribution_id!r} dataset_status mismatches bundle"
                )
            if entry.grant_id not in grant_ids:
                raise ValueError(
                    f"FundingLedger {entry.attribution_id!r} references missing grant_id {entry.grant_id!r}"
                )
            if entry.project_id not in entity_ids:
                raise ValueError(
                    f"FundingLedger {entry.attribution_id!r} references missing project_id {entry.project_id!r}"
                )
            for eid in entry.evidence_ids:
                if eid not in evidence_ids:
                    raise ValueError(
                        f"FundingLedger {entry.attribution_id!r} references missing evidence_id {eid!r}"
                    )
            for tid in entry.transfer_ids:
                if tid not in transfer_ids:
                    raise ValueError(
                        f"FundingLedger {entry.attribution_id!r} references missing transfer_id {tid!r}"
                    )

        for obs in self.package_observations:
            if obs.dataset_status != self.dataset_status:
                raise ValueError(
                    f"PackageObservation {obs.package_id!r} dataset_status mismatches bundle"
                )
            for eid in obs.evidence_ids:
                if eid not in evidence_ids:
                    raise ValueError(
                        f"PackageObservation {obs.package_id!r} references missing evidence_id {eid!r}"
                    )

        for fin in self.funding_inputs:
            if fin.dataset_status != self.dataset_status:
                raise ValueError(f"FundingInput {fin.package_id!r} dataset_status mismatches bundle")
            for eid in fin.evidence_ids:
                if eid not in evidence_ids:
                    raise ValueError(
                        f"FundingInput {fin.package_id!r} references missing evidence_id {eid!r}"
                    )
            for lid in fin.ledger_ids:
                if lid not in ledger_ids:
                    raise ValueError(
                        f"FundingInput {fin.package_id!r} references missing ledger_id {lid!r}"
                    )

        return self
