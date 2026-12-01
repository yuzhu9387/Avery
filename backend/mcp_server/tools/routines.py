"""avery_routines and avery_routine_blocks: the weekly template and its slots.

Three separate routers back these two tools (see app/routers/routines.py):
`/api/routines` for the routine itself, `/api/routine-blocks` (hyphenated,
its own prefix) for updating and deleting a block, and `/api/weeks` for
materializing a week. Creating a block is scoped under its owning routine
(`/api/routines/{routine_id}/blocks`) because a new block needs to know
which routine it belongs to; updating and deleting address the block by its
own id on the separate `/api/routine-blocks` router.
"""

from __future__ import annotations

from typing import Annotated, Any

from pydantic import Field

from mcp_server.shared import (
    _check_action,
    _get_client,
    _omit_none,
    _require_bare_day,
    _require_routine_ref,
    mcp,
)

_ROUTINE_ACTIONS = ("list", "get", "active", "create", "update", "delete", "preview", "materialize")
_BLOCK_ACTIONS = ("create", "update", "delete")


def _require(value: Any, name: str, action: str) -> Any:
    if value is None:
        raise ValueError(f"action {action!r} requires {name}.")
    return value


@mcp.tool()
async def avery_routines(
    action: Annotated[str, Field(description=f"One of: {', '.join(_ROUTINE_ACTIONS)}.")],
    routine_id: Annotated[int | None, Field(description="Which routine. Required for get, update, delete.")] = None,
    routine_ref: Annotated[str | None, Field(description='action="preview" only: a routine id as a string, or the literal "active".')] = None,
    any_day: Annotated[str | None, Field(description='A bare day "YYYY-MM-DD" (no time). Required for preview and materialize -- any day in the target week, not necessarily the Monday.')] = None,
    name: Annotated[str | None, Field(description='What the routine is called, e.g. "Default week". Required on create.')] = None,
    note: Annotated[str | None, Field(description="Free text about this version.")] = None,
    is_active: Annotated[bool | None, Field(description="Whether this is the one routine currently in force. There is no separate activate action -- set this via update.")] = None,
    copy_blocks_from_active: Annotated[bool | None, Field(description='action="create" only: copy the currently active routine\'s blocks into the new one instead of starting empty. There is no separate fork action -- this is how you make "a new version".')] = None,
) -> object:
    """Create, read, change, delete, preview and materialize weekly routines.

    A routine is a named, versioned weekly template. One routine is active;
    materialising a week stamps its blocks out as real events.

    There is no separate activate action: set is_active=true via update.
    There is no separate fork action: create with copy_blocks_from_active=true,
    which is almost always what "a new version" means -- starting empty is how
    an active routine ends up generating blank weeks.

    materialize skips any day that already has events, so it never overwrites
    work already recorded. A "partial" result is correct, not a failure to
    retry.

    preview writes nothing: it shows what a week WOULD materialise.

    Args:
        action: One of list, get, active, create, update, delete, preview, materialize.
        routine_id: Which routine, for get, update, delete.
        routine_ref: preview only -- a routine id as a string, or "active".
        any_day: A bare "YYYY-MM-DD" day. Required for preview and materialize.
        name: The routine's name.
        note: Free text about this version.
        is_active: Whether this routine is the one currently in force.
        copy_blocks_from_active: create only -- copy the active routine's blocks.
    """
    _check_action(action, _ROUTINE_ACTIONS, "avery_routines")
    client = _get_client()

    if action == "list":
        return await client.get("/api/routines")

    if action == "active":
        return await client.get("/api/routines/active")

    if action == "get":
        _require(routine_id, "routine_id", action)
        return await client.get(f"/api/routines/{routine_id}")

    if action == "create":
        _require(name, "name", action)
        body = _omit_none({
            "name": name, "note": note, "is_active": is_active,
            "copy_blocks_from_active": copy_blocks_from_active,
        })
        return await client.post("/api/routines", json=body)

    if action == "update":
        _require(routine_id, "routine_id", action)
        body = _omit_none({
            "name": name, "note": note, "is_active": is_active,
        })
        return await client.patch(f"/api/routines/{routine_id}", json=body)

    if action == "preview":
        _require(routine_ref, "routine_ref", action)
        _require(any_day, "any_day", action)
        _require_routine_ref(routine_ref, "routine_ref")
        _require_bare_day(any_day, "any_day")
        return await client.get(f"/api/routines/{routine_ref}/preview/{any_day}")

    if action == "materialize":
        _require(any_day, "any_day", action)
        _require_bare_day(any_day, "any_day")
        return await client.post(f"/api/weeks/{any_day}/materialize")

    _require(routine_id, "routine_id", action)
    await client.delete(f"/api/routines/{routine_id}")
    return {"deleted": routine_id}


