# Tasks and Events as Peers — Phase 3 (Repeat) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to
> implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Events (manual/agent) and tasks can repeat. Occurrences are real rows,
materialized 8 weeks ahead; edits and deletes ask for a scope (Only this / This
and following / All); the task and event pages show the series' Upcoming / Past.

**Architecture:**
- **Backend.** A new `repeat_rules` table holds the pattern *and* the template
  each occurrence is built from (`kind` = event|task, `template` JSON).
  `repeat_skips` records deleted event occurrences. `tasks` and `events` gain
  `repeat_rule_id` (FK, `ON DELETE SET NULL`), `repeat_index_date`,
  `repeat_detached`. Pure date math lives in `app/services/recurrence.py`; all
  series behaviour (create, extend, edit scopes, delete scopes, rule change,
  series lists) lives in `app/services/repeat.py`, which the event and task
  services call into. Extension runs from `get_week` (lazy) and from the Sunday
  roll job, for every user with a rule.
- **Frontend.** `lib/recurrence.ts` mirrors the backend date math (preview and
  labels). A `RepeatEditor` row sits right after When on both detail pages; a
  `SeriesScopeDialog` asks for the scope of a field edit or a delete/archive on
  a series member; a `SeriesLists` pair (Upcoming / Past) sits in the details
  section. The week strip collapses a series' missed occurrences into one entry
  with a "missed N" badge.

**Tech Stack:** FastAPI, SQLAlchemy 2 async, Alembic, pytest-asyncio; React 18,
React Query, Vitest, Tailwind.

**Spec:** `docs/superpowers/specs/2026-12-02-tasks-and-events-as-peers-design.md`
— "Repeat", the repeat parts of "Data model", "Overdue repeating tasks",
"Upcoming / Past", "Phase placement of the Upcoming / Past lists", "MCP tools",
"Testing". Reminders (incl. using `reminder_offsets`) are Phase 2 and out of
scope here.

## Global Constraints

- **Commands:**
  - Backend, from `backend/`:
    `arch -arm64 /Users/guoyuzhu/avery/backend/.venv/bin/python -m pytest -q`.
  - Frontend, from `frontend/` (node_modules symlinked, never committed):
    `arch -arm64 npx vitest run` and `arch -arm64 npx tsc -b`.
  - Alembic only ever with an explicit `DATABASE_URL` in the same command,
    pointing at a temp SQLite inside the worktree or the disposable Postgres 16
    container `avery-pg-phase3` on port 55434 (removed afterwards).
- **Alembic:** single head; new revision's `down_revision = "c3d8a6f1e2b4"`;
  `has_table` / column guards against the dev server's `create_all`; must
  round-trip up → down → up on SQLite and PG16.
- **Who repeats:** manual and agent events, and any task. Routine and
  google/lark events → 422. A repeating task must have a `planned_date`.
- **Patterns v1:** daily every N; weekly on ISO weekdays (1=Mon..7=Sun) every N
  weeks (weeks counted from the Monday of `starts_on`); monthly on
  `month_day`, every N months, skipping months without that day; optional
  inclusive `until`. Naive dates only.
- **Horizon:** materialize through `today + 8 weeks` (exclusive). Opening a week
  extends through that week's end too, capped at `today + 366 days`.
  Idempotent on `(rule, index_date)`; event skips are honoured.
- **Scopes:** `this` (default) | `following` | `all`.
  - Edit `this` sets `repeat_detached = true` (a status/completion change never
    detaches and never copies).
  - Edit `following` splits: old rule `until = index - 1`, new rule from this
    index; every occurrence at or after the index moves to the new rule (so
    detached ones keep their slot), the change applies to the non-detached ones.
  - Edit `all` applies to every non-detached occurrence, past included. A time
    change re-times each on its own index date; title/name, notes, tags,
    duration (and task priority/est/custom fields/due offset) copy.
  - A date change (event start date, task planned date) is `this`-only → 422
    otherwise.
  - Delete events: `this` = delete + skip; `following` = `until = index - 1` +
    delete non-detached at/after index (plus the row itself); `all` = delete
    all non-detached + the row + the rule (survivors unlinked).
  - Tasks are never hard-deleted: the same scopes archive instead; no skips;
    `all` also sets `until = today`.
