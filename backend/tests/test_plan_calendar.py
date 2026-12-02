"""Plans on the calendar: schedule, and keeping cards in step afterwards.

Dates are relative to the real today, because "this week or later" decides
whether the routine is materialized and "before today" decides missed.
"""

from datetime import date, timedelta

TODAY = date.today()


def d(offset: int) -> str:
    return (TODAY + timedelta(days=offset)).isoformat()


async def _tag(client, name="Fitness", color="#8FA8A2") -> int:
    return (await client.post("/api/tags", json={"name": name, "color": color})).json()["id"]


async def _plan(client, **over) -> dict:
    body = {"title": "马拉松备赛"}
    body.update(over)
    response = await client.post("/api/plans", json=body)
    assert response.status_code == 201, response.text
    return response.json()


async def _detail(client, plan_id: int) -> dict:
    response = await client.get(f"/api/plans/{plan_id}")
    assert response.status_code == 200, response.text
    return response.json()


async def _schedule(client, plan_id: int, **body):
    return await client.post(f"/api/plans/{plan_id}/schedule", json=body)


async def _events_on(client, day: str) -> list[dict]:
    next_day = (date.fromisoformat(day) + timedelta(days=1)).isoformat()
    response = await client.get(
        "/api/events", params={"start": f"{day}T00:00:00", "end": f"{next_day}T00:00:00"}
    )
    return [e for e in response.json() if e["start_at"].startswith(day)]


async def _active_routine(client, start="06:00:00", end="07:00:00", name="晨间"):
    routine_id = (await client.post("/api/routines", json={"name": "Default"})).json()["id"]
    block = await client.post(
        f"/api/routines/{routine_id}/blocks",
        json={"days": [1, 2, 3, 4, 5, 6, 7], "start_time": start, "end_time": end, "task_name": name},
    )
    assert block.status_code == 201, block.text
    return routine_id


def _session(day: str, title="轻松跑 3 km", **over) -> dict:
    item = {"day": day, "title": title, "start_time": "08:15:00", "duration_minutes": 60}
    item.update(over)
    return item


# ------------------------------------------------------------------ schedule


async def test_schedule_creates_task_and_card(client):
    tag_id = await _tag(client)
    plan = await _plan(
        client,
        tag_ids=[tag_id],
        items=[_session(d(14), detail="可聊天强度", label="训练跑")],
    )
    response = await _schedule(client, plan["id"])
    assert response.status_code == 200, response.text
    detail = response.json()
    assert detail["status"] == "active"

    item = detail["items"][0]
    assert item["task_id"] is not None
    assert item["event_id"] is not None
    assert item["state"] == "scheduled"

    card = (await client.get(f"/api/events/{item['event_id']}")).json()
    assert card["kind"] == "task"
    assert card["task_id"] == item["task_id"]
    assert card["title"] == "轻松跑 3 km"
    assert card["start_at"] == f"{d(14)}T08:15:00"
    assert card["end_at"] == f"{d(14)}T09:15:00"
    assert card["tag_ids"] == [tag_id]

    task = (await client.get(f"/api/tasks/{item['task_id']}")).json()
    assert task["name"] == "轻松跑 3 km"
    assert task["notes"] == "可聊天强度"
    assert task["tag_ids"] == [tag_id]
    assert task["due_date"] == d(14)
    assert task["status"] == "todo"


async def test_item_without_time_uses_plan_default_and_60_minutes(client):
    plan = await _plan(
        client,
        default_start_time="07:00:00",
        items=[{"day": d(14), "title": "力量 A"}],
    )
    detail = (await _schedule(client, plan["id"])).json()
    card = (await client.get(f"/api/events/{detail['items'][0]['event_id']}")).json()
    assert (card["start_at"], card["end_at"]) == (f"{d(14)}T07:00:00", f"{d(14)}T08:00:00")


async def test_missing_time_is_422_and_creates_nothing(client):
    plan = await _plan(
        client, items=[_session(d(14)), {"day": d(15), "title": "力量 B"}]
    )
    untimed = next(i for i in (await _detail(client, plan["id"]))["items"] if i["start_time"] is None)
    response = await _schedule(client, plan["id"])
    assert response.status_code == 422
    assert str(untimed["id"]) in response.json()["detail"]
    assert (await client.get("/api/tasks")).json() == []
    after = await _detail(client, plan["id"])
    assert after["status"] == "draft"
    assert all(i["task_id"] is None for i in after["items"])


