# Task Card Merge Design

**Date:** 2026-12-01
**Status:** Direction approved in chat; spec awaiting review

## Context

A task card (`kind="task"` event) is documented as 1:1 with its Task "so completion
can sync", but the two rows each store their own title, notes, tags and completion,
and sync runs one way only. Completing the card marks the task done
(`services/events.py:247`), but `update_task` writes the task alone. Renaming the task,
editing its notes, or marking it done never reaches the card.

Production shows it: event 1908's task (10) is done while the card still offers
"Mark done"; the card's notes are empty while the task's hold the full training plan;
and the card's title has since been corrupted with a pasted URL while the task's name
is intact.

## Goal

**The Task is the only object. A card is where that task sits on the calendar.**

For a `kind="task"` event, title, notes, tags and completion **are** its task's —
read from the task, written to the task, stored nowhere else. Nothing can drift,
because there is only one copy.

This is deliberately not two-way sync: sync keeps two copies equal by remembering to
update both, and the present bug is exactly a path that forgot.

## Non-goals

- Deleting the card's event row. Every placement concern — week and month grids,
  dragging, roll-over, hour totals — is event-based, and a card must keep its slot.
- Work sessions (`kind="event"` with a `task_id`): one task, many timed sessions. Those
  remain independent events with their own title and notes. (Production has none
  today; the model supports them.)
- Plain events and routine events, which have no task.

## Decisions

### 1. What a card owns

| Field | Card (`kind="task"`) | Everything else |
|---|---|---|
| `start_at`, `end_at`, `all_day` | the event row | the event row |
| `title` | **task.name** | the event row |
| `notes` | **task.notes** | the event row |
| `tag_ids` | **task.tag_ids** | the event row |
| `completed_at` | **task.completed_at** | the event row |

`task.completed_at` alone is the right source: `update_task` already sets it when the
status becomes done and clears it otherwise, and `archive_task` keeps it, so a task
that was finished and then archived still shows its card as done.

### 2. Reads resolve in one place

`Event` gains an eagerly loaded `task` relationship (`lazy="selectin"` — async
sessions cannot lazy-load) and four `effective_*` properties that apply the table
above. `EventOut` reads the effective values, so every API response — events, week
and month payloads, roll-over, MCP — returns the resolved card with no per-route code.

The Python consumers that read these fields switch to the effective properties. This
is the complete list:

- `services/evaluation.py:34` — tags in the ratio evaluation
- `services/calendar.py:71` — tags in the month payload's aggregates
- `services/tasks.py:76` — tags in task stats
- `services/events.py:298` — completion in roll-over's "already done" check
- `services/tags.py:126` — tag-in-use count, currently a raw SQL `select(Event.tag_ids)`;
  it must count a card's tags through its task

### 3. Writes go to the task

- `PATCH /events/{id}` on a card: `title` → `task.name`, `notes` → `task.notes`,
  `tag_ids` → `task.tag_ids`. Times stay on the event.
- `complete` / `uncomplete` on a card: set the task's status (done / todo); the event's
  own `completed_at` is not written. This replaces today's event→task copy. The
  existing rule stands: completing a card never un-archives its task.
- `create_event` with `kind="task"`: the task gets the name, notes and tags; the event
  row gets the placement only.
- Task writes (`update_task`) need no change — the card reads them directly.

### 4. The event row's copies are emptied

For cards, the event row's `title`, `notes`, `tag_ids` and `completed_at` are cleared by
the migration and never written again. A consumer that forgets to resolve then shows
an empty value — a visible bug — instead of a stale one that looks right.

### 5. Migration

An Alembic data migration, for every `kind="task"` event with a `task_id`:

- **title:** the task's name wins. (This repairs event 1908's corrupted title.)
- **notes:** if the card has notes the task lacks, move them into the task; if both
  have different notes, append the card's to the task's under a blank line, so no text
  is lost.
- **tags:** the task's tags win; if the task has none and the card has some, the task
  takes the card's.
- **completion:** a completed card whose task is not done or archived marks the task
  done with the card's `completed_at`.
- Then clear the card's four copies.

Measured against production first: 11 cards, none without a task, no task with two
cards, one title conflict (1908, the corruption), zero notes or tag conflicts, one
completion gap (1908 again: task done, card not).

**Downgrade** copies the task's values back into the card's columns.

A card whose `task_id` is null cannot occur today (production has none; the model
forbids it for `kind="task"`). Resolution falls back to the row's own columns for it,
rather than failing.

## Frontend

None required. The event page edits title, notes and tags through `PATCH /events`, and
Mark done goes through `complete`; both now land on the task. After a card is edited,
the task's queries must be invalidated as well as the event's — the one change, in the
event mutations' `onSuccess`.

## Testing

Backend (pytest), each written to fail first:

- renaming the task changes the card's title in `GET /events/{id}`, the week payload and
  the month payload;
- editing the card's notes changes `GET /tasks/{id}`;
- marking the task done shows the card completed; uncompleting the card reopens the task;
- changing the task's tags changes the card's tags in the ratio evaluation and month
  aggregates;
- roll-over treats a card whose task is done as done;
- the tag-in-use count still counts a tag used only through a card's task;
- work sessions (`kind="event"` + `task_id`) keep their own title and notes;
- the migration on a fixture reproducing event 1908: title repaired, notes kept,
  completion carried, copies cleared — and the downgrade restores them.
