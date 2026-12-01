"""avery_routines and avery_routine_blocks against a mocked Avery HTTP layer."""

import httpx
import pytest

from mcp_server.tools.routines import avery_routine_blocks, avery_routines
from tests.mcp_helpers import _install


def _routine(**over) -> dict:
    base = {"id": 1, "name": "Default week", "note": "", "is_active": True, "blocks": []}
    base.update(over)
    return base


async def test_activate_is_an_update_not_its_own_route():
    """Avery has no /activate route; activation is is_active on PATCH."""
    calls = _install(lambda r: httpx.Response(200, json=_routine()))
    await avery_routines(action="update", routine_id=2, is_active=True)
    assert calls[0][:2] == ("PATCH", "/api/routines/2")
    assert calls[0][3] == {"is_active": True}


async def test_create_can_copy_the_active_routines_blocks():
    """Forking is create + copy_blocks_from_active; starting empty is how an
    active routine ends up generating blank weeks."""
    calls = _install(lambda r: httpx.Response(201, json=_routine(id=3)))
    await avery_routines(action="create", name="v2", copy_blocks_from_active=True)
    assert calls[0][:2] == ("POST", "/api/routines")
    assert calls[0][3] == {"name": "v2", "copy_blocks_from_active": True}


async def test_preview_uses_the_ref_and_day_path():
    calls = _install(lambda r: httpx.Response(200, json={"events": []}))
    await avery_routines(action="preview", routine_ref="active", any_day="2026-08-17")
    assert calls[0][:2] == ("GET", "/api/routines/active/preview/2026-08-17")


async def test_materialize_posts_to_the_weeks_route():
    """materialize lives on a THIRD router, /api/weeks -- not under
    /api/routines, even though it is conceptually a routine action."""
    calls = _install(lambda r: httpx.Response(200, json={"created": 12}))
    await avery_routines(action="materialize", any_day="2026-08-17")
    assert calls[0][:2] == ("POST", "/api/weeks/2026-08-17/materialize")


async def test_list_and_active_and_get_hit_the_expected_routes():
    calls = _install(lambda r: httpx.Response(200, json=[_routine()]))
    await avery_routines(action="list")
    assert calls[0][:2] == ("GET", "/api/routines")

    calls2 = _install(lambda r: httpx.Response(200, json=_routine()))
    await avery_routines(action="active")
    assert calls2[0][:2] == ("GET", "/api/routines/active")

    calls3 = _install(lambda r: httpx.Response(200, json=_routine()))
    await avery_routines(action="get", routine_id=1)
    assert calls3[0][:2] == ("GET", "/api/routines/1")


async def test_delete_returns_a_confirmation():
    calls = _install(lambda r: httpx.Response(204))
    result = await avery_routines(action="delete", routine_id=5)
    assert calls[0][:2] == ("DELETE", "/api/routines/5")
    assert result == {"deleted": 5}


async def test_unknown_routine_action_lists_valid_ones():
    calls = _install(lambda r: httpx.Response(200, json=[]))
    with pytest.raises(ValueError, match="unknown action 'activate'"):
        await avery_routines(action="activate", routine_id=1)
    assert calls == []


async def test_block_create_sends_days_times_and_name_scoped_under_its_routine():
    calls = _install(lambda r: httpx.Response(201, json={"id": 9}))
    await avery_routine_blocks(
        action="create", routine_id=1, days=[1, 2, 3, 4, 5],
        start_time="09:30", end_time="16:30", task_name="Work",
    )
    assert calls[0][:2] == ("POST", "/api/routines/1/blocks")
    assert calls[0][3] == {
        "days": [1, 2, 3, 4, 5], "start_time": "09:30",
        "end_time": "16:30", "task_name": "Work",
    }


async def test_block_update_and_delete_use_the_separate_routine_blocks_prefix():
    """create is scoped under its routine (/api/routines/{id}/blocks); update
    and delete address the block by its own id on a DIFFERENT router,
    /api/routine-blocks/{id} (note the hyphen, and no /routines/blocks/{id}
    -- that plausible-looking path was a real mistake caught during planning
    and would 404)."""
    calls = _install(lambda r: httpx.Response(200, json={"id": 9}))
    await avery_routine_blocks(action="update", block_id=9, task_name="Deep work")
    assert calls[0][:2] == ("PATCH", "/api/routine-blocks/9")
    assert calls[0][3] == {"task_name": "Deep work"}

    calls2 = _install(lambda r: httpx.Response(204))
    result = await avery_routine_blocks(action="delete", block_id=9)
    assert calls2[0][:2] == ("DELETE", "/api/routine-blocks/9")
    assert result == {"deleted": 9}


async def test_block_create_requires_routine_id_and_core_fields():
    _install(lambda r: httpx.Response(201, json={"id": 9}))
    with pytest.raises(ValueError, match="routine_id"):
        await avery_routine_blocks(
            action="create", days=[1], start_time="09:00",
            end_time="10:00", task_name="Focus",
        )


async def test_unknown_block_action_lists_valid_ones():
    calls = _install(lambda r: httpx.Response(200, json=[]))
    with pytest.raises(ValueError, match="unknown action 'list'"):
        await avery_routine_blocks(action="list")
    assert calls == []