async def test_defaults_in_the_call_are_saved_on_the_plan(client):
    plan = await _plan(client, items=[{"day": d(14), "title": "力量 A"}])
    response = await _schedule(
        client, plan["id"], default_start_time="06:30:00", default_minutes=40
    )
    assert response.status_code == 200, response.text
    detail = response.json()
    assert detail["default_start_time"] == "06:30:00"
    assert detail["default_minutes"] == 40
    card = (await client.get(f"/api/events/{detail['items'][0]['event_id']}")).json()
    assert (card["start_at"], card["end_at"]) == (f"{d(14)}T06:30:00", f"{d(14)}T07:10:00")


async def test_schedule_is_idempotent(client):
    plan = await _plan(client, items=[_session(d(14)), _session(d(15))])
    await _schedule(client, plan["id"])
    tasks_before = len((await client.get("/api/tasks")).json())
    cards_before = len(await _events_on(client, d(14))) + len(await _events_on(client, d(15)))
    again = await _schedule(client, plan["id"])
    assert again.status_code == 200
    assert len((await client.get("/api/tasks")).json()) == tasks_before == 2
    assert len(await _events_on(client, d(14))) + len(await _events_on(client, d(15))) == cards_before


async def test_schedule_recreates_a_missing_card_only(client):
    plan = await _plan(client, items=[_session(d(14))])
    item = (await _schedule(client, plan["id"])).json()["items"][0]
    assert (await client.delete(f"/api/events/{item['event_id']}")).status_code == 204
    assert (await _detail(client, plan["id"]))["items"][0]["state"] == "planned"

    again = (await _schedule(client, plan["id"])).json()["items"][0]
    assert again["task_id"] == item["task_id"]
    assert again["state"] == "scheduled"
    # SQLite may hand the deleted row's id to the new card, so check the card
    # itself rather than that its id changed.
    cards = await _events_on(client, d(14))
    assert [(c["kind"], c["task_id"]) for c in cards] == [("task", item["task_id"])]
    assert again["event_id"] == cards[0]["id"]
    assert len((await client.get("/api/tasks")).json()) == 1


async def test_done_item_is_not_rescheduled(client):
    plan = await _plan(client, items=[_session(d(14))])
    item = (await _schedule(client, plan["id"])).json()["items"][0]
    await client.patch(f"/api/tasks/{item['task_id']}", json={"status": "done"})
    await client.delete(f"/api/events/{item['event_id']}")

    again = (await _schedule(client, plan["id"])).json()["items"][0]
    assert again["state"] == "done"
    assert again["event_id"] is None
    assert await _events_on(client, d(14)) == []


async def test_schedule_by_phase(client):
    plan = await _plan(
        client,
        phases=[
            {"name": "W01", "start_date": d(14), "end_date": d(20)},
            {"name": "W02", "start_date": d(21), "end_date": d(27)},
        ],
        items=[_session(d(14)), _session(d(21))],
    )
    first_phase = plan["phases"][0]["id"]
    detail = (await _schedule(client, plan["id"], phase_id=first_phase)).json()
    by_day = {i["day"]: i for i in detail["items"]}
    assert by_day[d(14)]["task_id"] is not None
    assert by_day[d(21)]["task_id"] is None


async def test_schedule_by_item_ids(client):
    plan = await _plan(client, items=[_session(d(14)), _session(d(15))])
    items = (await _detail(client, plan["id"]))["items"]
    detail = (await _schedule(client, plan["id"], item_ids=[items[1]["id"]])).json()
    by_id = {i["id"]: i for i in detail["items"]}
    assert by_id[items[0]["id"]]["task_id"] is None
    assert by_id[items[1]["id"]]["task_id"] is not None


async def test_schedule_scope_is_validated(client):
    plan = await _plan(
        client,
        phases=[{"name": "W01", "start_date": d(14), "end_date": d(20)}],
        items=[_session(d(14))],
    )
    other = await _plan(client, title="other", items=[_session(d(14))])
    foreign_item = (await _detail(client, other["id"]))["items"][0]["id"]
    own_item = (await _detail(client, plan["id"]))["items"][0]["id"]

    both = await _schedule(
        client, plan["id"], phase_id=plan["phases"][0]["id"], item_ids=[own_item]
    )
    assert both.status_code == 422
    assert (await _schedule(client, plan["id"], phase_id="nope")).status_code == 422
    assert (await _schedule(client, plan["id"], item_ids=[foreign_item])).status_code == 422
    assert (await client.get("/api/tasks")).json() == []


