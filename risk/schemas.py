"""Member 2 typed data contracts, intervals, and Member 1 adapters for STRATUM.

Reuses the team's shared `evidence.models` contracts (`Entity`, `Edge`, `Metric`,
`Allocation`, `FundingInput`, `PackageObservation`) and `evidence.ids` builders.
"""

from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timezone
from decimal import Decimal
from enum import StrEnum
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

from evidence.ids import make_package_id, make_repository_id
from evidence.models import (
    ConfidenceLevel,
    DatasetStatus,
    Edge,
    EdgeRelation,
    Entity,
    EntityType,
    FundingInput,
    FundingInputStatus,
    FundingLabel,
    Metric,
    OwnershipLabel,
    TransactionLabel,
)


class DataStatus(StrEnum):
    """Explicit epistemic/completeness state for intervals and risk records."""

    OBSERVED = "observed"
    SNAPSHOT_ONLY = "snapshot_only"
    PARTIAL = "partial"
    SCENARIO = "scenario"
    UNKNOWN = "unknown"
    INSUFFICIENT_DATA = "insufficient_data"
    CONFIRMED_ZERO = "confirmed_zero"


class FundingCompleteness(StrEnum):
    """Member 1 funding record completeness classification."""

    COMPLETE = "complete"
    PARTIAL = "partial"
    UNKNOWN = "unknown"
    CONFIRMED_ZERO = "confirmed_zero"


class DependencyScope(StrEnum):
    """Dependency relationship scope from package manifest/resolution."""

    RUNTIME = "runtime"
    DEV = "dev"
    PEER = "peer"
    OPTIONAL = "optional"
    UNKNOWN = "unknown"


class ResolutionStatus(StrEnum):
    """Resolution outcome for a dependency edge or package version."""

    RESOLVED = "resolved"
    UNRESOLVED = "unresolved"
    PARTIAL = "partial"


class SourceType(StrEnum):
    """Supported provenance sources for Member 2 evidence references."""

    DEPS_DEV = "deps_dev"
    NPM_REGISTRY = "npm_registry"
    GITHUB = "github"
    MEMBER1_GRANT = "member1_grant"
    ASSUMPTION = "assumption"
    SYNTHETIC_FIXTURE = "synthetic_fixture"


def validate_finite_optional(
    value: Optional[float], field_name: str, *, non_negative: bool = False
) -> None:
    """Validate an optional float is finite and optionally non-negative."""
    if value is None:
        return
    if not math.isfinite(value):
        raise ValueError(f"{field_name} must be finite, got {value!r}")
    if non_negative and value < 0:
        raise ValueError(f"{field_name} cannot be negative, got {value}")


def validate_ordered_bounds(
    value_low: Optional[float],
    value_high: Optional[float],
    *,
    non_negative: bool = False,
    allow_open_upper: bool = True,
) -> None:
    """Validate interval bounds: finite, optional non-negative, and value_low <= value_high."""
    validate_finite_optional(value_low, "value_low", non_negative=non_negative)
    validate_finite_optional(value_high, "value_high", non_negative=non_negative)
    if value_low is None and value_high is not None and not allow_open_upper:
        raise ValueError("value_high cannot be set when value_low is null")
    if value_low is not None and value_high is not None and value_low > value_high:
        raise ValueError(f"Reversed range: value_low ({value_low}) > value_high ({value_high})")


def parse_package_identifier(raw_id: str) -> tuple[str, str, Optional[str]]:
    """Parse canonical 'package:npm:<name>[@ver]' or shorthand 'npm:<name>[@ver]' IDs."""
    text = raw_id.strip()
    if text.startswith("package:"):
        text = text[len("package:") :]
    if ":" not in text:
        raise ValueError(f"Expected '<ecosystem>:<name>[@version]' package ID, got {raw_id!r}")
    ecosystem, rest = text.split(":", 1)
    if not ecosystem or not rest:
        raise ValueError(f"Malformed package ID: {raw_id!r}")
    # Scoped npm names start with '@', so version separator '@' is only after index 1
    at_idx = rest.rfind("@")
    if at_idx > 0:
        name = rest[:at_idx]
        version = rest[at_idx + 1 :]
        if not version:
            raise ValueError(f"Empty version in package ID: {raw_id!r}")
        return ecosystem, name, version
    return ecosystem, rest, None


