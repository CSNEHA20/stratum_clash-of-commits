"""Shared deterministic normalization helpers for money, slugs, URLs, and dates."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any

_SLUG_CLEAN_RE = re.compile(r"[^a-z0-9]+")
_GITHUB_URL_RE = re.compile(
    r"^(?:git\+)?(?:https?|git|ssh)://(?:git@)?github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$"
)
_SHORTHAND_GH_RE = re.compile(r"^([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)$")


def slugify(text: str) -> str:
    """Convert arbitrary display text to a deterministic lowercase hyphenated slug."""
    cleaned = _SLUG_CLEAN_RE.sub("-", text.strip().lower()).strip("-")
    return cleaned or "unknown"


def parse_exact_decimal(raw_value: Any) -> str | None:
    """Convert JSON numeric or decimal string from raw source into exact decimal string.

    Returns `None` if `raw_value` is `None` or blank (unknown is null, never zero).
    Raises `ValueError` on negative, non-finite, or malformed values.
    """
    if raw_value is None:
        return None
    if isinstance(raw_value, bool):
        raise ValueError(f"Boolean is not a valid monetary amount: {raw_value!r}")
    if isinstance(raw_value, str):
        stripped = raw_value.strip()
        if stripped == "":
            return None
        text = stripped
    elif isinstance(raw_value, (int, float)):
        # Convert JSON number via str() (avoids float binary tail representation)
        text = str(raw_value)
    elif isinstance(raw_value, Decimal):
        text = format(raw_value, "f")
    else:
        raise ValueError(f"Unsupported monetary value type {type(raw_value).__name__}: {raw_value!r}")

    if any(ch in text for ch in ("$", ",")) or " " in text:
        raise ValueError(f"Malformed monetary string {raw_value!r}")

    try:
        dec = Decimal(text)
    except InvalidOperation as exc:
        raise ValueError(f"Unparseable monetary value {raw_value!r}") from exc

    if dec.is_nan() or dec.is_infinite() or dec < Decimal(0):
        raise ValueError(f"Monetary amount must be finite and non-negative: {raw_value!r}")

    # Format without scientific notation
    formatted = format(dec, "f")
    if "." in formatted:
        formatted = formatted.rstrip("0").rstrip(".")
        if formatted == "":
            formatted = "0"
    return formatted


def extract_github_owner_repo(raw_url: str | None) -> str | None:
    """Extract canonical `owner/repo` lowercase slug from GitHub URL or shorthand."""
    if not raw_url or not isinstance(raw_url, str):
        return None
    cleaned = raw_url.strip()
    m = _GITHUB_URL_RE.match(cleaned)
    if m:
        return f"{m.group(1).lower()}/{m.group(2).lower()}"
    m_short = _SHORTHAND_GH_RE.match(cleaned)
    if m_short and "://" not in cleaned and not cleaned.startswith("@"):
        return f"{m_short.group(1).lower()}/{m_short.group(2).lower()}"
    return None


def parse_optional_utc_datetime(raw_value: str | None) -> datetime | None:
    """Parse optional ISO-8601 timestamp into UTC-aware `datetime`."""
    if not raw_value or not isinstance(raw_value, str):
        return None
    txt = raw_value.strip()
    if not txt:
        return None
    if txt.endswith("Z"):
        txt = txt[:-1] + "+00:00"
    dt = datetime.fromisoformat(txt)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)