async def test_two_items_same_day_same_time_get_separate_cards(client):
    plan = await _plan(
        client,
        items=[_session(d(14), "轻松跑 3 km", sort_order=0), _session(d(14), "力量 A", sort_order=1)],
    )
    items = (await _schedule(client, plan["id"])).json()["items"]
    assert [i["title"] for i in items] == ["轻松跑 3 km", "力量 A"]
    assert len({i["task_id"] for i in items}) == 2
    assert len({i["event_id"] for i in items}) == 2
    assert sorted(e["title"] for e in await _events_on(client, d(14))) == ["力量 A", "轻松跑 3 km"]


async def test_session_crossing_midnight(client):
    plan = await _plan(client, items=[_session(d(14), start_time="23:30:00", duration_minutes=60)])
    item = (await _schedule(client, plan["id"])).json()["items"][0]
    card = (await client.get(f"/api/events/{item['event_id']}")).json()
    assert card["start_at"] == f"{d(14)}T23:30:00"
    assert card["end_at"] == f"{d(15)}T00:30:00"
    assert item["effective_day"] == d(14)
    task = (await client.get(f"/api/tasks/{item['task_id']}")).json()
    assert task["due_date"] == d(15)


async def test_schedule_empty_plan_is_a_noop(client):
    plan = await _plan(client)
    response = await _schedule(client, plan["id"])
    assert response.status_code == 200
    assert response.json()["status"] == "draft"


async def test_rest_and_skipped_items_are_not_scheduled(client):
    plan = await _plan(client, items=[_session(d(14)), {"day": d(15), "kind": "rest"}])
    session_item = next(
        i for i in (await _detail(client, plan["id"]))["items"] if i["kind"] == "session"
    )
    await client.patch(f"/api/plan-items/{session_item['id']}", json={"skipped": True})
    response = await _schedule(client, plan["id"])
    assert response.status_code == 200
    assert response.json()["status"] == "draft"
    assert (await client.get("/api/tasks")).json() == []


async def test_routine_is_materialized_before_the_card(client):
    await _active_routine(client)
    plan = await _plan(client, items=[_session(d(21))])
    await _schedule(client, plan["id"])
    titles = sorted(e["title"] for e in await _events_on(client, d(21)))
    assert titles == ["晨间", "轻松跑 3 km"]


async def test_no_active_routine_is_not_an_error(client):
    plan = await _plan(client, items=[_session(d(21))])
    assert (await _schedule(client, plan["id"])).status_code == 200
    assert [e["title"] for e in await _events_on(client, d(21))] == ["轻松跑 3 km"]


async def test_past_week_is_not_materialized(client):
    await _active_routine(client)
    plan = await _plan(client, items=[_session(d(-14))])
    await _schedule_all(client, plan["id"])
    assert [e["title"] for e in await _events_on(client, d(-14))] == ["轻松跑 3 km"]


async def test_schedule_on_done_plan_is_409(client):
    plan = await _plan(client, status="done", outcome="achieved")
    assert (await _schedule(client, plan["id"])).status_code == 409


async def test_schedule_another_users_plan_is_404(make_client, client):
    plan = await _plan(client, items=[_session(d(14))])
    other = make_client()
    signup = {"email": "plans-cal-b@example.com", "password": "password-b1", "name": "B"}
    assert (await other.post("/api/auth/signup", json=signup)).status_code == 201
    assert (await _schedule(other, plan["id"])).status_code == 404
    assert (await client.get("/api/tasks")).json() == []


# ------------------------------------------------------- after scheduling


async def _schedule_all(client, plan_id: int):
    """Place every item, past ones included — a whole-plan schedule skips the past."""
    ids = [i["id"] for i in (await _detail(client, plan_id))["items"] if i["kind"] == "session"]
    return await _schedule(client, plan_id, item_ids=ids)


async def _scheduled(client, *items, **plan_over) -> tuple[dict, list[dict]]:
    plan = await _plan(client, items=list(items), **plan_over)
    detail = (await _schedule_all(client, plan["id"])).json()
    return detail, detail["items"]


async def _item(client, plan_id: int, item_id: int) -> dict:
    return next(i for i in (await _detail(client, plan_id))["items"] if i["id"] == item_id)