class PackageId(BaseModel):
    """Canonical package-family identifier matching `evidence.ids.make_package_id`."""

    model_config = ConfigDict(extra="forbid")

    ecosystem: str = Field(default="npm", min_length=1)
    name: str = Field(min_length=1)

    @property
    def canonical_id(self) -> str:
        """Return canonical package-family ID `package:<ecosystem>:<name>`."""
        return make_package_id(self.ecosystem, self.name)

    def to_core_entity(
        self,
        *,
        dataset_status: DatasetStatus = DatasetStatus.REAL,
        evidence_ids: Optional[list[str]] = None,
    ) -> Entity:
        """Convert to shared `evidence.models.Entity` contract."""
        return Entity(
            id=self.canonical_id,
            type=EntityType.PACKAGE,
            canonical_name=self.name,
            ecosystem=self.ecosystem,
            package_name=self.name,
            evidence_ids=list(evidence_ids or []),
            dataset_status=dataset_status,
        )


class PackageVersionKey(BaseModel):
    """Version-specific package key matching `package:<ecosystem>:<name>@<version>`."""

    model_config = ConfigDict(extra="forbid")

    ecosystem: str = Field(default="npm", min_length=1)
    name: str = Field(min_length=1)
    version: str = Field(min_length=1)

    @property
    def package_id(self) -> str:
        """Return parent package-family ID `package:<ecosystem>:<name>`."""
        return make_package_id(self.ecosystem, self.name)

    @property
    def node_id(self) -> str:
        """Return unique versioned node ID `package:<ecosystem>:<name>@<version>`."""
        return make_package_id(self.ecosystem, self.name, self.version)


class EvidenceRef(BaseModel):
    """Traceable source reference and response hash for any observation."""

    model_config = ConfigDict(extra="forbid")

    ref_id: str = Field(min_length=1)
    source_type: SourceType
    source_url: Optional[str] = None
    fetched_at: Optional[datetime] = None
    response_hash: Optional[str] = None
    evidence_label: ConfidenceLevel = ConfidenceLevel.DOCUMENTED
    notes: Optional[str] = None


class RepoLink(BaseModel):
    """Package-to-repository mapping with explicit monorepo and conflict flags."""

    model_config = ConfigDict(extra="forbid")

    repo_id: str = Field(min_length=1)
    url: Optional[str] = None
    mapping_source: str = Field(min_length=1)
    is_monorepo: bool = False
    conflict_flag: bool = False
    evidence_refs: list[EvidenceRef] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)

    @classmethod
    def from_github_slug(
        cls,
        owner_repo: str,
        *,
        mapping_source: str,
        is_monorepo: bool = False,
        conflict_flag: bool = False,
        evidence_refs: Optional[list[EvidenceRef]] = None,
        limitations: Optional[list[str]] = None,
    ) -> RepoLink:
        """Construct canonical `repository:github:<owner>/<repo>` link."""
        return cls(
            repo_id=make_repository_id(owner_repo),
            url=f"https://github.com/{owner_repo.lower()}",
            mapping_source=mapping_source,
            is_monorepo=is_monorepo,
            conflict_flag=conflict_flag,
            evidence_refs=list(evidence_refs or []),
            limitations=list(limitations or []),
        )


class MetricInterval(BaseModel):
    """Two-sided metric interval preserving null for unknown values."""

    model_config = ConfigDict(extra="forbid")

    value_low: Optional[float] = None
    value_high: Optional[float] = None
    status: DataStatus = DataStatus.UNKNOWN
    unit: Optional[str] = None
    limitations: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_interval(self) -> MetricInterval:
        """Reject non-finite or reversed intervals; never coerce null to 0."""
        validate_ordered_bounds(self.value_low, self.value_high, non_negative=False)
        return self

    def to_core_metric(
        self,
        *,
        entity_id: str,
        component_name: str,
        method_version: str,
        inputs_hash: str,
        computed_at: datetime,
    ) -> Optional[Metric]:
        """Convert finite non-negative bounds into shared `evidence.models.Metric`.

        Shared `Metric` v1 requires finite non-null decimal strings; unknown
        (`None`) intervals return `None` so missing values are never faked as `0`.
        """
        if self.value_low is None or self.value_high is None:
            return None
        if self.value_low < 0 or self.value_high < 0:
            raise ValueError("Shared Metric v1 requires non-negative DecimalStr bounds")
        return Metric(
            entity_id=entity_id,
            component_name=component_name,
            value_low=f"{Decimal(str(self.value_low)):f}",
            value_high=f"{Decimal(str(self.value_high)):f}",
            method_version=method_version,
            inputs_hash=inputs_hash,
            computed_at=computed_at.astimezone(timezone.utc),
        )


