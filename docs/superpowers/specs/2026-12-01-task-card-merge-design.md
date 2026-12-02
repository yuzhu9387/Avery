# Task Card Merge Design

**Date:** 2026-12-01
**Status:** Approved in review (tags decided: they stay on the card)

## Context

A task card (`kind="task"` event) is documented as 1:1 with its Task "so completion
can sync", but the two rows each store their own title, notes and completion, and
sync runs one way only. Completing the card marks the task done
(`services/events.py:247`), but `update_task` writes the task alone. Renaming the task,
editing its notes, or marking it done never reaches the card.

Production shows it: event 1908's task (10) is done while the card still offers
"Mark done"; the card's notes are empty while the task's hold the full training plan;
and the card's title has since been corrupted with a pasted URL while the task's name
is intact.

## Goal

**The Task is the only object for what the to-do *is*. A card is where that task sits
on the calendar.**

For a `kind="task"` event, title, notes and completion **are** its task's — read from
the task, written to the task, stored nowhere else. Nothing can drift, because there
is only one copy.

This is deliberately not two-way sync: sync keeps two copies equal by remembering to
update both, and the present bug is exactly a path that forgot.

## Tags stay on the card

Decided in review. A tag on a time slot records what that time *counted as*, and every
ratio and report is computed from each event's own `tag_ids`. If a card's tags followed
its task, recategorising a task would silently rewrite the category of time already
logged — including past weeks. The Task Board design
(`docs/superpowers/specs/2026-12-01-task-board-design.md`) forbids exactly that as an
anti-goal ("Do not add any 'propagate to events' behaviour"), and the two designs must
agree.

So a card keeps its own `tag_ids`. Creating a card still copies the task's tags as its
starting point (today's behaviour). Editing the card's categories edits the card;
editing the task's categories affects cards created afterwards. No analytics code
changes.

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
| `tag_ids` | the event row | the event row |
| `title` | **task.name** | the event row |
| `notes` | **task.notes** | the event row |
| `completed_at` | **task.completed_at** | the event row |

`task.completed_at` alone is the right source: `update_task` already sets it when the
status becomes done and clears it otherwise, and `archive_task` keeps it, so a task
that was finished and then archived still shows its card as done.

### 2. Reads resolve in one place

`Event` gains an eagerly loaded `task` relationship (`lazy="selectin"` — async
sessions cannot lazy-load) and three `effective_*` properties that apply the table
above. `EventOut` reads the effective values, so every API response — events, week
and month payloads, roll-over, MCP — returns the resolved card with no per-route code.

The only other Python consumer of these three fields is roll-over's "already done"
check (`services/events.py:298`), which switches to the effective completion. Nothing
else in the backend reads an event's title, notes or completion for a card
(enumerated by grep before writing this).

### 3. Writes go to the task

- `PATCH /events/{id}` on a card: `title` → `task.name`, `notes` → `task.notes`. Times
  and `tag_ids` stay on the event.
- `complete` / `uncomplete` on a card: set the task's status (done / todo); the event's
  own `completed_at` is not written. This replaces today's event→task copy. The
  existing rule stands: completing a card never un-archives its task.
- `create_event` with `kind="task"`: the task gets the name and notes; the event row
  gets the placement and its starting tags.
- Task writes (`update_task`) need no change — the card reads them directly.

### 4. The event row's copies are emptied

For cards, the event row's `title`, `notes` and `completed_at` are cleared by the
migration and never written again. A consumer that forgets to resolve then shows an
empty value — a visible bug — instead of a stale one that looks right.

### 5. Migration

An Alembic data migration, for every `kind="task"` event with a `task_id`:

- **title:** the task's name wins. (This repairs event 1908's corrupted title.)
- **notes:** if the card has notes the task lacks, move them into the task; if both
  have different notes, append the card's to the task's under a blank line, so no text
  is lost.
- **completion:** a completed card whose task is not done or archived marks the task
  done with the card's `completed_at`.
- Then clear the card's three copies. Tags are not touched.

Measured against production first: 11 cards, none without a task, no task with two
cards, one title conflict (1908, the corruption), zero notes conflicts, one completion
gap (1908 again: task done, card not).

**Downgrade** copies the task's values back into the card's columns.

A card whose `task_id` is null cannot occur today (production has none; the model
forbids it for `kind="task"`). Resolution falls back to the row's own columns for it,
rather than failing.

## Frontend

The event page needs no change: it edits title and notes through `PATCH /events` and
Mark done goes through `complete`, and both now land on the task. Its mutations already
call `invalidateCalendar`, which already refreshes the task queries.

The one change is the other direction. Every task edit — renaming, notes, the status
toggle on the Tasks page — goes through `useUpdateTask` (`hooks/useTasks.ts:28`), whose
`onSuccess` refreshes only the task queries. Once a card reads its title and completion
from the task, the week grid would keep showing the stale card until something else
refetched it. `useUpdateTask`'s `onSuccess` calls `invalidateCalendar` instead.

## Testing

Backend (pytest), each written to fail first:

- renaming the task changes the card's title in `GET /events/{id}`, the week payload and
  the month payload;
- editing the card's notes changes `GET /tasks/{id}`;
- marking the task done shows the card completed; uncompleting the card reopens the task;
- roll-over treats a card whose task is done as done;
- **changing the task's tags does not change an existing card's tags** (the Task Board
  anti-goal, pinned);
- work sessions (`kind="event"` + `task_id`) keep their own title and notes;
- the migration on a fixture reproducing event 1908: title repaired, notes kept,
  completion carried, copies cleared, tags untouched — and the downgrade restores them.
