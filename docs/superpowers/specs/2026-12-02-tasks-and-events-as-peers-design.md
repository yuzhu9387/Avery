# Tasks and events as peers, with repeat and reminders — design

**Date:** 2026-12-02
**Status:** draft, awaiting approval
**Supersedes:** `2026-12-01-event-task-model-proposal.md` (Fable's proposal kept a
task-owns-its-slots model. The user chose peers instead.) Also reverses the "a
card IS its task" rule from `2026-12-01-task-card-merge-design.md`.

## Intent

The user thinks of an **event** as a *time* and a **task** as a *thing*.

- A meeting with someone is an event.
- Filling in a form is a task.

Both live on the calendar but look different. Neither is nested inside the
other. Today a task has no time of its own: to reach the calendar it borrows an
event with `kind="task"` (a "task card"), so title, notes and done-state are
shared through that card. That coupling is what makes the model feel muddled,
and it goes away.

Both kinds also need **repeat** and **reminders**. Reminders must actually
reach the user, in-app.

## Decisions the user made

1. **Peers, with an optional link.** Task and event are separate objects.
   - An event may optionally say which task it was time spent on
     (`events.task_id`). This is only for hour totals.
   - Title, notes and done-state are never shared.
   - Deleting or finishing one never changes the other.
2. **Two tables, not one.** The `tasks` and `events` tables stay. Reminders and
   repeat rules are shared machinery that either kind can use.
3. **A task has its own time.**
   - It has a *planned date* plus an optional *planned time*.
   - The *due date* is a separate field, because planned day and deadline often
     differ for this user.
4. **Calendar placement of tasks:**
   - **Planned date, no time:** a fixed-height strip at the top of that day's
     column, between the date header and the time grid. It scrolls inside
     itself when full. Each task has a checkbox to complete it right there.
   - **Planned date and time:** on the time grid, styled differently from an
     event.
   - **No planned date:** not on the calendar. It appears in the Tasks page's
     automatic **Unscheduled** list. The manual "Floating" checkbox
     (`is_floating`) is removed.
5. **Task page layout mirrors the event page.**
   - The same label/value grid holds the fields both kinds share.
   - Task-only fields go in a section below.
   - There is no "Edit details" button: every field is editable in place.
6. **Status is a clickable progress bar** (todo → doing → done), not a
   dropdown. Clicking a segment sets that status.
7. **Routine is a background layer.** Other events never block it. This shipped
   as `64a96f5`, before this design.
8. **Editing "all" of a repeating series changes past occurrences too.**
9. **Reminders are delivered in-app.** A delivered reminder appears in a
   notification dropdown beside the user's avatar (bottom of the sidebar).

## Goals

- Create a task or an event from the same quick-create popover, with a kind
  toggle. A task created there gets its own planned date and time. No card
  event is created.
- Every task with a planned date is visible on the week view, and can be
  completed from there in one click.
- Repeat works for both events and tasks.
- Reminders can be set on any event or task (including repeating ones) and
  show up in the notification dropdown when due.
- No data is lost moving from today's schema.
- MCP tools (used by Claude and the Lark bot) keep working, with updated
  descriptions.

## Non-goals

- Lark, browser or iOS push delivery. The `channel` column stays, but only
  `inapp` is delivered and offered.
- Merging the two tables.
- Repeat for externally synced events. Google and Lark own their recurrences.
  Avery shows the occurrences the provider sends.
- Per-occurrence notes for repeating items. Each occurrence is its own row, so
  it already has notes; there is no special UI.
- Routines change only as stated in decision 7.

## Anti-goals

- Completing an event marks a task done, or vice versa. Today
  `complete_event` on any event with a `task_id` marks the task done; that
  stops.
- A task or event created by migration loses its time, notes, tags or done
  state.
- An overdue, unfinished task silently disappears into a past day.

## Constraints

- FastAPI + SQLAlchemy 2 async. Alembic conventions apply:
  - single head;
  - SQL exposed as module constants;
  - a `has_table` guard;
  - the dev server's `create_all` pre-creates tables but never adds columns.