- **Rule change** (`PUT /{kind}/{id}/repeat`) is "all" by definition: remove
  (delete / archive+unlink for tasks) non-detached occurrences that no longer
  match, generate missing, keep matching ones untouched. `null` = stop
  repeating from this occurrence on.
- **Overdue repeating tasks:** one strip entry per series on today ("missed N"
  badge) — today's occurrence if any, else the latest missed; older missed ones
  stay on their own days.
- **UI copy:** row label `Repeat`; options `None`, `Daily`, `Weekly`,
  `Monthly`; `every N day(s)/week(s)/month(s)`; ends `Never` / `On`; scope
  choices `Only this`, `This and following`, `All`; lists `Upcoming`, `Past`;
  badge `missed N`.
- **No reminders code.** `repeat_rules.reminder_offsets` is stored (default
  `[]`) and returned, never used.

## Review Focus

1. "All" with a time change re-times *past* non-detached occurrences on their
   own index dates and never touches `completed_at` / task status. Pinned in
   Task 4.
2. "This and following" moves detached occurrences after the split to the new
   rule, so the new rule never regenerates a twin in their slot. Pinned in
   Task 4.
3. Deleting a *detached* event occurrence with "Only this" still records a skip
   (its slot would otherwise regenerate). Pinned in Task 5.
4. A rule change keeps matching occurrences' completion and archives (tasks) /
   deletes (events) only non-detached non-matching ones. Pinned in Task 6.
5. `roll_next_week` extends series for a user with no routine. Pinned in
   Task 7.
6. The week payload keeps missed occurrences of a series on their own past
   days, and the strip shows one entry per series with the right count. Pinned
   in Tasks 7 and 10.

---

### Task 1: Recurrence math (pure, backend)

**Files:** Create `backend/app/services/recurrence.py`; Test
`backend/tests/test_recurrence.py`.

**Interfaces (produces):**
- `@dataclass(frozen=True) class Pattern: freq: str; interval: int;
  weekdays: tuple[int, ...]; month_day: int | None; starts_on: date;
  until: date | None`
- `matches(p: Pattern, day: date) -> bool`
- `dates_between(p: Pattern, start: date, end_exclusive: date) -> list[date]`
- `validate(p: Pattern) -> None` (raises `ValueError`)

- [ ] Tests: `test_daily_every_day`, `test_daily_every_three_days`,
  `test_weekly_on_chosen_weekdays`, `test_weekly_every_two_weeks_counts_from_start_monday`,
  `test_weekly_never_before_starts_on`, `test_monthly_31st_skips_short_months`,
  `test_monthly_29th_in_leap_and_common_february`, `test_monthly_every_two_months`,
  `test_until_is_inclusive`, `test_window_is_half_open`,
  `test_year_boundary`, `test_validate_rejects_bad_specs`.
- [ ] Run → FAIL; implement; run → PASS; commit
  `feat(repeat): recurrence date math`.

### Task 2: Schema — repeat_rules, repeat_skips, occurrence columns

**Files:** Create `backend/app/models/repeat.py`,
`backend/alembic/versions/e5b9d3a7c1f2_repeat_rules.py` (down `c3d8a6f1e2b4`);
Modify `backend/app/models/{__init__,task,event}.py`; Test
`backend/tests/test_repeat_migration.py`.

**Interfaces (produces):**
- `RepeatRule(id, user_id, kind, freq, interval, weekdays JSON, month_day,
  starts_on, until, template JSON, reminder_offsets JSON=[], created_at)`
- `RepeatSkip(id, repeat_rule_id FK CASCADE, index_date)` unique pair.
- `Task`/`Event`: `repeat_rule_id` (FK `repeat_rules.id` SET NULL, indexed),
  `repeat_index_date`, `repeat_detached` (default false).

- [ ] Tests: `test_upgrade_adds_repeat_schema_and_downgrade_removes_it`
  (alembic on temp SQLite: head → c3d8a6f1e2b4 → head),
  `test_upgrade_tolerates_precreated_tables` (create_all-style pre-created
  tables, then upgrade from c3d8a6f1e2b4).
