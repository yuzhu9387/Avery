from sqlalchemy import select

from app.models import TaskViewSettings

URL = "/api/task-view-settings"


async def _field(client, name="F", type="text"):
    r = await client.post("/api/task-fields", json={"name": name, "type": type})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def test_defaults_when_nothing_saved(client):
    r = await client.get(URL)
    assert r.status_code == 200
    d = r.json()
    assert d["active_view"] == "list" and d["status"] == "all"
    assert d["views"]["list"] == {
        "filters": [], "sort": {"key": "custom", "dir": "asc"}, "group_by": "category",
        "columns": ["start", "due"], "collapsed_groups": [],
    }
    assert d["views"]["kanban"]["card_fields"] == ["due"]
    g = d["views"]["gantt"]
    assert g["columns"] == ["due"] and g["color"] == 0 and g["scale"] == "days"
    assert g["working_days_only"] is False and g["timeline_mode"] is False
    assert g["table_collapsed"] is False
    assert d["views"]["date"] == {"filters": [], "columns": ["start", "category"]}


async def test_round_trip(client):
    fid = await _field(client)
    doc = (await client.get(URL)).json()
    doc["active_view"] = "gantt"
    doc["status"] = "ongoing"
    doc["views"]["list"]["filters"] = [
        {"field": "due", "op": "before", "value": {"kind": "exact", "date": "2026-12-25"}},
        {"field": "start", "op": "is", "value": {"kind": "relative", "value": "next_n_days", "n": 7}},
        {"field": f"cf:{fid}", "op": "contains", "value": None},
    ]
    doc["views"]["list"]["sort"] = {"key": f"cf:{fid}", "dir": "desc"}
    doc["views"]["list"]["columns"] = ["due", f"cf:{fid}"]
    doc["views"]["gantt"]["color"] = 5
    doc["views"]["gantt"]["scale"] = "weeks"
    put = await client.put(URL, json=doc)
    assert put.status_code == 200, put.text
    assert put.json() == doc
    assert (await client.get(URL)).json() == doc


async def test_unknown_key_rejected(client):
    doc = (await client.get(URL)).json()
    assert (await client.put(URL, json={**doc, "bogus": 1})).status_code == 422
    doc["views"]["list"]["nope"] = 1
    assert (await client.put(URL, json=doc)).status_code == 422


def _with_date(value):
    doc_filters = [{"field": "due", "op": "is", "value": value}]
    return {"views": {"list": {"filters": doc_filters}}}


async def test_relative_n_rules(client):
    rel = lambda **kw: {"kind": "relative", **kw}  # noqa: E731
    bad = [
        rel(value="next_n_days"),
        rel(value="past_n_days"),
        rel(value="today", n=3),
        rel(value="next_n_days", n=366),
        rel(value="next_n_days", n=0),
        rel(value="someday"),
    ]
    for v in bad:
        r = await client.put(URL, json=_with_date(v))
        assert r.status_code == 422, (v, r.text)
    for v in (rel(value="today"), rel(value="past_n_days", n=365), rel(value="next_month")):
        r = await client.put(URL, json=_with_date(v))
        assert r.status_code == 200, (v, r.text)


async def test_unknown_operator_rejected(client):
    body = {"views": {"list": {"filters": [{"field": "due", "op": "like", "value": 1}]}}}
    assert (await client.put(URL, json=body)).status_code == 422
    body = {"views": {"list": {"filters": [{"field": "nope", "op": "is"}]}}}
    assert (await client.put(URL, json=body)).status_code == 422