- Prod is Cloud Run with Postgres; local and tests use SQLite.
- Reminder sweep:
  - In prod it runs via Cloud Scheduler hitting `POST /api/jobs/sweep-reminders`
    (currently every 15 minutes, per `DEPLOY.md`). It should become every
    minute; that is a deploy step for the user.
  - Locally APScheduler runs it, also changed to every minute.
- Hour ratios (`analytics.py`, `evaluation.py`, reports) are tag-based and
  read only events today.
  - **User's decision:** a timed task counts toward them, like an event, at
    `planned_date + planned_time` for `est_minutes` (default 30), with its
    tags. Its done state doesn't matter; neither does an event's.
  - Untimed tasks don't count.
  - The evaluation and report inputs become "events + timed tasks". Overlap
    detection sees timed tasks too.
  - A timed task that also has a linked event covering the same time counts
    twice and is flagged as an overlap, exactly as two overlapping events are
    today. That is visible and fixable, not silent.
- Task hour stats (`task_stats`) read events with `task_id`. They keep working
  through the optional link.

## Approaches considered

1. **Two tables, shared reminder and repeat tables — chosen.** Each table keeps
   clear constraints. Events require start and end; tasks have status,
   priority and two dates.
   - Reminders get a target that is exactly one of event or task.
   - A `repeat_rules` row is referenced by the occurrences it generated, in
     either table.
2. **One `items` table with a type column.** This would allow one-click
   conversion and one query per week. It was rejected by the user after weighing
   the cost:
   - every id would be remapped across reminders, links, MCP and URLs;
   - many type-dependent nullable columns.
3. **Keep task cards, add repeat and reminders on top.** This was Fable's
   proposal. It was rejected because it keeps the nesting the user wants gone.

## Design

### Data model

**tasks** (changes):
- `planned_date` (date, nullable): the day the task shows on the calendar.
- `planned_time` (time, nullable): the start time within that day, only valid
  with `planned_date`.
- `est_minutes` (existing): with a `planned_time`, this is the block height on
  the grid. It defaults to 30 when unset.
- `due_date` (existing): the deadline. It is shown on the task and in lists,
  and turns red when past and unfinished. It does not affect calendar
  placement.
- `repeat_rule_id` (FK, nullable) and `repeat_index_date` (date, nullable).
  These identify an occurrence of a repeating series (see Repeat).
- `repeat_detached` (bool): this occurrence was edited on its own (see Repeat).
- `is_floating`: **dropped**. "Unscheduled" means `planned_date IS NULL`.

**events** (changes):
- `kind`: **dropped**, after migration (below).
- `task_id`: kept as the optional "time spent on" link. It has no effect on
  title, notes or completion.
- `repeat_rule_id`, `repeat_index_date` and `repeat_detached`: as for tasks.

**repeat_rules** (new): `id`, `user_id`, `freq`, `interval`, `weekdays`,
`month_day`, `starts_on`, `until` (nullable), `created_at`.
- `freq` is one of `daily`, `weekly` or `monthly`.
- `interval` is "every N".
- `weekdays` is used when weekly.
- `month_day` is used when monthly.
- The template fields (what each occurrence looks like) are **not** on the
  rule. The series is edited by applying a change to its occurrences (see
  Repeat), so the latest occurrence row is the template.
  - *Builder's call:* an explicit template is allowed if it simplifies
    generation, as long as editing behaves as specified.

**repeat_skips** (new): `repeat_rule_id`, `index_date`, with a unique
constraint on the pair. It records occurrences the user deleted, so they are
not regenerated. This is the same idea as `routine_skips`.

**reminders** (changes):
- `task_id` becomes nullable, and `event_id` is added (FK, cascade).
  - A CHECK constraint enforces that exactly one of them is set.
- `offset_minutes` (int, nullable) is added. It means "this many minutes before
  the target's start".
  - The target's start is: an event's `start_at`; a timed task's
    `planned_date + planned_time`; or an untimed task's `planned_date` at 09:00.
- `remind_at` stays the stored fire time. When a target's time changes, every
  unsent offset reminder on it is recomputed. An absolute reminder
  (`offset_minutes` null) never moves.