async def test_editing_title_and_detail_reaches_task_and_card(client):
    plan, (item,) = await _scheduled(client, _session(d(14)))
    response = await client.patch(
        f"/api/plan-items/{item['id']}", json={"title": "轻松跑 4 km", "detail": "心率 140 以下"}
    )
    assert response.status_code == 200, response.text
    task = (await client.get(f"/api/tasks/{item['task_id']}")).json()
    assert (task["name"], task["notes"]) == ("轻松跑 4 km", "心率 140 以下")
    card = (await client.get(f"/api/events/{item['event_id']}")).json()
    assert card["title"] == "轻松跑 4 km"


async def test_editing_day_and_time_moves_the_card_and_due_date(client):
    plan, (item,) = await _scheduled(client, _session(d(14)))
    response = await client.patch(
        f"/api/plan-items/{item['id']}",
        json={"day": d(16), "start_time": "18:00:00", "duration_minutes": 30},
    )
    assert response.status_code == 200, response.text
    card = (await client.get(f"/api/events/{item['event_id']}")).json()
    assert (card["start_at"], card["end_at"]) == (f"{d(16)}T18:00:00", f"{d(16)}T18:30:00")
    task = (await client.get(f"/api/tasks/{item['task_id']}")).json()
    assert task["due_date"] == d(16)
    assert response.json()["effective_day"] == d(16)


async def test_moving_an_item_into_an_untouched_week_keeps_its_routine(client):
    await _active_routine(client)
    plan, (item,) = await _scheduled(client, _session(d(14)))
    await client.patch(f"/api/plan-items/{item['id']}", json={"day": d(28)})
    assert sorted(e["title"] for e in await _events_on(client, d(28))) == ["晨间", "轻松跑 3 km"]


async def test_card_dragged_on_calendar_changes_effective_slot_not_day(client):
    plan, (item,) = await _scheduled(client, _session(d(14)))
    moved = await client.post(
        f"/api/events/{item['event_id']}/move", json={"start_at": f"{d(15)}T07:00:00"}
    )
    assert moved.status_code == 200, moved.text
    after = await _item(client, plan["id"], item["id"])
    assert after["day"] == d(14)
    assert after["effective_day"] == d(15)
    assert after["effective_start"] == f"{d(15)}T07:00:00"


async def test_done_item_time_is_locked_but_result_is_editable(client):
    plan, (item,) = await _scheduled(client, _session(d(14)))
    await client.post(f"/api/events/{item['event_id']}/complete")
    locked = await client.patch(f"/api/plan-items/{item['id']}", json={"day": d(15)})
    assert locked.status_code == 422
    result = await client.patch(f"/api/plan-items/{item['id']}", json={"result": "21:40"})
    assert result.status_code == 200
    assert result.json()["result"] == "21:40"
    same_day = await client.patch(f"/api/plan-items/{item['id']}", json={"day": d(14)})
    assert same_day.status_code == 200


async def test_skip_lets_go(client):
    plan, (item,) = await _scheduled(client, _session(d(14)))
    response = await client.patch(f"/api/plan-items/{item['id']}", json={"skipped": True})
    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["state"], body["task_id"], body["event_id"]) == ("skipped", None, None)
    assert await _events_on(client, d(14)) == []
    task = (await client.get(f"/api/tasks/{item['task_id']}")).json()
    assert task["status"] == "archived"


async def test_unskip_returns_to_planned_and_can_be_scheduled_again(client):
    plan, (item,) = await _scheduled(client, _session(d(14)))
    await client.patch(f"/api/plan-items/{item['id']}", json={"skipped": True})
    unskipped = await client.patch(f"/api/plan-items/{item['id']}", json={"skipped": False})
    assert unskipped.json()["state"] == "planned"
    again = (await _schedule(client, plan["id"])).json()["items"][0]
    assert again["state"] == "scheduled"
    assert again["task_id"] not in (None, item["task_id"])


async def test_skip_done_item_is_422(client):
    plan, (item,) = await _scheduled(client, _session(d(14)))
    await client.post(f"/api/events/{item['event_id']}/complete")
    response = await client.patch(f"/api/plan-items/{item['id']}", json={"skipped": True})
    assert response.status_code == 422


async def test_turning_a_scheduled_session_into_rest_lets_go(client):
    plan, (item,) = await _scheduled(client, _session(d(14)))
    response = await client.patch(f"/api/plan-items/{item['id']}", json={"kind": "rest"})
    assert response.status_code == 200, response.text
    assert response.json()["state"] == "rest"
    assert await _events_on(client, d(14)) == []


async def test_delete_scheduled_item_removes_card_archives_task(client):
    plan, (item,) = await _scheduled(client, _session(d(14)))
    assert (await client.delete(f"/api/plan-items/{item['id']}")).status_code == 204
    assert await _events_on(client, d(14)) == []
    assert (await client.get(f"/api/tasks/{item['task_id']}")).json()["status"] == "archived"