class NonNegativeInterval(MetricInterval):
    """Non-negative interval for counts, USD costs, funding, coverage, and scores."""

    @model_validator(mode="after")
    def validate_non_negative(self) -> NonNegativeInterval:
        """Reject negative lower or upper bounds."""
        validate_ordered_bounds(self.value_low, self.value_high, non_negative=True)
        return self


class SnapshotMetadata(BaseModel):
    """Provenance metadata for a pinned ecosystem dependency snapshot."""

    model_config = ConfigDict(extra="forbid")

    snapshot_id: str = Field(min_length=1)
    scope: str = Field(min_length=1)
    as_of: datetime
    fetched_at: datetime
    snapshot_hash: str = Field(min_length=1)
    method_version: str = Field(default="risk-v1", min_length=1)
    seed_packages: list[str] = Field(default_factory=list)
    is_synthetic: bool = False
    limitations: list[str] = Field(default_factory=list)


class PackageVersionNode(BaseModel):
    """A resolved or unresolved package-version node in the dependency snapshot."""

    model_config = ConfigDict(extra="forbid")

    version_key: PackageVersionKey
    node_id: Optional[str] = None
    package_id: Optional[str] = None
    repo_link: Optional[RepoLink] = None
    is_seed: bool = False
    resolution_status: ResolutionStatus = ResolutionStatus.RESOLVED
    external_dependent_count: Optional[int] = Field(default=None, ge=0)
    evidence_refs: list[EvidenceRef] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def sync_ids(self) -> PackageVersionNode:
        """Ensure node_id and package_id match version_key if omitted or provided."""
        expected_node = self.version_key.node_id
        expected_pkg = self.version_key.package_id
        if self.node_id is None:
            self.node_id = expected_node
        elif self.node_id != expected_node:
            raise ValueError(f"node_id '{self.node_id}' does not match version_key '{expected_node}'")

        if self.package_id is None:
            self.package_id = expected_pkg
        elif self.package_id != expected_pkg:
            raise ValueError(f"package_id '{self.package_id}' does not match version_key '{expected_pkg}'")
        return self


