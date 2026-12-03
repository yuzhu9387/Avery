# Plan Page Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rework PR #2's plans so sessions are real tasks, goals are leveled cards, Shift is gone, and the plan page edits everything in place.

**Architecture:** `plan_items` is dropped; `tasks` gains `plan_id`, `planned_time`, `result`. Plans gain `description`, `goals` and `day_notes` JSON lists. `plan_progress` stays pure over per-task facts; `plan_calendar` owns every write that touches tasks and cards. The frontend page is rebuilt from small in-place editing components.

**Tech Stack:** FastAPI, async SQLAlchemy, Alembic, pytest; React 19, TanStack Query, Tailwind 4, vitest.

**Spec:** `docs/superpowers/specs/2026-12-02-plan-page-redesign.md` (binding). Background: `docs/superpowers/specs/2026-12-01-plan-page-design.md`.

## Global Constraints

- Backend tests: `cd backend && PYTHONPATH=$PWD /Users/guoyuzhu/avery/backend/.venv/bin/python -m pytest -q -p no:cacheprovider` (the worktree has no venv).
- Frontend: `cd frontend && npx vitest run`, `npx tsc -b --noEmit`, `npm run build`.
- Tasks and cards are created, changed and removed only through `task_service` and `event_service`.
- A completed task or completed card is never deleted or archived by plan code.
- Another user's plan, plan task or check-in is a 404 on every route.
- Migration `a7d3e9c15b24` is rewritten in place and revises `5c1e0a7b3d92`.
- MCP stays at 13 tools: `avery_plan_items` becomes `avery_plan_tasks`.
- Copy is plain English, sentence case, no exclamation marks.

## Review Focus

1. A task archived on the Tasks page reads as skipped in an open plan, and a finished plan still tells skipped from released (missed) tasks.
2. Editing only a task's time or minutes on the plan page keeps a card that was dragged to another day on that day.
3. Changing the plan's category retags open tasks and open cards but never a done task or a completed card.
4. Put on calendar with an explicit list places past tasks too; without a list it never places a past one.
5. Removing a done task from a plan leaves it completed on the Tasks page, with its card.

---

### Task 1: Data model and migration

**Files:** `backend/app/models/plan.py`, `backend/app/models/task.py`, `backend/app/models/__init__.py`, `backend/alembic/versions/a7d3e9c15b24_plans.py`, `backend/app/schemas/task.py`.

- Plan: drop `goal`, `why`, `items`; add `description` (Text, default ""), `goals` (JSON, default list), `day_notes` (JSON, default list). Drop `PlanItem`, `ItemKind`; `CheckinDecision` loses `SHIFT`.
- Task: `plan_id` (FK plans.id SET NULL, index), `planned_time` (Time, null), `result` (Text, default "").
- Migration: create `plans` (new columns), `plan_checkins`; add the three task columns in `batch_alter_table`; downgrade reverses.
- `TaskOut.plan_id: int | None`.
- Test: `test_plans_migration.py::test_upgrade_downgrade_upgrade` runs alembic up/down/up on a temp SQLite file and checks the three task columns exist after up.

### Task 2: Pure progress over tasks

**Files:** `backend/app/services/plan_progress.py`, `backend/tests/test_plan_progress.py`.

**Produces:** `TaskFacts(id, day: date|None, planned_time, minutes, done: bool, skipped: bool, card_start, card_end)`; `effective_slot(f, default_start, default_minutes) -> (date|None, datetime|None, datetime|None)`; `task_state(f, plan_status, as_of) -> "done"|"skipped"|"missed"|"scheduled"|"planned"`; `progress(facts, plan_status, as_of, phases)`; `health`, `snapshot`, `check_in_due` unchanged.

Tests: state table rows (done beats skipped, skipped beats missed, undated never missed, draft never missed, scheduled vs planned), effective day prefers the card, counts exclude skipped, per-phase counts by effective day.

### Task 3: Plan service — CRUD, payloads, check-ins

**Files:** `backend/app/schemas/plan.py`, `backend/app/services/plans.py`, `backend/tests/test_plans.py`.

**Produces:** schemas `GoalIn/Out {id?, text 1..300, level 1..3}`, `DayNoteIn/Out {id?, day, text 1..200}`, `PlanTaskIn {title 1..200, notes="", day, time?, minutes? 1..1440}`, `PlanTaskUpdate` (title, notes, day, time, minutes, result, skipped; time/minutes nullable), `PlanTaskOut`, `ScheduleIn {task_ids?, default_start_time?, default_minutes?}`; `PlanCreate/PlanUpdate` with `description`, `goals`, `day_notes` (+ `tasks` on create, draft only); `PlanOut` with `task_count`; `PlanDetail.tasks`.
Service: `list_plan_tasks(session, plan) -> list[Task]`, `load_facts(session, plan, tasks)`, `task_payload(...)`, `plan_payload(session, plan, today, detail)`, `get_plan_task(session, task_id, user_id) -> Task|None` (task with a plan_id whose plan belongs to the user).
Rules: goals/day_notes ids via `merge_ids`; structural fields on a finished plan (`phases`, dates, `tag_ids`, `day_notes`, defaults) → `PlanClosed`; goals, title, description, criteria, retro stay editable.

