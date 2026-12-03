# Plan page redesign

Supersedes parts of `2026-12-01-plan-page-design.md` (the PR #2 design): the
session model, the plan's goal fields, Shift, and the plan page layout. What is
not mentioned here is unchanged.

> **Simplified (2026-12-02)** — the section of that name at the end of this
> document replaces sessions, day notes, results, Put on calendar and the
> check-in model described below. Where they disagree, it wins.

## Why

The first plan page works but reads as a form: a header of buttons, an Edit
button on every block, modals for everything, and sessions that are a separate
kind of thing from the to-dos they turn into. The owner wants it to read as a
plan: goals first, progress next to the success criteria, the sessions as real
tasks, and every change made in place.

## Goals

- Goals are the hero: one card per goal, tagged level 1, 2 or 3, reorderable by
  dragging.
- Progress (a bar) and success criteria sit side by side under the goals.
- A session is a task from the moment it is added. No second object, no "turn
  it into a task" step.
- Everything on the page is edited in place: title, description, dates,
  category, goals, criteria, phases, tasks, notes, results, check-ins.
- Two prominent actions, top right: Put on calendar and Finish plan. Delete is
  an icon.
- Check-in notes and results keep their content but show in fixed-size boxes.

## Non-goals

- Goal hierarchy (a tree of goals). Levels are a tag, not nesting.
- Per-goal progress. Tasks are not linked to goals.
- Shift. Removed everywhere: UI, API, MCP, and the check-in decision.
- Writing plan cards back to Google Calendar (unchanged follow-up).

## Data model

Migration `a7d3e9c15b24` has never shipped (PR #2 is open), so it is rewritten
in place, revising main's head `5c1e0a7b3d92`.

**`plans`** — as before, except:

- `goal` and `why` are gone; `description` (text) replaces both.
- `goals` (JSON list): `{id, text, level}`. `level` is 1, 2 or 3; `text` is
  1–300 characters. List order is display order. Ids are server-assigned with
  `merge_ids`, like criteria and phases.
- `day_notes` (JSON list): `{id, day, text}` — a line of text on a day, e.g.
  "Rest day". Not a task.
- `default_start_time` / `default_minutes` stay, but only as the values the
  Put-on-calendar dialog remembers. They are not shown in the plan's details.
- `criteria`, `phases`, `retro`, `final`, status, outcome, dates, closed_on,
  `tag_ids` (the category) are unchanged.

**`plan_items`** is dropped.

**`tasks`** gains three columns:

- `plan_id` — FK `plans.id`, `ON DELETE SET NULL`, nullable, indexed.
- `planned_time` — time of day, nullable. Used when the task is put on the
  calendar.
- `result` — text, default `""`. What happened ("21:40 · avg HR 152").

A **plan task** is a task whose `plan_id` is the plan. Its fields map as:
title = `name`, notes = `notes`, day = `due_date`, minutes = `est_minutes`,
time = `planned_time`, category = `tag_ids`, done = `completed_at` set.

`plan_checkins` is unchanged; `CheckinDecision` loses `shift`
(continue / adjust / drop).

## Rules

**State of a plan task**, as of day D (D = today, or `closed_on` for a finished
plan). First match wins:

| State | When |
|---|---|
| done | `completed_at` is set |
| skipped | archived and not done — while the plan is open. In a finished plan: its id is in `final.skipped_ids`, or it was archived after the plan closed |
| missed | plan active or done, and its effective day < D |
| scheduled | it has a task card |
| planned | otherwise |

*Effective day* = the date of its first `kind="task"` card if it has one, else
`due_date`. A task with neither is undated: never missed, shown under "No date".

Archiving a plan task on the Tasks page is therefore the same as skipping it in
the plan.

**Progress** keeps the existing counts (total, done, skipped, due, missed,
adherence, health, per-phase, current phase, check-in due) over the plan's
tasks. Skipped tasks are in no denominator. A finished plan's frozen `final`
numbers still win.

**Adding tasks.** `POST /api/plans/{id}/tasks` takes a list of
`{title, notes?, day, time?, minutes?}` and creates real tasks with the plan's
category. The plan must not be finished. Adding never places a card.

**Editing a task** (`PATCH /api/plan-tasks/{task_id}`): title, notes, day,
time, minutes, result, skipped.

- Title and notes are written to the task, and its card shows them (task-card
  merge).
- Day, time and minutes update `due_date`, `planned_time` and `est_minutes`.
  If the task has an open card, the card moves with it: a new day keeps the
  card's time and length; a new time keeps its day and length; new minutes keep
  its start. The routine is materialized for the target week first
  (`ensure_routine`).
- A done task's day, time and minutes are fixed; it cannot be skipped.
- `skipped: true` deletes the task's open cards and archives it; it stays in the
  plan. `skipped: false` sets it back to `todo`.
- In a finished plan only `result` can change.

**Removing a task** (`DELETE /api/plan-tasks/{task_id}`): if it is not done,
its open cards are deleted and it is archived; either way it leaves the plan
(`plan_id` cleared). A done task stays on the Tasks page as an ordinary
completed task.

**Changing the category** of an open plan sets the new `tag_ids` on every plan
task that is not done, and on their open cards. Done tasks and completed cards
keep theirs: they are history and feed past ratios.

**Put on calendar** (`POST /api/plans/{id}/schedule`, body
`{task_ids?, default_start_time?, default_minutes?}`):

- Eligible: plan tasks that are not done, not skipped, have no card, and have
  a day.
- With `task_ids`, exactly those that are eligible. An id not in the plan is a
  400. Without `task_ids`, every eligible task whose day is today or later.
- Start = `planned_time` or the default time; a task with neither is a 400
  listing it, checked before anything is written. Length = `est_minutes`, then
  the default minutes, then 60.
- The defaults sent are saved on the plan. Cards are created through the event
  service with the task's tags and `source` = agent for agent tokens, manual
  otherwise. A draft with at least one new card becomes active.

The dialog lists every eligible task, today-and-later ones ticked, earlier ones
unticked; unticking keeps a task off the calendar (it stays a to-do).

**Finish** grades the criteria, stores the retro and outcome, and freezes the
numbers as before. Every plan task that is not done and not skipped is released:
its open cards are deleted and it is archived. `final` records
`skipped_ids` and `released_ids` so the finished plan can still tell a skipped
session from one that was missed.

**Reopen** sets the tasks in `final.released_ids` that are still archived and
not done back to `todo`, clears outcome, closed_on and final, and makes the
plan active if any of its tasks has a card, draft otherwise.

**Delete plan**: every task that is not done has its open cards deleted and is
archived; all tasks are detached; the plan and its check-ins are deleted.

**Tags**: deleting a category a plan uses is still refused (409).

## API

| Route | Change |
|---|---|
| `GET/POST /api/plans`, `GET/PATCH/DELETE /api/plans/{id}` | new fields above; create takes `tasks` (draft only), `goals`, `day_notes` |
| `POST /api/plans/{id}/tasks` | new — add tasks |
| `PATCH/DELETE /api/plan-tasks/{task_id}` | new — replaces `/api/plan-items` |
| `POST /api/plans/{id}/schedule` | `task_ids` replaces `item_ids` and `phase_id` |
| `POST /api/plans/{id}/shift` | removed |
| check-ins, finish, reopen | unchanged |

A plan task in a payload: `id` (the task id), `plan_id`, `title`, `notes`,
`day`, `time`, `minutes`, `result`, `state`, `event_id`, `effective_day`,
`effective_start`, `effective_end`, `completed_at`. `TaskOut` gains
`plan_id`.

Another user's plan, plan task or check-in is a 404 on every route. A task not
in a plan is a 404 on `/api/plan-tasks`.

## MCP

Still 13 tools. `avery_plans`: list, get, create, update, delete, schedule,
check_in, update_check_in, delete_check_in, finish, reopen (no shift).
`avery_plan_items` becomes `avery_plan_tasks`: create, update, delete. Create
takes `goals`, `criteria`, `phases`, `day_notes` and `tasks` so Claude can still
draft a whole plan in one call.

## The page

Max width 4xl. Every section shares one left edge; the session list is a grid
so dates, times and actions line up in columns.

```
‹ Plans
Half marathon under 2h      [On track]   [Put on calendar · 12] [Finish plan] 🗑
Description, edited in place
11/16 – 1/10 · ● Fitness

┌ L1 ───────────┐ ┌ L2 ───────────┐ ┌ L3 ───────────┐ ┌ ┄ + Add goal ┄ ┐
│ Sub-2:00 half │ │ Run 3× a week │ │ No injuries   │ └┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┘
└───────────────┘ └───────────────┘ └───────────────┘

PROGRESS                               SUCCESS CRITERIA
▓▓▓▓▓▓▓▓░░░░░░  18 of 40 done          ○ Finish under 2:00:00
90% of what was due · 2 missed         ○ No run missed two weeks in a row
Base · 6 of 9                          + Add criterion

SESSIONS
Base  11/16 – 12/6 · build the base                        6/9   ✕
 12/1 Mon  Rest day
 12/2 Tue  ☐ Easy run 8 km                    06:30–07:26   Skip  ✕
             Conversational pace
 [12/3] [Add a task or a note…]  (Task|Note)  [Add]
+ Add phase

CHECK-INS                                                 [Check in]
RESULTS
LOOKING BACK (finished plans)
```

- **Title, description, dates, category**: click and edit; saved on blur or
  Enter, Escape cancels. A finished plan keeps its dates and category fixed.
- **Goal cards**: level chip (click to choose 1/2/3), text edited in place,
  ✕ to delete, dragged to reorder (HTML5 drag and drop; the new order is saved
  as the whole list), "+ Add goal" opens a new card in edit mode.
- **Progress | Success criteria** in two columns (one column on narrow
  screens). Criteria are added, reworded and deleted in place; a finished plan
  shows and edits grades.
- **Sessions** grouped by phase. Phase name, dates and theme edit in place;
  ✕ deletes a phase (its tasks stay, regrouped by date). A day row shows its
  note (if any) and its tasks. A task row: completion box, title and notes
  edited in place, the time cell opens an inline Day / Time / Minutes editor,
  Skip / Unskip, ✕ removes. Each phase ends with an add row (date, text,
  Task/Note toggle). "+ Add phase" appends a phase after the last one.
- **Check-ins**: the Check in button lives in this section's header and opens
  an inline form (note, decision). The "a stretch just ended" prompt shows
  here. Each note is a fixed-height box that scrolls; click to edit in place.
- **Results**: day, title, result; the result cell is fixed width and height
  and scrolls; click to edit in place. A done task can also get its result from
  its row.
- **Modals** remain only for Put on calendar (the checklist), Finish, and the
  delete confirmation.
- **Plans list**: cards show the description (first line) instead of the goal.
  New plan and Log accomplishment forms ask for title, description, dates,
  category (and outcome and retro for an accomplishment); no default time.
- **Task board**: a plan task shows a small chip with the plan's title next to
  its name, linking to the plan, in every view and on the task page.

## Decisions made without asking (owner can overturn)

- Goals, criteria, phases and day notes are JSON lists on the plan (edited as a
  whole), not tables: they are small, single-user, and already follow this
  pattern.
- Goals stay editable on a finished plan (they are words); day notes and phases
  freeze with the rest of the structure.
- A task's planned time lives on the task (`planned_time`) so a plan Claude
  drafts keeps its per-session times until it is put on the calendar.
- Phase-scoped scheduling is gone; the checklist covers it.
- Item labels (Easy / Long chips) are gone; titles carry that.

## Simplified (2026-12-02)

The owner found the page confusing: what is a session next to a task, why add
tasks before phases, why does a task have both a When and a Due (a task with
only a Due is not on the calendar), and check-in notes should be their own
section, not mixed with tasks. So the plan reuses the task as it is and drops
everything that existed only to bridge the two.

**A. Sessions are tasks, in name too.** Every user-facing "session" says
"task": the plan page and Plans list, MCP descriptions, API errors ("a task
needs a title"). `SessionList` is `PlanTaskList`, `groupSessions` is
`groupTasks`. A task's notes field reads "Add details", so it is not mistaken
for a check-in.

**B. Phase first, then tasks.** An open plan with no phases shows "Add a phase
to start — e.g. Base, Build, Taper" with the Add phase button. Tasks are added
only inside a phase: each phase ends with an add row whose day is bounded to
the phase and defaults to its next free day (from today on while it runs). The
add row adds tasks only. Membership stays date-based (no `phase_id`); tasks
outside every phase still show under "Other dates" / "No date", with no add
row.

**C. A plan task's day is its When and its Due.**

- Its day is written to `planned_date` and `due_date` together, its time to
  `planned_time`, its minutes to `est_minutes`; clearing the day clears both
  and the time. Adding tasks does the same, so a task with a day is on the
  calendar at once (at the top of its day without a time).
- The general task update keeps them in step: when a task with a `plan_id` gets
  a new `planned_date` and the same update does not set `due_date`, the due
  date follows (also for re-plan). Dragging it on the calendar never leaves it
  overdue on a day it has left.
- Gone: `tasks.plan_time`, `plans.default_start_time`, `plans.default_minutes`,
  the Put-on-calendar dialog, `POST /api/plans/{id}/schedule`, the MCP
  schedule action, and `on_calendar` / `scheduled` / `effective_*`. A task in
  a payload is `id, plan_id, title, notes, day, time, minutes, state, start,
  end, completed_at`; `day` is the planned date (the due date if that is all it
  has).
- State: done, skipped, missed (not done or skipped, its day past, in an active
  or finished plan), else planned. Progress numbers are unchanged.
- `POST /api/plans/{id}/start` turns a draft active (409 otherwise); it is the
  draft's primary action on the page. Finish stays for active plans. Reopen
  makes a plan with tasks active, one without (a logged accomplishment) a
  draft. Delete returns `{tasks_archived}`.
- `plan_calendar` is `plan_tasks`: edit, skip (archive), remove, retag, finish
  (release), reopen, delete — all task edits.

**D. Check-ins are their own log.** `plan_checkins.kind` is `log` or `review`
(not null, default `review`), and `decision` is nullable.

- `log`: a dated free-text record of a workout or of what happened that day.
  Needs a note; no decision; snapshot `{}`.
- `review`: the weekly review — note, a required decision (continue / adjust /
  drop) and frozen numbers. A drop still goes on to Finish. Only a review
  answers a due check-in.
- An entry's day, note (and a review's decision) can be edited.
- One "Check-ins" section, apart from the task list, newest first, each entry
  labelled Log or Weekly review, with "Log a workout" and "Weekly review"
  buttons; the check-in-due prompt opens a weekly review. Shown for active and
  finished plans, and for a draft that already has entries.
- Gone with notes in the task list: `plans.day_notes` (note lines and the
  Task/Note toggle), `tasks.result` (the inline Result) and the Results list.
  Workout results go in log entries.

**E. Migration.** `a7d3e9c15b24` (never shipped) is rewritten in place, still
revising `f7c2a9e4b1d8`: `tasks` gains only `plan_id`; `plans` has no
`day_notes` / `default_*`; `plan_checkins` has `kind` and a nullable
`decision`.

**F. MCP.** Still 13 tools. `avery_plans`: list, get, create, update, delete,
start, check_in (`kind` log or review; a log takes a note and no decision),
update_check_in (note, decision, day), delete_check_in, finish, reopen; no
`day_notes`, `default_*` or `task_ids`. `avery_plan_tasks`: create, update,
delete; no `result`; `day` sets planned and due together and can be cleared.
