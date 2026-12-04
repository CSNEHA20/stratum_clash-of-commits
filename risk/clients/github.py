"""Read-only GitHub REST client for public maintenance events (PRs and releases).

Collects bounded, deduplicated events within a trailing 12-month window without
exposing tokens or personal email addresses, and separates observation states
(unavailable repo, rate limit, partial pagination, no activity).
"""

from __future__ import annotations

import hashlib
import os
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import httpx
from pydantic import BaseModel, ConfigDict, Field

from evidence.models import ConfidenceLevel
from risk.schemas import DataStatus, EvidenceRef, SourceType

GITHUB_REST_BASE = "https://api.github.com"

KNOWN_BOT_LOGINS = frozenset(
    {
        "dependabot",
        "dependabot-preview",
        "renovate",
        "github-actions",
        "codecov",
        "allcontributors",
        "semantic-release-bot",
        "mergify",
        "snyk-bot",
        "greenkeeper",
    }
)


def is_bot_actor(actor_obj: Optional[dict[str, Any]]) -> tuple[bool, Optional[str]]:
    """Apply explicit deterministic bot exclusion rules."""
    if not isinstance(actor_obj, dict):
        return False, None
    login = (actor_obj.get("login") or "").strip().lower()
    actor_type = (actor_obj.get("type") or "").strip()
    if actor_type == "Bot":
        return True, "GitHub account type == 'Bot'"
    if login.endswith("[bot]"):
        return True, "Login ends with '[bot]'"
    if login in KNOWN_BOT_LOGINS:
        return True, f"Known automation account '{login}'"
    return False, None


def _parse_iso_utc(raw: Optional[str]) -> Optional[datetime]:
    if not raw or not isinstance(raw, str):
        return None
    text = raw.replace("Z", "+00:00") if raw.endswith("Z") else raw
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class GitHubEventRecord(BaseModel):
    """Normalized deduplicated merged-PR or release event (no emails/secrets)."""

    model_config = ConfigDict(extra="forbid")

    event_uid: str = Field(min_length=1)
    event_type: str = Field(min_length=1)  # "merged_pr" | "release"
    actor_login: Optional[str] = None
    actor_role: str = Field(min_length=1)
    is_bot: bool = False
    bot_reason: Optional[str] = None
    occurred_at: datetime
    source_url: Optional[str] = None


