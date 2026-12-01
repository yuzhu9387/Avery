"""avery_rules against a mocked Avery HTTP layer."""

import httpx
import pytest

from mcp_server.tools.rules import avery_rules
from tests.mcp_helpers import _install

_GROUPS = [
    {"key": "work", "label": "Work & Study", "ratio": 6, "tag_ids": [2, 3]},
    {"key": "family", "label": "Family care", "ratio": 3, "tag_ids": [5]},
    {"key": "fit", "label": "Fitness", "ratio": 1, "tag_ids": [7]},
]


def _rule(**over) -> dict:
    base = {
        "id": 1, "name": "6:3:1", "groups": _GROUPS, "tolerance": 0.2,
        "exclude_tag_ids": [], "effective_from": "2026-01-01", "effective_to": None,
        "note": "", "created_at": "2026-01-01T00:00:00",
    }
    base.update(over)
    return base


async def test_list_hits_the_rules_route_with_no_params():
    calls = _install(lambda r: httpx.Response(200, json=[_rule()]))
    await avery_rules(action="list")
    assert calls[0][:2] == ("GET", "/api/rules")
    assert calls[0][2] == {}


async def test_active_hits_the_active_route_not_an_id():
    calls = _install(lambda r: httpx.Response(200, json=_rule()))
    await avery_rules(action="active")
    assert calls[0][:2] == ("GET", "/api/rules/active")


async def test_get_hits_the_rule_route():
    calls = _install(lambda r: httpx.Response(200, json=_rule()))
    await avery_rules(action="get", rule_id=1)
    assert calls[0][:2] == ("GET", "/api/rules/1")


async def test_get_requires_rule_id():
    _install(lambda r: httpx.Response(200, json=_rule()))
    with pytest.raises(ValueError, match="rule_id"):
        await avery_rules(action="get")


async def test_create_sends_groups_and_tolerance():
    calls = _install(lambda r: httpx.Response(201, json=_rule()))
    await avery_rules(action="create", name="6:3:1", groups=_GROUPS, tolerance=0.2)
    assert calls[0][:2] == ("POST", "/api/rules")
    assert calls[0][3] == {"name": "6:3:1", "groups": _GROUPS, "tolerance": 0.2}


async def test_create_requires_name_and_groups():
    _install(lambda r: httpx.Response(201, json=_rule()))
    with pytest.raises(ValueError, match="name"):
        await avery_rules(action="create", groups=_GROUPS)
    with pytest.raises(ValueError, match="groups"):
        await avery_rules(action="create", name="6:3:1")


async def test_update_omits_unset_fields():
    calls = _install(lambda r: httpx.Response(200, json=_rule(tolerance=0.1)))
    await avery_rules(action="update", rule_id=1, tolerance=0.1)
    assert calls[0][:2] == ("PATCH", "/api/rules/1")
    assert calls[0][3] == {"tolerance": 0.1}


async def test_update_can_send_groups_and_exclude_tag_ids_together():
    calls = _install(lambda r: httpx.Response(200, json=_rule()))
    await avery_rules(action="update", rule_id=1, groups=_GROUPS, exclude_tag_ids=[9])
    assert calls[0][:2] == ("PATCH", "/api/rules/1")
    assert calls[0][3] == {"groups": _GROUPS, "exclude_tag_ids": [9]}


async def test_delete_returns_a_confirmation():
    calls = _install(lambda r: httpx.Response(204))
    result = await avery_rules(action="delete", rule_id=2)
    assert calls[0][:2] == ("DELETE", "/api/rules/2")
    assert result == {"deleted": 2}


async def test_delete_referenced_by_a_report_surfaces_the_409_detail():
    """Avery 409s with the specific reason -- a report snapshots this rule --
    when delete is refused. That sentence is what lets the model explain to
    the user *why* the rule can't be removed, so it must reach the model
    unedited -- not just as *some* exception, but with the detail text intact."""
    calls = _install(
        lambda r: httpx.Response(
            409, json={"detail": "rule is snapshotted by a report and cannot be deleted"}
        )
    )
    with pytest.raises(Exception, match="snapshotted by a report"):
        await avery_rules(action="delete", rule_id=1)
    assert calls[0][:2] == ("DELETE", "/api/rules/1")


async def test_unknown_action_lists_the_valid_ones_without_calling_avery():
    calls = _install(lambda r: httpx.Response(200, json=[]))
    with pytest.raises(ValueError, match="unknown action 'destroy'"):
        await avery_rules(action="destroy")
    assert calls == []