- [ ] Implement, run, then manual round-trip on PG16; commit
  `feat(repeat): repeat rules, skips and occurrence columns`.

### Task 3: Create a series and materialize it

**Files:** Create `backend/app/services/repeat.py`,
`backend/app/schemas/repeat.py`; Modify `schemas/{event,task}.py`
(`repeat` on create; repeat fields on Out), `services/{events,tasks}.py`,
`routers/{events,tasks}.py`; Test `backend/tests/test_repeat_create.py`.

**Interfaces (produces):**
- `RepeatSpec(freq, interval=1, weekdays=[], month_day=None, until=None)`;
  `RepeatRuleOut`.
- `EventCreate.repeat`, `TaskCreate.repeat: RepeatSpec | None`.
- `EventOut`/`TaskOut`: `repeat_rule_id`, `repeat_index_date`,
  `repeat_detached`.
- `repeat.HORIZON_WEEKS = 8`; `repeat.horizon(today) -> date`;
  `repeat.start_series(session, row, spec, today) -> row` (returns the first
  occurrence); `repeat.extend_rule(session, rule, through) -> int`;
  `repeat.extend_user(session, user_id, through) -> int`;
  `repeat.RepeatRejected(ValueError)`.

- [ ] Tests: `test_create_event_with_weekly_repeat_materializes_8_weeks`,
  `test_create_returns_first_matching_occurrence`,
  `test_create_task_with_repeat_requires_planned_date`,
  `test_create_task_series_each_occurrence_own_row`,
  `test_extend_is_idempotent_and_respects_skips`,
  `test_routine_source_cannot_repeat`, `test_repeat_with_no_dates_is_422`,
  `test_monthly_31st_series_skips_short_months`,
  `test_template_copies_tags_notes_link_and_due_offset`.
- [ ] Commit `feat(repeat): create repeating events and tasks`.

### Task 4: Edit scopes

**Files:** Modify `services/repeat.py`, `services/{events,tasks}.py`,
`routers/{events,tasks}.py` (`scope` query param on PATCH); Test
`backend/tests/test_repeat_edit.py`.

**Interfaces (produces):** `Scope = Literal["this","following","all"]`;
`update_event(..., scope="this")`; `update_task(..., scope="this")`.

- [ ] Tests: `test_edit_only_this_detaches`,
  `test_status_change_never_detaches_or_copies`,
  `test_edit_all_changes_past_but_not_completion`,
  `test_edit_all_time_change_keeps_each_index_date`,
  `test_edit_all_skips_detached`,
  `test_edit_following_splits_the_rule`,
  `test_edit_following_moves_detached_and_skips_to_new_rule`,
  `test_edit_following_at_first_occurrence_is_all`,
  `test_date_change_needs_scope_this`,
  `test_task_edit_all_copies_name_priority_and_due_offset`,
  `test_scope_on_non_series_row_is_plain_edit`.
- [ ] Commit `feat(repeat): edit a series with a scope`.

### Task 5: Delete / archive scopes

**Files:** Modify `services/repeat.py`, `services/events.py`
(`delete_event(..., scope)`), `services/tasks.py`
(`archive_task(..., scope, today)`), routers; Test
`backend/tests/test_repeat_delete.py`.

- [ ] Tests: `test_delete_only_this_records_skip`,
  `test_delete_detached_only_this_records_skip`,
  `test_delete_following_sets_until_and_keeps_past`,
  `test_delete_all_removes_rule_keeps_detached_unlinked`,
  `test_archive_task_only_this_is_not_regenerated`,
  `test_archive_task_following`, `test_archive_task_all_sets_until_today`.
- [ ] Commit `feat(repeat): delete and archive a series with a scope`.

### Task 6: Rule change and series lists

**Files:** Modify `services/repeat.py`, routers (`PUT /api/events/{id}/repeat`,
`PUT /api/tasks/{id}/repeat`, `GET /api/events/{id}/series`,
`GET /api/tasks/{id}/series`); Test `backend/tests/test_repeat_rule_change.py`.

