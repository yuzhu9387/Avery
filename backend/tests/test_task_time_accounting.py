"""Timed tasks are time: they count toward ratios, the month heat map and their own
stats. The week payload carries the week's tasks (and today's overdue ones)."""

from datetime import date, timedelta

EVAL = "/api/analytics/evaluate"
RULE_BODY = {
    "name": "one group", "tolerance": 0.2, "exclude_tag_ids": [],
    "groups": [{"key": "A", "label": "Admin", "ratio": 1, "tag_ids": [1]}],
}


async def _setup_rule(client):
    await client.post("/api/tags", json={"name": "Admin", "color": "#888888"})
    await client.post("/api/rules", json=RULE_BODY)


async def _task(client, **body):
    resp = await client.post("/api/tasks", json={"name": "Form", **body})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _evaluate(client, start="2026-12-01T00:00:00", end="2026-12-08T00:00:00"):
    resp = await client.post(EVAL, json={"period_start": start, "period_end": end})
    assert resp.status_code == 200, resp.text
    return resp.json()["metrics"]


async def test_timed_task_counts_toward_ratios_with_its_tags(client):
    await _setup_rule(client)
    await _task(client, planned_date="2026-12-03", planned_time="09:00:00", est_minutes=90, tag_ids=[1])
    metrics = await _evaluate(client)
    assert metrics["total_minutes"] == 90
    assert metrics["minutes_by_primary_tag"] == {"1": 90}


async def test_untimed_task_does_not_count(client):
    await _setup_rule(client)
    await _task(client, planned_date="2026-12-03", tag_ids=[1])
    await _task(client, name="loose", tag_ids=[1])
    assert (await _evaluate(client))["total_minutes"] == 0


async def test_done_and_default_length_timed_task_still_counts_30_minutes(client):
    await _setup_rule(client)
    await _task(client, planned_date="2026-12-03", planned_time="09:00:00", status="done", tag_ids=[1])
    assert (await _evaluate(client))["total_minutes"] == 30


async def test_midnight_crossing_task_splits_across_days_in_month(client):
    await _task(client, planned_date="2026-12-03", planned_time="23:30:00", est_minutes=60)
    days = {d["date"]: d for d in (await client.get("/api/months/2026-12")).json()["days"]}
    assert days["2026-12-03"]["total_minutes"] == 30
    assert days["2026-12-04"]["total_minutes"] == 30
    assert days["2026-12-03"]["event_count"] == 1


async def test_event_and_task_with_same_id_both_count_and_overlap_once(client):
    await _setup_rule(client)
    task = await _task(client, planned_date="2026-12-03", planned_time="09:00:00", est_minutes=60, tag_ids=[1])
    event = (await client.post("/api/events", json={
        "title": "Meeting", "start_at": "2026-12-03T09:00:00", "end_at": "2026-12-03T10:00:00", "tag_ids": [1],
    })).json()
    metrics = await _evaluate(client)
    assert metrics["total_minutes"] == 120
    assert len(metrics["overlaps"]) == 1
    assert sorted(metrics["overlaps"][0]) == sorted([event["id"], -task["id"]])


async def test_task_stats_are_its_own_timed_window_only(client):
    """Events carry no task link, so an event at another time never counts here."""
    today = date.today()
    task = await _task(client, planned_date=today.isoformat(), planned_time="00:00:00", est_minutes=45)
    await client.post("/api/events", json={
        "title": "Work on it",
        "start_at": f"{today.isoformat()}T13:00:00", "end_at": f"{today.isoformat()}T14:00:00",
    })
    stats = (await client.get(f"/api/tasks/{task['id']}/stats")).json()
    assert stats["minutes_all_time"] == 45
    assert stats["minutes_this_week"] == 45


# ------------------------------------------------------------------ week payload


def _monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


async def _week(client, monday: date):
    return (await client.get(f"/api/weeks/{monday.isoformat()}")).json()


async def test_week_payload_lists_planned_tasks(client):
    monday = _monday(date.today()) + timedelta(days=7)  # next week: no overdue in play
    inside = await _task(client, name="inside", planned_date=(monday + timedelta(days=2)).isoformat())
    await _task(client, name="next week", planned_date=(monday + timedelta(days=7)).isoformat())
    await _task(client, name="loose")
    names = [t["name"] for t in (await _week(client, monday))["tasks"]]
    assert names == ["inside"]
    assert inside["id"] in [t["id"] for t in (await _week(client, monday))["tasks"]]


async def test_current_week_carries_overdue_tasks_once(client):
    today = date.today()
    late = await _task(client, name="late", planned_date=(today - timedelta(days=10)).isoformat())
    tasks = (await _week(client, _monday(today)))["tasks"]
    assert [t["id"] for t in tasks].count(late["id"]) == 1


async def test_past_week_has_no_overdue_tasks(client):
    today = date.today()
    await _task(client, name="late", planned_date=(today - timedelta(days=30)).isoformat())
    past_monday = _monday(today) - timedelta(days=7)
    assert (await _week(client, past_monday))["tasks"] == []


async def test_task_finished_late_is_in_the_week_it_was_finished(client):
    today = date.today()
    task = await _task(client, name="late", planned_date=(today - timedelta(days=14)).isoformat())
    await client.patch(f"/api/tasks/{task['id']}", json={"status": "done"})
    assert [t["id"] for t in (await _week(client, _monday(today)))["tasks"]] == [task["id"]]


async def test_archived_timed_task_stops_counting(client):
    """Archive is how a to-do that turned out not to matter is removed; its slot is no
    longer drawn anywhere, so it must not keep inflating totals nobody can trace."""
    await _setup_rule(client)
    task = await _task(client, planned_date="2026-12-03", planned_time="09:00:00", est_minutes=180, tag_ids=[1])
    await client.delete(f"/api/tasks/{task['id']}")
    assert (await _evaluate(client))["total_minutes"] == 0
    days = {d["date"]: d for d in (await client.get("/api/months/2026-12")).json()["days"]}
    assert days["2026-12-03"]["total_minutes"] == 0
