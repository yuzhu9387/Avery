# Tasks and Events as Peers — Phase 2 (Reminders) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Reminders can target an event or a task, can be "N minutes before" the
target's start (and follow it when it moves), and actually reach the user in-app
through a notification bell beside the avatar.

**Architecture:**
- **Backend.** `reminders` gains `event_id` (exactly one of `task_id` /
  `event_id`), `offset_minutes` and `read_at`. `remind_at` stays the stored fire
  time; the reminders service recomputes it for unsent offset reminders whenever
  an event or task service changes the target's start. The sweep marking
  `sent_at` *is* in-app delivery. A new `GET /api/notifications` lists sent,
  non-dismissed reminders with a summary of their target.
- **Frontend.** A shared `RemindersRow` (presets + custom time, chips) sits in
  the top grid of both detail pages. A `NotificationBell` beside the sidebar
  avatar polls the notifications list.

**Tech Stack:** FastAPI, SQLAlchemy 2 async, Alembic, pytest-asyncio; React 18,
React Query, Vitest, Tailwind.

**Spec:** `docs/superpowers/specs/2026-12-02-tasks-and-events-as-peers-design.md`,
Phase 2 only. Repeat and series reminder defaults (`repeat_rules.reminder_offsets`)
are Phase 3 and are not touched here.

## Global Constraints

