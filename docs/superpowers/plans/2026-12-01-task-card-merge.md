# Task Card Merge Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A task card's title, notes and completion become its Task's — read from it and written to it — so a card and its task can no longer disagree.

**Architecture:** `Event` gains an eagerly loaded `task` relationship and three `effective_*` properties; `EventOut` reads those, so every API response resolves a card in one place. Card writes are redirected to the task. A data migration repairs current drift and empties the card rows' own copies.

**Tech Stack:** FastAPI, SQLAlchemy 2 async (SQLite in tests, Postgres in prod), Alembic, pytest + pytest-asyncio; React + TanStack Query.

**Spec:** `docs/superpowers/specs/2026-12-01-task-card-merge-design.md`

## Global Constraints

- A **card** is an event with `kind == "task"` and a non-null `task_id`. Only cards resolve from the task; everything else (plain events, work sessions `kind="event"` + `task_id`, routine and external events) keeps its own columns.
- Resolved fields: `title ← task.name`, `notes ← task.notes`, `completed_at ← task.completed_at`.
- **`tag_ids` never resolves from the task**, and no code may propagate task tags to existing events (Task Board anti-goal, `docs/superpowers/specs/2026-12-01-task-board-design.md`).
- Completing a card never un-archives its task; uncompleting only reopens a task whose status is `done`.
- Backend tests: `cd backend && arch -arm64 .venv/bin/pytest -q`. Frontend: `cd frontend && arch -arm64 npx vitest run` and `arch -arm64 npx tsc -b`. The `arch -arm64` prefix is mandatory on this machine.
- Commit after every task with the `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` trailer.

## Review Focus

1. **An endpoint returns a card whose `task` was never loaded.** Async sessions raise `MissingGreenlet` on a lazy load, so one forgotten path is a 500, not a stale value. Every event-returning route is exercised for a card in Task 1's `test_every_event_route_resolves_a_card`.
2. **The agent creates a card with notes** (`avery_events create kind="task" notes=…`). The notes must land on the task, not vanish into the emptied card column — Task 2's `test_task_card_creation_puts_notes_on_the_task`.
3. **A card naming an existing task that already has notes.** New notes must not overwrite the task's — Task 2's `test_card_for_an_existing_task_appends_notes`.
4. **Recategorising a task** must leave its existing cards' categories, and therefore past ratios, alone — Task 2's `test_changing_a_tasks_tags_does_not_change_an_existing_cards_tags`.
5. **Renaming a task from the Tasks page** must refresh the card on an already-open week grid without a reload — Task 4's browser check.

---

## File Structure

| File | Responsibility |
|---|---|
| `backend/app/models/event.py` | MODIFY — `task` relationship, `effective_title` / `effective_notes` / `effective_completed_at` |
| `backend/app/schemas/event.py` | MODIFY — `EventOut` reads the effective values |
| `backend/app/services/events.py` | MODIFY — card writes go to the task; roll-over reads effective completion |
| `backend/alembic/versions/<rev>_merge_task_cards.py` | CREATE — data migration exposing `UPGRADE_STATEMENTS` / `DOWNGRADE_STATEMENTS` |
| `backend/tests/test_task_card_merge.py` | CREATE — read, write and migration tests |
| `frontend/src/hooks/useTasks.ts` | MODIFY — `useUpdateTask` refreshes the calendar |

---

### Task 1: Cards read their title, notes and completion from the task

**Files:**
- Modify: `backend/app/models/event.py`, `backend/app/schemas/event.py`, `backend/app/services/events.py` (roll-over check, ~line 298)
- Test: `backend/tests/test_task_card_merge.py`

**Interfaces:**
- Produces:
  - `Event.task: Mapped["Task | None"]` — `relationship(lazy="selectin")`, read-only from the event side
  - `Event.is_card -> bool` — `kind == EventKind.TASK and task_id is not None`
  - `Event.effective_title -> str`, `Event.effective_notes -> str`, `Event.effective_completed_at -> datetime | None` — the task's value when `is_card and task is not None`, else the row's own column
  - `EventOut.title / notes / completed_at` read via `validation_alias=AliasChoices("effective_<field>", "<field>")`, so ORM objects resolve and plain dicts still validate by name

