# Plans on the peers model

Ports `2026-12-02-plan-page-redesign.md` onto
`2026-12-02-tasks-and-events-as-peers-design.md` (branch `feat/detail-ui-polish`),
which the owner chose to land first. Everything in the redesign that is not
about calendar cards is unchanged.

## What changes

The peers model removes task cards. A task is on the calendar when it has a
`planned_date`, on the time grid when it also has a `planned_time` (it then runs
`est_minutes`, default 30), and in the day's top strip without one. An archived
task is not on the calendar. Tasks never count as time spent; only events do.

So a plan session — still an ordinary task — reaches the calendar by getting a
planned date, not a card. Nothing in the plan code creates, moves or deletes
events any more, and `ensure_routine` goes (a task never blocks the routine).

## Where a session's values live

| Session value | Before Put on calendar | After |
|---|---|---|
| day | `due_date` | `planned_date` (and `due_date`, kept equal by plan edits) |
| time | `plans.unplaced_times[task_id]` | `planned_time` |
| minutes | `est_minutes` | `est_minutes` |

`planned_time` needs a `planned_date` in the peers model, so a time chosen for a
session still in a draft is held on the plan, in a new JSON column
`plans.unplaced_times` (`{"<task id>": "HH:MM:SS"}`), and moved onto the task
when it is placed. Dragging a placed task on the calendar changes its
`planned_date` / `planned_time` directly, and the plan reads them.

`tasks.planned_time` comes from the peers migrations; the plans migration adds
only `plan_id` and `result`, and revises `e5b9d3a7c1f2`.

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
  its stage; a placed session's day writes both `planned_date` and `due_date`.
  A value counts as changed when it differs from what the plan shows.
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