- `read_at` (datetime, nullable) is added for the dropdown's unread state.
  `dismissed_at` already exists and means removed from the dropdown.
- `channel` stays, and is always `inapp` from the UI.

**Series reminder defaults:** `repeat_rules.reminder_offsets` (JSON list of
ints). Every generated occurrence gets one offset reminder per entry. Changing
the list with scope "all" rewrites the unsent reminders on every occurrence.

### Migration (existing data)

- **Task cards** (`kind="task"` events):
  - **Past cards** (those that started before the migration runs) are logged
    time. They become plain events: `task_id` is kept as the link, they are
    titled with the task's name, and they keep their time and tags. Each gets
    `completed_at = task.completed_at`, because a card currently reads its done
    state from its task. Nothing is deleted, so hour ratios and `task_stats`
    keep their minutes.
  - **Upcoming cards:** the earliest one per task supplies that task's
    `planned_date` and `planned_time`. Its duration becomes `est_minutes` if the
    task has none. That card row is then deleted.
  - Any further upcoming cards of the same task become linked plain events, like
    the past ones.
  - A task whose cards are all past gets `planned_date` set to the latest
    card's date and no time. An unfinished one therefore surfaces as overdue
    in today's strip and does not vanish.
  - The card-merge migration already moved card notes and titles onto the
    task, so nothing else is lost.
  - *Measure first:* the card-merge spec recorded 11 cards in prod. The
    migration should log how many tasks had more than one card.
- **Plain events with a `task_id`:** unchanged. They are the optional link
  now.
- **`is_floating`:**
  - A floating task with no planned date simply lands in Unscheduled.
  - A non-floating task with no planned date also lands there. Today such a
    task shows under "Scheduled" only if it has events. In the new model,
    scheduled means having a planned date, so it moves to Unscheduled unless a
    card gave it a planned date above.
- **Reminders:** existing rows keep `task_id` and an absolute `remind_at`.
  `event_id` is null and `offset_minutes` is null.
- `kind` is dropped last, after the conversion.
- **Downgrade:** recreate a card per task that has a planned date, and
  re-derive `is_floating` (true when there is no planned date).
  - A task with no planned time gets a card at 09:00 for `est_minutes`
    (default 30). *My call.*

### Behaviour changes in services

- `create_event`:
  - It no longer accepts `kind`.
  - `task_id` only links.
  - `task_name` no longer mints a task: an event always carries its own
    `title`, and `task_name` is kept as an alias for `title` (for older MCP
    callers).
- `complete_event` / `uncomplete_event` touch only the event.
- `update_task` with a planned-time change recomputes offset reminders.
  `update_event` with a time change does the same.
- Task completion stays on the task. The calendar checkbox calls the task
  status endpoint, which sets done or todo.
- `list_tasks` gains filters:
  - `planned_from` / `planned_to`, for the week view;
  - `unscheduled=true`;
  - `overdue_open=true`: planned date before today and not done or archived.
- **Overdue tasks:**
  - The week view shows an unfinished task whose planned date has passed in
    **today's** strip, labelled "from Mon Nov 30".
  - Its timed occurrence is not drawn on the past day's grid. The task appears
    only in today's strip until it is done or re-planned.
  - A done task shows greyed on its planned date. One finished *after* its
    planned date (it was overdue) shows on the day it was completed instead.
    So checking it off in today's strip leaves it in today's strip, greyed.
  - *My call:* a task does not vanish into a past day (anti-goal); a past grid
    keeps what was actually done there.
  - **Overdue repeating tasks** (*my call*):
    - Missed occurrences do not pile up. Today's strip shows one entry per
      series, with a "missed N" badge: today's occurrence if there is one,
      otherwise the latest missed one.
    - The older missed occurrences stay on their own past days, unfinished
      and not greyed.
- **Roll-over:** `POST /api/events/roll-over`, the MCP `avery_events`
  `roll_over` action and the frontend `rollOverEvents` only handle task cards
  today.
  - They become a **task re-plan**: move every unfinished task planned before
    date X to X, keeping each task's time.
  - The endpoint moves to `POST /api/tasks/re-plan`. The MCP action moves to
    `avery_tasks` (`re_plan`). The `avery_events` `roll_over` action returns an
    error that names the new action. *My call.*