- [ ] **Step 1: Write the failing tests** in `backend/tests/test_task_card_merge.py`. Use the `client` fixture. Helper `_card(client, title="Run")` posts `{"title": title, "kind": "task", "start_at": "2026-08-03T09:00:00", "end_at": "2026-08-03T10:00:00", "tag_ids": []}` to `/api/events` and returns the JSON (it carries `task_id`).

```python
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
    session_ev = (await client.post("/api/events", json={
        "title": "Session 1", "kind": "event", "task_id": task["id"],
        "start_at": "2026-08-03T09:00:00", "end_at": "2026-08-03T10:00:00", "tag_ids": [],
    })).json()
    await client.patch(f"/api/tasks/{task['id']}", json={"name": "Quarterly report"})
    assert (await client.get(f"/api/events/{session_ev['id']}")).json()["title"] == "Session 1"

async def test_roll_over_refuses_a_card_whose_task_is_done(client):
    card = await _card(client)
    await client.patch(f"/api/tasks/{card['task_id']}", json={"status": "done"})
    resp = await client.post("/api/events/roll-over",
                             json={"event_ids": [card["id"]], "to_date": "2026-08-04"})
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
        ("PATCH", f"/api/events/{cid}", {"start_at": "2026-08-03T09:30:00", "end_at": "2026-08-03T10:30:00"}),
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
        assert any(r.get("title") == "Long run" for r in rows), f"{method} {path}"
```

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && arch -arm64 .venv/bin/pytest tests/test_task_card_merge.py -q`
Expected: the title/notes/done/roll-over tests FAIL on the card still showing its own stale column (`"Run"`, `""`, `None`, roll-over accepted); `test_work_session_keeps_its_own_title` PASSES already (it pins behaviour that must survive).

- [ ] **Step 3: Implement the read side**

In `event.py`, add `Event.task` (string target `"Task"`, `lazy="selectin"`, no backref, `viewonly=True`), `is_card`, and the three `effective_*` properties per the Interfaces block. In `schemas/event.py`, give `EventOut.title`, `notes` and `completed_at` the `AliasChoices` validation aliases. In `services/events.py:roll_over`, compute `already_done` from `effective_completed_at`.

Known pitfall: a path that adds or refreshes an event without loading `task` will raise `MissingGreenlet` when serialized. If Step 4 shows one, load it on that path with `await session.refresh(event, ["task"])` rather than switching the relationship to lazy loading.

- [ ] **Step 4: Run the new file and the full suite**

Run: `cd backend && arch -arm64 .venv/bin/pytest -q`
Expected: all pass, including every pre-existing event test.

- [ ] **Step 5: Commit** — `feat(backend): task cards read title, notes and completion from their task`

---

### Task 2: Card writes go to the task

**Files:**
- Modify: `backend/app/services/events.py` (`create_event`, `update_event`, `complete_event`, `uncomplete_event`)
- Test: `backend/tests/test_task_card_merge.py`

**Interfaces:**
- Consumes: `Event.is_card`, `Event.task` (Task 1)
- Produces: helper `_append_notes(existing: str, extra: str) -> str` in `services/events.py` — returns `extra` if `existing` is empty, `existing` if `extra` is empty or equal, else `existing + "\n\n" + extra`. Task 3's SQL applies the same rule.

- [ ] **Step 1: Write the failing tests** (same file). The `session` fixture reads raw rows where a test must prove the card's own column stayed empty.

```python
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
    assert row.completed_at is None          # the card row holds no copy
    assert row.effective_completed_at is not None

async def test_uncompleting_a_card_reopens_its_task(client):
    card = await _card(client)
    await client.post(f"/api/events/{card['id']}/complete")
    await client.post(f"/api/events/{card['id']}/uncomplete")
    assert (await client.get(f"/api/tasks/{card['task_id']}")).json()["status"] == "todo"
    assert (await client.get(f"/api/events/{card['id']}")).json()["completed_at"] is None

async def test_task_card_creation_puts_notes_on_the_task(client, session):
    from app.models import Event
    resp = await client.post("/api/events", json={
        "title": "Run", "kind": "task", "notes": "easy pace",
        "start_at": "2026-08-03T09:00:00", "end_at": "2026-08-03T10:00:00", "tag_ids": []})
    card = resp.json()
    assert (await client.get(f"/api/tasks/{card['task_id']}")).json()["notes"] == "easy pace"
    row = await session.get(Event, card["id"])
    assert (row.title, row.notes) == ("", "")