Tests: create with goals/criteria/phases/day_notes/tasks (tasks are real tasks with the plan's category, `due_date`, `est_minutes`, `planned_time`); goal ids survive a reorder; finished plan refuses day_notes but accepts goals; an accomplishment cannot carry tasks; payload states; cross-user 404s.

### Task 4: Calendar side — add, edit, remove, schedule, retag, finish, reopen, delete

**Files:** `backend/app/services/plan_calendar.py`, `backend/tests/test_plan_calendar.py`, `backend/tests/test_plan_lifecycle.py`.

**Produces:** `add_tasks(session, plan, items) -> list[Task]`, `edit_task(session, task, plan, data, user_id) -> Task`, `remove_task(session, task, plan, user_id) -> int`, `retag(session, plan, user_id)`, `schedule(session, plan, data, source) -> int`, `let_go(session, task, user_id) -> int` (cards removed; archives, never detaches), `finish`, `reopen`, `delete_plan -> (cards_removed, tasks_archived)`. `shift` removed.

Tests (each Review Focus item has one): edit day moves the card keeping its time; edit time keeps a dragged card's day; edit minutes keeps start; done task refuses day edits and skip; skip deletes open cards and archives, unskip restores todo; remove a not-done task archives and detaches; remove a done task detaches only and keeps its card; retag skips done tasks and completed cards; schedule without ids skips past tasks, with ids places them; schedule refuses a task with no time before writing anything; schedule saves defaults and activates a draft; routine preserved in an unmaterialized week; finish releases and records `skipped_ids`/`released_ids`; finished plan reads released past tasks as missed and skipped ones as skipped; reopen restores released tasks to todo; delete plan detaches all and keeps done tasks.

### Task 5: Routers, tags, isolation

**Files:** `backend/app/routers/plans.py`, `backend/app/main.py`, `backend/tests/test_cross_user_isolation.py`, `backend/tests/test_tag_crud.py`.

- Replace `item_router` with `task_router` at `/api/plan-tasks` (PATCH, DELETE); `POST /api/plans/{id}/tasks` (list or one); remove `/shift`; PATCH plan calls `plan_calendar.retag` when `tag_ids` was sent.
- Tests: isolation for plan tasks (another user's plan task → 404 on PATCH and DELETE; a task with no plan → 404), schedule source agent vs manual, tag delete still 409.

### Task 6: MCP tools

**Files:** `backend/mcp_server/tools/plans.py`, `backend/mcp_server/shared.py`, `backend/tests/test_mcp_tools_plans.py`, `backend/tests/test_mcp_security.py`.

- `avery_plans`: drop `shift`; create/update take `description`, `goals`, `day_notes`, `tasks` (create); schedule takes `task_ids`.
- `avery_plan_tasks`: create (`plan_id`, `tasks`), update (`task_id`, fields, `clear` for time/minutes), delete.
- Tests: tool list (13, new name), create-with-tasks round trip, update clears time, schedule passes ids, path ids are ints.

### Task 7: Frontend data layer

**Files:** `frontend/src/api/types.ts`, `frontend/src/api/plans.ts`, `frontend/src/hooks/usePlans.ts`, `frontend/src/lib/plans.ts`, `frontend/src/lib/plans.test.ts`.

**Produces:** types `PlanGoal`, `DayNote`, `PlanTask`, `Plan`/`PlanDetail` new shape, `Task.plan_id`; hooks `useAddPlanTasks`, `useUpdatePlanTask`, `useDeletePlanTask` (invalidate plans and tasks); lib `groupSessions(tasks, phases, dayNotes)` → phase groups of days with notes and tasks, `schedulable(tasks, today)` → `{task, checked}` list, `weekProgress`, `formatDayRange`, `shortDay`, `weekdayShort`, `formatSlot`, `moveItem(list, from, to)`, `levelLabel`.
Tests for each pure helper.

### Task 8: Plan page — hero, goals, progress and criteria

**Files:** `frontend/src/pages/PlanDetailPage.tsx`, `frontend/src/components/plans/{PlanHero,GoalCards,ProgressPanel,CriteriaEditor,ui,styles}.tsx`.

Hero with in-place title, description, dates and category; status pill; Put on calendar (count, disabled at 0), Finish plan, trash icon; Reopen for finished plans. Goal cards with level chip, in-place text, delete, drag reorder, add. Two-column Progress | Success criteria (in-place add/edit/delete; grades when finished).

### Task 9: Plan page — sessions, check-ins, results, dialogs

**Files:** `frontend/src/components/plans/{SessionList,TaskRow,AddRow,CheckinsSection,ResultsSection,ScheduleDialog,FinishDialog}.tsx`; delete `ItemForm`, `ItemRow`, `PhaseForm`, `ShiftDialog`, `CheckinDialog`.

Sessions grid with in-place phases, day notes, task rows (completion, title, notes, slot editor, skip, remove, result for done tasks), add row. Check-ins inline form and fixed-height notes. Results fixed-size cells. Put on calendar checklist dialog; Finish dialog; delete confirm.

### Task 10: Plans list, task board chip, docs

**Files:** `frontend/src/pages/PlansPage.tsx`, `frontend/src/components/plans/PlanForm.tsx`, `frontend/src/components/plans/PlanChip.tsx`, task board rows (`ListRow`, `DateView`, `KanbanColumn`, `GanttTable`), `TaskDetailPage.tsx`, `README.md`.

PlanForm asks title, description, dates, category (+ outcome, retro when logging). List cards show description. Plan chip next to a plan task's name everywhere on the board and on the task page. README: plan concepts, MCP table, API rows.

### Final

Browser walk on a throwaway database through the whole journey, fresh-context review of the branch, fixes with failing-first tests.
