"""Offline fixture loaders for STRATUM Member 2 tests."""

from __future__ import annotations

import json
from pathlib import Path

from risk.schemas import FundingBatch, GraphSnapshot

FIXTURES_DIR = Path(__file__).resolve().parent


def load_graph_fixture(filename: str) -> GraphSnapshot:
    """Load and validate a labeled synthetic GraphSnapshot JSON fixture."""
    payload = json.loads((FIXTURES_DIR / filename).read_text(encoding="utf-8"))
    return GraphSnapshot.model_validate(payload)


def load_funding_fixture(filename: str = "synthetic_funding_batch.json") -> FundingBatch:
    """Load and validate a labeled synthetic FundingBatch JSON fixture."""
    payload = json.loads((FIXTURES_DIR / filename).read_text(encoding="utf-8"))
    return FundingBatch.model_validate(payload)
