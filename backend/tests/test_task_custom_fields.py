async def _field(client, name, type_, options=None):
    body = {"name": name, "type": type_}
    if options is not None:
        body["options"] = options
    r = await client.post("/api/task-fields", json=body)
    assert r.status_code == 201, r.text
    return r.json()


async def _task(client, **extra):
    r = await client.post("/api/tasks", json={"name": "t", **extra})
    assert r.status_code == 201, r.text
    return r.json()


async def _patch(client, task_id, cf):
    return await client.patch(f"/api/tasks/{task_id}", json={"custom_fields": cf})


async def test_set_and_read_each_type(client):
    txt = await _field(client, "T", "text")
    num = await _field(client, "N", "number")
    dt = await _field(client, "D", "date")
    one = await _field(client, "S", "single_select", [{"name": "a"}, {"name": "b"}])
    many = await _field(client, "M", "multi_select", [{"name": "x"}, {"name": "y"}])
    chk = await _field(client, "C", "checkbox")
    task = await _task(client)
    assert task["custom_fields"] == {}
    cf = {
        str(txt["id"]): "hello",
        str(num["id"]): 3.5,
        str(dt["id"]): "2026-12-01",
        str(one["id"]): one["options"][1]["id"],
        str(many["id"]): [o["id"] for o in many["options"]],
        str(chk["id"]): True,
    }
    r = await _patch(client, task["id"], cf)
    assert r.status_code == 200, r.text
    assert r.json()["custom_fields"] == cf
    assert (await client.get(f"/api/tasks/{task['id']}")).json()["custom_fields"] == cf


async def test_create_with_custom_fields(client):
    f = await _field(client, "N", "number")
    task = await _task(client, custom_fields={str(f["id"]): 7})
    assert task["custom_fields"] == {str(f["id"]): 7}
    r = await client.post("/api/tasks", json={"name": "x", "custom_fields": {"999999": 1}})
    assert r.status_code == 422


async def test_merge_leaves_unmentioned_keys(client):
    a = await _field(client, "A", "text")
    b = await _field(client, "B", "text")
    task = await _task(client, custom_fields={str(a["id"]): "one"})
    r = await _patch(client, task["id"], {str(b["id"]): "two"})
    assert r.json()["custom_fields"] == {str(a["id"]): "one", str(b["id"]): "two"}
    r = await client.patch(f"/api/tasks/{task['id']}", json={"name": "renamed"})
    assert r.json()["custom_fields"] == {str(a["id"]): "one", str(b["id"]): "two"}


async def test_null_clears_a_key(client):
    a = await _field(client, "A", "text")
    task = await _task(client, custom_fields={str(a["id"]): "one"})
    r = await _patch(client, task["id"], {str(a["id"]): None})
    assert r.status_code == 200 and r.json()["custom_fields"] == {}


async def test_top_level_null_rejected(client):
    task = await _task(client)
    r = await client.patch(f"/api/tasks/{task['id']}", json={"custom_fields": None})
    assert r.status_code == 422


async def test_checkbox_false_clears(client):
    c = await _field(client, "C", "checkbox")
    task = await _task(client, custom_fields={str(c["id"]): True})
    r = await _patch(client, task["id"], {str(c["id"]): False})
    assert r.json()["custom_fields"] == {}
    r = await _task(client, custom_fields={str(c["id"]): False})
    assert r["custom_fields"] == {}


async def test_wrong_type_rejected(client):
    num = await _field(client, "N", "number")
    dt = await _field(client, "D", "date")
    txt = await _field(client, "T", "text")
    chk = await _field(client, "C", "checkbox")
    one = await _field(client, "S", "single_select", [{"name": "a"}])
    many = await _field(client, "M", "multi_select", [{"name": "a"}])
    task = await _task(client)
    bad = [
        (num, "5"), (num, True), (num, [1]),
        (dt, "2026-13-01"), (dt, "2026-1-1"), (dt, 20261201),
        (txt, 5), (txt, ["a"]),
        (chk, "yes"), (chk, 1),
        (one, "nope"), (one, 3), (one, [one["options"][0]["id"]]),
        (many, many["options"][0]["id"]), (many, ["nope"]),
    ]
    for field, value in bad:
        r = await _patch(client, task["id"], {str(field["id"]): value})
        assert r.status_code == 422, (field["type"], value, r.text)
    assert (await client.get(f"/api/tasks/{task['id']}")).json()["custom_fields"] == {}


