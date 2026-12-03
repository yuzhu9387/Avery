"""The `repeat` and `scope` parameters avery_events and avery_tasks share.

Checked here, before any HTTP call, so a model that guesses a value gets the
accepted ones back and can retry in the same turn.
"""

from __future__ import annotations

from typing import Any

from mcp_server.shared import _require_bare_day

SCOPES = ("this", "following", "all")
FREQS = ("daily", "weekly", "monthly")
_KEYS = {"freq", "interval", "weekdays", "month_day", "until"}

REPEAT_DESCRIPTION = (
    'How it repeats: {"freq": "daily"|"weekly"|"monthly", "interval": N (every N '
    'days/weeks/months, default 1), "weekdays": [1..7] (weekly only; 1=Mon, 7=Sun; '
    'default the item\'s own weekday), "month_day": 1..31 (monthly only; default the '
    'item\'s own day; months without that day are skipped), "until": "YYYY-MM-DD" '
    '(last day, optional)}. On create: makes a series starting on the item\'s own day. '
    'On update: changes the series\' rule from today on (occurrences before today stay '
    'exactly as they were), '
    'or starts one from this item. {"freq": "none"} stops repeating from this '
    "occurrence on."
)
SCOPE_DESCRIPTION = (
    'For an occurrence of a repeating series: how far update/delete/archive reaches. '
    '"this" (default) = only this occurrence; "following" = this and every later one '
    '(splits the series); "all" = every occurrence, past ones included. Done state is '
    "never copied. Moving to another day is only allowed with \"this\"."
)


def check_scope(scope: str | None) -> str | None:
    if scope is not None and scope not in SCOPES:
        raise ValueError(f"scope must be one of {', '.join(SCOPES)} (got {scope!r}).")
    return scope


def repeat_body(repeat: dict[str, Any] | None) -> tuple[bool, dict[str, Any] | None]:
    """(given, body). `{"freq": "none"}` means stop: given, with a null body."""
    if repeat is None:
        return False, None
    freq = repeat.get("freq")
    if freq == "none":
        return True, None
    if freq not in FREQS:
        raise ValueError(
            f'repeat.freq must be one of {", ".join(FREQS)}, or "none" to stop (got {freq!r}).'
        )
    unknown = set(repeat) - _KEYS
    if unknown:
        raise ValueError(f"unknown repeat keys: {sorted(unknown)}; allowed: {sorted(_KEYS)}.")
    if repeat.get("until") is not None:
        _require_bare_day(repeat["until"], "repeat.until")
    return True, dict(repeat)


def scope_params(scope: str | None) -> dict | None:
    return {"scope": scope} if scope is not None else None