async def test_delete_done_item_leaves_task_and_completed_card(client):
    plan, (item,) = await _scheduled(client, _session(d(14)))
    await client.post(f"/api/events/{item['event_id']}/complete")
    assert (await client.delete(f"/api/plan-items/{item['id']}")).status_code == 204
    card = (await client.get(f"/api/events/{item['event_id']}"))
    assert card.status_code == 200
    assert card.json()["completed_at"] is not None
    assert (await client.get(f"/api/tasks/{item['task_id']}")).json()["status"] == "done"


async def test_task_archived_elsewhere_releases_the_item(client):
    plan, (item,) = await _scheduled(client, _session(d(14)))
    await client.delete(f"/api/tasks/{item['task_id']}")
    released = await _item(client, plan["id"], item["id"])
    assert (released["state"], released["event_id"]) == ("planned", None)

    # Placing it again does not leave the released task's card behind.
    again = (await _schedule(client, plan["id"])).json()["items"][0]
    assert again["state"] == "scheduled"
    cards = await _events_on(client, d(14))
    assert [c["task_id"] for c in cards] == [again["task_id"]]


async def test_done_then_archived_still_counts_as_done(client):
    plan, (item,) = await _scheduled(client, _session(d(14)))
    await client.post(f"/api/events/{item['event_id']}/complete")
    await client.delete(f"/api/tasks/{item['task_id']}")
    assert (await _item(client, plan["id"], item["id"]))["state"] == "done"


# -------------------------------------------------------------------- shift


async def _shift(client, plan_id: int, **body):
    return await client.post(f"/api/plans/{plan_id}/shift", json=body)


async def test_shift_moves_items_cards_phases_and_end_date(client):
    plan = await _plan(
        client,
        start_date=d(-6),
        end_date=d(30),
        phases=[
            {"name": "W01", "start_date": d(-6), "end_date": d(3)},
            {"name": "W02", "start_date": d(4), "end_date": d(10)},
        ],
        items=[
            _session(d(-3), "done one"),
            _session(d(-2), "skipped one"),
            _session(d(2), "future one", start_time="18:30:00", duration_minutes=45),
            {"day": d(5), "kind": "rest"},
        ],
    )
    detail = (await _schedule_all(client, plan["id"])).json()
    by_title = {i["title"]: i for i in detail["items"]}
    await client.post(f"/api/events/{by_title['done one']['event_id']}/complete")
    await client.patch(f"/api/plan-items/{by_title['skipped one']['id']}", json={"skipped": True})

    response = await _shift(client, plan["id"], days=7)
    assert response.status_code == 200, response.text
    shifted = response.json()
    after = {i["title"] or i["kind"]: i for i in shifted["items"]}

    assert after["done one"]["day"] == d(-3)
    assert after["skipped one"]["day"] == d(-2)
    assert after["future one"]["day"] == d(9)
    assert after["rest"]["day"] == d(12)
    card = (await client.get(f"/api/events/{after['future one']['event_id']}")).json()
    assert (card["start_at"], card["end_at"]) == (f"{d(9)}T18:30:00", f"{d(9)}T19:15:00")
    task = (await client.get(f"/api/tasks/{after['future one']['task_id']}")).json()
    assert task["due_date"] == d(9)

    w01, w02 = shifted["phases"]
    assert (w01["start_date"], w01["end_date"]) == (d(-6), d(10))
    assert (w02["start_date"], w02["end_date"]) == (d(11), d(17))
    assert shifted["start_date"] == d(-6)
    assert shifted["end_date"] == d(37)


async def test_shift_from_an_earlier_day_carries_missed_items(client):
    plan, (item,) = await _scheduled(client, _session(d(-2)))
    assert (await _item(client, plan["id"], item["id"]))["state"] == "missed"
    response = await _shift(client, plan["id"], days=3, from_day=d(-2))
    assert response.status_code == 200, response.text
    moved = response.json()["items"][0]
    assert (moved["day"], moved["state"]) == (d(1), "scheduled")


async def test_shift_validates_days(client):
    plan = await _plan(client, items=[_session(d(14))])
    assert (await _shift(client, plan["id"], days=0)).status_code == 422
    assert (await _shift(client, plan["id"], days=366)).status_code == 422
    done = await _plan(client, title="done", status="done", outcome="achieved")
    assert (await _shift(client, done["id"], days=7)).status_code == 409