async def test_card_for_an_existing_task_appends_notes(client):
    task = (await client.post("/api/tasks", json={"name": "Run", "notes": "plan A", "tag_ids": []})).json()
    await client.post("/api/events", json={
        "kind": "task", "task_id": task["id"], "notes": "plan B",
        "start_at": "2026-08-03T09:00:00", "end_at": "2026-08-03T10:00:00", "tag_ids": []})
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
```

`seeded_tag_ids` is a local fixture: create two tags via `POST /api/tags` (`{"name": "A", "color": "#AA5566"}`, `{"name": "B", "color": "#5566AA"}`) and return their ids.

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && arch -arm64 .venv/bin/pytest tests/test_task_card_merge.py -q`
Expected: title/notes/complete-writes-only-task/creation-notes/append-notes FAIL. The two tag tests are expected to PASS already — they pin current behaviour that the Task Board design depends on.

- [ ] **Step 3: Implement the write side**

- `update_event`: for a card, pop `title` → `task.name` and `notes` → `task.notes` from the fields before they are assigned to the event; `start_at`, `end_at`, `tag_ids` still go to the event. Keep the prospective-values validation order the function already documents.
- `complete_event` / `uncomplete_event`: for a card, update only the task (the existing archived / done guards), and do not write `event.completed_at`. Non-card events keep today's behaviour exactly.
- `create_event` for `kind="task"`: the event row gets `title=""`, `notes=""`; a newly minted task gets `notes=data.notes`; an explicit existing `task_id` gets `task.notes = _append_notes(task.notes, data.notes)`.

- [ ] **Step 4: Run the full suite**

Run: `cd backend && arch -arm64 .venv/bin/pytest -q`
Expected: all pass. Pre-existing tests that asserted a card's own `completed_at` or `title` column may need updating to read the API instead — change the assertion's *source*, never its expected value.

- [ ] **Step 5: Commit** — `feat(backend): task card edits and completion write to the task`

---

### Task 3: Migration — repair drift and empty the card copies

**Files:**
- Create: `backend/alembic/versions/<rev>_merge_task_cards.py`
- Test: `backend/tests/test_task_card_merge.py`

**Interfaces:**
- Produces: module constants `UPGRADE_STATEMENTS: list[str]` and `DOWNGRADE_STATEMENTS: list[str]`; `upgrade()` / `downgrade()` execute them in order via `op.execute`. Same pattern as `39e8fd1e6386_cleanup_routine_orphaned_tasks.py` (`CLEANUP_SQL`), so the test runs the exact production SQL.

- [ ] **Step 1: Pick the revision id**

Run: `cd backend && arch -arm64 .venv/bin/alembic heads`
Expected: exactly one head (`b3f8c1d47e02` at the time of writing). Set `down_revision` to it. **If there is more than one head, stop and ask** — the Task Board work adds migrations from the same base.

- [ ] **Step 2: Write the failing test**

Load the module like `tests/test_task_cleanup.py` does. Build the fixture with the `session` fixture's ORM models, reproducing event 1908: a user; task `name="W03 日常跑 40min"`, `notes="plan"`, `status="done"`, `completed_at=2026-12-01 11:30`; a card for it with `title="W03 日常跑 4https://avery.dodofamily.com/0min"`, `notes=""`, `completed_at=None`, `tag_ids=[7]`. A second card + task pair where the card holds notes `"card note"` and the task holds `"task note"`, and the card is completed while its task is `todo`.

```python
async def test_migration_repairs_drift_and_empties_card_copies(session):
    ...  # fixture above
    for sql in mod.UPGRADE_STATEMENTS:
        await session.execute(text(sql))
    await session.commit()
    # 1908: title repaired via the task, copies cleared, tags untouched
    assert (card1.title, card1.notes, card1.completed_at, card1.tag_ids) == ("", "", None, [7])
    assert card1.effective_title == "W03 日常跑 40min"
    # second pair: notes appended, completion carried to the task
    assert task2.notes == "task note\n\ncard note"
    assert task2.status == "done" and task2.completed_at == CARD2_DONE_AT

async def test_migration_downgrade_restores_card_copies(session):
    ...  # same fixture, run UPGRADE then DOWNGRADE
    assert card1.title == "W03 日常跑 40min" and card1.notes == "plan"
    assert card1.completed_at == datetime(2026, 12, 1, 11, 30)
```