async def test_hidden_field_references_pruned_on_read(client):
    keep = await _field(client, "keep")
    gone = await _field(client, "gone")
    ref = f"cf:{gone}"
    keepref = f"cf:{keep}"
    filt = [{"field": ref, "op": "empty"}, {"field": keepref, "op": "empty"},
            {"field": "due", "op": "empty"}]
    body = {
        "views": {
            "list": {"filters": filt, "sort": {"key": ref, "dir": "desc"}, "group_by": ref,
                     "columns": ["due", ref, keepref]},
            "kanban": {"filters": filt, "sort": {"key": ref}, "group_by": ref,
                       "card_fields": [ref, "due"]},
            "gantt": {"filters": filt, "sort": {"key": keepref}, "group_by": "due",
                      "columns": [ref]},
            "date": {"filters": filt, "columns": [ref, "category", keepref]},
        }
    }
    assert (await client.put(URL, json=body)).status_code == 200
    assert (await client.patch(f"/api/task-fields/{gone}", json={"hidden": True})).status_code == 200
    d = (await client.get(URL)).json()
    expect_filters = [{"field": keepref, "op": "empty", "value": None},
                      {"field": "due", "op": "empty", "value": None}]
    v = d["views"]
    assert v["list"]["filters"] == expect_filters
    assert v["list"]["sort"]["key"] == "custom"
    assert v["list"]["group_by"] == "category"
    assert v["list"]["columns"] == ["due", keepref]
    assert v["kanban"]["filters"] == expect_filters
    assert v["kanban"]["sort"]["key"] == "custom" and v["kanban"]["group_by"] == "category"
    assert v["kanban"]["card_fields"] == ["due"]
    assert v["gantt"]["sort"]["key"] == keepref and v["gantt"]["group_by"] == "due"
    assert v["gantt"]["columns"] == []
    assert v["date"]["filters"] == expect_filters
    assert v["date"]["columns"] == ["category", keepref]


async def test_nonexistent_field_reference_pruned_on_put_response(client):
    body = {"views": {"list": {"filters": [{"field": "cf:99999", "op": "empty"}],
                               "group_by": "cf:99999"}}}
    r = await client.put(URL, json=body)
    assert r.status_code == 200
    assert r.json()["views"]["list"]["filters"] == []
    assert r.json()["views"]["list"]["group_by"] == "category"


async def test_last_put_wins(client, session):
    a = (await client.get(URL)).json()
    b = (await client.get(URL)).json()
    a["active_view"] = "kanban"
    b["active_view"] = "date"
    b["status"] = "completed"
    assert (await client.put(URL, json=a)).status_code == 200
    assert (await client.put(URL, json=b)).status_code == 200
    d = (await client.get(URL)).json()
    assert d == b
    assert len((await session.scalars(select(TaskViewSettings))).all()) == 1


async def test_stale_stored_shape_falls_back_to_defaults(client, session):
    await client.put(URL, json={"active_view": "gantt"})
    row = (await session.scalars(select(TaskViewSettings))).one()
    row.settings = {"active_view": "timeline", "legacy": True}
    await session.commit()
    r = await client.get(URL)
    assert r.status_code == 200
    assert r.json()["active_view"] == "list"


async def test_date_view_saved_before_columns_gets_default_columns(client, session):
    """Settings saved before the Date view had columns read back with the default
    ones, keeping everything else that was saved."""
    await client.put(URL, json={"active_view": "date"})
    row = (await session.scalars(select(TaskViewSettings))).one()
    stored = dict(row.settings)
    stored["views"] = {**stored["views"], "date": {"filters": [{"field": "due", "op": "empty"}]}}
    row.settings = stored
    await session.commit()
    d = (await client.get(URL)).json()
    assert d["active_view"] == "date"
    assert d["views"]["date"] == {
        "filters": [{"field": "due", "op": "empty", "value": None}],
        "columns": ["start", "category"],
    }


async def test_defaults_are_not_shared_between_instances():
    from app.schemas.task_view_settings import TaskViewSettingsDoc

    a, b = TaskViewSettingsDoc(), TaskViewSettingsDoc()
    a.views.list.columns.append("id")
    assert b.views.list.columns == ["start", "due"]


async def test_malformed_date_value_is_422_not_500(client):
    bad = [
        {"kind": []},
        {"kind": {"a": 1}},
        {"kind": "weekly"},
        {"kind": "exact", "date": "not-a-date"},
    ]
    for v in bad:
        r = await client.put(URL, json=_with_date(v))
        assert r.status_code == 422, (v, r.status_code, r.text[:200])
