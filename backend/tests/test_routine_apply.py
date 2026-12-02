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


# ------------------------------------------------- Task 4: replace_blocks

REST = {
    "days": [1, 2, 3, 4, 5, 6, 7],
    "start_time": "23:00:00",
    "end_time": "07:00:00",
    "task_name": "Rest",
    "tag_ids": [],
}


async def _two_weeks(client):
    """Active routine: Gym Mon-Fri 09-10, Rest daily 23-07. Weeks of 2026-08-03 and
    2026-08-10 materialized. Returns (user_id, routine_id, gym_id, rest_id)."""
    user_id = (await client.get("/api/auth/me")).json()["id"]
    routine_id = (await client.post("/api/routines", json={"name": "R"})).json()["id"]
    gym_id = (await client.post(f"/api/routines/{routine_id}/blocks", json=GYM)).json()["id"]
    rest_id = (await client.post(f"/api/routines/{routine_id}/blocks", json=REST)).json()["id"]
    for monday in ("2026-08-03", "2026-08-10"):
        await client.post(f"/api/weeks/{monday}/materialize")
    return user_id, routine_id, gym_id, rest_id


def _set(gym_id, rest_id, *, gym=("09:00:00", "10:00:00"), rest=("23:00:00", "07:00:00"), drop_rest=False):
    from app.schemas.routine import RoutineBlockDraft

    blocks = [RoutineBlockDraft(id=gym_id, **{**GYM, "start_time": gym[0], "end_time": gym[1]})]
    if not drop_rest:
        blocks.append(RoutineBlockDraft(id=rest_id, **{**REST, "start_time": rest[0], "end_time": rest[1]}))
    return blocks


def _req(blocks, scope=None, start=None, end=None):
    from app.schemas.routine import ApplyScope, RoutineBlocksReplace

    apply = None if scope is None else ApplyScope(scope=scope, start=start, end=end)
    return RoutineBlocksReplace(blocks=blocks, apply=apply)


async def _occ(client, block_id, start="2026-08-03", end="2026-08-24"):
    """{day: [HH:MM, ...]} for one block's occurrences, by start day."""
    events = (await client.get(f"/api/events?start={start}T00:00:00&end={end}T00:00:00")).json()
    out: dict[str, list[str]] = {}
    for e in events:
        if e["routine_block_id"] == block_id:
            out.setdefault(e["start_at"][:10], []).append(e["start_at"][11:16])
    return out


async def test_apply_all_rewrites_every_materialized_week(client, session):
    from app.services.routines import replace_blocks

    uid, rid, gym, rest = await _two_weeks(client)
    _, applied = await replace_blocks(
        session, rid, _req(_set(gym, rest, gym=("18:00:00", "19:00:00")), "all"), uid, date(2026, 8, 12))
    occ = await _occ(client, gym)
    assert len(occ) == 10 and all(times == ["18:00"] for times in occ.values())
    assert (applied.start, applied.end) == (date(2026, 8, 3), date(2026, 8, 16))
    assert (applied.deleted, applied.created) == (24, 24)


async def test_from_today_leaves_earlier_days_alone(client, session):
    from app.services.routines import replace_blocks

    uid, rid, gym, rest = await _two_weeks(client)
    await replace_blocks(
        session, rid, _req(_set(gym, rest, gym=("18:00:00", "19:00:00")), "from_today"), uid, date(2026, 8, 12))
    occ = await _occ(client, gym)
    for day in ("2026-08-03", "2026-08-04", "2026-08-05", "2026-08-06", "2026-08-07", "2026-08-10", "2026-08-11"):
        assert occ[day] == ["09:00"], day
    for day in ("2026-08-12", "2026-08-13", "2026-08-14"):
        assert occ[day] == ["18:00"], day


async def test_custom_range_is_inclusive(client, session):
    from app.services.routines import replace_blocks

    uid, rid, gym, rest = await _two_weeks(client)
    await replace_blocks(
        session, rid, _req(_set(gym, rest, gym=("18:00:00", "19:00:00")), "range",
                           date(2026, 8, 4), date(2026, 8, 5)), uid, date(2026, 8, 12))
    occ = await _occ(client, gym)
    assert occ["2026-08-04"] == ["18:00"] and occ["2026-08-05"] == ["18:00"]
    for day in ("2026-08-03", "2026-08-06", "2026-08-07", "2026-08-10"):
        assert occ[day] == ["09:00"], day


