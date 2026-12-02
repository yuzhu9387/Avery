"""Manual (drag) task order is server data: Task.sort_order, set by create and `move`."""


async def _make(client, name, **extra) -> int:
    r = await client.post("/api/tasks", json={"name": name, **extra})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _order(client) -> list[int]:
    return [t["id"] for t in (await client.get("/api/tasks")).json()]


async def _sort_orders(client) -> dict[int, float]:
    return {t["id"]: t["sort_order"] for t in (await client.get("/api/tasks")).json()}


async def test_new_tasks_append_in_creation_order(client):
    ids = [await _make(client, n) for n in "abc"]
    assert await _order(client) == ids


async def test_move_between_two_neighbours(client):
    a, b, c, d = [await _make(client, n) for n in "abcd"]
    r = await client.post(f"/api/tasks/{d}/move", json={"after_id": a, "before_id": b})
    assert r.status_code == 200, r.text
    assert r.json()["id"] == d
    assert await _order(client) == [a, d, b, c]


async def test_move_with_only_after_goes_directly_after_it(client):
    a, b, c = [await _make(client, n) for n in "abc"]
    r = await client.post(f"/api/tasks/{a}/move", json={"after_id": b})
    assert r.status_code == 200, r.text
    assert await _order(client) == [b, a, c]


async def test_move_with_only_after_the_last_task_goes_to_the_end(client):
    a, b, c = [await _make(client, n) for n in "abc"]
    await client.post(f"/api/tasks/{a}/move", json={"after_id": c})
    assert await _order(client) == [b, c, a]


async def test_move_with_only_before_goes_directly_before_it(client):
    a, b, c = [await _make(client, n) for n in "abc"]
    r = await client.post(f"/api/tasks/{c}/move", json={"before_id": a})
    assert r.status_code == 200, r.text
    assert await _order(client) == [c, a, b]


async def test_repeated_inserts_at_one_spot_renumber_and_keep_order(client):
    a = await _make(client, "a")
    b = await _make(client, "b")
    moved = []
    for i in range(60):
        t = await _make(client, f"m{i}")
        # Always squeeze into the gap right after `a`: each insert halves it.
        successor = moved[-1] if moved else b
        r = await client.post(f"/api/tasks/{t}/move", json={"after_id": a, "before_id": successor})
        assert r.status_code == 200, r.text
        moved.append(t)
    assert await _order(client) == [a, *reversed(moved), b]
    orders = list((await _sort_orders(client)).values())
    assert len(set(orders)) == len(orders)


async def test_move_with_missing_neighbour_is_404_and_changes_nothing(client):
    a, b = await _make(client, "a"), await _make(client, "b")
    before = await _sort_orders(client)
    for body in ({"after_id": 99999}, {"before_id": 99999}, {"after_id": a, "before_id": 99999}):
        r = await client.post(f"/api/tasks/{b}/move", json=body)
        assert r.status_code == 404
        assert r.json()["detail"] == "task 99999 not found"
    assert await _sort_orders(client) == before


async def test_move_requires_a_neighbour_and_not_itself(client):
    a, b = await _make(client, "a"), await _make(client, "b")
    assert (await client.post(f"/api/tasks/{a}/move", json={})).status_code == 422
    assert (await client.post(f"/api/tasks/{a}/move", json={"after_id": a})).status_code == 422
    assert (await client.post(f"/api/tasks/{a}/move", json={"before_id": a})).status_code == 422
    assert (
        await client.post(f"/api/tasks/{a}/move", json={"after_id": b, "before_id": a})
    ).status_code == 422


async def test_move_unknown_task_is_404(client):
    a = await _make(client, "a")
    r = await client.post("/api/tasks/99999/move", json={"after_id": a})
    assert r.status_code == 404


async def test_create_after_id_places_the_task_after_it(client):
    a, b, c = [await _make(client, n) for n in "abc"]
    d = await _make(client, "d", after_id=a)
    assert await _order(client) == [a, d, b, c]


async def test_create_with_missing_after_id_is_404_and_creates_nothing(client):
    a = await _make(client, "a")
    r = await client.post("/api/tasks", json={"name": "x", "after_id": 99999})
    assert r.status_code == 404
    assert await _order(client) == [a]
