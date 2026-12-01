"""avery_tags against a mocked Avery HTTP layer."""

import httpx
import pytest

from mcp_server.tools.tags import avery_tags
from tests.mcp_helpers import _install


def _tag(**over) -> dict:
    base = {
        "id": 1, "name": "Work", "color": "#AA5566", "description": "",
        "icon": None, "sort_order": 0, "archived": False,
    }
    base.update(over)
    return base


async def test_list_defaults_to_excluding_archived():
    calls = _install(lambda r: httpx.Response(200, json=[_tag()]))
    await avery_tags(action="list")
    assert calls[0][:2] == ("GET", "/api/tags")
    assert calls[0][2] == {}


async def test_list_passes_include_archived_as_params():
    calls = _install(lambda r: httpx.Response(200, json=[_tag()]))
    await avery_tags(action="list", include_archived=True)
    assert calls[0][:2] == ("GET", "/api/tags")
    assert calls[0][2] == {"include_archived": "true"}


async def test_get_hits_the_tag_route():
    calls = _install(lambda r: httpx.Response(200, json=_tag()))
    await avery_tags(action="get", tag_id=1)
    assert calls[0][:2] == ("GET", "/api/tags/1")


async def test_get_requires_tag_id():
    _install(lambda r: httpx.Response(200, json=_tag()))
    with pytest.raises(ValueError, match="tag_id"):
        await avery_tags(action="get")


async def test_create_requires_name_and_color():
    calls = _install(lambda r: httpx.Response(201, json=_tag()))
    await avery_tags(action="create", name="Work", color="#AA5566")
    assert calls[0][:2] == ("POST", "/api/tags")
    assert calls[0][3] == {"name": "Work", "color": "#AA5566"}


async def test_update_omits_unset_fields():
    calls = _install(lambda r: httpx.Response(200, json=_tag(name="Deep work")))
    await avery_tags(action="update", tag_id=1, name="Deep work")
    assert calls[0][:2] == ("PATCH", "/api/tags/1")
    assert calls[0][3] == {"name": "Deep work"}


async def test_update_can_unarchive_by_setting_archived_false():
    """archived=False must survive _omit_none (it drops None, not False) and
    reach the body, because action="update" with archived=false is the only
    way this tool can reverse an archive -- there is no unarchive action."""
    calls = _install(lambda r: httpx.Response(200, json=_tag(archived=False)))
    await avery_tags(action="update", tag_id=1, archived=False)
    assert calls[0][:2] == ("PATCH", "/api/tags/1")
    assert calls[0][3] == {"archived": False}


async def test_archive_posts_to_the_archive_route():
    calls = _install(lambda r: httpx.Response(200, json=_tag(archived=True)))
    await avery_tags(action="archive", tag_id=1)
    assert calls[0][:2] == ("POST", "/api/tags/1/archive")


async def test_delete_returns_a_confirmation():
    calls = _install(lambda r: httpx.Response(204))
    result = await avery_tags(action="delete", tag_id=2)
    assert calls[0][:2] == ("DELETE", "/api/tags/2")
    assert result == {"deleted": 2}


async def test_delete_in_use_surfaces_avery_s_count_verbatim():
    """Avery 409s with a count when the category is still referenced. That
    sentence is what lets the model offer archiving instead, so it must reach
    the model unedited -- not just as *some* exception, but with the count
    text intact."""
    calls = _install(
        lambda r: httpx.Response(409, json={"detail": "12 event(s) still use this category"})
    )
    with pytest.raises(Exception, match="12 event\\(s\\) still use this category"):
        await avery_tags(action="delete", tag_id=1)
    assert calls[0][:2] == ("DELETE", "/api/tags/1")


async def test_unknown_action_lists_the_valid_ones_without_calling_avery():
    calls = _install(lambda r: httpx.Response(200, json=[]))
    with pytest.raises(ValueError, match="unknown action 'destroy'"):
        await avery_tags(action="destroy")
    assert calls == []
