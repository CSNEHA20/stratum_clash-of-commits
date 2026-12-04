"""Module 2: Immutable raw evidence snapshots, retry HTTP client, and offline replay.

Guarantees:
1. Raw response bytes are written to disk and SHA-256 hashed before normalization.
2. Authorization headers, API keys, query secrets, and embedded RPC URL keys are never stored.
3. Frozen snapshots reject overwrites; tampered or missing raw files fail SHA-256 verification.
4. Offline replay (`offline=True`) never performs network I/O.
5. Failed or partial fetches are recorded as explicit status entries, never silent empty results.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import time
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx
from pydantic import BaseModel, ConfigDict, Field

from evidence.models import DatasetStatus, Evidence, SourceType, UtcDatetime

SENSITIVE_QUERY_KEYS = {
    "apikey",
    "api_key",
    "key",
    "token",
    "access_token",
    "auth",
    "signature",
    "sig",
}
SENSITIVE_HEADER_KEYS = {
    "authorization",
    "proxy-authorization",
    "x-api-key",
    "api-key",
    "cookie",
    "set-cookie",
}
_PROVIDER_PATH_KEY_RE = re.compile(r"(/v[123]/)([A-Za-z0-9_-]{16,})")
_LOCATOR_STEP_RE = re.compile(r"^\.?([A-Za-z0-9_-]+)?(?:\[(\d+)\])?$")


class SnapshotError(Exception):
    """Base error for snapshot operations."""


class OfflineModeError(SnapshotError):
    """Raised when a live fetch is attempted while offline mode is active."""


class SnapshotFrozenError(SnapshotError):
    """Raised when attempting to mutate a frozen snapshot."""


class SnapshotOverwriteError(SnapshotError):
    """Raised when attempting to overwrite an existing capture key without permission."""


class SnapshotIntegrityError(SnapshotError):
    """Raised when a raw snapshot file is missing or fails SHA-256 verification."""


class FetchStatus(str, Enum):
    SUCCESS = "SUCCESS"
    HTTP_ERROR = "HTTP_ERROR"
    NETWORK_ERROR = "NETWORK_ERROR"


def sanitize_url(url: str) -> str:
    """Strip userinfo, secret query parameters, and RPC path keys from a URL."""
    parts = urlsplit(url)
    hostname = parts.hostname or ""
    if parts.port:
        hostname = f"{hostname}:{parts.port}"

    path = _PROVIDER_PATH_KEY_RE.sub(r"\1REDACTED", parts.path)
    filtered_query: list[tuple[str, str]] = []
    for k, v in parse_qsl(parts.query, keep_blank_values=True):
        if k.lower() in SENSITIVE_QUERY_KEYS:
            filtered_query.append((k, "REDACTED"))
        else:
            filtered_query.append((k, v))
    clean_query = urlencode(filtered_query)
    return urlunsplit((parts.scheme, hostname, path, clean_query, ""))


def sanitize_headers(headers: dict[str, str] | None) -> dict[str, str]:
    """Return header dictionary with all credential headers removed."""
    if not headers:
        return {}
    clean: dict[str, str] = {}
    for k, v in headers.items():
        if k.lower() in SENSITIVE_HEADER_KEYS:
            continue
        clean[k] = v
    return clean


def compute_sha256_bytes(data: bytes) -> str:
    """Return lowercase 64-character SHA-256 hex digest of `data`."""
    return hashlib.sha256(data).hexdigest()


def make_capture_key(method: str, url: str, request_body: bytes | None = None) -> str:
    """Build deterministic capture key from HTTP method, sanitized URL, and body hash."""
    clean_url = sanitize_url(url)
    upper_method = method.upper().strip()
    base = f"{upper_method}:{clean_url}"
    if request_body:
        body_hash = compute_sha256_bytes(request_body)[:16]
        base = f"{base}:body={body_hash}"
    digest = compute_sha256_bytes(base.encode("utf-8"))[:20]
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", clean_url.split("://")[-1])[:48].strip("_")
    return f"{upper_method.lower()}_{slug}_{digest}"


class SnapshotEntry(BaseModel):
    """Metadata for a single captured raw HTTP/RPC response inside a snapshot."""

    model_config = ConfigDict(extra="forbid")

    capture_key: str
    request_identity: str
    source_url: str
    source_type: SourceType
    http_method: str
    status_code: int | None = None
    fetch_status: FetchStatus
    fetched_at: UtcDatetime
    content_type: str | None = None
    raw_rel_path: str | None = None
    raw_sha256: str | None = None
    byte_length: int = Field(default=0, ge=0)
    bytes_transformed: bool = Field(
        default=False,
        description="True only if public-data redaction changed stored bytes prior to hashing",
    )
    hashed_target: str = Field(default="raw_response_bytes")
    truncated_pagination: bool = False
    error_reason: str | None = None
    dataset_status: DatasetStatus = Field(default=DatasetStatus.REAL)


class SnapshotManifest(BaseModel):
    """Manifest of all raw captures belonging to an immutable snapshot."""

    model_config = ConfigDict(extra="forbid")

    manifest_version: str = Field(default="1.0.0")
    snapshot_id: str = Field(min_length=1)
    created_at: UtcDatetime
    frozen: bool = False
    method_version: str = Field(default="evidence-v1.0.0")
    dataset_status: DatasetStatus = Field(default=DatasetStatus.REAL)
    entries: dict[str, SnapshotEntry] = Field(default_factory=dict)


class SnapshotStore:
    """Local filesystem store for raw evidence captures and SHA-256 verification."""

    def __init__(
        self,
        base_dir: Path,
        snapshot_id: str,
        method_version: str = "evidence-v1.0.0",
        dataset_status: DatasetStatus = DatasetStatus.REAL,
    ) -> None:
        self.base_dir = Path(base_dir)
        self.snapshot_id = snapshot_id
        self.root_dir = self.base_dir / snapshot_id
        self.raw_dir = self.root_dir / "raw"
        self.manifest_path = self.root_dir / "manifest.json"
        self._method_version = method_version
        self._dataset_status = dataset_status

        if self.manifest_path.is_file():
            raw_manifest = json.loads(self.manifest_path.read_text(encoding="utf-8"))
            self.manifest = SnapshotManifest.model_validate(raw_manifest)
        else:
            self.manifest = SnapshotManifest(
                snapshot_id=snapshot_id,
                created_at=datetime.now(timezone.utc),
                method_version=method_version,
                dataset_status=dataset_status,
            )

    def save_manifest(self) -> None:
        self.root_dir.mkdir(parents=True, exist_ok=True)
        payload = self.manifest.model_dump(mode="json")
        self.manifest_path.write_text(
            json.dumps(payload, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )

    def freeze(self) -> None:
        """Freeze snapshot to prevent any subsequent overwrites or additions."""
        self.manifest.frozen = True
        self.save_manifest()

    def record_capture(
        self,
        *,
        capture_key: str,
        request_identity: str,
        source_url: str,
        source_type: SourceType,
        http_method: str,
        fetch_status: FetchStatus,
        status_code: int | None,
        raw_bytes: bytes | None,
        content_type: str | None = None,
        fetched_at: datetime | None = None,
        bytes_transformed: bool = False,
        truncated_pagination: bool = False,
        error_reason: str | None = None,
        allow_overwrite: bool = False,
        file_ext: str = ".bin",
    ) -> SnapshotEntry:
        """Persist raw bytes and record metadata in the manifest."""
        if self.manifest.frozen:
            raise SnapshotFrozenError(
                f"Snapshot {self.snapshot_id!r} is frozen and cannot be modified"
            )
        if capture_key in self.manifest.entries and not allow_overwrite:
            raise SnapshotOverwriteError(
                f"Capture key {capture_key!r} already exists in snapshot {self.snapshot_id!r}"
            )

        clean_url = sanitize_url(source_url)
        ts = (fetched_at or datetime.now(timezone.utc)).astimezone(timezone.utc)
        rel_path: str | None = None
        sha256_hex: str | None = None
        byte_len = 0

        if raw_bytes is not None:
            self.raw_dir.mkdir(parents=True, exist_ok=True)
            ext = file_ext if file_ext.startswith(".") else f".{file_ext}"
            filename = f"{capture_key}{ext}"
            target_file = self.raw_dir / filename
            target_file.write_bytes(raw_bytes)
            rel_path = f"raw/{filename}"
            sha256_hex = compute_sha256_bytes(raw_bytes)
            byte_len = len(raw_bytes)

        entry = SnapshotEntry(
            capture_key=capture_key,
            request_identity=request_identity,
            source_url=clean_url,
            source_type=source_type,
            http_method=http_method.upper(),
            status_code=status_code,
            fetch_status=fetch_status,
            fetched_at=ts,
            content_type=content_type,
            raw_rel_path=rel_path,
            raw_sha256=sha256_hex,
            byte_length=byte_len,
            bytes_transformed=bytes_transformed,
            hashed_target="projected_public_bytes" if bytes_transformed else "raw_response_bytes",
            truncated_pagination=truncated_pagination,
            error_reason=error_reason,
            dataset_status=self.manifest.dataset_status,
        )
        self.manifest.entries[capture_key] = entry
        self.save_manifest()
        return entry

    def read_bytes(self, capture_key: str) -> bytes:
        """Read and verify raw bytes for `capture_key` strictly offline."""
        if capture_key not in self.manifest.entries:
            raise SnapshotIntegrityError(
                f"Capture key {capture_key!r} not found in snapshot {self.snapshot_id!r}"
            )
        entry = self.manifest.entries[capture_key]
        if entry.fetch_status != FetchStatus.SUCCESS or not entry.raw_rel_path or not entry.raw_sha256:
            raise SnapshotIntegrityError(
                f"Capture key {capture_key!r} does not have successful raw bytes "
                f"(status={entry.fetch_status.value}, error={entry.error_reason!r})"
            )
        file_path = self.root_dir / entry.raw_rel_path
        if not file_path.is_file():
            raise SnapshotIntegrityError(
                f"Missing raw snapshot file on disk for {capture_key!r}: {file_path}"
            )
        content = file_path.read_bytes()
        actual_hash = compute_sha256_bytes(content)
        if actual_hash != entry.raw_sha256:
            raise SnapshotIntegrityError(
                f"SHA-256 mismatch for {capture_key!r}: expected {entry.raw_sha256}, got {actual_hash}"
            )
        return content

    def read_json(self, capture_key: str) -> Any:
        """Read verified raw bytes and parse UTF-8 JSON."""
        return json.loads(self.read_bytes(capture_key).decode("utf-8"))

    def validate_snapshot(self) -> dict[str, Any]:
        """Verify all manifest entries against on-disk files and SHA-256 digests."""
        if not self.manifest_path.is_file():
            raise SnapshotIntegrityError(f"Manifest file missing: {self.manifest_path}")
        verified_count = 0
        failed_fetches = 0
        for key, entry in sorted(self.manifest.entries.items()):
            if entry.raw_rel_path is not None:
                file_path = self.root_dir / entry.raw_rel_path
                if not file_path.is_file():
                    raise SnapshotIntegrityError(f"Missing raw file for {key!r}: {file_path}")
                raw = file_path.read_bytes()
                actual_sha = compute_sha256_bytes(raw)
                if actual_sha != entry.raw_sha256:
                    raise SnapshotIntegrityError(
                        f"Tampered raw file for {key!r}: expected {entry.raw_sha256}, got {actual_sha}"
                    )
                if len(raw) != entry.byte_length:
                    raise SnapshotIntegrityError(
                        f"Byte length mismatch for {key!r}: expected {entry.byte_length}, got {len(raw)}"
                    )
                verified_count += 1
            if entry.fetch_status != FetchStatus.SUCCESS:
                failed_fetches += 1
        return {
            "snapshot_id": self.snapshot_id,
            "frozen": self.manifest.frozen,
            "total_entries": len(self.manifest.entries),
            "verified_files": verified_count,
            "non_success_entries": failed_fetches,
        }

    def make_evidence(
        self,
        capture_key: str,
        record_locator: str,
        *,
        observed_at: datetime | None = None,
        evidence_slug: str | None = None,
    ) -> Evidence:
        """Create a deterministic `Evidence` record pointing to an exact row/locator."""
        if capture_key not in self.manifest.entries:
            raise SnapshotIntegrityError(f"Unknown capture_key: {capture_key!r}")
        entry = self.manifest.entries[capture_key]
        if entry.fetch_status != FetchStatus.SUCCESS or not entry.raw_rel_path or not entry.raw_sha256:
            raise SnapshotIntegrityError(
                f"Cannot create Evidence from failed capture {capture_key!r} ({entry.fetch_status.value})"
            )
        locator_hash = compute_sha256_bytes(
            f"{self.snapshot_id}:{capture_key}:{record_locator}".encode("utf-8")
        )[:12]
        slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", evidence_slug or entry.source_type.value).strip("-").lower()
        ev_id = f"evidence:{self.snapshot_id}:{slug}:{locator_hash}"
        return Evidence(
            evidence_id=ev_id,
            source_url=entry.source_url,
            source_type=entry.source_type,
            snapshot_id=self.snapshot_id,
            raw_path=entry.raw_rel_path,
            raw_sha256=entry.raw_sha256,
            fetched_at=entry.fetched_at,
            record_locator=record_locator,
            observed_at=observed_at,
            method_version=self._method_version,
            dataset_status=entry.dataset_status,
        )


def resolve_record_locator(payload: Any, locator: str) -> Any:
    """Resolve JSONPath-lite (`$[1]`, `$.result.logs[0]`) or CSV row (`csv:row=1`) locators."""
    if locator.startswith("csv:row="):
        row_idx = int(locator.split("=", 1)[1])
        if isinstance(payload, (bytes, bytearray)):
            text = payload.decode("utf-8")
        elif isinstance(payload, str):
            text = payload
        else:
            raise ValueError("csv:row locator requires CSV text or bytes")
        rows = list(csv.DictReader(io.StringIO(text)))
        if row_idx < 0 or row_idx >= len(rows):
            raise IndexError(f"CSV row index {row_idx} out of range (total={len(rows)})")
        return rows[row_idx]

    if not locator.startswith("$"):
        raise ValueError(f"Unsupported record_locator syntax (expected '$...' or 'csv:row=N'): {locator!r}")

    cur = payload
    rest = locator[1:]
    if not rest:
        return cur
    tokens = [tok for tok in rest.split(".") if tok]
    for tok in tokens:
        m = _LOCATOR_STEP_RE.match(tok)
        if not m:
            raise ValueError(f"Malformed locator token {tok!r} in {locator!r}")
        key_name, idx_str = m.group(1), m.group(2)
        if key_name:
            if not isinstance(cur, dict) or key_name not in cur:
                raise KeyError(f"Key {key_name!r} not found while resolving {locator!r}")
            cur = cur[key_name]
        if idx_str is not None:
            idx = int(idx_str)
            if not isinstance(cur, list) or idx < 0 or idx >= len(cur):
                raise IndexError(f"Index {idx} out of bounds while resolving {locator!r}")
            cur = cur[idx]
    return cur


RETRYABLE_STATUS_CODES = {429, 502, 503, 504}


def _parse_retry_after_seconds(header_val: str | None, max_wait: float) -> float | None:
    if not header_val:
        return None
    try:
        secs = float(header_val.strip())
        return max(0.0, min(secs, max_wait))
    except ValueError:
        return None


class SnapshotHttpClient:
    """Bounded-retry HTTP/RPC client integrated with `SnapshotStore` and offline replay."""

    def __init__(
        self,
        store: SnapshotStore,
        *,
        offline: bool = False,
        timeout_seconds: float = 25.0,
        max_attempts: int = 3,
        base_backoff_seconds: float = 0.5,
        max_retry_wait_seconds: float = 10.0,
        transport: httpx.BaseTransport | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.store = store
        self.offline = offline
        self.timeout_seconds = timeout_seconds
        self.max_attempts = max(1, max_attempts)
        self.base_backoff_seconds = base_backoff_seconds
        self.max_retry_wait_seconds = max_retry_wait_seconds
        self._transport = transport
        self._sleep_fn = sleep_fn

    def fetch(
        self,
        url: str,
        *,
        source_type: SourceType,
        method: str = "GET",
        headers: dict[str, str] | None = None,
        json_body: Any | None = None,
        capture_key: str | None = None,
        use_cached_capture: bool = True,
        file_ext: str = ".json",
    ) -> SnapshotEntry:
        """Fetch an endpoint or replay from `SnapshotStore` without leaking credentials."""
        canonical_body: bytes | None = None
        if json_body is not None:
            canonical_body = json.dumps(json_body, sort_keys=True, separators=(",", ":")).encode("utf-8")

        key = capture_key or make_capture_key(method, url, canonical_body)
        if use_cached_capture and key in self.store.manifest.entries:
            existing = self.store.manifest.entries[key]
            if existing.raw_rel_path is not None and existing.raw_sha256 is not None:
                # Verify integrity of stored raw bytes (both SUCCESS and recorded HTTP_ERROR)
                raw_file = self.store.root_dir / existing.raw_rel_path
                if not raw_file.is_file():
                    raise SnapshotIntegrityError(f"Missing raw snapshot file on disk: {raw_file}")
                if compute_sha256_bytes(raw_file.read_bytes()) != existing.raw_sha256:
                    raise SnapshotIntegrityError(f"SHA-256 mismatch on replay for {key!r}")
            return existing

        if self.offline:
            raise OfflineModeError(
                f"Offline replay active: capture {key!r} ({sanitize_url(url)}) is missing from snapshot "
                f"{self.store.snapshot_id!r}; network requests are disabled."
            )

        clean_url = sanitize_url(url)
        clean_hdrs = sanitize_headers(headers)
        req_id = json.dumps(
            {
                "method": method.upper(),
                "url": clean_url,
                "headers": clean_hdrs,
                "body_sha256": compute_sha256_bytes(canonical_body) if canonical_body else None,
            },
            sort_keys=True,
        )

        last_exc: Exception | None = None
        last_response: httpx.Response | None = None

        with httpx.Client(
            follow_redirects=True,
            timeout=self.timeout_seconds,
            transport=self._transport,
        ) as client:
            for attempt in range(1, self.max_attempts + 1):
                try:
                    resp = client.request(
                        method=method.upper(),
                        url=url,
                        headers=headers,
                        content=canonical_body,
                    )
                    last_response = resp
                    if resp.status_code in RETRYABLE_STATUS_CODES and attempt < self.max_attempts:
                        retry_wait = _parse_retry_after_seconds(
                            resp.headers.get("Retry-After"),
                            self.max_retry_wait_seconds,
                        )
                        if retry_wait is None:
                            retry_wait = min(
                                self.base_backoff_seconds * (2 ** (attempt - 1)),
                                self.max_retry_wait_seconds,
                            )
                        self._sleep_fn(retry_wait)
                        continue
                    break
                except httpx.TransportError as exc:
                    last_exc = exc
                    if attempt < self.max_attempts:
                        wait = min(
                            self.base_backoff_seconds * (2 ** (attempt - 1)),
                            self.max_retry_wait_seconds,
                        )
                        self._sleep_fn(wait)
                        continue
                    break

        if last_response is not None:
            is_ok = 200 <= last_response.status_code < 300
            return self.store.record_capture(
                capture_key=key,
                request_identity=req_id,
                source_url=url,
                source_type=source_type,
                http_method=method,
                fetch_status=FetchStatus.SUCCESS if is_ok else FetchStatus.HTTP_ERROR,
                status_code=last_response.status_code,
                raw_bytes=last_response.content,
                content_type=last_response.headers.get("content-type"),
                error_reason=None if is_ok else f"HTTP {last_response.status_code}",
                allow_overwrite=not use_cached_capture,
                file_ext=file_ext,
            )

        return self.store.record_capture(
            capture_key=key,
            request_identity=req_id,
            source_url=url,
            source_type=source_type,
            http_method=method,
            fetch_status=FetchStatus.NETWORK_ERROR,
            status_code=None,
            raw_bytes=None,
            error_reason=f"{type(last_exc).__name__}: {last_exc}",
            allow_overwrite=not use_cached_capture,
            file_ext=file_ext,
        )

    def fetch_paginated(
        self,
        initial_url: str,
        *,
        source_type: SourceType,
        next_url_fn: Callable[[Any, httpx.Headers | dict[str, str]], str | None],
        headers: dict[str, str] | None = None,
        max_pages: int = 5,
    ) -> tuple[list[SnapshotEntry], bool]:
        """Fetch bounded paginated JSON endpoints and mark truncation explicitly."""
        if max_pages < 1:
            raise ValueError("max_pages must be >= 1")
        entries: list[SnapshotEntry] = []
        current_url: str | None = initial_url
        truncated = False

        for page_idx in range(max_pages):
            if current_url is None:
                break
            entry = self.fetch(
                current_url,
                source_type=source_type,
                headers=headers,
                file_ext=".json",
            )
            entries.append(entry)
            if entry.fetch_status != FetchStatus.SUCCESS:
                break
            payload = self.store.read_json(entry.capture_key)
            nxt = next_url_fn(payload, {})
            if nxt and page_idx == max_pages - 1:
                truncated = True
                # Persist truncation flag in manifest if not frozen
                if not self.store.manifest.frozen:
                    entry.truncated_pagination = True
                    self.store.save_manifest()
                break
            current_url = nxt

        return entries, truncated