class DependencyEdge(BaseModel):
    """Directed dependency edge: consumer -> dependency.

    Financial evidence dimensions are explicitly NOT_APPLICABLE on dependency edges.
    """

    model_config = ConfigDict(extra="forbid")

    edge_id: Optional[str] = None
    source_node_id: str = Field(min_length=1)  # consumer
    target_node_id: str = Field(min_length=1)  # dependency
    relation: Literal["depends_on"] = "depends_on"
    dependency_scope: DependencyScope = DependencyScope.RUNTIME
    version_requirement: Optional[str] = None
    resolution_status: ResolutionStatus = ResolutionStatus.RESOLVED
    transaction_label: Literal[TransactionLabel.NOT_APPLICABLE] = TransactionLabel.NOT_APPLICABLE
    ownership_label: Literal[OwnershipLabel.NOT_APPLICABLE] = OwnershipLabel.NOT_APPLICABLE
    funding_label: Literal[FundingLabel.NOT_APPLICABLE] = FundingLabel.NOT_APPLICABLE
    source_confidence: ConfidenceLevel = ConfidenceLevel.DOCUMENTED
    evidence_refs: list[EvidenceRef] = Field(default_factory=list)

    @model_validator(mode="after")
    def normalize_edge_id(self) -> DependencyEdge:
        """Generate deterministic edge_id when omitted."""
        if self.edge_id is None:
            self.edge_id = f"{self.source_node_id}->{self.target_node_id}:{self.dependency_scope}"
        return self

    def to_core_edge(
        self,
        *,
        observed_at: datetime,
        method_version: str = "risk-v1",
        dataset_status: DatasetStatus = DatasetStatus.REAL,
    ) -> Edge:
        """Convert to shared `evidence.models.Edge` with NOT_APPLICABLE financial labels."""
        default_url = (
            "https://synthetic.example/dependency"
            if dataset_status == DatasetStatus.SYNTHETIC
            else "https://api.deps.dev/v3/"
        )
        evidence_url = next(
            (ref.source_url for ref in self.evidence_refs if ref.source_url),
            default_url,
        )
        evidence_ids = [ref.ref_id for ref in self.evidence_refs] or ["evidence:synthetic:dep-edge"]
        return Edge(
            edge_id=f"edge:depends_on:{self.edge_id}",
            source_id=self.source_node_id,
            target_id=self.target_node_id,
            relation=EdgeRelation.DEPENDS_ON,
            amount=None,
            currency=None,
            asset_id=None,
            value_low=None,
            value_high=None,
            transaction_label=TransactionLabel.NOT_APPLICABLE,
            ownership_label=OwnershipLabel.NOT_APPLICABLE,
            funding_label=FundingLabel.NOT_APPLICABLE,
            source_confidence=self.source_confidence,
            overall_label=self.source_confidence,
            tx_hash=None,
            transfer_ids=[],
            evidence_url=evidence_url,
            evidence_ids=evidence_ids,
            observed_at=observed_at.astimezone(timezone.utc),
            flags=[f"SCOPE:{self.dependency_scope.upper()}"],
            label_explanations={
                "financial_dimensions": "Not applicable to software dependency edges.",
            },
            method_version=method_version,
            dataset_status=dataset_status,
        )


class GraphSnapshot(BaseModel):
    """Normalized dependency graph snapshot enforcing unique node and edge IDs."""

    model_config = ConfigDict(extra="forbid")

    metadata: SnapshotMetadata
    nodes: list[PackageVersionNode]
    edges: list[DependencyEdge]
    resolution_errors: list[dict[str, Any]] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_uniqueness_and_refs(self) -> GraphSnapshot:
        """Reject duplicate node IDs, duplicate edge IDs, and dangling resolved endpoints."""
        seen_nodes: set[str] = set()
        for node in self.nodes:
            assert node.node_id is not None
            if node.node_id in seen_nodes:
                raise ValueError(f"Duplicate node_id in snapshot: '{node.node_id}'")
            seen_nodes.add(node.node_id)

        seen_edges: set[str] = set()
        seen_triples: set[tuple[str, str, DependencyScope]] = set()
        for edge in self.edges:
            assert edge.edge_id is not None
            if edge.edge_id in seen_edges:
                raise ValueError(f"Duplicate edge_id in snapshot: '{edge.edge_id}'")
            seen_edges.add(edge.edge_id)

            triple = (edge.source_node_id, edge.target_node_id, edge.dependency_scope)
            if triple in seen_triples:
                raise ValueError(f"Duplicate dependency edge triple: {triple}")
            seen_triples.add(triple)

            if edge.source_node_id not in seen_nodes:
                raise ValueError(f"Edge source_node_id missing from nodes: '{edge.source_node_id}'")
            if edge.resolution_status == ResolutionStatus.RESOLVED and edge.target_node_id not in seen_nodes:
                raise ValueError(f"Resolved edge target_node_id missing from nodes: '{edge.target_node_id}'")
        return self


class ActorObservation(BaseModel):
    """Observed public human/bot actor activity counts in a repository window."""

    model_config = ConfigDict(extra="forbid")

    actor_id: str = Field(min_length=1)
    is_bot: bool = False
    bot_reason: Optional[str] = None
    merged_pr_count: int = Field(default=0, ge=0)
    release_count: int = Field(default=0, ge=0)
    actor_role: str = Field(default="observed_actor", min_length=1)

    @property
    def total_events(self) -> int:
        """Total counted events for concentration proxy."""
        return self.merged_pr_count + self.release_count


