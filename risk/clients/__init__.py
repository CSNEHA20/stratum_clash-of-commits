"""Read-only API clients for npm, deps.dev, and GitHub."""

from risk.clients.github import (
    GitHubActivityClient,
    GitHubEventRecord,
    GitHubRepoActivityPayload,
    is_bot_actor,
)
from risk.clients.npm_depsdev import (
    DEFAULT_WEB3_NPM_SEEDS,
    DepsDevClient,
    FetchRecord,
    NpmRegistryClient,
    SnapshotBuilder,
    extract_github_slug,
    load_seed_packages_from_registry,
    snapshot_from_member1_risk_inputs,
)

__all__ = [
    "DEFAULT_WEB3_NPM_SEEDS",
    "DepsDevClient",
    "FetchRecord",
    "GitHubActivityClient",
    "GitHubEventRecord",
    "GitHubRepoActivityPayload",
    "NpmRegistryClient",
    "SnapshotBuilder",
    "extract_github_slug",
    "is_bot_actor",
    "load_seed_packages_from_registry",
    "snapshot_from_member1_risk_inputs",
]
