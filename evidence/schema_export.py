"""JSON Schema v1 exporter for STRATUM shared and Member 1 contracts."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from evidence.models import (
    Allocation,
    Edge,
    Entity,
    Evidence,
    EvidenceBundle,
    FundingInput,
    FundingLedger,
    Grant,
    Metric,
    PackageObservation,
    Transfer,
)

SCHEMA_MODELS: dict[str, type[BaseModel]] = {
    "entity": Entity,
    "evidence": Evidence,
    "grant": Grant,
    "transfer": Transfer,
    "edge": Edge,
    "funding_ledger": FundingLedger,
    "package_observation": PackageObservation,
    "funding_input": FundingInput,
    "metric": Metric,
    "allocation": Allocation,
    "evidence_bundle": EvidenceBundle,
}


def _enrich_schema_rules(name: str, schema: dict[str, Any]) -> dict[str, Any]:
    """Attach Draft 2020-12 cross-field invariants for non-Python consumers."""
    schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    schema["$id"] = f"https://stratum.synthetic.example/schemas/v1/{name}.schema.json"

    if name == "edge":
        # Allow legacy "VERIFIED" input in raw JSON schema while still requiring tx_hash
        props = schema.get("properties", {})
        if "transaction_label" in props:
            props["transaction_label"] = {
                "type": "string",
                "enum": ["ON_CHAIN_VERIFIED", "UNVERIFIED", "NOT_APPLICABLE", "VERIFIED"],
                "description": (
                    "Canonical: ON_CHAIN_VERIFIED | UNVERIFIED | NOT_APPLICABLE. "
                    "Legacy alias 'VERIFIED' is accepted and normalized to 'ON_CHAIN_VERIFIED'."
                ),
            }
        schema["allOf"] = [
            {
                "if": {
                    "properties": {
                        "transaction_label": {"enum": ["ON_CHAIN_VERIFIED", "VERIFIED"]}
                    },
                    "required": ["transaction_label"],
                },
                "then": {
                    "properties": {
                        "tx_hash": {"type": "string", "pattern": "^0x[0-9a-fA-F]{64}$"}
                    },
                    "required": ["tx_hash"],
                },
            },
            {
                "if": {
                    "properties": {"relation": {"enum": ["funds", "transfers_to"]}},
                    "required": ["relation"],
                },
                "then": {
                    "properties": {
                        "transaction_label": {"not": {"const": "NOT_APPLICABLE"}},
                        "ownership_label": {"not": {"const": "NOT_APPLICABLE"}},
                        "funding_label": {"not": {"const": "NOT_APPLICABLE"}},
                    }
                },
            },
        ]
    elif name == "funding_input":
        schema["allOf"] = [
            {
                "if": {
                    "properties": {"status": {"const": "UNKNOWN"}},
                    "required": ["status"],
                },
                "then": {
                    "properties": {
                        "known_attributed_amount": {"type": "null"},
                        "value_low": {"type": "null"},
                        "value_high": {"type": "null"},
                    }
                },
            }
        ]
    return schema


def build_all_schemas() -> dict[str, dict[str, Any]]:
    """Generate canonical JSON Schema dictionaries for all v1 contracts."""
    exported: dict[str, dict[str, Any]] = {}
    for name, model_cls in SCHEMA_MODELS.items():
        raw_schema = model_cls.model_json_schema()
        exported[name] = _enrich_schema_rules(name, raw_schema)
    return exported


def export_schemas(output_dir: Path) -> list[Path]:
    """Write deterministic, sorted JSON Schema files to `output_dir`."""
    output_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for name, schema in build_all_schemas().items():
        target = output_dir / f"{name}.schema.json"
        content = json.dumps(schema, indent=2, sort_keys=True) + "\n"
        target.write_text(content, encoding="utf-8")
        written.append(target)
    return written