### Repeat

- **Who repeats:** a manual or agent event, and any task. Not routine events
  (the routine is its own weekly template) and not synced events.
- **Generation:**
  - Occurrences are materialized as real rows, 8 weeks ahead of today, each
    carrying `repeat_rule_id` and `repeat_index_date` (the date the rule
    produced it for).
  - It is extended by the existing Sunday roll job and lazily when a week view
    is opened.
  - `roll_next_week` today visits only users with an active routine. Repeat
    extension must run for every user who has a repeat rule, routine or not.
  - Generation skips an index date when a row for `(rule, index_date)` already
    exists or `repeat_skips` lists it, so it is idempotent.
- **Editing an occurrence** asks for a scope:
  - **Only this:** change this row and set `repeat_detached=true`.
  - **This and following:** split the series. End the old rule the day before
    (`until`), start a new rule from this occurrence, move the following
    non-detached occurrences to the new rule and apply the change to them.
  - **All:** apply the change to every non-detached occurrence, **past ones
    included** (user's decision 8).
    - A time-of-day change shifts each occurrence on its own index date.
    - Title, notes, tags and duration copy across.
    - Completion is never copied.
- **Deleting an occurrence:**
  - **Only this:** delete the row and add a `repeat_skips` entry.
  - **This and following:** set `until`, then delete future non-detached rows.
  - **All:** delete every non-detached row, past included, and the rule.
  - Detached rows survive every scope except an explicit delete of that row.
  - **For tasks, "delete" means archive** (*my call*). Tasks are never
    hard-deleted, and `events.task_id` and `reminders.task_id` cascade, so a
    hard delete would erase linked logged time.
    - Each scope archives the matching task occurrences instead of deleting
      them.
    - An archived occurrence still occupies its `(rule, index_date)`, so it
      is never regenerated; no skip row is needed.
    - "All" also ends the rule (`until` = today).
- **Changing the rule** (frequency, days, end date) is "all" by definition:
  1. delete the non-detached occurrences that no longer match;
  2. generate the missing ones;
  3. keep the matching ones, preserving their completion.
- **Repeating tasks:** each occurrence is its own task row with its own status,
  so ticking Monday's "Water plants" does not tick Tuesday's. A repeating task
  must have a planned date (the series start). It may have no time.
- **Patterns, first version:**
  - daily, every N days;
  - weekly on chosen weekdays, every N weeks;
  - monthly on day-of-month (a day that doesn't exist in a month is skipped);
  - an optional end date.
  - No "third Tuesday" patterns.

### Reminders and the notification dropdown

- **Setting reminders:** on both the event page and the task page, in a
  "Reminders" row.
  - Presets: at start, 5, 15 and 30 minutes, 1 hour, 1 day before.
  - Plus a custom absolute date-time.
  - For a repeating item, the row edits the series default
    (`reminder_offsets`) and asks for a scope like any series edit.
- **Delivery:** the sweep marks due reminders `sent_at`. That *is* delivery for
  `inapp`: a sent, non-dismissed reminder is a notification.
- **Dropdown:** a bell button beside the avatar at the bottom of the sidebar.
  - It shows an unread count badge (sent and `read_at IS NULL`).
  - Opening it lists the latest notifications, newest first. Each row shows
    the target's title, the time, and "in 15 min" / "now" / "2h ago".
  - Clicking a row opens the event or task page and marks it read.
  - Each row has a "dismiss" ×, plus a "Mark all read" action.
  - It polls every 60 s (React Query `refetchInterval`) and on window focus.
  - New API:
    - `GET /api/notifications` returns sent, non-dismissed reminders with their
      target summary;
    - `POST /api/notifications/read-all`;
    - `PATCH /api/reminders/{id}` gains `read`.
- **Cadence:** the APScheduler interval changes to 1 minute, and `DEPLOY.md`'s
  Cloud Scheduler job to `* * * * *`. The user runs the `gcloud scheduler jobs
  update` command themselves.
- A reminder on a deleted target cascades away. A reminder on a done task
  still fires (*my call*: the user may have set it as a follow-up). The
  dropdown shows the done state. A reminder on an archived task does not fire.
- **The archived-task filter must not drop event reminders.** In the reminders
  service, `_not_archived()` is `task_id IN (non-archived tasks)`. Once
  `task_id` can be NULL, that would silently exclude every event reminder from
  the sweep and from lists. It becomes "event reminder, or task reminder whose
  task isn't archived".
- **Which events can carry reminders** (*my call*): manual and agent events,
  repeating or not.
  - **Routine events can't.** Applying a routine change regenerates them, so
    their reminders would cascade away. A routine reminder would belong on
    the block. That is out of scope.
  - **Synced Google/Lark events can't.** The provider has its own reminders,
    and `external_sync` writes times and deletes rows directly.
  - The UI hides the row for these events, and the API returns 422.

### UI

**Week view (`WeekGrid`):**
- **Task strip per day:**
  - It sits between the date header and the time grid, below existing all-day
    event banners.
  - Fixed height of about 3 rows (≈ 72 px), with inner scroll when there are
    more.
  - Each row: checkbox, task name, and a small due-date or priority mark when
    relevant.
  - Ticking a task strikes it through and keeps it in place until the next
    refetch.
  - Clicking the name opens the task page.
  - Today's strip also lists overdue tasks, labelled with their original date.
- **Timed tasks on the grid:**
  - Drawn with an outline (not a filled block) and a checkbox at the left, in
    the task's tag colour.
  - Draggable and resizable like events. Dragging changes the planned
    date/time; resizing changes `est_minutes`.
- **Quick-create popover:** the event/task toggle stays.
  - Task creates a task with `planned_date` and `planned_time` from the
    clicked slot, and `est_minutes` from the chosen span.
  - Clicking in the task strip creates an untimed task for that day (*builder's
    call* on the exact affordance).

**Month view:** each day lists that day's tasks with a small checkbox after its
events, using the existing overflow treatment.

**Event page:**
- Rows: Title; When (date and both times on one line, as shipped in
  `f31205f`); Repeat; Reminders; Categories; Notes; "Time spent on" (an
  optional task picker); Source.
- Below that are Mark done and Delete.
- For a repeating event, edits ask for a scope.

**Task page:**
- **Top grid, the same labels and order as the event page where they exist:**
  - Title.
  - When: planned date, optional time, and duration (est minutes), on one
    line, with a "No date" state.
  - Repeat.
  - Reminders.
  - Categories.
  - Notes.
  - All fields edit in place and save on change or blur, as on the event page.
- **Status:** a three-segment progress bar (Todo · Doing · Done).
  - The current and earlier segments are filled.
  - Clicking a segment sets that status.
  - Archived is shown as a separate state with Restore.
- **"Task details" section below:**
  - Priority (three-way segmented control).
  - Due date (date input; red when past and unfinished).
  - **Upcoming / Past** (user's point 5: these lists only make sense once
    tasks repeat). For a repeating task they list the *other occurrences of the
    same series*:
    - **Upcoming:** the next 10, each with its date and time.
    - **Past:** the last 10, each with done / missed state, so the user can see
      the streak.
    - Each entry links to the week view at that slot, as in `bdd6a57`. A
      checkbox ticks that occurrence from here.
    - For a non-repeating task the two lists are hidden.
  - **Time spent:** week, month and all-time totals. They now sum the task's
    own timed occurrences (series included) plus events linked by `task_id`.
  - **Linked events:** events with this `task_id`, upcoming and recent. Shown
    only when there are any.
- Bottom: Archive only. Tasks are never hard-deleted; Archive is the strongest
  removal, as today.
- "Edit details" and its modal (`TaskForm`) are removed.

**Tasks page:**
- The Floating section is replaced by **Unscheduled** (no planned date).
- Other groups are by planned date, with overdue first.
- The due date is shown on each row.

### MCP tools

- `avery_tasks`:
  - gains `planned_date`, `planned_time` and `repeat` (rule fields) plus
    `scope`;
  - loses `is_floating`;
  - its description rewritten for peers.
- `avery_events`:
  - loses `kind`;
  - `task_id` is described as "optional: the to-do this time was spent on";
  - gains `repeat` and `scope`.
- `avery_reminders`: a target of `event_id` or `task_id`, with
  `offset_minutes`.
- `avery_today`:
  - It reads `e["kind"]`, which crashes once `kind` is dropped, and describes
    "scheduled task cards".
  - It is rewritten to list today's events plus today's tasks (planned today,
    or overdue by planned date). Each task shows its due date.
  - "Overdue" means one thing everywhere: planned date before today and not
    finished. A past due date is shown as a flag on the task.
- The server instructions in `mcp_server/shared.py` are rewritten:
  - task and event are peers;
  - no shared title or done state;
  - how to put a to-do on the calendar (give it a planned date and time).
- MCP is not called out separately in each phase. Each phase updates the tools
  it touches.

### Everything that reads `kind`, `is_floating` or the card coupling today

Phase 1 must update each of these, not only the obvious ones.

- **Backend:**
  - `EventOut`, including the `effective_*` validation aliases and the
    `Event.task` relationship (`is_card`, `_from_task`, `effective_*`).
  - `create_event` and `update_event` card branches, and `complete_event`
    syncing to the task.
  - `external_sync`, which writes `kind`.
  - `routers/tasks.py` `is_floating` / `floating_only` filters, and
    `TaskForm`'s Floating checkbox.
- **Frontend:**
  - `chipStyle.ts`, `EventCard.tsx` and `MonthChip.tsx`, which style events by
    `kind`.
  - `QuickCreatePopover`, which sends `kind`.
  - `taskGroups.ts`.
  - `CalendarOverlayShell.tsx`.
- **MCP:** `avery_events`, `avery_tasks`, `avery_today` and `avery_reminders`.

## Phases (each ships on its own)

1. **Peers.**
   - Migration: task planned fields, card conversion, `kind` and `is_floating`
     dropped.
   - Service behaviour changes.
   - Week strip plus timed tasks on the grid.
   - Quick-create for tasks.
   - Task page relayout with the status bar and no Edit details.
   - Event page "Time spent on".
   - Tasks page Unscheduled.
   - MCP updates.
2. **Reminders.**
   - Polymorphic target, offsets and recompute.
   - Notification API and the bell dropdown.
   - Reminders rows on both pages.
   - 1-minute sweep.
3. **Repeat.**
   - `repeat_rules` and skips, generation, scope dialogs, editing and deleting.
   - Series reminder defaults.
   - MCP repeat params.

## Testing (what must be proven)

- **Migration**, on SQLite and a disposable PG16, as the card-merge migration
  was. Cards become task planned fields. Extra cards become linked plain
  events. Completion, tags and time are preserved. A floating task with no
  date reads Unscheduled. The downgrade round-trips.
- Completing an event with `task_id` leaves the task untouched, and the reverse
  holds too.
- The week strip and the overdue rule: an unfinished task planned yesterday
  shows in today's strip with its original date. A task done yesterday shows
  greyed on yesterday.
- **Repeat:**
  - Generation is idempotent and respects skips.
  - Each scope works for edit and delete.
  - "All" changes past occurrences but never completion.
  - Detached occurrences survive.
  - A rule change keeps the matching occurrences' completion.
  - A monthly 31st skips short months.
- **Reminders:**
  - An offset reminder moves with its target.
  - An absolute one does not.
  - The sweep marks sent once.
  - Notifications list, read and dismiss.
  - Exactly-one-target is enforced.
- **MCP:** the tools reflect the new parameters, and an event created with
  `task_name` gets that as its title and mints no task.

## Phase placement of the Upcoming / Past lists

The lists depend on repeat, so they ship in phase 3. Until then the task page's
details section shows Priority, Due date, Time spent and Linked events. The
event page gets the same Upcoming / Past pair for a repeating event in phase 3
(*my call*, for symmetry).

## Left to the builder

- Module layout. Exact pixel sizes, within the stated intent (fixed-height strip
  with inner scroll; outline style for timed tasks).
- How the repeat template is stored (on the rule or read from the latest
  occurrence), as long as the editing behaviour is as specified.
- How the task strip's "click to create" works.
