"""Task-board schema: the migration's backfill SQL and the updated_at bump.

The migration file is loaded by path so the SQL under test is the exact SQL that
runs against the real database, not a copy that could drift.
"""

import importlib.util
from datetime import datetime
from pathlib import Path

from sqlalchemy import select, text, update

from app.models import Task, User

VERSIONS = Path(__file__).resolve().parent.parent / "alembic" / "versions"
LONG_AGO = datetime(2020, 1, 1, 12, 0, 0)


def _load_migration():
    path = next(VERSIONS.glob("*_task_board.py"))
    spec = importlib.util.spec_from_file_location("task_board_migration", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


async def _user(session, email: str) -> int:
    user = User(email=email, name=email, password_hash="x")
    session.add(user)
    await session.flush()
    return user.id


async def _task(session, user_id, name, created_at, completed_at=None) -> Task:
    task = Task(
        user_id=user_id, name=name, created_at=created_at, completed_at=completed_at
    )
    session.add(task)
    await session.flush()
    return task


async def test_sort_order_backfill_numbers_each_users_tasks_by_creation(session):
    a = await _user(session, "a@example.com")
    b = await _user(session, "b@example.com")
    t1, t2, t3 = (datetime(2026, 1, d) for d in (1, 2, 3))
    # Inserted out of creation order on purpose.
    await _task(session, a, "a3", t3)
    await _task(session, a, "a1", t1)
    await _task(session, a, "a2", t2)
    await _task(session, b, "b1", t2)
    # Equal created_at -> id breaks the tie.
    tie_first = await _task(session, a, "tie1", datetime(2026, 2, 1))
    tie_second = await _task(session, a, "tie2", datetime(2026, 2, 1))
    await session.commit()

    await session.execute(text(_load_migration().BACKFILL_SORT_ORDER_SQL))
    await session.commit()
    session.expire_all()  # the raw UPDATE bypassed the identity map

    rows = {
        t.name: t.sort_order
        for t in (await session.execute(select(Task))).scalars().all()
    }
    assert [rows[n] for n in ("a1", "a2", "a3")] == [1.0, 2.0, 3.0]
    assert rows["tie1"] == 4.0 and rows["tie2"] == 5.0
    assert rows["b1"] == 1.0
    assert tie_first.id < tie_second.id


async def test_updated_at_backfill_takes_the_later_of_created_and_completed(session):
    u = await _user(session, "a@example.com")
    created = datetime(2026, 1, 1, 9)
    completed = datetime(2026, 1, 5, 9)
    open_task = await _task(session, u, "open", created)
    done_task = await _task(session, u, "done", created, completed_at=completed)
    await session.commit()
    await session.execute(update(Task).values(updated_at=LONG_AGO))
    await session.commit()

    await session.execute(text(_load_migration().BACKFILL_UPDATED_AT_SQL))
    await session.commit()
    await session.refresh(open_task)
    await session.refresh(done_task)

    assert open_task.updated_at == created
    assert done_task.updated_at == completed


async def _age_task(session, task_id: int) -> None:
    await session.execute(
        update(Task).where(Task.id == task_id).values(updated_at=LONG_AGO)
    )
    await session.commit()


async def test_renaming_a_task_bumps_updated_at(client, session):
    t = (await client.post("/api/tasks", json={"name": "a"})).json()
    assert "updated_at" in t
    await _age_task(session, t["id"])
    r = (await client.patch(f"/api/tasks/{t['id']}", json={"name": "b"})).json()
    assert datetime.fromisoformat(r["updated_at"]) > LONG_AGO


async def test_completing_a_linked_event_leaves_its_task_untouched(client, session):
    """Tasks and events are peers: finishing time spent on a task is not editing the
    task, so its updated_at (the board's "modified") must not move."""
    task = (await client.post("/api/tasks", json={"name": "Form"})).json()
    event = (
        await client.post(
            "/api/events",
            json={
                "title": "work on it",
                "task_id": task["id"],
                "start_at": "2026-08-03T09:00:00",
                "end_at": "2026-08-03T10:00:00",
            },
        )
    ).json()
    await _age_task(session, task["id"])

    r = await client.post(f"/api/events/{event['id']}/complete")
    assert r.status_code == 200, r.text

    after = next(t for t in (await client.get("/api/tasks")).json() if t["id"] == task["id"])
    assert after["status"] == "todo"
    assert datetime.fromisoformat(after["updated_at"]) == LONG_AGO


async def test_archiving_a_task_bumps_updated_at(client, session):
    t = (await client.post("/api/tasks", json={"name": "a"})).json()
    await _age_task(session, t["id"])
    r = await client.delete(f"/api/tasks/{t['id']}")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "archived"
    assert datetime.fromisoformat(r.json()["updated_at"]) > LONG_AGO


async def test_moving_a_task_bumps_the_moved_tasks_updated_at(client, session):
    a = (await client.post("/api/tasks", json={"name": "a"})).json()
    b = (await client.post("/api/tasks", json={"name": "b"})).json()
    await _age_task(session, a["id"])
    await _age_task(session, b["id"])
    r = await client.post(f"/api/tasks/{a['id']}/move", json={"after_id": b["id"]})
    assert r.status_code == 200, r.text
    assert datetime.fromisoformat(r.json()["updated_at"]) > LONG_AGO
