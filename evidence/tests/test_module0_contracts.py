"""Module 0 unit and contract tests for STRATUM Member 1."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import jsonschema
import pytest
from pydantic import ValidationError

from evidence.cli import main as cli_main
from evidence.config import EvidenceConfig
from evidence.ids import (
    make_grant_id,
    make_package_id,
    make_repository_id,
    make_transfer_id,
    make_wallet_id,
)
from evidence.models import (
    ConfidenceLevel,
    DatasetStatus,
    Edge,
    Evidence,
    EvidenceBundle,
    FundingInput,
    Transfer,
)
from evidence.schema_export import build_all_schemas

FIXTURE_DIR = Path(__file__).parent / "fixtures"
SYNTHETIC_BUNDLE_PATH = FIXTURE_DIR / "synthetic_bundle_v1.json"


def _load_fixture_dict() -> dict:
    return json.loads(SYNTHETIC_BUNDLE_PATH.read_text(encoding="utf-8"))


def test_valid_synthetic_bundle_parses_and_matches_json_schema() -> None:
    raw = _load_fixture_dict()
    bundle = EvidenceBundle.model_validate(raw)
    assert bundle.dataset_status == DatasetStatus.SYNTHETIC
    assert len(bundle.grants) == 2
    assert len(bundle.transfers) == 2

    # Check weakest-link degradation on missing ownership case
    edges_by_id = {e.edge_id: e for e in bundle.edges}
    assert edges_by_id["edge:funds:g-001-to-funded-sdk"].overall_label == ConfidenceLevel.DOCUMENTED
    assert edges_by_id["edge:funds:g-002-missing-ownership"].overall_label == ConfidenceLevel.UNKNOWN

    # Validate raw JSON against exported Draft 2020-12 JSON Schemas
    schemas = build_all_schemas()
    jsonschema.validate(instance=raw, schema=schemas["evidence_bundle"])
    for edge_dict in raw["edges"]:
        jsonschema.validate(instance=edge_dict, schema=schemas["edge"])
    for fin_dict in raw["funding_inputs"]:
        jsonschema.validate(instance=fin_dict, schema=schemas["funding_input"])


def test_reject_verified_edge_without_tx_hash() -> None:
    raw = _load_fixture_dict()
    bad_edge = copy.deepcopy(raw["edges"][2])  # transfers_to with ON_CHAIN_VERIFIED
    bad_edge["tx_hash"] = None

    with pytest.raises(ValidationError, match="requires a non-null tx_hash"):
        Edge.model_validate(bad_edge)

    # Also verify exported JSON Schema rejects missing tx_hash
    edge_schema = build_all_schemas()["edge"]
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(instance=bad_edge, schema=edge_schema)


def test_legacy_verified_alias_requires_tx_hash_and_records_migration_flag() -> None:
    raw = _load_fixture_dict()
    legacy_edge = copy.deepcopy(raw["edges"][2])
    legacy_edge["transaction_label"] = "VERIFIED"

    parsed = Edge.model_validate(legacy_edge)
    assert parsed.transaction_label.value == "ON_CHAIN_VERIFIED"
    assert (
        "LEGACY_ALIAS_NORMALIZED:transaction_label:VERIFIED->ON_CHAIN_VERIFIED" in parsed.flags
    )

    legacy_missing_hash = copy.deepcopy(legacy_edge)
    legacy_missing_hash["tx_hash"] = None
    with pytest.raises(ValidationError, match="requires a non-null tx_hash"):
        Edge.model_validate(legacy_missing_hash)


def test_reject_not_applicable_bypass_on_financial_edge() -> None:
    raw = _load_fixture_dict()
    bypass_edge = copy.deepcopy(raw["edges"][3])  # relation == "funds"
    bypass_edge["ownership_label"] = "NOT_APPLICABLE"

    with pytest.raises(ValidationError, match="cannot mark .* NOT_APPLICABLE"):
        Edge.model_validate(bypass_edge)


def test_null_funding_never_zero_and_nullable_upper_bound() -> None:
    raw = _load_fixture_dict()
    unknown_fin = copy.deepcopy(raw["funding_inputs"][1])
    assert unknown_fin["status"] == "UNKNOWN"
    assert unknown_fin["known_attributed_amount"] is None

    # Passing "0" for UNKNOWN funding must fail loudly
    zero_unknown = copy.deepcopy(unknown_fin)
    zero_unknown["known_attributed_amount"] = "0"
    zero_unknown["currency"] = "OP"
    with pytest.raises(ValidationError, match="unknown funding is null, never zero"):
        FundingInput.model_validate(zero_unknown)

    # JSON Schema also enforces null on status == UNKNOWN
    fin_schema = build_all_schemas()["funding_input"]
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(instance=zero_unknown, schema=fin_schema)

    # Lower bound known + null upper bound (unbounded ceiling) is valid
    open_upper = copy.deepcopy(raw["funding_inputs"][0])
    open_upper["value_low"] = "6000.00"
    open_upper["value_high"] = None
    parsed_open = FundingInput.model_validate(open_upper)
    assert parsed_open.value_high is None


def test_reject_invalid_intervals() -> None:
    raw = _load_fixture_dict()
    inverted_fin = copy.deepcopy(raw["funding_inputs"][0])
    inverted_fin["value_low"] = "12000.00"
    inverted_fin["value_high"] = "10000.00"

    with pytest.raises(ValidationError, match="Invalid FundingInput interval"):
        FundingInput.model_validate(inverted_fin)

    inverted_edge = copy.deepcopy(raw["edges"][3])
    inverted_edge["value_low"] = "99999.00"
    inverted_edge["value_high"] = "100.00"
    with pytest.raises(ValidationError, match="Invalid Edge interval"):
        Edge.model_validate(inverted_edge)


@pytest.mark.parametrize(
    "bad_amount",
    [
        100.0,       # binary float forbidden
        100,         # raw int forbidden on decimal money fields
        "-50.00",    # negative forbidden
        "$100.00",   # currency symbol forbidden
        "1,000.00",  # comma forbidden
        "1e4",       # scientific notation forbidden
        "NaN",       # non-finite forbidden
    ],
)
def test_reject_invalid_money_values(bad_amount: object) -> None:
    raw = _load_fixture_dict()
    edge_data = copy.deepcopy(raw["edges"][3])
    edge_data["amount"] = bad_amount
    with pytest.raises(ValidationError):
        Edge.model_validate(edge_data)


def test_reject_transfer_raw_decimal_mismatch_and_missing_currency() -> None:
    raw = _load_fixture_dict()
    bad_transfer = copy.deepcopy(raw["transfers"][0])
    bad_transfer["amount"] = "6001"  # mismatches amount_raw 6000 * 10^18
    with pytest.raises(ValidationError, match="does not equal amount_raw"):
        Transfer.model_validate(bad_transfer)

    missing_currency_edge = copy.deepcopy(raw["edges"][3])
    missing_currency_edge["currency"] = None
    with pytest.raises(ValidationError, match="currency is required"):
        Edge.model_validate(missing_currency_edge)


def test_reject_id_collisions_and_synthetic_contamination() -> None:
    raw = _load_fixture_dict()

    # 1. Duplicate Entity ID collision
    dup_entity_bundle = copy.deepcopy(raw)
    dup_entity_bundle["entities"].append(copy.deepcopy(raw["entities"][0]))
    with pytest.raises(ValidationError, match="Duplicate Entity ID collision"):
        EvidenceBundle.model_validate(dup_entity_bundle)

    # 2. Duplicate Transfer ID / natural key collision
    dup_tx_bundle = copy.deepcopy(raw)
    dup_tx_bundle["transfers"].append(copy.deepcopy(raw["transfers"][0]))
    with pytest.raises(ValidationError, match="Duplicate Transfer ID collision"):
        EvidenceBundle.model_validate(dup_tx_bundle)

    # 3. Dangling evidence reference
    dangling_ev_bundle = copy.deepcopy(raw)
    dangling_ev_bundle["grants"][0]["evidence_ids"].append("evidence:syn:does-not-exist")
    with pytest.raises(ValidationError, match="references missing evidence_id"):
        EvidenceBundle.model_validate(dangling_ev_bundle)

    # 4. Synthetic URL rejected if marked REAL
    fake_real_ev = copy.deepcopy(raw["evidence_index"][0])
    fake_real_ev["dataset_status"] = "REAL"
    with pytest.raises(ValidationError, match="cannot reference synthetic/local domain"):
        Evidence.model_validate(fake_real_ev)


def test_stable_id_builders_and_config_redaction(tmp_path: Path) -> None:
    assert (
        make_wallet_id(10, "0xAbCdEf0123456789AbCdEf0123456789AbCdEf01")
        == "wallet:eip155:10:0xabcdef0123456789abcdef0123456789abcdef01"
    )
    assert (
        make_transfer_id(
            10,
            "0xAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",
            "log:12",
        )
        == "transfer:eip155:10:0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa:log:12"
    )
    assert make_package_id("npm", "@wevm/viem", "2.21.0") == "package:npm:@wevm/viem@2.21.0"
    assert make_repository_id("Wevm/Viem") == "repository:github:wevm/viem"
    assert make_grant_id("optimism", "retropgf3", "proj-1") == "grant:optimism:retropgf3:proj-1"

    dotenv = tmp_path / ".env"
    secret_token = "ghp_SUPER_SECRET_TOKEN_VALUE_123456"
    secret_rpc = "https://opt-mainnet.g.alchemy.com/v2/SUPER_SECRET_ALCHEMY_KEY_987654"
    dotenv.write_text(
        f"GITHUB_TOKEN={secret_token}\nOPTIMISM_RPC_URL={secret_rpc}\n",
        encoding="utf-8",
    )
    cfg = EvidenceConfig.from_env(environ={}, dotenv_path=dotenv)
    assert secret_token not in repr(cfg)
    assert secret_token not in str(cfg)
    summary_json = json.dumps(cfg.redacted_summary())
    assert secret_token not in summary_json
    assert "SUPER_SECRET_ALCHEMY_KEY_987654" not in summary_json
    assert cfg.redacted_summary()["github_token_configured"] is True

    # CLI smoke checks
    schema_out = tmp_path / "schemas_v1"
    assert cli_main(["export-schemas", "--output-dir", str(schema_out)]) == 0
    assert (schema_out / "edge.schema.json").is_file()
    assert cli_main(["validate-fixtures", "--bundle", str(SYNTHETIC_BUNDLE_PATH)]) == 0
