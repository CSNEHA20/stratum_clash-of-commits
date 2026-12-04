"""Real GitHub activity adapter bridging Member 1 raw snapshots into Member 2's risk engine.

Reads verified raw GitHub contributor and release captures from `data/snapshots/<id>/`
without making network requests or fabricating activity counts.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from evidence.normalize import parse_optional_utc_datetime, slugify
from evidence.snapshots import FetchStatus, SnapshotStore
from risk.schemas import (
    ActivityObservation,
    ActorObservation,
    DataStatus,
    EvidenceRef,
    SourceType,
    parse_package_identifier,
)

_BOT_SUFFIXES = ("[bot]", "-bot")
_KNOWN_BOTS = {"dependabot", "renovate", "github-actions", "changeset-bot", "codecov"}


def _is_bot_login(login: str, account_type: str | None = None) -> tuple[bool, str | None]:
    low = login.strip().lower()
    if (account_type or "").lower() == "bot":
        return True, "github_account_type_bot"
    if any(low.endswith(suf) for suf in _BOT_SUFFIXES) or low in _KNOWN_BOTS:
        return True, "known_bot_login_pattern"
    return False, None


def extract_activities_from_member1_snapshot(
    *,
    snapshot_dir: Path,
    snapshot_id: str,
    member2_risk_inputs_path: Path,
) -> dict[str, ActivityObservation]:
    """Build `ActivityObservation` map (keyed by canonical family `package:npm:<name>`)
    from verified raw GitHub captures in `data/snapshots/<snapshot_id>/`.
    """
    store = SnapshotStore(snapshot_dir, snapshot_id)
    store.validate_snapshot()
    risk_inputs = json.loads(member2_risk_inputs_path.read_text(encoding="utf-8"))
    pkg_obs_list: list[dict[str, Any]] = risk_inputs.get("package_observations", [])

    # Build lookup of manifest entries by source_url suffix for O(1) resolution
    entries_by_url: dict[str, str] = {}
    for key, entry in store.manifest.entries.items():
        if entry.fetch_status == FetchStatus.SUCCESS:
            entries_by_url[entry.source_url.lower()] = key

    repo_cache: dict[str, dict[str, Any]] = {}
    activities: dict[str, ActivityObservation] = {}

    for obs in pkg_obs_list:
        repo_id = obs.get("repository_id")
        if not repo_id or not str(repo_id).startswith("repository:github:"):
            continue
        owner_repo = str(repo_id).split("repository:github:", 1)[1].lower()
        eco, name, _ = parse_package_identifier(obs["package_id"])
        family_pkg_id = f"package:{eco}:{name}"

        p_start_raw = obs.get("observed_period_start") or "2025-12-01"
        p_end_raw = obs.get("observed_period_end") or "2026-12-01"
        win_start = datetime.fromisoformat(f"{p_start_raw}T00:00:00+00:00")
        win_end = datetime.fromisoformat(f"{p_end_raw}T23:59:59+00:00")

        if owner_repo not in repo_cache:
            slug = slugify(owner_repo)
            rel_key = f"github_releases_{slug}"
            contrib_url = f"https://api.github.com/repos/{owner_repo}/contributors?per_page=100&page=1"
            contrib_key = entries_by_url.get(contrib_url)

            actor_map: dict[str, dict[str, Any]] = {}
            ev_refs: list[EvidenceRef] = []
            limitations: list[str] = [
                "GitHub /contributors returns cumulative public commit counts rather than trailing-12m merged PR counts.",
                "Public GitHub API does not expose npm publish or branch merge permissions; release_capable_maintainers and merge_capable_maintainers remain null.",
            ]

            if contrib_key and contrib_key in store.manifest.entries:
                c_entry = store.manifest.entries[contrib_key]
                c_list = store.read_json(contrib_key)
                if isinstance(c_list, list):
                    ev_refs.append(
                        EvidenceRef(
                            ref_id=f"snapshot:{snapshot_id}:{contrib_key}",
                            source_type=SourceType.GITHUB,
                            source_url=c_entry.source_url,
                            fetched_at=c_entry.fetched_at,
                            response_hash=c_entry.raw_sha256,
                        )
                    )
                    for row in c_list:
                        login = (row.get("login") or "").strip()
                        if not login:
                            continue
                        is_bot, bot_reason = _is_bot_login(login, row.get("type"))
                        rec = actor_map.setdefault(
                            login.lower(),
                            {
                                "actor_id": login,
                                "is_bot": is_bot,
                                "bot_reason": bot_reason,
                                "merged_pr_count": 0,
                                "release_count": 0,
                            },
                        )
                        rec["merged_pr_count"] += int(row.get("contributions") or 0)

            if rel_key in store.manifest.entries and store.manifest.entries[rel_key].fetch_status == FetchStatus.SUCCESS:
                r_entry = store.manifest.entries[rel_key]
                r_list = store.read_json(rel_key)
                if isinstance(r_list, list):
                    ev_refs.append(
                        EvidenceRef(
                            ref_id=f"snapshot:{snapshot_id}:{rel_key}",
                            source_type=SourceType.GITHUB,
                            source_url=r_entry.source_url,
                            fetched_at=r_entry.fetched_at,
                            response_hash=r_entry.raw_sha256,
                        )
                    )
                    for rel in r_list:
                        pub_dt = parse_optional_utc_datetime(
                            rel.get("published_at") or rel.get("created_at")
                        )
                        if not pub_dt or not (win_start <= pub_dt <= win_end):
                            continue
                        author = (rel.get("author") or {}).get("login") or ""
                        if not author:
                            continue
                        is_bot, bot_reason = _is_bot_login(author, (rel.get("author") or {}).get("type"))
                        rec = actor_map.setdefault(
                            author.lower(),
                            {
                                "actor_id": author,
                                "is_bot": is_bot,
                                "bot_reason": bot_reason,
                                "merged_pr_count": 0,
                                "release_count": 0,
                            },
                        )
                        rec["release_count"] += 1

            repo_cache[owner_repo] = {
                "actors": [ActorObservation(**v) for v in actor_map.values()],
                "ev_refs": ev_refs,
                "limitations": limitations,
            }

        cached = repo_cache[owner_repo]
        if not cached["actors"]:
            continue

        human_actors = sorted(
            [a for a in cached["actors"] if not a.is_bot and a.total_events > 0],
            key=lambda a: (-a.total_events, a.actor_id.lower()),
        )
        excluded_bots = sorted({a.actor_id for a in cached["actors"] if a.is_bot})
        total_human = sum(a.total_events for a in human_actors)
        bus_factor: int | None = None
        conc_r: float | None = None
        if total_human > 0:
            threshold = 0.5 * total_human
            running = 0
            count = 0
            for actor in human_actors:
                running += actor.total_events
                count += 1
                if running >= threshold:
                    break
            bus_factor = max(1, count)
            conc_r = round(1.0 / bus_factor, 12)

        analyzed = ActivityObservation(
            package_id=family_pkg_id,
            repo_id=repo_id,
            window_start=win_start,
            window_end=win_end,
            actors=human_actors,
            excluded_bots=excluded_bots,
            merged_pr_events=sum(a.merged_pr_count for a in human_actors),
            release_events=sum(a.release_count for a in human_actors),
            bus_factor_proxy=bus_factor,
            concentration_r=conc_r,
            release_capable_maintainers=None,
            merge_capable_maintainers=None,
            completeness=DataStatus.PARTIAL if human_actors else DataStatus.UNKNOWN,
            evidence_refs=cached["ev_refs"],
            limitations=cached["limitations"],
        )
        activities[family_pkg_id] = analyzed

    return activities
