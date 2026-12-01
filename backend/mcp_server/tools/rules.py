"""avery_rules: the versioned ratio targets Avery evaluates logged time against."""

from __future__ import annotations

from typing import Annotated, Any

from pydantic import Field

from mcp_server.shared import _check_action, _get_client, _omit_none, mcp

_ACTIONS = ("list", "active", "get", "create", "update", "delete")

_GROUP_SHAPE = (
    'Each group is {"key": str (<=16 chars), "label": str, "ratio": float (> 0), '
    '"tag_ids": list[int]}.'
)


def _require(value: Any, name: str, action: str) -> Any:
    if value is None:
        raise ValueError(f"action {action!r} requires {name}.")
    return value


@mcp.tool()
async def avery_rules(
    action: Annotated[str, Field(description=f"One of: {', '.join(_ACTIONS)}.")],
    rule_id: Annotated[int | None, Field(description="Which rule version. Required for get, update, delete.")] = None,
    name: Annotated[str | None, Field(description='What this ratio target is called, e.g. "6:3:1". Required on create.')] = None,
    groups: Annotated[list[dict[str, Any]] | None, Field(description=f"The ratio's groups, at least one. {_GROUP_SHAPE} Required on create.")] = None,
    tolerance: Annotated[float | None, Field(description="How far off the ratio a day/week can drift before it's flagged, 0..1. Defaults to 0.2 on create.")] = None,
    exclude_tag_ids: Annotated[list[int] | None, Field(description="Tag ids whose time is dropped from the maths entirely -- typically sleep or commuting.")] = None,
    note: Annotated[str | None, Field(description="Free-text note about this version.")] = None,
) -> object:
    """Create, read, edit and delete versioned ratio targets.

    A rule is a versioned ratio target -- e.g. 6 : 3 : 1 across Work & Study /
    Family care / Fitness, with a tolerance band. Ratios are RELATIVE WEIGHTS,
    not percentages: 6:3:1 means six parts to three to one, not 6%/3%/1%.

    action="create" opens a new version: it closes whatever version is
    currently active (sets its effective_to to today) and inserts a fresh one
    starting today. Use this when the user wants to start a new dated ratio
    target -- reports already run keep pointing at the version that was
    active when they ran, so their numbers never change retroactively.

    action="update" edits the named version's fields IN PLACE -- name, note,
    groups, tolerance and exclude_tag_ids can all be patched without opening
    a new version and without changing effective_from/effective_to. A report
    already generated is still unaffected (it snapshots its own metrics at
    generation time and never reads the rule back), but report.rule_id then
    points at a definition that has since moved, so "which rule produced
    this report" gets fuzzier. Tell the user this distinction when they ask
    to "change" a rule: action="update" tunes the current version in place;
    action="create" starts a fresh version instead.

    Each group is {"key", "label", "ratio", "tag_ids"}. exclude_tag_ids drops
    that time from the maths entirely -- typically sleep or commuting; a tag
    id cannot be both excluded and assigned to a group.

    action="active" returns the single rule with no effective_to set yet --
    the one Avery is currently evaluating time against. There is exactly one
    active rule at a time (or none).

    action="delete" refuses with a 409 when a report still references the
    rule (snapshots it), because deleting it would break that report's
    provenance link. There is no archive alternative for rules -- if delete
    is refused, that rule version has to stay.

    Args:
        action: One of list, active, get, create, update, delete.
        rule_id: Which rule version, for the single-rule actions.
        name: The rule's name.
        groups: The ratio's groups; see shape above.
        tolerance: Drift tolerance, 0..1.
        exclude_tag_ids: Tag ids left out of the ratio entirely.
        note: Free-text note about this version.
    """
    _check_action(action, _ACTIONS, "avery_rules")
    client = _get_client()

    if action == "list":
        return await client.get("/api/rules")

    if action == "active":
        return await client.get("/api/rules/active")

    if action == "get":
        _require(rule_id, "rule_id", action)
        return await client.get(f"/api/rules/{rule_id}")

    if action == "create":
        _require(name, "name", action)
        _require(groups, "groups", action)
        body = _omit_none({
            "name": name, "groups": groups, "tolerance": tolerance,
            "exclude_tag_ids": exclude_tag_ids, "note": note,
        })
        return await client.post("/api/rules", json=body)

    if action == "update":
        _require(rule_id, "rule_id", action)
        body = _omit_none({
            "name": name, "groups": groups, "tolerance": tolerance,
            "exclude_tag_ids": exclude_tag_ids, "note": note,
        })
        return await client.patch(f"/api/rules/{rule_id}", json=body)

    _require(rule_id, "rule_id", action)
    await client.delete(f"/api/rules/{rule_id}")
    return {"deleted": rule_id}
