"""Environment configuration loader with strict credential redaction.

Credentials are loaded from environment variables (and optional local .env file)
into SecretStr fields and are redacted in repr(), str(), and diagnostic dumps.
"""

from __future__ import annotations

import os
import re
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from pydantic import BaseModel, ConfigDict, Field, SecretStr

_SENSITIVE_URL_PATH_RE = re.compile(r"(/v[123]/)([A-Za-z0-9_-]{12,})")


def _mask_url_credentials(url: str | None) -> str | None:
    """Redact userinfo, query tokens, or embedded provider path keys from RPC URLs."""
    if not url:
        return url
    try:
        parts = urlsplit(url)
    except ValueError:
        return "***REDACTED_URL***"

    netloc = parts.hostname or ""
    if parts.port:
        netloc = f"{netloc}:{parts.port}"
    if parts.username or parts.password:
        netloc = f"***:***@{netloc}"

    path = _SENSITIVE_URL_PATH_RE.sub(r"\1***REDACTED***", parts.path)
    query = "***REDACTED***" if parts.query else ""
    return urlunsplit((parts.scheme, netloc, path, query, ""))


def _parse_dotenv_file(dotenv_path: Path) -> dict[str, str]:
    """Minimal key=value .env reader that never logs loaded values."""
    values: dict[str, str] = {}
    if not dotenv_path.is_file():
        return values
    for raw_line in dotenv_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, raw_val = line.split("=", 1)
        key = key.strip()
        val = raw_val.strip().strip("'").strip('"')
        if key:
            values[key] = val
    return values


class EvidenceConfig(BaseModel):
    """Runtime configuration for STRATUM Member 1."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    github_token: SecretStr | None = Field(default=None, description="GitHub API token")
    rpc_url: SecretStr | None = Field(default=None, description="Default chain JSON-RPC URL")
    optimism_rpc_url: SecretStr | None = Field(
        default=None, description="Optimism Mainnet (chain_id=10) JSON-RPC URL"
    )
    ethereum_rpc_url: SecretStr | None = Field(
        default=None, description="Ethereum Mainnet (chain_id=1) JSON-RPC URL"
    )
    blockscout_base_url: str = Field(
        default="https://optimism.blockscout.com/api/v2",
        description="Public Blockscout REST base URL",
    )
    blockscout_api_key: SecretStr | None = Field(default=None, description="Blockscout API key")
    etherscan_api_key: SecretStr | None = Field(default=None, description="Etherscan v2 API key")
    snapshot_dir: Path = Field(default=Path("data/snapshots"))
    processed_dir: Path = Field(default=Path("data/processed"))
    as_of_date: date = Field(default=date(2026, 12, 1))
    method_version: str = Field(default="evidence-v1.0.0")

    @classmethod
    def from_env(
        cls,
        environ: dict[str, str] | None = None,
        dotenv_path: Path | None = None,
    ) -> EvidenceConfig:
        """Load configuration from optional .env file overridden by environment variables."""
        merged: dict[str, str] = {}
        if dotenv_path is not None:
            merged.update(_parse_dotenv_file(dotenv_path))
        source_env = os.environ if environ is None else environ
        merged.update(source_env)

        def _opt_secret(name: str) -> SecretStr | None:
            val = merged.get(name, "").strip()
            return SecretStr(val) if val else None

        payload: dict[str, object] = {
            "github_token": _opt_secret("GITHUB_TOKEN"),
            "rpc_url": _opt_secret("RPC_URL"),
            "optimism_rpc_url": _opt_secret("OPTIMISM_RPC_URL"),
            "ethereum_rpc_url": _opt_secret("ETHEREUM_RPC_URL"),
            "blockscout_api_key": _opt_secret("BLOCKSCOUT_API_KEY"),
            "etherscan_api_key": _opt_secret("ETHERSCAN_API_KEY"),
        }
        if merged.get("BLOCKSCOUT_BASE_URL", "").strip():
            payload["blockscout_base_url"] = merged["BLOCKSCOUT_BASE_URL"].strip()
        if merged.get("STRATUM_SNAPSHOT_DIR", "").strip():
            payload["snapshot_dir"] = Path(merged["STRATUM_SNAPSHOT_DIR"].strip())
        if merged.get("STRATUM_PROCESSED_DIR", "").strip():
            payload["processed_dir"] = Path(merged["STRATUM_PROCESSED_DIR"].strip())
        if merged.get("STRATUM_AS_OF_DATE", "").strip():
            payload["as_of_date"] = date.fromisoformat(merged["STRATUM_AS_OF_DATE"].strip())
        if merged.get("STRATUM_METHOD_VERSION", "").strip():
            payload["method_version"] = merged["STRATUM_METHOD_VERSION"].strip()

        return cls(**payload)

    def redacted_summary(self) -> dict[str, object]:
        """Return safe diagnostic dictionary with all credentials masked."""
        return {
            "github_token_configured": self.github_token is not None,
            "rpc_url": _mask_url_credentials(
                self.rpc_url.get_secret_value() if self.rpc_url else None
            ),
            "optimism_rpc_url": _mask_url_credentials(
                self.optimism_rpc_url.get_secret_value() if self.optimism_rpc_url else None
            ),
            "ethereum_rpc_url": _mask_url_credentials(
                self.ethereum_rpc_url.get_secret_value() if self.ethereum_rpc_url else None
            ),
            "blockscout_base_url": _mask_url_credentials(self.blockscout_base_url),
            "blockscout_api_key_configured": self.blockscout_api_key is not None,
            "etherscan_api_key_configured": self.etherscan_api_key is not None,
            "snapshot_dir": str(self.snapshot_dir),
            "processed_dir": str(self.processed_dir),
            "as_of_date": self.as_of_date.isoformat(),
            "method_version": self.method_version,
        }