class ActivityObservation(BaseModel):
    """Public GitHub maintenance activity and concentration observation."""

    model_config = ConfigDict(extra="forbid")

    package_id: str = Field(min_length=1)
    repo_id: Optional[str] = None
    window_start: datetime
    window_end: datetime
    actors: list[ActorObservation] = Field(default_factory=list)
    excluded_bots: list[str] = Field(default_factory=list)
    merged_pr_events: int = Field(default=0, ge=0)
    release_events: int = Field(default=0, ge=0)
    issue_events_context: Optional[int] = Field(default=None, ge=0)
    advisory_events_context: Optional[int] = Field(default=None, ge=0)
    bus_factor_proxy: Optional[int] = Field(default=None, ge=1)
    concentration_r: Optional[float] = Field(default=None, gt=0, le=1)
    release_capable_maintainers: Optional[int] = Field(default=None, ge=0)
    merge_capable_maintainers: Optional[int] = Field(default=None, ge=0)
    completeness: DataStatus = DataStatus.UNKNOWN
    evidence_refs: list[EvidenceRef] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_window(self) -> ActivityObservation:
        """Ensure observation window_start <= window_end."""
        if self.window_start > self.window_end:
            raise ValueError("ActivityObservation window_start cannot be after window_end")
        return self


class MonorepoAllocationShare(BaseModel):
    """Documented cost/funding allocation share for packages sharing one repository."""

    model_config = ConfigDict(extra="forbid")

    repo_id: str = Field(min_length=1)
    package_id: str = Field(min_length=1)
    share_fraction: float = Field(gt=0, le=1.0)
    rationale: str = Field(min_length=1)
    evidence_ref: Optional[str] = None


class RiskModelAssumptions(BaseModel):
    """Editable assumptions for criticality decay and annual maintenance cost bounds."""

    model_config = ConfigDict(extra="forbid")

    assumption_id: str = Field(min_length=1)
    method_version: str = Field(default="risk-v1", min_length=1)
    annual_horizon_years: float = Field(default=1.0, gt=0)
    depth_decay: float = Field(default=0.5, gt=0, le=1.0)
    hours_low: float = Field(gt=0)
    hours_high: float = Field(gt=0)
    hours_central: Optional[float] = Field(default=None, gt=0)
    hourly_rate_usd_low: float = Field(gt=0)
    hourly_rate_usd_high: float = Field(gt=0)
    hourly_rate_usd_central: Optional[float] = Field(default=None, gt=0)
    currency: Literal["USD"] = "USD"
    rationale: str = Field(min_length=1)
    is_scenario: bool = True

    @model_validator(mode="after")
    def validate_ranges(self) -> RiskModelAssumptions:
        """Ensure ordered assumption bounds."""
        if self.hours_low > self.hours_high:
            raise ValueError(f"hours_low ({self.hours_low}) > hours_high ({self.hours_high})")
        if self.hourly_rate_usd_low > self.hourly_rate_usd_high:
            raise ValueError(
                f"hourly_rate_usd_low ({self.hourly_rate_usd_low}) > "
                f"hourly_rate_usd_high ({self.hourly_rate_usd_high})"
            )
        if self.hours_central is not None and not (self.hours_low <= self.hours_central <= self.hours_high):
            raise ValueError("hours_central must lie within [hours_low, hours_high]")
        if self.hourly_rate_usd_central is not None and not (
            self.hourly_rate_usd_low <= self.hourly_rate_usd_central <= self.hourly_rate_usd_high
        ):
            raise ValueError("hourly_rate_usd_central must lie within [hourly_rate_usd_low, hourly_rate_usd_high]")
        return self