async def test_unmaterialized_weeks_are_not_created(client, session):
    from app.services.routines import replace_blocks

    uid, rid, gym, rest = await _two_weeks(client)
    await replace_blocks(session, rid, _req(_set(gym, rest), "all"), uid, date(2026, 8, 12))
    week3 = (await client.get("/api/events?start=2026-08-17T00:00:00&end=2026-08-24T00:00:00")).json()
    assert [e for e in week3 if e["start_at"] >= "2026-08-17"] == []


async def test_skipped_occurrence_stays_deleted(client, session):
    from app.services.routines import replace_blocks

    uid, rid, gym, rest = await _two_weeks(client)
    wed = (await _ids(client, gym))["2026-08-05"]
    await client.delete(f"/api/events/{wed}")
    await replace_blocks(
        session, rid, _req(_set(gym, rest, gym=("18:00:00", "19:00:00")), "all"), uid, date(2026, 8, 12))
    assert "2026-08-05" not in await _occ(client, gym)


async def test_detached_occurrence_is_kept_and_not_duplicated(client, session):
    from app.services.routines import replace_blocks

    uid, rid, gym, rest = await _two_weeks(client)
    thu = (await _ids(client, gym))["2026-08-06"]
    await client.patch(f"/api/events/{thu}", json={"title": "Gym (short)"})
    await replace_blocks(
        session, rid, _req(_set(gym, rest, gym=("18:00:00", "19:00:00")), "all"), uid, date(2026, 8, 12))
    events = (await client.get("/api/events?start=2026-08-06T00:00:00&end=2026-08-07T00:00:00")).json()
    gym_events = [e for e in events if e["routine_block_id"] == gym]
    assert [(e["title"], e["start_at"][11:16]) for e in gym_events] == [("Gym (short)", "09:00")]


async def test_non_routine_events_untouched(client, session):
    from app.services.routines import replace_blocks

    uid, rid, gym, rest = await _two_weeks(client)
    lunch = (await client.post("/api/events", json={
        "title": "Lunch", "start_at": "2026-08-04T12:00:00", "end_at": "2026-08-04T13:00:00", "tag_ids": []})).json()
    await replace_blocks(session, rid, _req(_set(gym, rest), "all"), uid, date(2026, 8, 12))
    after = (await client.get(f"/api/events/{lunch['id']}")).json()
    assert (after["title"], after["start_at"]) == ("Lunch", "2026-08-04T12:00:00")


async def test_removed_block_loses_its_occurrences_in_range(client, session):
    from app.services.routines import replace_blocks

    uid, rid, gym, rest = await _two_weeks(client)
    await replace_blocks(
        session, rid, _req(_set(gym, rest, drop_rest=True), "range", date(2026, 8, 10), date(2026, 8, 16)),
        uid, date(2026, 8, 12))
    occ = await _occ(client, rest)
    assert [d for d in occ if d >= "2026-08-10"] == []
    assert len([d for d in occ if d < "2026-08-10"]) == 7


async def test_midnight_block_at_range_edges(client, session):
    from app.services.routines import replace_blocks

    uid, rid, gym, rest = await _two_weeks(client)
    await replace_blocks(
        session, rid, _req(_set(gym, rest, rest=("22:00:00", "06:00:00")), "range",
                           date(2026, 8, 11), date(2026, 8, 12)), uid, date(2026, 8, 12))
    occ = await _occ(client, rest)
    assert occ["2026-08-10"] == ["23:00"]   # started the day before the range: kept
    assert occ["2026-08-11"] == ["22:00"] and occ["2026-08-12"] == ["22:00"]
    assert occ["2026-08-13"] == ["23:00"]   # after the range: kept


async def test_range_with_no_materialized_week_saves_blocks_only(client, session):
    from app.services.routines import replace_blocks

    uid, rid, gym, rest = await _two_weeks(client)
    routine, applied = await replace_blocks(
        session, rid, _req(_set(gym, rest, gym=("18:00:00", "19:00:00")), "range",
                           date(2026, 9, 1), date(2026, 9, 7)), uid, date(2026, 8, 12))
    assert [b.start_time.isoformat() for b in routine.blocks if b.id == gym] == ["18:00:00"]
    assert (applied.start, applied.end, applied.deleted, applied.created) == (None, None, 0, 0)


