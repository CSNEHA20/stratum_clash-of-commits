"""50% concentration-based bus-factor proxy (§6B) without inflating permissions."""

from __future__ import annotations

import math
from typing import Optional

from risk.clients.github import GitHubRepoActivityPayload
from risk.schemas import ActivityObservation, ActorObservation, DataStatus


def analyze_maintainer_concentration(
    package_id: str,
    payload: GitHubRepoActivityPayload,
    *,
    verified_release_capable_maintainers: Optional[int] = None,
    verified_merge_capable_maintainers: Optional[int] = None,
    issue_events_context: Optional[int] = None,
    advisory_events_context: Optional[int] = None,
) -> ActivityObservation:
    """Compute B (50% concentration proxy) and R = 1 / B from deduplicated events.

    - Excludes confirmed bot accounts from concentration counts.
    - Returns `bus_factor_proxy=None` and `concentration_r=None` when no identifiable
      human events exist (never defaults to B=1).
    - Keeps `release_capable_maintainers` / `merge_capable_maintainers` as None
      unless independently verified counts are explicitly supplied.
    """
    seen_uids: set[str] = set()
    actor_counts: dict[str, dict[str, int | str]] = {}
    excluded_bots: set[str] = set()
    merged_pr_events = 0
    release_events = 0
    unattributed_events = 0

    for ev in payload.events:
        if ev.event_uid in seen_uids:
            continue
        seen_uids.add(ev.event_uid)

        if ev.is_bot:
            if ev.actor_login:
                excluded_bots.add(ev.actor_login)
            continue

        if not ev.actor_login:
            unattributed_events += 1
            continue

        bucket = actor_counts.setdefault(
            ev.actor_login,
            {"merged_pr": 0, "release": 0, "role": ev.actor_role},
        )
        if ev.event_type == "merged_pr":
            bucket["merged_pr"] = int(bucket["merged_pr"]) + 1
            merged_pr_events += 1
        elif ev.event_type == "release":
            bucket["release"] = int(bucket["release"]) + 1
            release_events += 1

    actors = [
        ActorObservation(
            actor_id=login,
            is_bot=False,
            merged_pr_count=int(info["merged_pr"]),
            release_count=int(info["release"]),
            actor_role=str(info["role"]),
        )
        for login, info in actor_counts.items()
    ]
    actors.sort(key=lambda a: (-a.total_events, a.actor_id))

    total_counted = sum(a.total_events for a in actors)
    limitations = list(payload.limitations)
    if unattributed_events:
        limitations.append(
            f"{unattributed_events} event(s) had missing actor identity and were excluded from concentration."
        )
    if verified_release_capable_maintainers is None:
        limitations.append(
            "release_capable_maintainers is null because public GitHub endpoints do not verify release permissions."
        )

    if total_counted == 0:
        if payload.fetch_state in ("unavailable", "rate_limited"):
            completeness = DataStatus.INSUFFICIENT_DATA
        else:
            completeness = DataStatus.UNKNOWN
        limitations.append("No identifiable human maintenance events observed; bus factor proxy is unknown.")
        return ActivityObservation(
            package_id=package_id,
            repo_id=payload.repo_id,
            window_start=payload.window_start,
            window_end=payload.window_end,
            actors=[],
            excluded_bots=sorted(excluded_bots),
            merged_pr_events=0,
            release_events=0,
            issue_events_context=issue_events_context,
            advisory_events_context=advisory_events_context,
            bus_factor_proxy=None,
            concentration_r=None,
            release_capable_maintainers=verified_release_capable_maintainers,
            merge_capable_maintainers=verified_merge_capable_maintainers,
            completeness=completeness,
            evidence_refs=list(payload.evidence_refs),
            limitations=list(dict.fromkeys(limitations)),
        )

    threshold = 0.5 * total_counted
    running = 0
    bus_factor = 0
    for actor in actors:
        running += actor.total_events
        bus_factor += 1
        if running >= threshold - 1e-12:
            break

    concentration_r = round(1.0 / bus_factor, 12)
    if payload.fetch_state in ("partial_pagination", "rate_limited"):
        completeness = DataStatus.PARTIAL
    elif unattributed_events > 0 or payload.pr_actor_is_author_proxy:
        completeness = DataStatus.PARTIAL
    else:
        completeness = DataStatus.OBSERVED

    return ActivityObservation(
        package_id=package_id,
        repo_id=payload.repo_id,
        window_start=payload.window_start,
        window_end=payload.window_end,
        actors=actors,
        excluded_bots=sorted(excluded_bots),
        merged_pr_events=merged_pr_events,
        release_events=release_events,
        issue_events_context=issue_events_context,
        advisory_events_context=advisory_events_context,
        bus_factor_proxy=bus_factor,
        concentration_r=concentration_r,
        release_capable_maintainers=verified_release_capable_maintainers,
        merge_capable_maintainers=verified_merge_capable_maintainers,
        completeness=completeness,
        evidence_refs=list(payload.evidence_refs),
        limitations=list(dict.fromkeys(limitations)),
    )