class Member1FundingInput(BaseModel):
    """Normalized Member 2 funding adapter model (bridged to Member 1 `FundingInput`)."""

    model_config = ConfigDict(extra="forbid")

    attribution_id: str = Field(min_length=1)
    canonical_project_id: str = Field(min_length=1)
    package_ids: list[str] = Field(min_length=1)
    window_start: datetime
    window_end: datetime
    currency: str = Field(default="USD", min_length=1)
    attributed_funding_usd: NonNegativeInterval
    completeness: FundingCompleteness
    allocation_share_documented: bool = False
    is_synthetic: bool = False
    evidence_refs: list[EvidenceRef] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_funding_consistency(self) -> Member1FundingInput:
        """Preserve unknown as null and distinguish confirmed zero from missing records."""
        if self.window_start > self.window_end:
            raise ValueError("Funding observation window_start cannot be after window_end")
        if len(set(self.package_ids)) != len(self.package_ids):
            raise ValueError("Duplicate package_ids in Member1FundingInput")

        low = self.attributed_funding_usd.value_low
        high = self.attributed_funding_usd.value_high

        if self.completeness == FundingCompleteness.UNKNOWN:
            if low is not None or high is not None:
                raise ValueError("UNKNOWN funding completeness must keep value_low and value_high as null")
        elif self.completeness == FundingCompleteness.CONFIRMED_ZERO:
            if low != 0.0 or high != 0.0:
                raise ValueError("CONFIRMED_ZERO funding must have value_low == 0.0 and value_high == 0.0")
        elif self.completeness == FundingCompleteness.COMPLETE:
            if low is None or high is None:
                raise ValueError("COMPLETE funding record requires finite value_low and value_high")
        elif self.completeness == FundingCompleteness.PARTIAL:
            if low is None and high is not None:
                raise ValueError("PARTIAL funding cannot specify finite upper bound without lower bound")

        return self

    @classmethod
    def from_core_funding_input(
        cls,
        core: FundingInput,
        *,
        fx_rates_to_usd: Optional[dict[str, tuple[float, float]]] = None,
    ) -> Member1FundingInput:
        """Adapt Member 1's `evidence.models.FundingInput` without silent FX conversion."""
        eco, name, _ = parse_package_identifier(core.package_id)
        family_id = make_package_id(eco, name)
        win_start = datetime.combine(core.period_start, datetime.min.time(), tzinfo=timezone.utc)
        win_end = datetime.combine(core.period_end, datetime.max.time(), tzinfo=timezone.utc)
        limitations = list(core.flags)

        if core.status == FundingInputStatus.UNKNOWN:
            completeness = FundingCompleteness.UNKNOWN
            interval = NonNegativeInterval(
                value_low=None,
                value_high=None,
                status=DataStatus.UNKNOWN,
                unit="USD",
                limitations=limitations or ["Unknown funding preserved as null"],
            )
            currency = "USD"
        else:
            raw_low = float(core.value_low) if core.value_low is not None else (
                float(core.known_attributed_amount) if core.known_attributed_amount is not None else None
            )
            raw_high = float(core.value_high) if core.value_high is not None else None
            src_ccy = core.currency or "USD"

            if src_ccy == "USD":
                conv_low, conv_high = raw_low, raw_high
                currency = "USD"
            elif fx_rates_to_usd and src_ccy in fx_rates_to_usd:
                fx_low, fx_high = fx_rates_to_usd[src_ccy]
                if fx_low <= 0 or fx_high <= 0 or fx_low > fx_high:
                    raise ValueError(f"Invalid FX rate interval for {src_ccy}: {(fx_low, fx_high)}")
                conv_low = raw_low * fx_low if raw_low is not None else None
                conv_high = raw_high * fx_high if raw_high is not None else None
                currency = "USD"
                limitations.append(f"Converted from {src_ccy} using explicit FX bounds [{fx_low}, {fx_high}]")
            else:
                # Preserve non-USD currency transparently so downstream rejects unapproved FX mixing
                conv_low, conv_high = raw_low, raw_high
                currency = src_ccy
                limitations.append(f"Unconverted non-USD currency ({src_ccy}); requires explicit FX table")

            if core.status == FundingInputStatus.ATTRIBUTED and conv_low is not None and conv_high is not None:
                completeness = FundingCompleteness.COMPLETE
                status = DataStatus.OBSERVED
            elif core.status in (FundingInputStatus.ATTRIBUTED, FundingInputStatus.PARTIAL):
                completeness = FundingCompleteness.PARTIAL
                status = DataStatus.PARTIAL
            else:
                completeness = FundingCompleteness.UNKNOWN
                status = DataStatus.INSUFFICIENT_DATA
                conv_low = None
                conv_high = None

            interval = NonNegativeInterval(
                value_low=conv_low,
                value_high=conv_high,
                status=status,
                unit=currency,
                limitations=limitations,
            )

        attribution_id = (
            core.ledger_ids[0]
            if len(core.ledger_ids) == 1
            else f"m1:{core.package_id}:{core.inputs_hash[:12]}"
        )
        return cls(
            attribution_id=attribution_id,
            canonical_project_id=f"project_or_pkg:{family_id}",
            package_ids=[family_id],
            window_start=win_start,
            window_end=win_end,
            currency=currency,
            attributed_funding_usd=interval,
            completeness=completeness,
            allocation_share_documented="PROJECT_LEVEL_UNSPLIT_GRANT" not in core.flags,
            is_synthetic=core.dataset_status == DatasetStatus.SYNTHETIC,
            evidence_refs=[
                EvidenceRef(
                    ref_id=eid,
                    source_type=SourceType.MEMBER1_GRANT,
                    evidence_label=core.confidence,
                )
                for eid in core.evidence_ids
            ],
            limitations=limitations,
        )


