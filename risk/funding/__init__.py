"""Evidence-backed funding adapter, coverage intervals, and funding gap detector."""

from risk.funding.coverage import (
    FundingCoverageResult,
    evaluate_funding_coverage,
    load_member1_funding_batch,
)

__all__ = [
    "FundingCoverageResult",
    "evaluate_funding_coverage",
    "load_member1_funding_batch",
]