async def test_text_over_2000_rejected(client):
    t = await _field(client, "T", "text")
    task = await _task(client)
    assert (await _patch(client, task["id"], {str(t["id"]): "x" * 2000})).status_code == 200
    assert (await _patch(client, task["id"], {str(t["id"]): "x" * 2001})).status_code == 422


async def test_unknown_or_hidden_field_rejected(client):
    t = await _field(client, "T", "text")
    task = await _task(client)
    assert (await _patch(client, task["id"], {"999999": "x"})).status_code == 422
    assert (await _patch(client, task["id"], {"abc": "x"})).status_code == 422
    assert (await _patch(client, task["id"], {"": "x"})).status_code == 422
    await client.patch(f"/api/task-fields/{t['id']}", json={"hidden": True})
    assert (await _patch(client, task["id"], {str(t["id"]): "x"})).status_code == 422


async def test_hidden_option_cannot_be_newly_set_but_existing_value_survives(client):
    t = await _field(client, "T", "text")
    one = await _field(client, "S", "single_select", [{"name": "a"}, {"name": "b"}])
    many = await _field(client, "M", "multi_select", [{"name": "a"}, {"name": "b"}])
    oa, ob = one["options"][0]["id"], one["options"][1]["id"]
    ma, mb = many["options"][0]["id"], many["options"][1]["id"]
    task = await _task(client, custom_fields={str(one["id"]): oa, str(many["id"]): [ma, mb]})
    opts = [dict(o) for o in one["options"]]
    opts[0]["hidden"] = True
    mopts = [dict(o) for o in many["options"]]
    mopts[0]["hidden"] = True
    assert (await client.patch(f"/api/task-fields/{one['id']}", json={"options": opts})).status_code == 200
    assert (await client.patch(f"/api/task-fields/{many['id']}", json={"options": mopts})).status_code == 200
    r = await _patch(client, task["id"], {str(t["id"]): "x"})
    assert r.status_code == 200
    assert r.json()["custom_fields"][str(one["id"])] == oa
    assert r.json()["custom_fields"][str(many["id"])] == [ma, mb]
    other = await _task(client)
    assert (await _patch(client, other["id"], {str(one["id"]): oa})).status_code == 422
    assert (await _patch(client, other["id"], {str(many["id"]): [ma]})).status_code == 422
    assert (await _patch(client, other["id"], {str(one["id"]): ob})).status_code == 200


async def test_multi_select_empty_or_duplicate_rejected(client):
    m = await _field(client, "M", "multi_select", [{"name": "a"}, {"name": "b"}])
    a = m["options"][0]["id"]
    task = await _task(client)
    assert (await _patch(client, task["id"], {str(m["id"]): []})).status_code == 422
    assert (await _patch(client, task["id"], {str(m["id"]): [a, a]})).status_code == 422


async def test_hiding_a_field_keeps_task_values(client):
    t = await _field(client, "T", "text")
    task = await _task(client, custom_fields={str(t["id"]): "keep"})
    await client.patch(f"/api/task-fields/{t['id']}", json={"hidden": True})
    got = (await client.get(f"/api/tasks/{task['id']}")).json()
    assert got["custom_fields"] == {str(t["id"]): "keep"}
    r = await client.patch(f"/api/tasks/{task['id']}", json={"name": "z"})
    assert r.json()["custom_fields"] == {str(t["id"]): "keep"}
    await client.patch(f"/api/task-fields/{t['id']}", json={"hidden": False})
    got = (await client.get(f"/api/tasks/{task['id']}")).json()
    assert got["custom_fields"] == {str(t["id"]): "keep"}


async def test_date_must_be_canonical_yyyy_mm_dd(client):
    d = await _field(client, "D", "date")
    task = await _task(client)
    for bad in ["2026-W49-2", "20261201", "2026-12-1", "٢٠٢٦-١٢-٠١", " 2026-12-01"]:
        r = await _patch(client, task["id"], {str(d["id"]): bad})
        assert r.status_code == 422, (bad, r.text)


async def test_empty_text_clears_the_key(client):
    t = await _field(client, "T", "text")
    task = await _task(client, custom_fields={str(t["id"]): "x"})
    r = await _patch(client, task["id"], {str(t["id"]): ""})
    assert r.status_code == 200 and r.json()["custom_fields"] == {}
    created = await _task(client, custom_fields={str(t["id"]): ""})
    assert created["custom_fields"] == {}
    r = await _patch(client, task["id"], {str(t["id"]): "  "})
    assert r.json()["custom_fields"] == {str(t["id"]): "  "}
