TYPES = ["text", "number", "date", "single_select", "multi_select", "checkbox"]


async def _mk(client, name="F", type="single_select", options=None):
    body = {"name": name, "type": type}
    if options is not None:
        body["options"] = options
    return await client.post("/api/task-fields", json=body)


async def test_create_each_type(client):
    for i, t in enumerate(TYPES):
        r = await _mk(client, name=f"f{i}", type=t)
        assert r.status_code == 201, r.text
        assert r.json()["type"] == t
        assert r.json()["hidden"] is False
        assert r.json()["options"] == []
    r = await _mk(
        client, "sel", "multi_select",
        [{"name": "b", "color": 3}, {"name": "a"}, {"name": "c"}],
    )
    assert r.status_code == 201
    opts = r.json()["options"]
    assert [o["name"] for o in opts] == ["b", "a", "c"]
    assert opts[0]["color"] == 3 and opts[1]["color"] == 0
    assert all(o["id"] and o["hidden"] is False for o in opts)
    assert len({o["id"] for o in opts}) == 3
    listed = (await client.get("/api/task-fields")).json()
    assert [f["name"] for f in listed] == [f"f{i}" for i in range(6)] + ["sel"]
    assert [f["sort_order"] for f in listed] == sorted(f["sort_order"] for f in listed)


async def test_options_rejected_on_non_select(client):
    r = await _mk(client, "t", "text", [{"name": "x"}])
    assert r.status_code == 422


async def test_more_than_100_options_rejected(client):
    ok = await _mk(client, "ok", "single_select", [{"name": f"o{i}"} for i in range(100)])
    assert ok.status_code == 201
    r = await _mk(client, "big", "single_select", [{"name": f"o{i}"} for i in range(101)])
    assert r.status_code == 422


async def test_duplicate_visible_field_name_conflicts(client):
    first = (await _mk(client, "Dup", "text")).json()
    assert (await _mk(client, "Dup", "number")).status_code == 409
    r = await client.patch(f"/api/task-fields/{first['id']}", json={"hidden": True})
    assert r.status_code == 200 and r.json()["hidden"] is True
    assert (await _mk(client, "Dup", "number")).status_code == 201


async def test_rename_to_existing_name_conflicts(client):
    await _mk(client, "A", "text")
    b = (await _mk(client, "B", "text")).json()
    r = await client.patch(f"/api/task-fields/{b['id']}", json={"name": "A"})
    assert r.status_code == 409


async def test_duplicate_option_names_rejected(client):
    r = await _mk(client, "d", "single_select", [{"name": "x"}, {"name": "x"}])
    assert r.status_code == 422


async def test_patch_cannot_change_type(client):
    f = (await _mk(client, "T", "text")).json()
    r = await client.patch(f"/api/task-fields/{f['id']}", json={"type": "number"})
    assert r.status_code == 422


async def test_patch_rejects_explicit_null(client):
    f = (await _mk(client, "T", "text")).json()
    for key in ("name", "sort_order", "hidden", "options"):
        r = await client.patch(f"/api/task-fields/{f['id']}", json={key: None})
        assert r.status_code == 422, key


async def test_patch_can_add_rename_recolour_reorder_hide_options(client):
    f = (await _mk(client, "S", "single_select", [{"name": "a"}, {"name": "b"}])).json()
    a, b = f["options"]
    r = await client.patch(
        f"/api/task-fields/{f['id']}",
        json={
            "name": "S2",
            "sort_order": 42.5,
            "options": [
                {"id": b["id"], "name": "b", "color": 5},
                {"id": a["id"], "name": "A!", "color": 0, "hidden": True},
                {"name": "new", "color": 2},
            ],
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["name"] == "S2" and body["sort_order"] == 42.5
    o = body["options"]
    assert [x["name"] for x in o] == ["b", "A!", "new"]
    assert o[0]["id"] == b["id"] and o[0]["color"] == 5
    assert o[1]["id"] == a["id"] and o[1]["hidden"] is True
    assert o[2]["id"] not in (a["id"], b["id"])
    again = (await client.get("/api/task-fields")).json()[0]
    assert again["options"] == o


async def test_patch_dropping_an_option_is_rejected(client):
    f = (await _mk(client, "S", "single_select", [{"name": "a"}, {"name": "b"}])).json()
    r = await client.patch(
        f"/api/task-fields/{f['id']}",
        json={"options": [{"id": f["options"][0]["id"], "name": "a"}]},
    )
    assert r.status_code == 422
    assert (await client.get("/api/task-fields")).json()[0]["options"] == f["options"]


async def test_patch_unknown_option_id_rejected(client):
    f = (await _mk(client, "S", "single_select", [{"name": "a"}])).json()
    r = await client.patch(
        f"/api/task-fields/{f['id']}",
        json={"options": [{"id": f["options"][0]["id"], "name": "a"}, {"id": "zzz", "name": "n"}]},
    )
    assert r.status_code == 422


async def test_patch_options_on_non_select_rejected(client):
    f = (await _mk(client, "T", "text")).json()
    r = await client.patch(f"/api/task-fields/{f['id']}", json={"options": [{"name": "x"}]})
    assert r.status_code == 422


async def test_hidden_option_id_is_never_reused(client):
    f = (await _mk(client, "S", "single_select", [{"name": "a"}])).json()
    o1 = f["options"][0]
    for _ in range(20):
        cur = (await client.get("/api/task-fields")).json()[0]["options"]
        hidden = [{**o, "hidden": True} for o in cur]
        r = await client.patch(
            f"/api/task-fields/{f['id']}",
            json={"options": hidden + [{"name": f"n{len(cur)}"}]},
        )
        assert r.status_code == 200, r.text
    ids = [o["id"] for o in r.json()["options"]]
    assert len(ids) == len(set(ids)) == 21 and ids[0] == o1["id"]


async def test_hidden_options_do_not_count_for_name_uniqueness(client):
    f = (await _mk(client, "S", "single_select", [{"name": "a"}])).json()
    o = f["options"][0]
    r = await client.patch(
        f"/api/task-fields/{f['id']}",
        json={"options": [{"id": o["id"], "name": "a", "hidden": True}, {"name": "a"}]},
    )
    assert r.status_code == 200


async def test_no_delete_route(client):
    f = (await _mk(client, "T", "text")).json()
    assert (await client.delete(f"/api/task-fields/{f['id']}")).status_code == 405


async def test_patch_missing_field_404(client):
    assert (await client.patch("/api/task-fields/9999", json={"name": "x"})).status_code == 404