async def test_shift_from_a_phases_first_day_keeps_its_start(client):
    # Shifting from the day a phase starts must not move the phase's start past
    # the sessions already done in it — they would fall out of their own phase.
    plan = await _plan(
        client,
        start_date=d(0),
        phases=[
            {"name": "W01", "start_date": d(0), "end_date": d(5)},
            {"name": "W02", "start_date": d(6), "end_date": d(12)},
        ],
        items=[_session(d(0), "done today"), _session(d(2), "later")],
    )
    detail = (await _schedule(client, plan["id"])).json()
    done_item = next(i for i in detail["items"] if i["title"] == "done today")
    await client.post(f"/api/events/{done_item['event_id']}/complete")

    shifted = (await _shift(client, plan["id"], days=7, from_day=d(0))).json()
    w01, w02 = shifted["phases"]
    assert (w01["start_date"], w01["end_date"]) == (d(0), d(12))
    assert (w02["start_date"], w02["end_date"]) == (d(13), d(19))
    assert shifted["start_date"] == d(0)
    by_title = {i["title"]: i["day"] for i in shifted["items"]}
    assert by_title == {"done today": d(0), "later": d(9)}


# ------------------------------------------------------------ review fixes


async def test_editing_duration_keeps_a_dragged_card_where_it_is(client):
    plan, (item,) = await _scheduled(client, _session(d(14)))
    await client.post(f"/api/events/{item['event_id']}/move", json={"start_at": f"{d(16)}T07:00:00"})
    response = await client.patch(f"/api/plan-items/{item['id']}", json={"duration_minutes": 45})
    assert response.status_code == 200, response.text
    card = (await client.get(f"/api/events/{item['event_id']}")).json()
    assert (card["start_at"], card["end_at"]) == (f"{d(16)}T07:00:00", f"{d(16)}T07:45:00")


async def test_editing_time_keeps_a_rolled_over_card_on_its_day(client):
    plan, (item,) = await _scheduled(client, _session(d(14)))
    await client.post(f"/api/events/{item['event_id']}/move", json={"start_at": f"{d(15)}T08:15:00"})
    await client.patch(f"/api/plan-items/{item['id']}", json={"start_time": "09:00:00"})
    card = (await client.get(f"/api/events/{item['event_id']}")).json()
    assert (card["start_at"], card["end_at"]) == (f"{d(15)}T09:00:00", f"{d(15)}T10:00:00")
    task = (await client.get(f"/api/tasks/{item['task_id']}")).json()
    assert task["due_date"] == d(15)


async def test_title_edit_keeps_notes_written_on_the_task(client):
    plan, (item,) = await _scheduled(client, _session(d(14), detail="可聊天强度"))
    await client.patch(f"/api/tasks/{item['task_id']}", json={"notes": "膝盖有点紧"})
    await client.patch(f"/api/plan-items/{item['id']}", json={"title": "轻松跑 4 km"})
    task = (await client.get(f"/api/tasks/{item['task_id']}")).json()
    assert (task["name"], task["notes"]) == ("轻松跑 4 km", "膝盖有点紧")


async def test_rescheduling_a_card_less_item_moves_its_due_date(client):
    plan, (item,) = await _scheduled(client, _session(d(14)))
    await client.delete(f"/api/events/{item['event_id']}")
    await client.patch(f"/api/plan-items/{item['id']}", json={"day": d(17)})
    task = (await client.get(f"/api/tasks/{item['task_id']}")).json()
    assert task["due_date"] == d(17)


async def test_a_task_archived_elsewhere_is_not_reported_as_the_items_task(client):
    plan, (item,) = await _scheduled(client, _session(d(14)))
    await client.delete(f"/api/tasks/{item['task_id']}")
    released = await _item(client, plan["id"], item["id"])
    assert released["task_id"] is None


async def test_schedule_skips_past_sessions_unless_they_are_named(client):
    plan = await _plan(client, items=[_session(d(-3), "past"), _session(d(3), "next")])
    detail = (await _schedule(client, plan["id"])).json()
    by_title = {i["title"]: i for i in detail["items"]}
    # A card in the past would count in that week's ratios as time spent.
    assert by_title["past"]["task_id"] is None
    assert by_title["next"]["state"] == "scheduled"

    named = (await _schedule(client, plan["id"], item_ids=[by_title["past"]["id"]])).json()
    assert next(i for i in named["items"] if i["title"] == "past")["event_id"] is not None