async def test_foreign_or_duplicate_block_ids_rejected(client, session):
    from app.schemas.routine import RoutineBlockDraft
    from app.services.routines import BlockSetRejected, replace_blocks

    uid, rid, gym, rest = await _two_weeks(client)
    other = (await client.post("/api/routines", json={"name": "Other", "is_active": False})).json()["id"]
    foreign = (await client.post(f"/api/routines/{other}/blocks", json=GYM)).json()["id"]
    before = await _occ(client, gym)
    with pytest.raises(BlockSetRejected):
        await replace_blocks(session, rid, _req([RoutineBlockDraft(id=foreign, **GYM)], "all"), uid, date(2026, 8, 12))
    with pytest.raises(BlockSetRejected):
        await replace_blocks(session, rid, _req(
            [RoutineBlockDraft(id=gym, **GYM), RoutineBlockDraft(id=gym, **GYM)], "all"), uid, date(2026, 8, 12))
    assert await _occ(client, gym) == before


async def test_apply_on_inactive_routine_rejected(client, session):
    from app.services.routines import ApplyRequiresActiveRoutine, replace_blocks

    uid, rid, gym, rest = await _two_weeks(client)
    other = (await client.post("/api/routines", json={"name": "Other", "is_active": False})).json()["id"]
    with pytest.raises(ApplyRequiresActiveRoutine):
        await replace_blocks(session, other, _req([], "all"), uid, date(2026, 8, 12))


