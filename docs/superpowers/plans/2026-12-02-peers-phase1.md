# Tasks and Events as Peers — Phase 1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give tasks their own planned date and time, end the task-card
coupling, and show tasks on the calendar in their own UI.

**Architecture:**
- **Backend.** `tasks` gains `planned_date` and `planned_time`. Task cards
  (`events.kind="task"`) are converted by migration, then `events.kind` and
  `tasks.is_floating` are dropped. Event services stop touching tasks.
  `get_week` returns the week's tasks alongside its events. Evaluation, the
  month heat map and `task_stats` count timed tasks as time.
- **Frontend.** Timed tasks are drawn on the grid as calendar items: an
  `AveryEvent`-shaped object with a client-only `kind: 'task'` discriminator
  and a negative id. Untimed tasks go in a per-day strip above the grid.

**Tech Stack:** FastAPI, SQLAlchemy 2 async, Alembic, pytest-asyncio; React 18,
React Query, Vitest, Tailwind.

**Spec:** `docs/superpowers/specs/2026-12-02-tasks-and-events-as-peers-design.md`
(Phase 1 only; reminders are Phase 2 and repeat is Phase 3).

## Global Constraints

- **Commands:**
  - Run every backend command with `arch -arm64` from `backend/`. Python is
    `.venv/bin/python`; tests run with `arch -arm64 .venv/bin/pytest -q`.
  - Run frontend commands from `frontend/` with `arch -arm64`:
    `npx vitest run` and `npx tsc -b`.
- **Alembic:**
  - single head (currently `22d8b03f48f1`);
  - SQL exposed as module constants so tests run the exact SQL;
  - a `has_table`/column guard against the dev server's `create_all`.
- **Peers:**
  - Event services never read or write a task's name, notes, status or
    `completed_at`.
  - `events.task_id` is only the optional "time spent on" link.
- **Task time:**
  - `planned_time` requires `planned_date`.
  - A timed task spans `planned_date + planned_time` for
    `est_minutes or 30` minutes.
- **Overdue:** planned date before today, and status not `done` or
  `archived`. This is the only meaning of "overdue" anywhere.
- **Hours:**
  - Timed tasks count toward ratios, the month heat map and `task_stats`,
    with their tags. Done-ness is ignored.
  - Untimed tasks never count.
- **No hard delete of tasks.**
- **UI copy:**
  - Strip overdue label: `from {Mon Nov 30}`.
  - Status bar segments: `Todo`, `Doing`, `Done`.
  - Details heading: `Task details`.
  - Event link label: `Time spent on`.
  - Tasks page section: `Unscheduled`.

## Review Focus

1. A timed task crossing midnight (23:30 for 60 min): its minutes split across
   both days in the month view and the ratios. Pinned in Task 4.
2. An event and a task sharing a numeric id overlap in time: both are counted
   and reported as one overlap pair, not deduplicated. Pinned in Task 4.
3. A task with both past and upcoming cards, and an archived task with a card:
   the migration keeps every past minute and the archived state. Pinned in
   Task 2.
4. A non-current week shows no overdue tasks, and today's strip shows each
   overdue task once. Pinned in Task 4.
5. Dragging a timed task to another day updates `planned_date`, and resizing it
   updates `est_minutes` and never `planned_time`. Pinned in Task 7.

---

### Task 1: Task planned date and time (additive)

**Files:**
- Create: `backend/alembic/versions/<rev>_task_planned_time.py` (down
  `22d8b03f48f1`)
- Modify: `backend/app/models/task.py`, `backend/app/schemas/task.py`,
  `backend/app/services/tasks.py`, `backend/app/routers/tasks.py`
- Test: `backend/tests/test_task_planned.py`

**Interfaces:**
- Produces:
  - `Task.planned_date: date | None`
  - `Task.planned_time: time | None`
  - `TaskCreate` / `TaskUpdate` / `TaskOut` fields `planned_date` and
    `planned_time` (`"HH:MM:SS"`)
  - `list_tasks(..., planned_from: date | None, planned_to: date | None,
    unscheduled: bool = False, overdue_on: date | None = None)`. `planned_to`
    is exclusive. `overdue_on=d` returns tasks with `planned_date < d` that are
    not done or archived.
  - The router query params have the same names.
  - `task_window(task) -> tuple[datetime, datetime] | None` in
    `app/services/tasks.py`: `None` unless both planned fields are set; the end
    is `start + (est_minutes or 30)` minutes.

