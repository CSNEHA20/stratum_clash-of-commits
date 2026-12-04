"""Offline tests for Module 05 GitHub activity client and concentration proxy."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
import pytest

from risk.clients.github import (
    GitHubActivityClient,
    GitHubEventRecord,
    GitHubRepoActivityPayload,
)
from risk.maintenance.concentration import analyze_maintainer_concentration
from risk.schemas import DataStatus

AS_OF = datetime(2026, 12, 1, tzinfo=timezone.utc)
WIN_START = AS_OF - timedelta(days=365)


def _ev(uid: str, actor: str | None, *, event_type: str = "merged_pr", is_bot: bool = False) -> GitHubEventRecord:
    return GitHubEventRecord(
        event_uid=uid,
        event_type=event_type,
        actor_login=actor,
        actor_role="merge_actor" if event_type == "merged_pr" else "release_author",
        is_bot=is_bot,
        bot_reason="Bot" if is_bot else None,
        occurred_at=AS_OF - timedelta(days=10),
        source_url="https://github.com/org/repo",
    )


def test_concentration_6_3_1_gives_b1_and_3_3_2_2_gives_b2() -> None:
    events_631 = (
        [_ev(f"pr:{i}", "alice") for i in range(6)]
        + [_ev(f"pr:{6+i}", "bob") for i in range(3)]
        + [_ev("rel:1", "carol", event_type="release")]
    )
    payload_1 = GitHubRepoActivityPayload(
        repo_id="repository:github:org/repo1",
        repo_slug="org/repo1",
        window_start=WIN_START,
        window_end=AS_OF,
        events=events_631,
        pr_actor_is_author_proxy=False,
    )
    obs1 = analyze_maintainer_concentration("package:npm:lib1", payload_1)
    assert obs1.bus_factor_proxy == 1
    assert obs1.concentration_r == pytest.approx(1.0)
    assert obs1.release_capable_maintainers is None

    events_3322 = (
        [_ev(f"pr:a{i}", "alice") for i in range(3)]
        + [_ev(f"pr:b{i}", "bob") for i in range(3)]
        + [_ev(f"pr:c{i}", "carol") for i in range(2)]
        + [_ev(f"rel:d{i}", "dave", event_type="release") for i in range(2)]
    )
    payload_2 = GitHubRepoActivityPayload(
        repo_id="repository:github:org/repo2",
        repo_slug="org/repo2",
        window_start=WIN_START,
        window_end=AS_OF,
        events=events_3322,
        pr_actor_is_author_proxy=False,
    )
    obs2 = analyze_maintainer_concentration("package:npm:lib2", payload_2)
    assert obs2.bus_factor_proxy == 2
    assert obs2.concentration_r == pytest.approx(0.5)


def test_empty_activity_returns_unknown_not_b1() -> None:
    payload = GitHubRepoActivityPayload(
        repo_id="repository:github:org/quiet",
        repo_slug="org/quiet",
        window_start=WIN_START,
        window_end=AS_OF,
        events=[],
        fetch_state="no_activity",
    )
    obs = analyze_maintainer_concentration("package:npm:quiet", payload)
    assert obs.bus_factor_proxy is None
    assert obs.concentration_r is None
    assert obs.completeness == DataStatus.UNKNOWN


def test_bot_exclusion_and_event_deduplication() -> None:
    events = [
        _ev("pr:1", "alice"),
        _ev("pr:1", "alice"),  # duplicate event_uid
        _ev("pr:2", "dependabot[bot]", is_bot=True),
        _ev("pr:3", "renovate[bot]", is_bot=True),
        _ev("pr:4", "bob"),
    ]
    payload = GitHubRepoActivityPayload(
        repo_id="repository:github:org/repo",
        repo_slug="org/repo",
        window_start=WIN_START,
        window_end=AS_OF,
        events=events,
        pr_actor_is_author_proxy=False,
    )
    obs = analyze_maintainer_concentration("package:npm:lib", payload)
    assert obs.merged_pr_events == 2
    assert obs.excluded_bots == ["dependabot[bot]", "renovate[bot]"]
    assert obs.bus_factor_proxy == 1


def test_github_client_handles_pagination_bots_rate_limit_and_404() -> None:
    recent = (AS_OF - timedelta(days=5)).strftime("%Y-%m-%dT%H:%M:%SZ")
    old = (AS_OF - timedelta(days=500)).strftime("%Y-%m-%dT%H:%M:%SZ")

    def handler(request: httpx.Request) -> httpx.Response:
        # Ensure token never leaks into URL
        assert "secret-token" not in str(request.url)
        url = str(request.url)
        if url.endswith("/repos/org/missing"):
            return httpx.Response(404, json={"message": "Not Found"})
        if url.endswith("/repos/org/ratelimited"):
            return httpx.Response(403, json={"message": "API rate limit exceeded"}, headers={"X-RateLimit-Remaining": "0"})
        if url.endswith("/repos/org/sample"):
            return httpx.Response(200, json={"full_name": "org/sample"})
        if "/repos/org/sample/releases" in url:
            return httpx.Response(
                200,
                json=[
                    {"id": 10, "published_at": recent, "author": {"login": "alice", "type": "User"}, "html_url": "https://github.com/org/sample/releases/1"},
                    {"id": 11, "published_at": old, "author": {"login": "olddev", "type": "User"}},
                ],
            )
        if "/repos/org/sample/pulls" in url and "page=1" in url:
            return httpx.Response(
                200,
                json=[
                    {"number": 1, "merged_at": recent, "user": {"login": "dependabot[bot]", "type": "Bot"}, "html_url": "https://github.com/org/sample/pull/1"},
                    {"number": 2, "merged_at": recent, "user": {"login": "bob", "type": "User"}, "html_url": "https://github.com/org/sample/pull/2"},
                ],
            )
        return httpx.Response(200, json=[])

    client = GitHubActivityClient(
        token="secret-token",
        max_pages=1,
        per_page=2,
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    missing = client.fetch_repo_activity("org/missing", as_of=AS_OF)
    assert missing.fetch_state == "unavailable"

    rl = client.fetch_repo_activity("org/ratelimited", as_of=AS_OF)
    assert rl.fetch_state == "rate_limited"

    ok = client.fetch_repo_activity("org/sample", as_of=AS_OF)
    assert ok.fetch_state == "partial_pagination"  # page=1 hit per_page=2 and max_pages=1
    obs = analyze_maintainer_concentration("package:npm:sample", ok)
    assert obs.excluded_bots == ["dependabot[bot]"]
    assert obs.completeness == DataStatus.PARTIAL
    assert obs.bus_factor_proxy == 1
    assert obs.release_capable_maintainers is None