@mcp.tool()
async def avery_routine_blocks(
    action: Annotated[str, Field(description=f"One of: {', '.join(_BLOCK_ACTIONS)}.")],
    routine_id: Annotated[int | None, Field(description="Which routine this block belongs to. Required for create.")] = None,
    block_id: Annotated[int | None, Field(description="Which block. Required for update, delete.")] = None,
    days: Annotated[list[int] | None, Field(description="Which weekdays this block occupies, 1=Monday through 7=Sunday. Required on create.")] = None,
    start_time: Annotated[str | None, Field(description='Wall-clock start, "HH:MM". No date and no timezone. Required on create.')] = None,
    end_time: Annotated[str | None, Field(description='Wall-clock end, "HH:MM". No date and no timezone. Required on create.')] = None,
    task_name: Annotated[str | None, Field(description='What the slot is for, e.g. "Work". Required on create.')] = None,
    tag_ids: Annotated[list[int] | None, Field(description="Category ids from avery_tags.")] = None,
    sort_order: Annotated[int | None, Field(description="Where it sits among other blocks; lower sorts first.")] = None,
) -> object:
    """Create, change and delete the recurring slots inside a routine.

    Blocks are the recurring slots inside a routine ("Work, Mon-Fri
    09:30-16:30"). days uses 1=Monday through 7=Sunday. Times are "HH:MM",
    wall-clock, with no date and no timezone.

    There is no list action: a routine's blocks come back embedded in
    avery_routines get.

    Editing a block changes future materialised weeks only. Events already
    stamped out keep the values they were created with.

    Args:
        action: One of create, update, delete.
        routine_id: Which routine this block belongs to. Required on create.
        block_id: Which block. Required for update, delete.
        days: Weekdays this block occupies, 1=Monday through 7=Sunday.
        start_time: Wall-clock start, "HH:MM".
        end_time: Wall-clock end, "HH:MM".
        task_name: What the slot is for.
        tag_ids: Category ids from avery_tags.
        sort_order: Where it sits among other blocks.
    """
    _check_action(action, _BLOCK_ACTIONS, "avery_routine_blocks")
    client = _get_client()

    if action == "create":
        _require(routine_id, "routine_id", action)
        _require(days, "days", action)
        _require(start_time, "start_time", action)
        _require(end_time, "end_time", action)
        _require(task_name, "task_name", action)
        body = _omit_none({
            "days": days, "start_time": start_time, "end_time": end_time,
            "task_name": task_name, "tag_ids": tag_ids, "sort_order": sort_order,
        })
        return await client.post(f"/api/routines/{routine_id}/blocks", json=body)

    if action == "update":
        _require(block_id, "block_id", action)
        body = _omit_none({
            "days": days, "start_time": start_time, "end_time": end_time,
            "task_name": task_name, "tag_ids": tag_ids, "sort_order": sort_order,
        })
        return await client.patch(f"/api/routine-blocks/{block_id}", json=body)

    _require(block_id, "block_id", action)
    await client.delete(f"/api/routine-blocks/{block_id}")
    return {"deleted": block_id}