- [ ] **Step 1: Write the failing tests.**
  - `test_create_with_planned_date_and_time`
  - `test_planned_time_without_date_is_rejected` (422, on create, and on a
    PATCH that clears the date while leaving a time)
  - `test_clearing_planned_date_via_null`
  - `test_list_by_planned_range_is_half_open`
  - `test_unscheduled_lists_tasks_without_planned_date`
  - `test_overdue_on_excludes_done_and_archived`
  - `test_task_window_defaults_to_30_minutes` (a pure call on an unsaved
    `Task`)
- [ ] **Step 2:** Run
  `arch -arm64 .venv/bin/pytest -q tests/test_task_planned.py`.
  Expected: FAIL (no such field).
- [ ] **Step 3:** Implement.
  - The migration adds two nullable columns.
  - `TaskUpdate` allows explicit null for both fields, as it already does for
    `due_date`.
  - The service validates against the *prospective* values: no
    `planned_time` without `planned_date`, else `ValueError`, which the router
    maps to 422.
- [ ] **Step 4:** Run the file and then the full suite. Expected: PASS.
- [ ] **Step 5:** Commit:
  `feat(tasks): planned date and optional planned time`.

### Task 2: Convert task cards and decouple events from tasks

**Files:**
- Create: `backend/alembic/versions/<rev>_events_tasks_peers.py` (down Task
  1's rev)
- Modify:
  - `backend/app/models/event.py`: drop `kind`, `EventKind`, the `task`
    relationship, `is_card`, `_from_task` and `effective_*`.
  - `backend/app/schemas/event.py`: `EventCreate` loses `kind` and keeps
    `task_name` as a title alias; `EventOut` uses plain `title`, `notes` and
    `completed_at` with no aliases and no `kind`.
  - `backend/app/services/events.py`
  - `backend/app/services/external_sync.py`: stop writing `kind`.
  - `backend/app/routers/events.py`
- Test:
  - `backend/tests/test_peers_migration.py`
  - `backend/tests/test_events_peers.py`
  - Delete `backend/tests/test_task_card_merge.py` (its subject no longer
    exists). In `backend/tests/test_event_completion.py`, remove the card
    tests and invert the task-sync tests.

**Interfaces:**
- Consumes: Task 1's planned fields.
- Produces:
  - Migration constants `CARD_CONVERSION_STATEMENTS` (list of SQL) and
    `DOWNGRADE_STATEMENTS`.
  - `create_event(session, data, user_id)`:
    - title = `data.title or data.task_name`;
    - never mints a task;
    - `task_id` is validated and only linked;
    - tags never inherited from the task.
  - `complete_event` / `uncomplete_event` only touch the event.
  - `roll_over` and `POST /api/events/roll-over` are removed. The route returns
    410 with detail `"moved: POST /api/tasks/re-plan"`.

- [ ] **Step 1: Write the failing migration test.**
  It seeds through raw SQL at the previous head, runs the constants, and
  asserts the following.
  - `test_past_cards_become_linked_plain_events`:
    - title = task name;
    - `completed_at` = the task's;
    - time and tags kept;
    - `task_id` kept.
  - `test_earliest_upcoming_card_plans_the_task_and_is_removed`:
    - `planned_date` and `planned_time` come from its start;
    - `est_minutes` comes from its duration when the task's was NULL, and an
      existing value is kept;
    - the row is gone.
  - `test_further_upcoming_cards_become_linked_events`.
  - `test_task_with_only_past_cards_is_planned_on_the_latest_card_day_without_time`.
  - `test_archived_task_card_keeps_archive_and_minutes`.
  - `test_downgrade_recreates_one_card_per_planned_task` (09:00 when no time;
    `est_minutes` or 30).
  - "Now" is a bound parameter `:now` in the SQL, so tests pin it.
- [ ] **Step 2: Write the failing behaviour tests**
  (`test_events_peers.py`):
  - `test_completing_a_linked_event_leaves_the_task_open`
  - `test_completing_the_task_leaves_linked_events_alone`
  - `test_event_title_never_follows_task_rename`
  - `test_task_name_is_a_title_alias_and_mints_nothing` (the task count is
    unchanged)
  - `test_kind_field_is_rejected_or_ignored` (sending `kind` neither 500s nor
    creates a task)
  - `test_roll_over_route_is_gone` (410)
- [ ] **Step 3:** Run both files. Expected: FAIL.
- [ ] **Step 4:** Implement the migration.
  1. Guard on the `kind` column existing.
  2. Run the conversion statements in this order:
     1. past cards (`start_at < :now`) → plain;
     2. the earliest upcoming card per task → task planned fields;
     3. delete that card;
     4. remaining upcoming cards → plain;
     5. tasks with only past cards → planned on the latest card's date.
  3. Drop `kind` with `batch_alter_table`.
  4. Log the number of tasks that had more than one card.
- [ ] **Step 5:** Implement the model, schema and service changes. Fix every
  test that asserted card semantics: invert it when the peers rule now says
  otherwise, and delete it only when its subject is gone.
- [ ] **Step 6:** Run the full suite. Expected: PASS. Also run the migration
  against a disposable PG16:
  ```bash
  docker run --rm -d -e POSTGRES_PASSWORD=pg -p 55432:5432 --name avery-pg16 postgres:16
  ```
  Then run `alembic upgrade head` and `alembic downgrade -1` with
  `DATABASE_URL=postgresql+asyncpg://postgres:pg@localhost:55432/postgres`.
  Expected: both succeed.
- [ ] **Step 7:** Commit: `feat!: tasks and events are peers; task cards
  converted`.

### Task 3: Drop `is_floating` and add task re-plan

**Files:**
- Create: `backend/alembic/versions/<rev>_drop_is_floating.py` (down Task 2's
  rev)
- Modify: `backend/app/models/task.py`, `backend/app/schemas/task.py`,
  `backend/app/services/tasks.py`, `backend/app/routers/tasks.py`
- Test: `backend/tests/test_tasks.py` (update), `backend/tests/test_task_replan.py`

**Interfaces:**
- Produces:
  - `TaskRePlan { task_ids: list[int] (min 1), to_date: date }`.
  - `re_plan_tasks(session, data, user_id) -> list[Task]`:
    - all-or-nothing;
    - unknown ids or another user's ids → `RePlanRejected("unknown task ids: [...]")`;
    - done or archived tasks → `RePlanRejected("already finished: [...]")`;
    - otherwise each task gets `planned_date = to_date`, keeping
      `planned_time`.
  - `POST /api/tasks/re-plan` returns `list[TaskOut]`.
  - The `is_floating` and `floating_only` params are removed.

- [ ] **Step 1:** Write the failing tests:
  - `test_re_plan_moves_open_tasks_keeping_time`
  - `test_re_plan_is_all_or_nothing`
  - `test_re_plan_rejects_done`
  - `test_is_floating_is_gone_from_task_out`
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement. The downgrade restores `is_floating` as
  `planned_date IS NULL`.
- [ ] **Step 4:** Run the full suite. Expected: PASS.
- [ ] **Step 5:** Commit: `feat(tasks): unscheduled replaces floating; re-plan
  moves open tasks`.

### Task 4: Timed tasks count as time; the week payload carries tasks

**Files:**
- Modify:
  - `backend/app/services/evaluation.py`
  - `backend/app/services/calendar.py` (`get_week`, `get_month`)
  - `backend/app/services/tasks.py` (`task_stats`)
  - `backend/app/schemas/calendar.py` (or wherever the week schema lives):
    `tasks: list[TaskOut]`
- Test: `backend/tests/test_task_time_accounting.py`,
  `backend/tests/test_calendar.py` (add)

**Interfaces:**
- Consumes: `task_window` (Task 1).
- Produces:
  - `task_slice(task) -> EventSlice | None` in `evaluation.py`, with
    `id = -task.id` so ids never collide with events.
  - `evaluate_period` adds the slices of tasks whose window overlaps the
    period.
  - `get_month` adds timed tasks to the per-day minutes and counts.
  - The `get_week` payload adds `tasks`, which holds:
    - tasks with `planned_date` in [monday, next_monday), except an unfinished
      overdue one when this week contains today;
    - every overdue task, when this week contains today;
    - done tasks whose `completed_at.date()` is in the week and later than
      their `planned_date`, placed by the frontend on the completion day.
    - Tasks are sorted by planned date, time (NULLs last), then id.
  - `task_stats` minutes = linked events + the task's own window.
    `upcoming`/`recent` stay events-only (see the spec's phase placement).

- [ ] **Step 1:** Write the failing tests.
  - `test_timed_task_counts_toward_ratios_with_its_tags`
  - `test_untimed_task_does_not_count`
  - `test_midnight_crossing_task_splits_across_days_in_month`
  - `test_event_and_task_with_same_id_both_count_and_overlap_once`: event id N
    and task id N at the same time; minutes doubled; `overlaps ==
    [[N, -N]]` in either order.
  - `test_week_payload_lists_planned_tasks`
  - `test_current_week_carries_overdue_tasks_once`
  - `test_past_week_has_no_overdue_tasks`
  - `test_task_finished_late_is_in_the_week_it_was_finished`
  - `test_task_stats_include_own_timed_window`
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement. `get_week` and `get_month` take a
  `today: date | None` parameter, defaulting to `date.today()`, so the tests
  pin it.
- [ ] **Step 4:** Run the full suite. Expected: PASS.
- [ ] **Step 5:** Commit: `feat: timed tasks count as time; week payload
  carries tasks`.

### Task 5: MCP tools speak peers

**Files:**
- Modify: `backend/mcp_server/shared.py` (instructions), `tools/events.py`,
  `tools/tasks.py`, `tools/today.py`
- Test: `backend/tests/test_mcp_tools_events.py`,
  `test_mcp_tools_tasks.py`, `test_mcp_server.py`, `test_mcp_card_semantics.py`
  (rewrite it as `test_mcp_peers.py`)

**Interfaces:**
- `avery_events`:
  - drop `kind`;
  - `task_id` is described as "Optional: the to-do this time was spent on.
    Links for hour totals only; does not change the to-do.";
  - `roll_over` stays in `_ACTIONS` but raises `ValueError("roll_over moved:
    use avery_tasks action=\"re_plan\" with task_ids and to_date")`.
- `avery_tasks`:
  - add `planned_date` (`YYYY-MM-DD`) and `planned_time` (`HH:MM`, sent as
    `HH:MM:00`), validated locally with the shared helpers;
  - add `re_plan` (`task_ids`, `to_date`);
  - drop `is_floating`;
  - the docstring says "To put a to-do on the calendar, give it planned_date
    (and planned_time for a slot)."
- `avery_today` returns:
  - `events`: no `kind`;
  - `tasks_today`: planned today;
  - `overdue`: the planned-date rule;
  - `open_tasks` as before;
  - each task carries `due_date` and `past_due: bool`.
- Instructions: task and event are peers, with no shared title or done state.

- [ ] **Step 1:** Write the failing tests:
  - `test_events_tool_has_no_kind_param`
  - `test_roll_over_names_re_plan`
  - `test_tasks_tool_plans_a_task`
  - `test_tasks_tool_re_plan`
  - `test_today_splits_today_and_overdue_by_planned_date`
  - `test_instructions_describe_peers` (asserts "task card" is absent and
    "planned_date" is present)
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the full suite. Expected: PASS.
- [ ] **Step 5:** Commit: `feat(mcp): tools describe tasks and events as peers`.

### Task 6: Frontend types, API and calendar items

**Files:**
- Modify:
  - `frontend/src/api/types.ts`:
    - `Task` gains `planned_date` and `planned_time`, and loses `is_floating`;
    - `AveryEvent` drops `kind` from the API shape;
    - `WeekPayload.tasks`.
  - `frontend/src/api/tasks.ts`: `listTasks` params, `rePlanTasks`.
  - `frontend/src/api/events.ts`: drop `rollOverEvents`.
  - `frontend/src/hooks/useEventMutations.ts`: drop `rollOver`.
- Create: `frontend/src/lib/calendarItems.ts` + `calendarItems.test.ts`

**Interfaces:**
- Produces:
  - `type CalendarItem = AveryEvent & { kind: 'event' | 'task'; taskId: number | null }`.
  - `eventItem(e: AveryEvent): CalendarItem` (`kind: 'event'`, `taskId: null`).
  - `taskItem(t: Task): CalendarItem | null`:
    - `null` unless both planned fields are set;
    - `id: -t.id`, `taskId: t.id`, `title: t.name`;
    - `start_at` / `end_at` from `planned_date + planned_time` and
      `est_minutes ?? 30`;
    - `completed_at` set when `status === 'done'`;
    - `source: 'manual'`, `all_day: false`.
  - `stripTasksByDay(tasks: Task[], days: string[], today: string): Map<string, StripEntry[]>`,
    with `StripEntry = { task: Task; overdueFrom: string | null }`:
    - untimed tasks go on their planned day;
    - overdue tasks (open, planned before today, timed or not) go on `today`
      with `overdueFrom = planned_date`;
    - done tasks finished after their planned date go on their completion day;
    - order within a day: overdue first, then by name.
  - Existing consumers of `event.kind` (`chipStyle.ts`, `EventCard.tsx`,
    `MonthChip.tsx`) take `CalendarItem`.

- [ ] **Step 1:** Write the failing vitest cases:
  - `taskItem returns null without a time`
  - `taskItem spans est_minutes, defaulting to 30`
  - `taskItem id is negative and never collides with an event id`
  - `strip puts untimed tasks on their day`
  - `strip moves overdue tasks to today with overdueFrom`
  - `strip shows a late-finished task on its completion day`
  - `strip leaves done-on-time tasks on their planned day`
- [ ] **Step 2:** Run `arch -arm64 npx vitest run src/lib/calendarItems.test.ts`.
  Expected: FAIL.
- [ ] **Step 3:** Implement. Retype the `kind` consumers and fix every
  `npx tsc -b` error the type change surfaces, without changing behaviour yet.
- [ ] **Step 4:** Run `npx vitest run` and `npx tsc -b`. Expected: PASS and
  exit 0.
- [ ] **Step 5:** Commit: `feat(frontend): calendar items and peer API types`.

### Task 7: Week and month views show tasks

**Files:**
- Create: `frontend/src/components/TaskStrip.tsx`
- Modify: `frontend/src/components/WeekGrid.tsx` (the strip row under the
  header banners, fixed height `72px`, `overflow-y-auto`),
  `frontend/src/pages/WeekPage.tsx`,
  `frontend/src/components/QuickCreatePopover.tsx`,
  `frontend/src/pages/MonthPage.tsx`
- Test: `frontend/src/lib/drag.test.ts` (add), plus browser verification

**Interfaces:**
- Consumes: `CalendarItem`, `taskItem`, `stripTasksByDay` (Task 6), and
  `WeekPayload.tasks`.
- Produces: `taskPatchFromDrag(item: CalendarItem, plan): TaskUpdate` in
  `frontend/src/lib/drag.ts`:
  - a move → `{ planned_date, planned_time }`;
  - a resize → `{ est_minutes }` only, with a minimum of 15;
  - a resize of the start edge → `{ planned_time, est_minutes }`, so the end
    stays put.
- Behaviour:
  - Grid items = `events.map(eventItem)` + timed, non-overdue tasks of the
    week via `taskItem`.
  - A task item's checkbox sends PATCH `status: done` / `todo`.
  - Clicking a task item opens `/tasks/{id}`.
  - Strip rows: checkbox, name (opens the task page), and `from {Mon Nov 30}`
    when overdue. A done row is struck through and greyed.
  - Quick-create with the Task toggle sends `createTask` with `planned_date`,
    `planned_time` and `est_minutes` = the chosen span. Event creation no
    longer sends `kind`.
  - Month: each day lists that day's tasks (planned, plus overdue on today)
    after its events, as a compact row with a checkbox, using the existing
    overflow treatment.

- [ ] **Step 1:** Write the failing vitest cases:
  - `taskPatchFromDrag move sets planned date and time`
  - `taskPatchFromDrag end-resize sets only est_minutes`
  - `taskPatchFromDrag start-resize keeps the end`
  - `taskPatchFromDrag clamps to 15 minutes`
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run vitest and tsc, then verify in the browser preview
  (`avery-frontend`, `avery-backend`) with the QA account:
  - a timed task is drawn outlined;
  - dragging it to another day persists after a reload;
  - the strip scrolls when it holds more than 3 tasks;
  - ticking in the strip marks the task done.
- [ ] **Step 5:** Commit: `feat(frontend): tasks on the week and month views`.

### Task 8: Task page relayout; event link; Tasks page Unscheduled

**Files:**
- Create: `frontend/src/components/StatusBar.tsx`,
  `frontend/src/components/StatusBar.test.tsx` (or a pure
  `statusSegments()` helper with its tests)
- Modify:
  - `frontend/src/pages/TaskDetailPage.tsx`: rewrite the layout; remove
    `TaskForm` and Edit details.
  - `frontend/src/pages/EventDetailPage.tsx`: a `Time spent on` row.
  - `frontend/src/pages/TasksPage.tsx`, `frontend/src/lib/taskGroups.ts` (+
    test).
  - `frontend/src/components/TaskForm.tsx`: remove Floating; add Planned
    date. It is now used only by TasksPage create.
- Test: `frontend/src/lib/taskGroups.test.ts` (update)

**Interfaces:**
- Produces:
  - `statusSegments(status): { key: 'todo'|'doing'|'done'; label; filled: boolean; current: boolean }[]`.
    `filled` is true for the current segment and every earlier one.
  - `groupActiveTasksByPlannedDate(tasks, today): { key; plannedDate: string | null; overdue: boolean; tasks }[]`.
    It replaces the due-date grouping, with the overdue section first. The
    `null` section is labelled `Unscheduled` and comes last.

Task page layout:
- **Top grid.** It uses the same `dl grid grid-cols-[7rem_1fr]` classes as
  EventDetailPage.
  - Title: an inline input, saved on blur or Enter.
  - When:
    - planned date (date input, with a "Clear" link);
    - time (time input, enabled only with a date);
    - duration (a number input in minutes, placeholder `30`);
    - all on one line, each saved on blur.
  - Categories: chips that save on toggle.
  - Notes: a bordered textarea with the placeholder `Add notes…`, saved on
    blur.
- **Status:** a `StatusBar` under the title. Clicking a segment PATCHes the
  status. Archived shows the `archived` pill plus `Restore`, as today.
- **`Task details` section:**
  - Priority: a segmented control (Low / Normal / High).
  - Due date: date input, red text when past and the task is unfinished.
  - Time spent: the existing three stats.
  - Linked events: the Upcoming and Recent event lists, hidden when both are
    empty.
- **Footer:** Archive.

Event page:
- A `Time spent on` row: a `<select>` of open tasks plus "None".
- It PATCHes `task_id`, which therefore joins `EventUpdate` as nullable in this
  task. Add the backend test
  `test_event_task_link_can_be_set_and_cleared` to
  `backend/tests/test_events_peers.py`.

- [ ] **Step 1:** Write the failing tests:
  - vitest: `statusSegments fills up to the current status`;
  - vitest: `groups by planned date with overdue first and Unscheduled last`;
  - pytest: `test_event_task_link_can_be_set_and_cleared`.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run backend pytest, vitest and tsc, then verify in the
  browser:
  - every task field edits in place and survives a reload;
  - the status bar switches status;
  - the event's `Time spent on` link sets and clears.
- [ ] **Step 5:** Commit: `feat(frontend): task page mirrors the event page;
  status bar; Unscheduled`.
