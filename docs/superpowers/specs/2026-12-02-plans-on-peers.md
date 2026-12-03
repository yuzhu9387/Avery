# Plans on the peers model

Ports `2026-12-02-plan-page-redesign.md` onto
`2026-12-02-tasks-and-events-as-peers-design.md` (branch `feat/detail-ui-polish`),
which the owner chose to land first. Everything in the redesign that is not
about calendar cards is unchanged.

> **Simplified (2026-12-02)** — see the section of that name at the end. It
> replaces the two-stage model below (before and after Put on calendar).

## What changes

The peers model removes task cards. A task is on the calendar when it has a
`planned_date`, on the time grid when it also has a `planned_time` (it then runs
`est_minutes`, default 30), and in the day's top strip without one. An archived
task is not on the calendar. A timed task counts toward its week's ratios as
time, done or not, exactly as an event does; an archived one does not.

So a plan session — still an ordinary task — reaches the calendar by getting a
planned date, not a card. A past session is still placed only when named: with a
time, it would count as time spent in that past week. Nothing in the plan code
creates, moves or deletes events any more, and `ensure_routine` goes (a task
never blocks the routine).

## Where a session's values live

| Session value | Before Put on calendar | After |
|---|---|---|
| day | `due_date` | `planned_date` (the due date is cleared) |
| time | `tasks.plan_time` | `planned_time` (`plan_time` kept as the plan's copy) |
| minutes | `est_minutes` | `est_minutes` |

`planned_time` needs a `planned_date` in the peers model, so a time chosen for a
session not yet on the calendar is held in a plan-owned task column,
`tasks.plan_time`, and copied to `planned_time` when it is placed. Placing also
clears the due date: from then on the planned date is the session's day, and a
due date left behind would read as past due once the session is moved. Moving a
placed task on the calendar changes its planned date and time directly, and the
plan reads them. A session taken off the calendar elsewhere keeps its time
(`plan_time`) but has no day until one is set.

Missed plan sessions stay on their own days in the week view, like a repeating
series' missed occurrences, with one entry per plan on today.

`tasks.planned_time` comes from the peers migrations; the plans migration adds
`plan_id`, `plan_time` and `result`, and revises `e5b9d3a7c1f2`.

## Rules that change

- **State:** done → skipped → missed → scheduled → planned, as before, with
  *scheduled* meaning "has a planned date" and the effective day being
  `planned_date`, else `due_date`.
- **Put on calendar:** eligible = not done, not skipped, no planned date, has a
  day. Placing sets `planned_date` to the day, `planned_time` to the session's
  time or the default time, and `est_minutes` to its own or the default length.
  A session with no time and no default time goes to the top of its day — so
  a missing time is no longer an error.
- **Editing** a session's day, time or length writes the fields listed above for
  its stage. A value counts as changed when it differs from what the plan shows.
- **Skip** archives the task (it leaves the calendar by itself); **Unskip** sets
  it back to `todo` (it returns to its planned day). **Remove**, **Finish**,
  **Reopen** and **Delete** keep their rules, minus every card step. A done task
  is still never touched.
- **Category** changes retag the plan's tasks that are not done. There are no
  cards to retag.
- **Completing** a session is the task's own status, from the plan, the Tasks
  page or the calendar.

## API and UI

- A plan task in a payload loses `event_id` and gains `on_calendar` (bool).
  `day`, `time` and `minutes` are the values the plan shows, per the table.
- `ScheduleIn` keeps `task_ids`, `default_start_time`, `default_minutes`; the
  default time is optional.
- MCP descriptions say "planned date and time" instead of "calendar card".
- The plan page toggles completion through the task, and the Put on calendar
  dialog says that sessions without a time go to the top of their day.

## Simplified (2026-12-02)

The two stages above are gone: a plan task (no longer called a session) is on
the calendar from the moment it has a day. The full change is in the
"Simplified (2026-12-02)" section of `2026-12-02-plan-page-redesign.md`; for
this document it means:

| Plan task value | Where it lives |
|---|---|
| day | `planned_date` **and** `due_date`, written together (cleared together) |
| time | `planned_time` |
| minutes | `est_minutes` |

- `tasks.plan_time` is dropped; so are `plans.default_start_time` and
  `default_minutes`, Put on calendar (`POST /api/plans/{id}/schedule`, the
  dialog, the MCP action) and `on_calendar`. The plans migration adds only
  `tasks.plan_id`.
- Moving a plan task on the calendar (a task update that sets `planned_date`
  without `due_date`) moves its due date too, so it never reads as past due
  on a day it has left. Re-plan does the same.
- State: done → skipped → missed → planned; "scheduled" is gone. The day is
  the planned date (the due date only if that is all a task has).
- A draft becomes active through `POST /api/plans/{id}/start` instead of by
  placing its first task. Reopen makes a plan with tasks active.
- Missed plan tasks still stay on their own days in the week view.