**Interfaces (produces):** `RepeatSet { repeat: RepeatSpec | null }`;
`SeriesOut { rule: RepeatRuleOut | null, upcoming: [..10], past: [..10] }`
(other occurrences only; archived excluded; upcoming = index date ≥ today
ascending, past = < today descending).

- [ ] Tests: `test_rule_change_keeps_matching_completion`,
  `test_rule_change_removes_non_matching_and_generates_missing`,
  `test_rule_change_keeps_detached`,
  `test_task_rule_change_archives_and_unlinks_non_matching`,
  `test_set_repeat_on_plain_event_starts_series_here`,
  `test_set_repeat_null_stops_from_here`,
  `test_series_lists_upcoming_and_past`, `test_series_of_plain_task_is_empty`.
- [ ] Commit `feat(repeat): change a series' rule; list its occurrences`.

### Task 7: Extension from the roll job and the week view; overdue series

**Files:** Modify `scheduler/jobs.py` (`roll_next_week`),
`services/calendar.py` (`get_week`, `week_tasks`); Test
`backend/tests/test_repeat_roll.py`.

- [ ] Tests: `test_roll_extends_series_for_user_without_routine`,
  `test_roll_keeps_routine_summary_shape`,
  `test_opening_a_far_week_extends_through_it_capped`,
  `test_week_keeps_missed_occurrences_on_their_own_days`,
  `test_current_week_carries_every_missed_occurrence`.
- [ ] Commit `feat(repeat): extend series weekly and on read`.

### Task 8: MCP `repeat` and `scope`

**Files:** Modify `backend/mcp_server/tools/{events,tasks}.py`; Test
`backend/tests/test_mcp_tools_events.py`, `test_mcp_tools_tasks.py`.

- [ ] Tests (each tool): `test_create_passes_repeat`,
  `test_update_passes_scope_as_query`, `test_delete_passes_scope`
  (`archive` for tasks), `test_update_with_repeat_puts_rule`,
  `test_repeat_none_stops_series`, `test_series_action`,
  `test_bad_scope_is_rejected`.
- [ ] Commit `feat(mcp): repeat and scope on events and tasks`.

### Task 9: Frontend recurrence + API

**Files:** Create `frontend/src/lib/recurrence.ts` (+ test); Modify
`src/api/{types,events,tasks,keys}.ts`.

**Interfaces (produces):** `RepeatSpec`, `RepeatRule`, `Series` types;
`matches`, `datesBetween`, `nextDates(spec, startsOn, from, n)`,
`describeRepeat(spec)`, `defaultSpec(freq, day)`; `updateEvent(id, body,
scope?)`, `deleteEvent(id, scope?)`, `setEventRepeat`, `getEventSeries`, and
the task equivalents.

- [ ] Tests mirror Task 1 plus `describeRepeat` labels.
- [ ] Commit `feat(frontend): recurrence helpers and repeat API`.

### Task 10: Week strip — one entry per missed series

**Files:** Modify `src/lib/calendarItems.ts` (+ test),
`src/components/TaskStrip.tsx`.

- [ ] Tests: `test series with today's occurrence shows it with missed N`,
  `latest missed represents a series without today's`,
  `older missed occurrences stay on their own days`,
  `timed representative leaves the grid`, `non-repeating overdue unchanged`.
- [ ] Commit `feat(frontend): missed repeating tasks collapse to one entry`.

### Task 11: Repeat row, scope dialog, Upcoming / Past

**Files:** Create `src/components/RepeatEditor.tsx`,
`src/components/SeriesScopeDialog.tsx`, `src/components/SeriesLists.tsx`,
`src/lib/repeatDraft.ts` (+ test); Modify `src/pages/EventDetailPage.tsx`,
`src/pages/TaskDetailPage.tsx`.

- [ ] Tests (pure): `repeatDraft` round-trips spec ↔ draft, weekday toggling
  never empties the set, interval clamps to ≥ 1, `canRepeatEvent` excludes
  routine/google/lark.
- [ ] Commit `feat(frontend): repeat row, series scope dialog, upcoming and past`.

### Task 12: Verification

- [ ] Full backend + frontend suites, `tsc -b`; alembic up → down → up on
  SQLite and PG16 (container removed afterwards).
