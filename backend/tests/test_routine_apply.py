"""Routine draft & apply: recording skipped / edited occurrences, materialize
honouring skips, and replacing a routine's blocks while regenerating a range.

Spec: docs/superpowers/specs/2026-12-01-routine-draft-apply-design.md
"""

from datetime import date

import pytest
from sqlalchemy import select

from app.models import Event, RoutineSkip

GYM = {
    "days": [1, 2, 3, 4, 5],
    "start_time": "09:00:00",
    "end_time": "10:00:00",
    "task_name": "Gym",
    "tag_ids": [],
}


async def _routine_week(client):
    """Active routine with one Mon–Fri Gym block, week of 2026-08-03 materialized.
    Returns (routine_id, block_id, {day_iso: event_id})."""
    routine_id = (await client.post("/api/routines", json={"name": "R"})).json()["id"]
    block_id = (await client.post(f"/api/routines/{routine_id}/blocks", json=GYM)).json()["id"]
    await client.post("/api/weeks/2026-08-03/materialize")
    events = (
        await client.get("/api/events?start=2026-08-03T00:00:00&end=2026-08-10T00:00:00")
    ).json()
    by_day = {e["start_at"][:10]: e["id"] for e in events if e["source"] == "routine"}
    assert len(by_day) == 5, events
    return routine_id, block_id, by_day


# ------------------------------------------------- Task 1: recording overrides


async def test_deleting_an_occurrence_records_a_skip(client, session):
    _, block_id, ev = await _routine_week(client)
    await client.delete(f"/api/events/{ev['2026-08-04']}")
    skips = (await session.scalars(select(RoutineSkip))).all()
    assert [(s.routine_block_id, s.day) for s in skips] == [(block_id, date(2026, 8, 4))]


@pytest.mark.parametrize("call", ["patch", "move", "complete", "uncomplete"])
async def test_changing_an_occurrence_detaches_it(client, session, call):
    _, _, ev = await _routine_week(client)
    eid = ev["2026-08-05"]
    method, path, body = {
        "patch": ("PATCH", f"/api/events/{eid}", {"title": "Gym (short)"}),
        "move": ("POST", f"/api/events/{eid}/move", {"start_at": "2026-08-05T11:00:00"}),
        "complete": ("POST", f"/api/events/{eid}/complete", None),
        "uncomplete": ("POST", f"/api/events/{eid}/uncomplete", None),
    }[call]
    assert (await client.request(method, path, json=body)).status_code == 200
    row = await session.get(Event, eid)
    await session.refresh(row)
    assert row.routine_detached is True and row.source == "routine"


async def test_plain_events_never_detach_or_skip(client, session):
    e = (
        await client.post(
            "/api/events",
            json={
                "title": "Lunch",
                "start_at": "2026-08-04T12:00:00",
                "end_at": "2026-08-04T13:00:00",
                "tag_ids": [],
            },
        )
    ).json()
    await client.patch(f"/api/events/{e['id']}", json={"title": "Long lunch"})
    row = await session.get(Event, e["id"])
    await session.refresh(row)
    assert row.routine_detached is False
    await client.delete(f"/api/events/{e['id']}")
    assert (await session.scalars(select(RoutineSkip))).all() == []


# ------------------------------------------------- Task 2: materialize + skips


async def test_materialize_does_not_resurrect_a_skipped_occurrence(client):
    _, _, ev = await _routine_week(client)
    # Tuesday's only event is the Gym occurrence: deleting it empties the day
    await client.delete(f"/api/events/{ev['2026-08-04']}")
    await client.post("/api/weeks/2026-08-03/materialize")
    tue = (await client.get("/api/events?start=2026-08-04T00:00:00&end=2026-08-05T00:00:00")).json()
    assert tue == []


# ------------------------------------------------- Task 3: schemas


def test_range_scope_requires_end_on_or_after_start():
    from pydantic import ValidationError

    from app.schemas.routine import ApplyScope

    with pytest.raises(ValidationError, match="on or after start"):
        ApplyScope(scope="range", start=date(2026, 8, 5), end=date(2026, 8, 4))


def test_range_scope_requires_both_dates():
    from pydantic import ValidationError

    from app.schemas.routine import ApplyScope

    with pytest.raises(ValidationError):
        ApplyScope(scope="range", start=date(2026, 8, 5))


def test_all_and_from_today_need_no_dates():
    from app.schemas.routine import ApplyScope, RoutineBlockDraft, RoutineBlocksReplace

    assert ApplyScope(scope="all").scope == "all"
    assert ApplyScope(scope="from_today").scope == "from_today"
    body = RoutineBlocksReplace(blocks=[RoutineBlockDraft(id=3, **GYM)], apply=None)
    assert body.blocks[0].id == 3 and body.apply is None