async def test_failure_mid_regeneration_changes_nothing(client, session, monkeypatch):
    from app.services import routines
    from app.services.routines import replace_blocks

    uid, rid, gym, rest = await _two_weeks(client)
    before = await _occ(client, gym)
    real, calls = routines._build_occurrence, {"n": 0}

    async def flaky(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 3:
            raise RuntimeError("boom")
        return await real(*args, **kwargs)

    monkeypatch.setattr(routines, "_build_occurrence", flaky)
    with pytest.raises(RuntimeError, match="boom"):
        await replace_blocks(
            session, rid, _req(_set(gym, rest, gym=("18:00:00", "19:00:00")), "all"), uid, date(2026, 8, 12))
    assert await _occ(client, gym) == before
    routine = (await client.get(f"/api/routines/{rid}")).json()
    assert [b["start_time"] for b in routine["blocks"] if b["id"] == gym] == ["09:00:00"]


async def _ids(client, block_id):
    events = (await client.get("/api/events?start=2026-08-03T00:00:00&end=2026-08-24T00:00:00")).json()
    return {e["start_at"][:10]: e["id"] for e in events if e["routine_block_id"] == block_id}


# ------------------------------------------------- Task 5: PUT route


async def test_put_blocks_saves_and_applies_over_http(client):
    uid, rid, gym, rest = await _two_weeks(client)
    resp = await client.put(f"/api/routines/{rid}/blocks", json={
        "blocks": [{**GYM, "id": gym, "start_time": "18:00:00", "end_time": "19:00:00"}, {**REST, "id": rest}],
        "apply": {"scope": "all"},
    })
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["applied"]["created"] > 0
    assert [b["start_time"] for b in body["routine"]["blocks"] if b["id"] == gym] == ["18:00:00"]
    assert (await _occ(client, gym))["2026-08-04"] == ["18:00"]


async def test_put_blocks_on_another_users_routine_is_404(client, make_client):
    _, rid, gym, rest = await _two_weeks(client)
    other = make_client()
    await other.post("/api/auth/signup", json={"email": "b@example.com", "password": "password123", "name": "B"})
    resp = await other.put(f"/api/routines/{rid}/blocks", json={"blocks": [], "apply": None})
    assert resp.status_code == 404


async def test_put_blocks_apply_on_inactive_routine_is_422(client):
    await _two_weeks(client)
    other = (await client.post("/api/routines", json={"name": "Other", "is_active": False})).json()["id"]
    resp = await client.put(f"/api/routines/{other}/blocks", json={"blocks": [], "apply": {"scope": "all"}})
    assert resp.status_code == 422


# ------------------------------------- final-review fixes (each RED first)


async def test_a_moved_occurrence_is_not_recreated_at_its_old_day(client, session):
    """I1: moving Wed's Gym to Thu must leave Wed without Gym after an apply, and
    Thu's own occurrence must still be regenerated beside the moved one."""
    from app.services.routines import replace_blocks

    uid, rid, gym, rest = await _two_weeks(client)
    wed = (await _ids(client, gym))["2026-08-05"]
    await client.post(f"/api/events/{wed}/move", json={"start_at": "2026-08-06T19:00:00"})
    await replace_blocks(
        session, rid, _req(_set(gym, rest, gym=("18:00:00", "19:00:00")), "all"), uid, date(2026, 8, 12))
    occ = await _occ(client, gym)
    assert "2026-08-05" not in occ
    assert sorted(occ["2026-08-06"]) == ["18:00", "19:00"]


async def test_deleting_a_moved_occurrence_does_not_skip_its_new_day(client, session):
    from app.services.routines import replace_blocks

    uid, rid, gym, rest = await _two_weeks(client)
    wed = (await _ids(client, gym))["2026-08-05"]
    await client.post(f"/api/events/{wed}/move", json={"start_at": "2026-08-06T19:00:00"})
    await client.delete(f"/api/events/{wed}")
    await replace_blocks(
        session, rid, _req(_set(gym, rest, gym=("18:00:00", "19:00:00")), "all"), uid, date(2026, 8, 12))
    occ = await _occ(client, gym)
    assert "2026-08-05" not in occ
    assert occ["2026-08-06"] == ["18:00"]


async def _activate_copy(client) -> tuple[int, dict[str, int]]:
    """A new version copying the active one's blocks (it becomes active).
    Returns (routine_id, {task_name: block_id})."""
    v2 = (await client.post("/api/routines", json={"name": "V2", "copy_blocks_from_active": True})).json()
    return v2["id"], {b["task_name"]: b["id"] for b in v2["blocks"]}


async def test_a_skip_carries_to_a_new_version_with_the_same_block(client, session):
    """I2: a copied version has new block ids; an occurrence deleted under V1 must
    stay deleted when V2 is applied."""
    from app.services.routines import replace_blocks

    uid, _, gym, _ = await _two_weeks(client)
    await client.delete(f"/api/events/{(await _ids(client, gym))['2026-08-05']}")
    v2, blocks = await _activate_copy(client)
    await replace_blocks(
        session, v2, _req(_set(blocks["Gym"], blocks["Rest"], gym=("18:00:00", "19:00:00")), "all"),
        uid, date(2026, 8, 12))
    assert "2026-08-05" not in await _occ(client, blocks["Gym"])


async def test_an_edited_occurrence_has_no_twin_after_a_version_switch(client, session):
    from app.services.routines import replace_blocks

    uid, _, gym, _ = await _two_weeks(client)
    thu = (await _ids(client, gym))["2026-08-06"]
    await client.patch(f"/api/events/{thu}", json={"title": "Gym (short)"})
    v2, blocks = await _activate_copy(client)
    await replace_blocks(
        session, v2, _req(_set(blocks["Gym"], blocks["Rest"], gym=("18:00:00", "19:00:00")), "all"),
        uid, date(2026, 8, 12))
    events = (await client.get("/api/events?start=2026-08-06T00:00:00&end=2026-08-07T00:00:00")).json()
    gym_like = [e for e in events if e["routine_block_id"] in (gym, blocks["Gym"])]
    assert [(e["title"], e["start_at"][11:16]) for e in gym_like] == [("Gym (short)", "09:00")]


async def test_backfill_detaches_occurrences_completed_before_this_shipped(client, session):
    """I3: completion was recordable before detachment existed. The migration's
    backfill must detach and skip those rows so an "Everything" apply keeps them."""
    import importlib.util
    from pathlib import Path

    from app.services.routines import replace_blocks

    uid, rid, gym, rest = await _two_weeks(client)
    thu_id = (await _ids(client, gym))["2026-08-06"]
    row = await session.get(Event, thu_id)
    row.completed_at = row.start_at          # the pre-ship state: completed, not detached
    row.routine_detached = False
    await session.commit()

    path = Path(__file__).resolve().parent.parent / "alembic" / "versions" / "22d8b03f48f1_routine_skips_and_detached.py"
    spec = importlib.util.spec_from_file_location("routine_skips_migration", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    await session.run_sync(lambda s: mod.backfill_completed(s.connection()))
    await session.commit()
    # The backfill writes through Core, bypassing the ORM; this session keeps objects
    # across commits (expire_on_commit=False), so drop its stale copies. In production
    # the migration runs in its own process before the app starts.
    session.expire_all()

    await replace_blocks(
        session, rid, _req(_set(gym, rest, gym=("18:00:00", "19:00:00")), "all"), uid, date(2026, 8, 12))
    after = (await client.get(f"/api/events/{thu_id}")).json()
    assert after["completed_at"] is not None and after["start_at"].endswith("09:00:00")
    assert (await _occ(client, gym))["2026-08-06"] == ["09:00"]   # kept, no 18:00 twin