class FundingBatch(BaseModel):
    """Collection of Member 1 funding attributions enforcing unique attribution IDs."""

    model_config = ConfigDict(extra="forbid")

    batch_id: str = Field(min_length=1)
    is_synthetic: bool = False
    records: list[Member1FundingInput]

    @model_validator(mode="after")
    def validate_unique_attributions(self) -> FundingBatch:
        """Prevent double counting via duplicate attribution_id entries."""
        seen: set[str] = set()
        for rec in self.records:
            if rec.attribution_id in seen:
                raise ValueError(f"Duplicate attribution_id in FundingBatch: '{rec.attribution_id}'")
            seen.add(rec.attribution_id)
        return self


class FundingSnapshotAdapter:
    """Explicit mapping-table adapter consuming Member 1 exports without fuzzy guessing."""

    def __init__(self, package_to_records: dict[str, list[Member1FundingInput]]) -> None:
        self._by_package = package_to_records

    @classmethod
    def from_batch(cls, batch: FundingBatch) -> FundingSnapshotAdapter:
        """Index deduplicated Member 1 records by explicit canonical package_id."""
        by_pkg: dict[str, list[Member1FundingInput]] = {}
        for rec in batch.records:
            for pkg_id in rec.package_ids:
                by_pkg.setdefault(pkg_id, []).append(rec)
        return cls(by_pkg)

    def get_for_package(self, package_id: str) -> list[Member1FundingInput]:
        """Return exact mapped records for package_id (empty list if unmapped)."""
        return list(self._by_package.get(package_id, []))


class BlastRadiusDependent(BaseModel):
    """One uniquely exposed downstream package with shortest depth and supporting path."""

    model_config = ConfigDict(extra="forbid")

    package_id: str = Field(min_length=1)
    dependent_node_ids: list[str] = Field(min_length=1)
    shortest_depth: int = Field(ge=1)
    relationship: Literal["direct", "indirect_only"]
    supporting_path: list[str] = Field(min_length=2)


class BlastRadiusReport(BaseModel):
    """Complete snapshot-scoped blast-radius result for a target package."""

    model_config = ConfigDict(extra="forbid")

    snapshot_id: str = Field(min_length=1)
    scope: str = Field(min_length=1)
    target_package_id: str = Field(min_length=1)
    target_node_ids: list[str] = Field(min_length=1)
    direct_dependents: list[str] = Field(default_factory=list)
    indirect_only_dependents: list[str] = Field(default_factory=list)
    total_unique_dependents: int = Field(ge=0)
    dependents: list[BlastRadiusDependent] = Field(default_factory=list)
    is_incomplete: bool = False
    limitations: list[str] = Field(default_factory=list)


class ScenarioExposureInput(BaseModel):
    """Optional scenario-only inputs for deterministic failure exposure (§6E)."""

    model_config = ConfigDict(extra="forbid")

    package_id: str = Field(min_length=1)
    hazard_rate_lambda: float = Field(ge=0)
    horizon_years: float = Field(gt=0)
    migration_cost_usd_low: float = Field(ge=0)
    migration_cost_usd_high: float = Field(ge=0)
    is_scenario: Literal[True] = True
    rationale: str = Field(min_length=1)

    @model_validator(mode="after")
    def check_cost_order(self) -> ScenarioExposureInput:
        if self.migration_cost_usd_low > self.migration_cost_usd_high:
            raise ValueError("migration_cost_usd_low cannot exceed migration_cost_usd_high")
        return self


