"""Resolve an engine pack's upstream pin from config/upstream-lock.json.

The lock is the single source of truth for tier-1 engines, so a manifest must not
hard-code a second copy of the SHA: when the two disagree the audit compares the
installed checkout against the stale manifest value and reports the environment
as broken even though the install was correct.

Falls back to the manifest's built-in value when the lock is absent, unreadable,
or does not cover the engine (tier-2 packs and fresh forks without a lock).
"""
from __future__ import annotations

import json
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
LOCK_PATH = _PROJECT_ROOT / "config" / "upstream-lock.json"


def locked_commit(engine_id: str) -> str:
    """Return the pinned commit for ``engine_id``, or ``""`` when not locked."""
    try:
        data = json.loads(LOCK_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    engines = data.get("engines")
    if not isinstance(engines, dict):
        return ""
    entry = engines.get(engine_id)
    if not isinstance(entry, dict):
        return ""
    return str(entry.get("pin") or "")


def pinned(engine_id: str, fallback: str = "") -> str:
    """Lock value when present, else ``fallback``."""
    return locked_commit(engine_id) or fallback