- **Commands:**
  - Backend, from `backend/`: `arch -arm64 <venv>/bin/python -m pytest -q`
    (`python -m` so the checkout's own `app` package is imported).
  - Frontend, from `frontend/`: `arch -arm64 npx vitest run` and
    `arch -arm64 npx tsc -b`.
- **Alembic:**
  - one new revision, `down_revision = "c3d8a6f1e2b4"`; single head;
  - SQL exposed as module constants; column/constraint guards against the dev
    server's `create_all`;
  - every alembic command sets `DATABASE_URL` explicitly, to a temp SQLite file or
    a disposable Postgres 16 on port 55433 (container `avery-pg-phase2`).
- **Targets:** exactly one of `task_id` / `event_id`, enforced by a CHECK
  constraint (`ck_reminders_one_target`) and, before it, by the schema (422).
- **Which events:** `source` in (`manual`, `agent`). `routine`, `google`, `lark`
  → 422.
- **Target start:** event `start_at`; timed task `planned_date + planned_time`;
  untimed task `planned_date` at 09:00; a task with no planned date has none.
- **Offsets:** `remind_at = start - offset_minutes`. Recomputed for every
  *unsent* offset reminder when the target's start changes. Absolute reminders
  (`offset_minutes` null) never move.
- **Firing:** event reminders always eligible; task reminders unless the task is
  archived (done tasks still fire). The sweep marks `sent_at` exactly once.
- **Delivery:** in-app only. No channel select in the UI.
- **UI copy:** row label `Reminders`; presets `At start`, `5 min before`,
  `15 min before`, `30 min before`, `1 hour before`, `1 day before`, `Custom time…`;
  bell `Notifications`, `Mark all read`, empty state `No notifications.`

## Review Focus

1. `_not_archived()` once `task_id` can be NULL: an event reminder must be due,
   listed and notified. Pinned in Task 2
   (`test_event_reminders_are_due_and_listed`).
2. Recompute touches only unsent offset reminders of the moved target — never an
   absolute one, never a sent one, never another target's. Pinned in Task 2.
3. Two overlapping sweeps (Cloud Scheduler retry) hand out a reminder once:
   `mark_sent` is a conditional `UPDATE … WHERE sent_at IS NULL`. Pinned in
   Task 2 (`test_mark_sent_twice_reports_once`).
4. Downgrade drops event reminders (no column for them) and round-trips task
   reminders, offset ones becoming plain absolute ones. Pinned in Task 1.
5. Notification dropdown closes on Escape without also closing the overlay
   behind it (`listenEscape(document, …)`), and on an outside click.

---

### Task 1: Migration and model — polymorphic target, offset, read state

**Files:**
- Create: `backend/alembic/versions/d6f3b8e1a2c7_reminder_targets.py`
  (down `c3d8a6f1e2b4`)
- Modify: `backend/app/models/reminder.py`
- Test: `backend/tests/test_reminder_targets_migration.py`

**Interfaces:**
- `Reminder.task_id: int | None`, `Reminder.event_id: int | None` (FK
  `events.id` ON DELETE CASCADE, indexed `ix_reminders_event_id`),
  `Reminder.offset_minutes: int | None`, `Reminder.read_at: datetime | None`.
- `CheckConstraint(ONE_TARGET_SQL, name="ck_reminders_one_target")`, with
  `ONE_TARGET_SQL = "(task_id IS NULL) <> (event_id IS NULL)"` shared by model
  and migration (the migration keeps its own literal copy, as revisions must not
  import app code that can change later).
- Migration constants: `ONE_TARGET_SQL`, `DROP_EVENT_REMINDERS_SQL`.

- [ ] **Step 1:** Write failing tests:
  - `test_upgrade_adds_targets_and_downgrade_round_trips_task_reminders`
    (SQLite file: upgrade head; insert a task reminder with an offset and an
    event reminder; downgrade one; the task reminder keeps its `remind_at`, the
    event reminder is gone, `event_id`/`offset_minutes`/`read_at` are gone and
    `task_id` is NOT NULL again; upgrade head again succeeds).
  - `test_check_rejects_both_and_neither_target` (raw inserts on the upgraded
    file raise `IntegrityError`).
  - `test_single_head`.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement with `batch_alter_table` (named FK
  `fk_reminders_event_id_events`), guarded per column/constraint.
- [ ] **Step 4:** Full suite PASS; up → down → up on SQLite and PG16.
- [ ] **Step 5:** Commit `feat(reminders): target an event or a task; offset and read state`.

### Task 2: Service — targets, offsets, recompute, firing rules

**Files:**
- Modify: `backend/app/schemas/reminder.py`, `backend/app/services/reminders.py`,
  `backend/app/routers/reminders.py`, `backend/app/services/events.py`
  (`update_event`, `move_event`), `backend/app/services/tasks.py`
  (`update_task`, `re_plan_tasks`)
- Test: `backend/tests/test_reminder_targets.py`; adjust
  `backend/tests/test_reminders.py` where the old schema is asserted.

**Interfaces:**
- `ReminderCreate { task_id?, event_id?, remind_at?, offset_minutes? (0..40320), channel }`:
  exactly one target and exactly one of `remind_at` / `offset_minutes`, else 422.
- `ReminderUpdate` adds `offset_minutes` and `read: bool`; `remind_at` and
  `offset_minutes` are mutually exclusive; setting `remind_at` makes the reminder
  absolute; changing the fire time of a sent reminder re-arms it (`sent_at` and
  `read_at` cleared).
- `ReminderOut` adds `event_id`, `offset_minutes`, `read_at`; `task_id` nullable.
- `GET /api/reminders` gains `event_id`.
- Service: `target_start(target) -> datetime | None`,
  `recompute_for_event(session, event)`, `recompute_for_task(session, task)`
  (no commit; callers commit), `TargetNotFound` (404), `TargetRejected` (422).
  `mark_sent` returns `None` when the reminder was already sent.

- [ ] **Step 1:** Failing tests:
  - `test_create_event_reminder_with_offset_computes_remind_at`
  - `test_create_task_offset_uses_planned_time_or_nine`
  - `test_task_offset_without_planned_date_is_422`
  - `test_exactly_one_target_is_enforced` (both / neither → 422)
  - `test_exactly_one_of_remind_at_and_offset` 
  - `test_routine_and_synced_events_reject_reminders`
  - `test_event_reminders_are_due_and_listed`
  - `test_offset_reminder_follows_event_update_and_move`
  - `test_offset_reminder_follows_task_plan_and_re_plan`
  - `test_absolute_and_sent_reminders_do_not_move`
  - `test_done_task_reminder_fires_archived_does_not`
  - `test_deleting_event_cascades_its_reminders`
  - `test_update_offset_recomputes_and_remind_at_makes_absolute`
  - `test_read_sets_and_clears_read_at`
  - `test_mark_sent_twice_reports_once`
  - `test_another_users_event_is_404`
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Full suite PASS.
- [ ] **Step 5:** Commit `feat(reminders): offsets follow their target; event reminders fire`.

### Task 3: Notifications API, one-minute sweep

**Files:**
- Create: `backend/app/routers/notifications.py`, `backend/app/schemas/notification.py`
- Modify: `backend/app/services/reminders.py`, `backend/app/main.py`,
  `backend/app/scheduler/jobs.py`, `DEPLOY.md` (section 7)
- Test: `backend/tests/test_notifications.py`, `backend/tests/test_scheduler.py`,
  `backend/tests/test_auth.py` (auth-required list)

**Interfaces:**
- `GET /api/notifications?limit=50` → `list[NotificationOut]`, newest first
  (`sent_at` desc, id desc): sent, not dismissed, task not archived.
  `NotificationOut { id, remind_at, sent_at, read_at, offset_minutes, target }`,
  `target { kind: "event"|"task", id, title, start_at: datetime|None, timed: bool, done: bool }`.
- `POST /api/notifications/read-all` → `{"updated": n}`.
- `REMINDER_SWEEP_TRIGGER = CronTrigger(minute="*")`.

- [ ] **Step 1:** Failing tests:
  - `test_notifications_list_sent_undismissed_newest_first`
  - `test_notification_target_summary_for_event_and_task`
  - `test_read_all_marks_only_unread_sent`
  - `test_notifications_are_per_user`
  - `test_sweep_runs_every_minute`
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement; DEPLOY.md documents
  `gcloud scheduler jobs update http avery-sweep-reminders --schedule="* * * * *"`.
- [ ] **Step 4:** Full suite PASS.
- [ ] **Step 5:** Commit `feat(notifications): in-app notification list; sweep every minute`.

### Task 4: MCP `avery_reminders`

**Files:**
- Modify: `backend/mcp_server/tools/reminders.py`
- Test: `backend/tests/test_mcp_tools_reminders_reports.py`

**Interfaces:** `event_id`, `offset_minutes`, `read` params. Create needs exactly
one of `task_id`/`event_id` and exactly one of `remind_at`/`offset_minutes`,
checked before any HTTP call. `list` filters by either. Docstring: event or task
target, in-app only, swept every minute.

- [ ] **Step 1:** Failing tests:
  - `test_reminder_create_on_an_event_with_offset`
  - `test_reminder_create_needs_exactly_one_target`
  - `test_reminder_create_needs_exactly_one_time`
  - `test_reminders_list_filters_by_event`
  - `test_reminder_update_offset_and_read`
  (replacing `test_reminders_attach_to_tasks_not_events`)
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5:** Commit `feat(mcp): reminders target events or tasks, with offsets`.

### Task 5: Frontend types, API and reminder helpers

**Files:**
- Modify: `frontend/src/api/types.ts`, `frontend/src/api/reminders.ts`,
  `frontend/src/api/keys.ts`
- Create: `frontend/src/api/notifications.ts`, `frontend/src/lib/reminders.ts`,
  `frontend/src/lib/reminders.test.ts`

**Interfaces:**
- `REMINDER_PRESETS: { offset: number; label: string }[]`
- `reminderLabel(r: Reminder): string` (preset label, generic "N min/hours/days
  before", or the absolute date-time)
- `relativeLabel(at: Date, now: Date, timed?: boolean): string` (`now`,
  `in 15 min`, `2h ago`, `in 3d`; untimed → `today` / `tomorrow` / `yesterday` /
  `in 3d` / `3d ago`)
- `notificationHref(n): string`, `unreadCount(ns): number`,
  `canUseOffsets(target)`.

- [ ] **Step 1:** Failing vitest cases for each helper.
- [ ] **Step 2–4:** FAIL → implement → PASS + tsc.
- [ ] **Step 5:** Commit `feat(frontend): reminder and notification helpers`.

### Task 6: Reminders row on the event and task pages

**Files:**
- Create: `frontend/src/components/RemindersRow.tsx`
- Modify: `frontend/src/pages/EventDetailPage.tsx` (row after When; hidden for
  routine/google/lark), `frontend/src/pages/TaskDetailPage.tsx` (row after When;
  `RemindersSection` and the channel select removed)

- [ ] **Step 1:** Implement (the logic is in Task 5's tested helpers).
- [ ] **Step 2:** vitest + tsc PASS.
- [ ] **Step 3:** Commit `feat(frontend): Reminders row on event and task pages`.

### Task 7: Notification bell

**Files:**
- Create: `frontend/src/components/NotificationBell.tsx`
- Modify: `frontend/src/components/CalendarSidebar.tsx`, `frontend/src/components/icons.tsx`

**Behaviour:** badge = unread count; dropdown opens upward, newest first; a row
click navigates (keeping the calendar context) and marks read; × dismisses;
`Mark all read`; `refetchInterval: 60_000`, `refetchOnWindowFocus: true`; closes
on Escape (`listenEscape(document, …)`) and outside mousedown.

- [ ] **Step 1:** Implement.
- [ ] **Step 2:** vitest + tsc PASS; full backend suite PASS.
- [ ] **Step 3:** Commit `feat(frontend): notification bell beside the avatar`.