class GitHubRepoActivityPayload(BaseModel):
    """Result of bounded public GitHub activity collection for one repository."""

    model_config = ConfigDict(extra="forbid")

    repo_id: str
    repo_slug: str
    window_start: datetime
    window_end: datetime
    events: list[GitHubEventRecord] = Field(default_factory=list)
    fetch_state: str = "complete"  # complete | partial_pagination | no_activity | rate_limited | unavailable
    pr_actor_is_author_proxy: bool = True
    evidence_refs: list[EvidenceRef] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class GitHubActivityClient:
    """Read-only GitHub REST v3 client with optional `GITHUB_TOKEN` auth."""

    def __init__(
        self,
        *,
        base_url: str = GITHUB_REST_BASE,
        token: Optional[str] = None,
        timeout_seconds: float = 15.0,
        max_pages: int = 3,
        per_page: int = 100,
        client: Optional[httpx.Client] = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._token = token if token is not None else os.environ.get("GITHUB_TOKEN")
        self.max_pages = max_pages
        self.per_page = per_page
        self._owns_client = client is None
        self._client = client or httpx.Client(timeout=timeout_seconds, follow_redirects=True)

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def _headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": "stratum-risk-engine/0.1",
        }
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        return headers

    def _get_page(self, url: str) -> tuple[Optional[Any], Optional[int], Optional[str], Optional[str]]:
        try:
            resp = self._client.get(url, headers=self._headers())
            resp_hash = hashlib.sha256(resp.content).hexdigest()
            if resp.status_code == 200:
                try:
                    return resp.json(), 200, resp_hash, None
                except ValueError as exc:
                    return None, 200, resp_hash, f"Malformed JSON: {exc}"
            if resp.status_code in (403, 429) and (
                "rate limit" in resp.text.lower() or resp.headers.get("X-RateLimit-Remaining") == "0" or resp.status_code == 429
            ):
                return None, resp.status_code, resp_hash, f"Rate limited (HTTP {resp.status_code})"
            return None, resp.status_code, resp_hash, f"HTTP {resp.status_code}"
        except (httpx.TimeoutException, httpx.HTTPError) as exc:
            return None, None, None, f"{type(exc).__name__}: {exc}"

    def fetch_repo_activity(
        self,
        repo_slug: str,
        *,
        as_of: datetime,
        lookback_days: int = 365,
    ) -> GitHubRepoActivityPayload:
        """Fetch bounded merged PR and release events in `[as_of - lookback_days, as_of]`."""
        window_end = as_of.astimezone(timezone.utc)
        window_start = window_end - timedelta(days=lookback_days)
        canonical_slug = repo_slug.strip().lower()
        repo_id = f"repository:github:{canonical_slug}"

        events_by_uid: dict[str, GitHubEventRecord] = {}
        ev_refs: list[EvidenceRef] = []
        limitations: list[str] = []
        partial = False
        rate_limited = False
        unavailable = False
        pr_author_proxy_used = False

        # 1. Verify repository availability & canonical rename
        repo_url = f"{self.base_url}/repos/{canonical_slug}"
        repo_data, repo_status, repo_hash, repo_err = self._get_page(repo_url)
        if repo_err is not None or not isinstance(repo_data, dict):
            if repo_status in (403, 429) and repo_err and "Rate limited" in repo_err:
                rate_limited = True
            else:
                unavailable = True
            limitations.append(f"GitHub repository endpoint failed: {repo_err or 'invalid payload'}")
            return GitHubRepoActivityPayload(
                repo_id=repo_id,
                repo_slug=canonical_slug,
                window_start=window_start,
                window_end=window_end,
                events=[],
                fetch_state="rate_limited" if rate_limited else "unavailable",
                evidence_refs=[],
                limitations=limitations,
            )

        actual_slug = (repo_data.get("full_name") or canonical_slug).lower()
        repo_id = f"repository:github:{actual_slug}"
        ev_refs.append(
            EvidenceRef(
                ref_id=f"gh:repo:{actual_slug}",
                source_type=SourceType.GITHUB,
                source_url=repo_url,
                fetched_at=datetime.now(timezone.utc),
                response_hash=repo_hash,
                evidence_label=ConfidenceLevel.DOCUMENTED,
            )
        )

        # 2. Paginated releases
        for page in range(1, self.max_pages + 1):
            rel_url = f"{self.base_url}/repos/{actual_slug}/releases?per_page={self.per_page}&page={page}"
            rel_data, rel_status, rel_hash, rel_err = self._get_page(rel_url)
            if rel_err is not None or not isinstance(rel_data, list):
                if rel_status in (403, 429) and rel_err and "Rate limited" in rel_err:
                    rate_limited = True
                partial = True
                limitations.append(f"Releases fetch incomplete on page {page}: {rel_err}")
                break

            ev_refs.append(
                EvidenceRef(
                    ref_id=f"gh:releases:{actual_slug}:p{page}",
                    source_type=SourceType.GITHUB,
                    source_url=rel_url,
                    fetched_at=datetime.now(timezone.utc),
                    response_hash=rel_hash,
                    evidence_label=ConfidenceLevel.DOCUMENTED,
                )
            )

            older_than_window = False
            for item in rel_data:
                if not isinstance(item, dict) or item.get("draft"):
                    continue
                pub_dt = _parse_iso_utc(item.get("published_at") or item.get("created_at"))
                if not pub_dt:
                    continue
                if pub_dt > window_end:
                    continue
                if pub_dt < window_start:
                    older_than_window = True
                    continue
                rel_id = item.get("id") or item.get("tag_name") or pub_dt.isoformat()
                uid = f"release:{rel_id}"
                author_obj = item.get("author") if isinstance(item.get("author"), dict) else None
                login = (author_obj.get("login") or "").strip().lower() if author_obj else None
                bot_flag, bot_reason = is_bot_actor(author_obj)
                events_by_uid[uid] = GitHubEventRecord(
                    event_uid=uid,
                    event_type="release",
                    actor_login=login or None,
                    actor_role="release_author",
                    is_bot=bot_flag,
                    bot_reason=bot_reason,
                    occurred_at=pub_dt,
                    source_url=item.get("html_url") or rel_url,
                )

            if older_than_window or len(rel_data) < self.per_page:
                break
            if page == self.max_pages:
                partial = True
                limitations.append(f"Releases pagination reached max_pages={self.max_pages}; window may be truncated.")

        # 3. Paginated closed PRs (filter merged_at within window)
        for page in range(1, self.max_pages + 1):
            pr_url = (
                f"{self.base_url}/repos/{actual_slug}/pulls"
                f"?state=closed&sort=updated&direction=desc&per_page={self.per_page}&page={page}"
            )
            pr_data, pr_status, pr_hash, pr_err = self._get_page(pr_url)
            if pr_err is not None or not isinstance(pr_data, list):
                if pr_status in (403, 429) and pr_err and "Rate limited" in pr_err:
                    rate_limited = True
                partial = True
                limitations.append(f"Pull requests fetch incomplete on page {page}: {pr_err}")
                break

            ev_refs.append(
                EvidenceRef(
                    ref_id=f"gh:pulls:{actual_slug}:p{page}",
                    source_type=SourceType.GITHUB,
                    source_url=pr_url,
                    fetched_at=datetime.now(timezone.utc),
                    response_hash=pr_hash,
                    evidence_label=ConfidenceLevel.DOCUMENTED,
                )
            )

            older_than_window = False
            for item in pr_data:
                if not isinstance(item, dict):
                    continue
                merged_dt = _parse_iso_utc(item.get("merged_at"))
                if merged_dt is None:
                    upd_dt = _parse_iso_utc(item.get("updated_at"))
                    if upd_dt and upd_dt < window_start:
                        older_than_window = True
                    continue
                if merged_dt > window_end:
                    continue
                if merged_dt < window_start:
                    older_than_window = True
                    continue

                pr_num = item.get("number") or item.get("id")
                uid = f"merged_pr:{pr_num}"
                merged_by = item.get("merged_by") if isinstance(item.get("merged_by"), dict) else None
                pr_author = item.get("user") if isinstance(item.get("user"), dict) else None

                if merged_by and merged_by.get("login"):
                    actor_obj = merged_by
                    actor_role = "merge_actor"
                elif pr_author and pr_author.get("login"):
                    actor_obj = pr_author
                    actor_role = "pr_author_proxy"
                    pr_author_proxy_used = True
                else:
                    actor_obj = None
                    actor_role = "unknown_actor"

                login = (actor_obj.get("login") or "").strip().lower() if actor_obj else None
                bot_flag, bot_reason = is_bot_actor(actor_obj)
                events_by_uid[uid] = GitHubEventRecord(
                    event_uid=uid,
                    event_type="merged_pr",
                    actor_login=login or None,
                    actor_role=actor_role,
                    is_bot=bot_flag,
                    bot_reason=bot_reason,
                    occurred_at=merged_dt,
                    source_url=item.get("html_url") or pr_url,
                )

            if older_than_window or len(pr_data) < self.per_page:
                break
            if page == self.max_pages:
                partial = True
                limitations.append(f"Pull requests pagination reached max_pages={self.max_pages}; window may be truncated.")

        if pr_author_proxy_used:
            limitations.append(
                "GitHub pulls list API omits merged_by; PR author login used as labeled activity proxy (not merge-permission proof)."
            )

        events_sorted = sorted(events_by_uid.values(), key=lambda e: (e.occurred_at, e.event_uid))
        if rate_limited:
            state = "rate_limited"
        elif partial:
            state = "partial_pagination"
        elif not events_sorted:
            state = "no_activity"
        else:
            state = "complete"

        return GitHubRepoActivityPayload(
            repo_id=repo_id,
            repo_slug=actual_slug,
            window_start=window_start,
            window_end=window_end,
            events=events_sorted,
            fetch_state=state,
            pr_actor_is_author_proxy=pr_author_proxy_used,
            evidence_refs=ev_refs,
            limitations=list(dict.fromkeys(limitations)),
        )
