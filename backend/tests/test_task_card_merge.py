"""A task card's title, notes and completion are its Task's.

Spec: docs/superpowers/specs/2026-12-01-task-card-merge-design.md. The card is the
task's placement on the calendar; everything about *what* the to-do is lives on the
task, so the two cannot disagree. Tags deliberately stay on the card (they record
what the logged time counted as).
"""


import pytest


async def _card(client, title: str = "Run") -> dict:
    resp = await client.post(
        "/api/events",
        json={
            "title": title,
            "kind": "task",
            "start_at": "2026-08-03T09:00:00",
            "end_at": "2026-08-03T10:00:00",
            "tag_ids": [],
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


# ------------------------------------------------------------------ read side


async def test_card_title_follows_its_task(client):
    card = await _card(client, "Run")
    await client.patch(f"/api/tasks/{card['task_id']}", json={"name": "Long run"})
    assert (await client.get(f"/api/events/{card['id']}")).json()["title"] == "Long run"
    week = (await client.get("/api/weeks/2026-08-03")).json()
    assert [e["title"] for e in week["events"] if e["id"] == card["id"]] == ["Long run"]


async def test_card_notes_come_from_its_task(client):
    card = await _card(client)
    await client.patch(f"/api/tasks/{card['task_id']}", json={"notes": "8 x 400m"})
    assert (await client.get(f"/api/events/{card['id']}")).json()["notes"] == "8 x 400m"


async def test_card_shows_done_when_its_task_is_done(client):
    card = await _card(client)
    await client.patch(f"/api/tasks/{card['task_id']}", json={"status": "done"})
    assert (await client.get(f"/api/events/{card['id']}")).json()["completed_at"] is not None


async def test_work_session_keeps_its_own_title(client):
    task = (await client.post("/api/tasks", json={"name": "Report", "tag_ids": []})).json()
    session_ev = (
        await client.post(
            "/api/events",
            json={
                "title": "Session 1",
                "kind": "event",
                "task_id": task["id"],
                "start_at": "2026-08-03T09:00:00",
                "end_at": "2026-08-03T10:00:00",
                "tag_ids": [],
            },
        )
    ).json()
    await client.patch(f"/api/tasks/{task['id']}", json={"name": "Quarterly report"})
    assert (await client.get(f"/api/events/{session_ev['id']}")).json()["title"] == "Session 1"


async def test_roll_over_refuses_a_card_whose_task_is_done(client):
    card = await _card(client)
    await client.patch(f"/api/tasks/{card['task_id']}", json={"status": "done"})
    resp = await client.post(
        "/api/events/roll-over", json={"event_ids": [card["id"]], "to_date": "2026-08-04"}
    )
    assert resp.status_code == 422
    assert "already complete" in resp.text


async def test_every_event_route_resolves_a_card(client):
    """Review Focus 1: no event-returning route may hand back an unloaded task."""
    card = await _card(client, "Run")
    await client.patch(f"/api/tasks/{card['task_id']}", json={"name": "Long run"})
    cid = card["id"]
    routes = [
        ("GET", f"/api/events/{cid}", None),
        ("GET", "/api/events?start=2026-08-03T00:00:00&end=2026-08-04T00:00:00", None),
        (
            "PATCH",
            f"/api/events/{cid}",
            {"start_at": "2026-08-03T09:30:00", "end_at": "2026-08-03T10:30:00"},
        ),
        ("POST", f"/api/events/{cid}/move", {"start_at": "2026-08-03T11:00:00"}),
        ("POST", f"/api/events/{cid}/complete", None),
        ("POST", f"/api/events/{cid}/uncomplete", None),
        ("POST", "/api/events/roll-over", {"event_ids": [cid], "to_date": "2026-08-05"}),
    ]
    for method, path, body in routes:
        resp = await client.request(method, path, json=body)
        assert resp.status_code == 200, f"{method} {path}: {resp.text}"
        payload = resp.json()
        rows = payload if isinstance(payload, list) else [payload]
        assert any(r.get("title") == "Long run" for r in rows), f"{method} {path}: {payload}"


# ----------------------------------------------------------------- write side

import pytest_asyncio  # noqa: E402


@pytest_asyncio.fixture
async def seeded_tag_ids(client) -> list[int]:
    ids = []
    for name, color in (("A", "#AA5566"), ("B", "#5566AA")):
        resp = await client.post("/api/tags", json={"name": name, "color": color})
        assert resp.status_code == 201, resp.text
        ids.append(resp.json()["id"])
    return ids


async def test_editing_a_cards_title_renames_its_task(client):
    card = await _card(client, "Run")
    await client.patch(f"/api/events/{card['id']}", json={"title": "Tempo run"})
    assert (await client.get(f"/api/tasks/{card['task_id']}")).json()["name"] == "Tempo run"


async def test_editing_a_cards_notes_edits_its_task(client):
    card = await _card(client)
    await client.patch(f"/api/events/{card['id']}", json={"notes": "keep HR < 150"})
    assert (await client.get(f"/api/tasks/{card['task_id']}")).json()["notes"] == "keep HR < 150"


async def test_completing_a_card_writes_only_the_task(client, session):
    from app.models import Event

    card = await _card(client)
    await client.post(f"/api/events/{card['id']}/complete")
    assert (await client.get(f"/api/tasks/{card['task_id']}")).json()["status"] == "done"
    row = await session.get(Event, card["id"])
    await session.refresh(row)
    assert row.completed_at is None  # the card row holds no copy
    assert row.effective_completed_at is not None


async def test_uncompleting_a_card_reopens_its_task(client):
    card = await _card(client)
    await client.post(f"/api/events/{card['id']}/complete")
    await client.post(f"/api/events/{card['id']}/uncomplete")
    assert (await client.get(f"/api/tasks/{card['task_id']}")).json()["status"] == "todo"
    assert (await client.get(f"/api/events/{card['id']}")).json()["completed_at"] is None


async def test_task_card_creation_puts_notes_on_the_task(client, session):
    from app.models import Event

    resp = await client.post(
        "/api/events",
        json={
            "title": "Run",
            "kind": "task",
            "notes": "easy pace",
            "start_at": "2026-08-03T09:00:00",
            "end_at": "2026-08-03T10:00:00",
            "tag_ids": [],
        },
    )
    card = resp.json()
    assert (await client.get(f"/api/tasks/{card['task_id']}")).json()["notes"] == "easy pace"
    row = await session.get(Event, card["id"])
    await session.refresh(row)
    assert (row.title, row.notes) == ("", "")


async def test_card_for_an_existing_task_appends_notes(client):
    task = (
        await client.post("/api/tasks", json={"name": "Run", "notes": "plan A", "tag_ids": []})
    ).json()
    await client.post(
        "/api/events",
        json={
            "kind": "task",
            "task_id": task["id"],
            "notes": "plan B",
            "start_at": "2026-08-03T09:00:00",
            "end_at": "2026-08-03T10:00:00",
            "tag_ids": [],
        },
    )
    assert (await client.get(f"/api/tasks/{task['id']}")).json()["notes"] == "plan A\n\nplan B"


async def test_editing_a_cards_tags_edits_the_card_not_the_task(client, seeded_tag_ids):
    card = await _card(client)
    await client.patch(f"/api/events/{card['id']}", json={"tag_ids": [seeded_tag_ids[0]]})
    assert (await client.get(f"/api/events/{card['id']}")).json()["tag_ids"] == [seeded_tag_ids[0]]
    assert (await client.get(f"/api/tasks/{card['task_id']}")).json()["tag_ids"] == []


async def test_changing_a_tasks_tags_does_not_change_an_existing_cards_tags(client, seeded_tag_ids):
    """Pins the Task Board anti-goal: recategorising a task must not rewrite logged time."""
    card = await _card(client)
    await client.patch(f"/api/tasks/{card['task_id']}", json={"tag_ids": [seeded_tag_ids[0]]})
    assert (await client.get(f"/api/events/{card['id']}")).json()["tag_ids"] == []


async def test_completing_an_archived_tasks_card_shows_done_but_stays_archived(client):
    """Ruling: completion never un-archives, but the card must not silently ignore
    "Mark done" — the archived task records when it was finished."""
    card = await _card(client)
    await client.delete(f"/api/tasks/{card['task_id']}")  # archive
    await client.post(f"/api/events/{card['id']}/complete")
    task = (await client.get(f"/api/tasks/{card['task_id']}")).json()
    assert task["status"] == "archived"
    assert (await client.get(f"/api/events/{card['id']}")).json()["completed_at"] is not None


async def test_card_for_an_existing_task_keeps_the_tasks_name(client):
    """Ruling: scheduling an existing to-do never renames it."""
    task = (await client.post("/api/tasks", json={"name": "Run", "tag_ids": []})).json()
    card = (
        await client.post(
            "/api/events",
            json={
                "kind": "task",
                "task_id": task["id"],
                "title": "Something else",
                "start_at": "2026-08-03T09:00:00",
                "end_at": "2026-08-03T10:00:00",
                "tag_ids": [],
            },
        )
    ).json()
    assert card["title"] == "Run"
    assert (await client.get(f"/api/tasks/{task['id']}")).json()["name"] == "Run"


# ------------------------------------------------------------------ migration

import importlib.util  # noqa: E402
from datetime import datetime  # noqa: E402
from pathlib import Path  # noqa: E402

from sqlalchemy import text  # noqa: E402

MIGRATION_PATH = (
    Path(__file__).resolve().parent.parent / "alembic" / "versions" / "195341ff1ab7_merge_task_cards.py"
)
CARD1_TASK_DONE_AT = datetime(2026, 12, 1, 11, 30)
CARD2_DONE_AT = datetime(2026, 8, 3, 10, 5)


def _migration():
    spec = importlib.util.spec_from_file_location("merge_task_cards", MIGRATION_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


async def _drifted_rows(client, session):
    """Pre-migration state, written straight through the ORM. Pair 1 reproduces
    production event 1908; pair 2 exercises the notes and completion rules."""
    from app.models import Event, Task

    user_id = (await client.get("/api/auth/me")).json()["id"]
    task1 = Task(user_id=user_id, name="W03 日常跑 40min", notes="plan", status="done",
                 completed_at=CARD1_TASK_DONE_AT, tag_ids=[7])
    task2 = Task(user_id=user_id, name="T2", notes="task note", status="todo", tag_ids=[])
    session.add_all([task1, task2])
    await session.flush()
    card1 = Event(user_id=user_id, task_id=task1.id, kind="task", source="agent",
                  title="W03 日常跑 4https://avery.dodofamily.com/0min", notes="",
                  completed_at=None, tag_ids=[7],
                  start_at=datetime(2026, 12, 1, 8, 15), end_at=datetime(2026, 12, 1, 9, 15))
    card2 = Event(user_id=user_id, task_id=task2.id, kind="task", source="manual",
                  title="T2", notes="card note", completed_at=CARD2_DONE_AT, tag_ids=[],
                  start_at=datetime(2026, 8, 3, 9), end_at=datetime(2026, 8, 3, 10))
    session.add_all([card1, card2])
    await session.commit()
    return task1, task2, card1, card2


async def _run(session, statements):
    for sql in statements:
        await session.execute(text(sql))
    await session.commit()


async def test_migration_repairs_drift_and_empties_card_copies(client, session):
    mod = _migration()
    task1, task2, card1, card2 = await _drifted_rows(client, session)
    await _run(session, mod.UPGRADE_STATEMENTS)
    for obj in (task1, task2, card1, card2):
        await session.refresh(obj)
    # 1908: copies cleared, tags untouched, title now resolves to the task's name
    assert (card1.title, card1.notes, card1.completed_at, card1.tag_ids) == ("", "", None, [7])
    assert card1.effective_title == "W03 日常跑 40min"
    assert card1.effective_completed_at == CARD1_TASK_DONE_AT
    # pair 2: differing notes appended, completion carried to the task
    assert task2.notes == "task note\n\ncard note"
    assert task2.status == "done" and task2.completed_at == CARD2_DONE_AT
    assert (card2.title, card2.notes, card2.completed_at) == ("", "", None)


async def test_migration_downgrade_restores_card_copies(client, session):
    mod = _migration()
    task1, _, card1, _ = await _drifted_rows(client, session)
    await _run(session, mod.UPGRADE_STATEMENTS)
    await _run(session, mod.DOWNGRADE_STATEMENTS)
    await session.refresh(card1)
    assert card1.title == "W03 日常跑 40min" and card1.notes == "plan"
    assert card1.completed_at == CARD1_TASK_DONE_AT


async def test_migration_keeps_an_archived_tasks_completed_card_done(client, session):
    """Matches the Task 2 ruling: an archived task records its finish so its card
    still shows done once the card's own copy is cleared."""
    from app.models import Event, Task

    mod = _migration()
    user_id = (await client.get("/api/auth/me")).json()["id"]
    task = Task(user_id=user_id, name="Old", notes="", status="archived", completed_at=None, tag_ids=[])
    session.add(task)
    await session.flush()
    card = Event(user_id=user_id, task_id=task.id, kind="task", source="manual", title="Old",
                 notes="", completed_at=CARD2_DONE_AT, tag_ids=[],
                 start_at=datetime(2026, 8, 3, 9), end_at=datetime(2026, 8, 3, 10))
    session.add(card)
    await session.commit()
    await _run(session, mod.UPGRADE_STATEMENTS)
    await session.refresh(task)
    await session.refresh(card)
    assert task.status == "archived"
    assert card.effective_completed_at == CARD2_DONE_AT


# --------------------------------------------- final-review fixes (TDD each)


@pytest.mark.parametrize("bad_title", ["", "x" * 201])
async def test_a_card_title_cannot_break_its_tasks_name(client, bad_title):
    """Final review M1: a card's title IS its task's name, so it must meet the
    task's own rule (1-200 chars) instead of bypassing it."""
    card = await _card(client, "Run")
    resp = await client.patch(f"/api/events/{card['id']}", json={"title": bad_title})
    assert resp.status_code == 422
    assert (await client.get(f"/api/tasks/{card['task_id']}")).json()["name"] == "Run"


async def test_archiving_a_finished_task_through_patch_keeps_its_card_done(client):
    """Final review M3: archiving (by DELETE or by status) must keep the finish
    stamp, or a finished card silently reads open again."""
    card = await _card(client)
    await client.post(f"/api/events/{card['id']}/complete")
    await client.patch(f"/api/tasks/{card['task_id']}", json={"status": "archived"})
    assert (await client.get(f"/api/events/{card['id']}")).json()["completed_at"] is not None


async def test_migration_detects_a_task_whose_cards_carry_differing_notes(client, session):
    """Final review M2: the notes step folds ONE card's notes into the task, then
    clears every card. Two cards of one task with different notes would lose text,
    so the upgrade must refuse (NOTES_CONFLICT_SQL non-empty) rather than drop it."""
    from app.models import Event, Task

    mod = _migration()
    user_id = (await client.get("/api/auth/me")).json()["id"]
    task = Task(user_id=user_id, name="Twice", notes="", status="todo", tag_ids=[])
    session.add(task)
    await session.flush()
    for i, note in enumerate(("first plan", "second plan")):
        session.add(Event(user_id=user_id, task_id=task.id, kind="task", source="manual",
                          title="Twice", notes=note, completed_at=None, tag_ids=[],
                          start_at=datetime(2026, 8, 3 + i, 9), end_at=datetime(2026, 8, 3 + i, 10)))
    await session.commit()
    conflicts = (await session.execute(text(mod.NOTES_CONFLICT_SQL))).scalars().all()
    assert conflicts == [task.id]


async def test_migration_finds_no_conflict_in_ordinary_drift(client, session):
    mod = _migration()
    await _drifted_rows(client, session)
    assert (await session.execute(text(mod.NOTES_CONFLICT_SQL))).scalars().all() == []
