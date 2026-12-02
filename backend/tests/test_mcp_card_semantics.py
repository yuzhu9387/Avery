"""The agent-facing text must describe task cards truthfully.

Final review of the task-card merge (I1): a task card's title, notes and done-state
ARE its to-do's, but the MCP server told the agent the opposite — "finishing a to-do
does not, by itself, mark any calendar slot as having happened". These strings are
the agent's only model of Avery, so a contradiction makes it tell the user the wrong
thing, or rename a to-do while believing it renamed only a calendar slot.
"""

import mcp_server.server  # noqa: F401  -- registers every tool
from mcp_server.shared import mcp


async def _description(name: str) -> str:
    return next(t.description for t in await mcp.list_tools() if t.name == name)


async def test_tasks_tool_no_longer_claims_done_never_reaches_the_calendar():
    text = await _description("avery_tasks")
    assert "does NOT mark any calendar slot as having happened" not in text
    assert "task card" in text


async def test_events_tool_says_a_cards_title_notes_and_done_state_are_its_to_dos():
    text = await _description("avery_events")
    assert "title, notes and done-state ARE its to-do's" in text


async def test_server_instructions_qualify_the_separation_for_task_cards():
    instructions = mcp.instructions
    assert "finishing a to-do does not, by itself, mark any calendar slot" not in instructions
    assert "task card" in instructions