(Refresh the ORM objects after executing raw SQL before asserting.)

- [ ] **Step 3: Run to verify it fails** — `ModuleNotFoundError`/file not found for the migration path.

- [ ] **Step 4: Write the migration**

The statements must be portable between SQLite and Postgres: correlated subqueries in `UPDATE`, `||` for concatenation, and a literal newline inside the string literal (never `char(10)` / `chr(10)`). Order:

```sql
-- 1. notes: card notes the task lacks move over; differing notes append (blank line)
UPDATE tasks SET notes = CASE
  WHEN notes = '' THEN (SELECT e.notes FROM events e WHERE e.task_id = tasks.id AND e.kind = 'task' AND e.notes <> '' LIMIT 1)
  ELSE notes || '<newline><newline>' || (SELECT e.notes FROM events e WHERE e.task_id = tasks.id AND e.kind = 'task' AND e.notes <> '' LIMIT 1)
END
WHERE EXISTS (SELECT 1 FROM events e WHERE e.task_id = tasks.id AND e.kind = 'task'
              AND e.notes <> '' AND e.notes <> tasks.notes);
-- 2. completion: a completed card's task that is not done/archived becomes done
UPDATE tasks SET status = 'done',
  completed_at = (SELECT e.completed_at FROM events e WHERE e.task_id = tasks.id AND e.kind = 'task' AND e.completed_at IS NOT NULL LIMIT 1)
WHERE status NOT IN ('done', 'archived')
  AND EXISTS (SELECT 1 FROM events e WHERE e.task_id = tasks.id AND e.kind = 'task' AND e.completed_at IS NOT NULL);
-- 3. empty the card copies (title: the task's name wins by construction); tags untouched
UPDATE events SET title = '', notes = '', completed_at = NULL
WHERE kind = 'task' AND task_id IS NOT NULL;
```

`<newline>` stands for an actual newline character in the Python string. `DOWNGRADE_STATEMENTS` is one `UPDATE events SET title = (SELECT name …), notes = (SELECT notes …), completed_at = (SELECT completed_at …) WHERE kind = 'task' AND task_id IS NOT NULL` using correlated subqueries on `tasks`.

- [ ] **Step 5: Run the migration tests, then the full suite, then the real upgrade path**

Run: `cd backend && arch -arm64 .venv/bin/pytest -q`
Then, against a throwaway copy: `cp ../data/avery.db /tmp/avery-mig.db && DATABASE_URL=sqlite+aiosqlite:////tmp/avery-mig.db arch -arm64 .venv/bin/alembic upgrade head && DATABASE_URL=sqlite+aiosqlite:////tmp/avery-mig.db arch -arm64 .venv/bin/alembic downgrade -1`
Expected: tests pass; upgrade and downgrade both complete without error.

- [ ] **Step 6: Commit** — `feat(backend): migrate task cards to read from their task`

---

### Task 4: Task edits refresh the calendar

**Files:**
- Modify: `frontend/src/hooks/useTasks.ts` (`useUpdateTask`, line ~28)

**Interfaces:**
- Consumes: `invalidateCalendar(queryClient)` from `frontend/src/api/invalidate.ts` (already invalidates `week`, `evaluate`, `month`, `task`, `tasks`, `events`)

- [ ] **Step 1: Baseline in the browser** — with the dev servers running (`preview_start` `avery-backend` and `avery-frontend`), open a week containing a card, open its task in `/tasks/<id>`, rename it, navigate back to the week without reloading. Expected today: the card still shows the old title until the 30 s stale window passes.

- [ ] **Step 2: Implement** — `useUpdateTask`'s `onSuccess` calls `invalidateCalendar(queryClient)` in addition to its existing `qk.task(id)` invalidation.

- [ ] **Step 3: Verify** — repeat Step 1: the card shows the new title immediately; toggling the task done on `/tasks` shows the card done on the week grid. Then `cd frontend && arch -arm64 npx tsc -b && arch -arm64 npx vitest run` — both clean.

- [ ] **Step 4: Commit** — `fix(frontend): task edits refresh the calendar cards that read from them`