class ScenarioExposureResult(BaseModel):
    """Deterministic exposure output (or null with inputs when unconfigured)."""

    model_config = ConfigDict(extra="forbid")

    p_fail: Optional[float] = Field(default=None, ge=0, le=1)
    exposure_usd: NonNegativeInterval
    affected_package_ids: list[str] = Field(default_factory=list)
    is_scenario: bool = True
    limitations: list[str] = Field(default_factory=list)


class PackageRiskRecord(BaseModel):
    """Member 2 per-package risk record exported to Members 3 & 4."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = "1.0"
    method_version: str = "risk-v1"
    snapshot_id: str = Field(min_length=1)
    as_of: datetime
    scope: str = Field(min_length=1)
    package_id: str = Field(min_length=1)
    package_versions: list[str] = Field(default_factory=list)
    repo_id: Optional[str] = None
    direct_dependents: Optional[int] = Field(default=None, ge=0)
    indirect_only_dependents: Optional[int] = Field(default=None, ge=0)
    total_unique_dependents: Optional[int] = Field(default=None, ge=0)
    weighted_dependents: Optional[float] = Field(default=None, ge=0)
    affected_package_ids: list[str] = Field(default_factory=list)
    criticality: NonNegativeInterval
    bus_factor_proxy: Optional[int] = Field(default=None, ge=1)
    concentration_r: Optional[float] = Field(default=None, gt=0, le=1)
    release_capable_maintainers: Optional[int] = Field(default=None, ge=0)
    maintenance_requirement_usd: NonNegativeInterval
    attributed_funding_usd: NonNegativeInterval
    funding_coverage: NonNegativeInterval
    funding_gap_usd: NonNegativeInterval
    priority: Optional[NonNegativeInterval] = None
    scenario_exposure: Optional[ScenarioExposureResult] = None
    excluded_from_ranking: bool = False
    exclusion_reasons: list[str] = Field(default_factory=list)
    weakest_evidence_label: ConfidenceLevel = ConfidenceLevel.UNKNOWN
    input_refs: list[str] = Field(default_factory=list)
    inputs_hash: str = Field(min_length=1)
    evidence_refs: list[EvidenceRef] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    is_synthetic: bool = False

    def to_core_metrics(self, computed_at: datetime) -> list[Metric]:
        """Convert finite non-negative components into shared `evidence.models.Metric` objects."""
        components = {
            "criticality": self.criticality,
            "maintenance_requirement_usd": self.maintenance_requirement_usd,
            "attributed_funding_usd": self.attributed_funding_usd,
            "funding_coverage": self.funding_coverage,
            "funding_gap_usd": self.funding_gap_usd,
        }
        if self.priority is not None:
            components["priority"] = self.priority

        metrics: list[Metric] = []
        for name, interval in components.items():
            metric = interval.to_core_metric(
                entity_id=self.package_id,
                component_name=name,
                method_version=self.method_version,
                inputs_hash=self.inputs_hash,
                computed_at=computed_at,
            )
            if metric is not None:
                metrics.append(metric)
        return metrics


class RiskExportBundle(BaseModel):
    """Top-level deterministic export consumed by Members 3 and 4."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = "1.0"
    method_version: str = "risk-v1"
    snapshot_id: str = Field(min_length=1)
    as_of: datetime
    generated_at: datetime
    scope: str = Field(min_length=1)
    is_synthetic: bool = False
    candidate_package_count: int = Field(ge=0)
    d_max: float = Field(ge=0)
    records: list[PackageRiskRecord] = Field(default_factory=list)
    excluded_packages: list[dict[str, Any]] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    export_sha256: str = Field(min_length=1)


def compute_inputs_hash(payload: dict[str, Any]) -> str:
    """Compute deterministic SHA-256 hex digest of canonical JSON inputs."""
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
