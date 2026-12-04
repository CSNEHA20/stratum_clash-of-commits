"""Module 2 tests: immutable raw snapshots, hash tampering, retries, redaction, and offline replay."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from evidence.models import DatasetStatus, SourceType
from evidence.snapshots import (
    FetchStatus,
    OfflineModeError,
    SnapshotFrozenError,
    SnapshotHttpClient,
    SnapshotIntegrityError,
    SnapshotOverwriteError,
    SnapshotStore,
    resolve_record_locator,
)


def test_offline_replay_and_hash_tampering_detection(tmp_path: Path) -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            200,
            json={"items": [{"id": "row-0", "amount": "25000.0"}]},
            headers={"content-type": "application/json"},
        )

    transport = httpx.MockTransport(handler)
    store = SnapshotStore(tmp_path, "syn-snap-m2", dataset_status=DatasetStatus.SYNTHETIC)
    live_client = SnapshotHttpClient(store, offline=False, transport=transport)

    url = "https://synthetic.example/api/grants?round=s8"
    entry = live_client.fetch(url, source_type=SourceType.SYNTHETIC_FIXTURE)
    assert calls == 1
    assert entry.fetch_status == FetchStatus.SUCCESS

    # Freeze snapshot and replay strictly offline (network transport would fail if called)
    store.freeze()

    def forbidden_handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("Network should never be invoked during offline replay")

    reloaded_store = SnapshotStore(tmp_path, "syn-snap-m2", dataset_status=DatasetStatus.SYNTHETIC)
    offline_client = SnapshotHttpClient(
        reloaded_store, offline=True, transport=httpx.MockTransport(forbidden_handler)
    )
    replay_entry = offline_client.fetch(url, source_type=SourceType.SYNTHETIC_FIXTURE)
    assert replay_entry.raw_sha256 == entry.raw_sha256
    payload = reloaded_store.read_json(replay_entry.capture_key)
    row = resolve_record_locator(payload, "$.items[0]")
    assert row == {"id": "row-0", "amount": "25000.0"}

    ev1 = reloaded_store.make_evidence(replay_entry.capture_key, "$.items[0]")
    ev2 = reloaded_store.make_evidence(replay_entry.capture_key, "$.items[0]")
    assert ev1.evidence_id == ev2.evidence_id
    assert ev1.raw_sha256 == entry.raw_sha256

    # Uncaptured URL must fail immediately in offline mode
    with pytest.raises(OfflineModeError, match="Offline replay active"):
        offline_client.fetch(
            "https://synthetic.example/api/uncaptured",
            source_type=SourceType.SYNTHETIC_FIXTURE,
        )

    # Frozen store must reject new writes
    with pytest.raises(SnapshotFrozenError):
        reloaded_store.record_capture(
            capture_key="new_key",
            request_identity="{}",
            source_url="https://synthetic.example/new",
            source_type=SourceType.SYNTHETIC_FIXTURE,
            http_method="GET",
            fetch_status=FetchStatus.SUCCESS,
            status_code=200,
            raw_bytes=b"{}",
        )

    # Tamper with raw bytes on disk -> must fail SHA-256 verification
    assert entry.raw_rel_path is not None
    raw_file = reloaded_store.root_dir / entry.raw_rel_path
    raw_file.write_bytes(b'{"items":[{"id":"TAMPERED"}]}')
    with pytest.raises(SnapshotIntegrityError, match="Tampered raw file"):
        reloaded_store.validate_snapshot()
    with pytest.raises(SnapshotIntegrityError, match="SHA-256 mismatch"):
        reloaded_store.read_bytes(entry.capture_key)

    # Missing raw file on disk -> must fail validation
    raw_file.unlink()
    with pytest.raises(SnapshotIntegrityError, match="Missing raw file"):
        reloaded_store.validate_snapshot()


def test_rate_limit_retry_after_and_permanent_error_non_retry(tmp_path: Path) -> None:
    attempts_429 = 0
    attempts_404 = 0
    slept: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts_429, attempts_404
        if request.url.path == "/ratelimited":
            attempts_429 += 1
            if attempts_429 == 1:
                return httpx.Response(429, headers={"Retry-After": "1.5"}, text="rate limited")
            return httpx.Response(200, json={"ok": True})
        attempts_404 += 1
        return httpx.Response(404, json={"error": "not found"})

    store = SnapshotStore(tmp_path, "syn-retry-m2", dataset_status=DatasetStatus.SYNTHETIC)
    client = SnapshotHttpClient(
        store,
        transport=httpx.MockTransport(handler),
        sleep_fn=lambda s: slept.append(s),
    )

    ok_entry = client.fetch(
        "https://synthetic.example/ratelimited",
        source_type=SourceType.SYNTHETIC_FIXTURE,
    )
    assert attempts_429 == 2
    assert slept == [1.5]
    assert ok_entry.fetch_status == FetchStatus.SUCCESS

    # 404 permanent client error must NOT be retried and must be recorded as HTTP_ERROR
    err_entry = client.fetch(
        "https://synthetic.example/missing",
        source_type=SourceType.SYNTHETIC_FIXTURE,
    )
    assert attempts_404 == 1
    assert err_entry.fetch_status == FetchStatus.HTTP_ERROR
    assert err_entry.status_code == 404
    with pytest.raises(SnapshotIntegrityError):
        store.make_evidence(err_entry.capture_key, "$")

    # Offline replay of recorded HTTP_ERROR entry returns explicit HTTP_ERROR without raising or hitting network
    offline_replay_client = SnapshotHttpClient(store, offline=True)
    replayed_err = offline_replay_client.fetch(
        "https://synthetic.example/missing",
        source_type=SourceType.SYNTHETIC_FIXTURE,
    )
    assert replayed_err.fetch_status == FetchStatus.HTTP_ERROR
    assert replayed_err.status_code == 404


def test_secret_redaction_and_overwrite_guard(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        # Confirm actual wire request received auth header while snapshot strips it
        assert request.headers.get("Authorization") == "Bearer ghp_TOP_SECRET_999"
        return httpx.Response(200, json={"status": "ok"})

    store = SnapshotStore(tmp_path, "syn-redact-m2", dataset_status=DatasetStatus.SYNTHETIC)
    client = SnapshotHttpClient(store, transport=httpx.MockTransport(handler))

    secret_url = "https://synthetic.example/v2/SUPER_SECRET_PROVIDER_KEY_123456?apikey=MY_API_KEY_777&page=1"
    entry = client.fetch(
        secret_url,
        source_type=SourceType.SYNTHETIC_FIXTURE,
        headers={"Authorization": "Bearer ghp_TOP_SECRET_999", "Accept": "application/json"},
    )
    manifest_text = store.manifest_path.read_text(encoding="utf-8")
    assert "ghp_TOP_SECRET_999" not in manifest_text
    assert "MY_API_KEY_777" not in manifest_text
    assert "SUPER_SECRET_PROVIDER_KEY_123456" not in manifest_text
    assert "page=1" in entry.source_url

    # Overwrite without allow_overwrite must raise SnapshotOverwriteError
    with pytest.raises(SnapshotOverwriteError):
        store.record_capture(
            capture_key=entry.capture_key,
            request_identity="{}",
            source_url="https://synthetic.example/v2/REDACTED?page=1",
            source_type=SourceType.SYNTHETIC_FIXTURE,
            http_method="GET",
            fetch_status=FetchStatus.SUCCESS,
            status_code=200,
            raw_bytes=b"{}",
        )


def test_bounded_pagination_marks_truncation(tmp_path: Path) -> None:
    pages = {
        "https://synthetic.example/items?page=1": {
            "items": [1],
            "next": "https://synthetic.example/items?page=2",
        },
        "https://synthetic.example/items?page=2": {
            "items": [2],
            "next": "https://synthetic.example/items?page=3",
        },
        "https://synthetic.example/items?page=3": {"items": [3], "next": None},
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=pages[str(request.url)])

    store = SnapshotStore(tmp_path, "syn-page-m2", dataset_status=DatasetStatus.SYNTHETIC)
    client = SnapshotHttpClient(store, transport=httpx.MockTransport(handler))

    entries, truncated = client.fetch_paginated(
        "https://synthetic.example/items?page=1",
        source_type=SourceType.SYNTHETIC_FIXTURE,
        next_url_fn=lambda body, _hdrs: body.get("next"),
        max_pages=2,
    )
    assert len(entries) == 2
    assert truncated is True
    assert entries[-1].truncated_pagination is True
