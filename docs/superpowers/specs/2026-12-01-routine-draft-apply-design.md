# Routine Draft & Apply-to-Calendar Design

**Date:** 2026-12-01
**Status:** Direction approved in chat; spec awaiting review

## Context

Editing the routine does not change the calendar. Weeks are materialized ahead of
time — production holds 799 routine events from 2026-08-17 through 2026-12-31 — and
`materialize_week` skips any day that already holds an event, so a routine edit
reaches only weeks that have never been materialized. Every week the user can see
already has been, so their edits appear to do nothing.

Block edits also save the instant they are made (`useCreateBlock` /
`useUpdateBlock` / `useDeleteBlock` each fire a request), so there is no moment at
which to ask "and what should happen to the calendar?"

## Goals

- Routine edits become a draft with an explicit **Save**.
- Saving an **active** routine asks how far to apply the change, then updates the
  routine and the calendar together, atomically.
- Three scopes: everything (past and future), from today on, or a custom date range.

## Non-goals

- Applying a *different* routine version when one is activated. Same problem, separate
  change (see Follow-ups).
- Changing lazy materialization, `materialize_week`, or `preview_week`.
- New ways to edit a single occurrence. The UI keeps today's behaviour exactly:
  occurrences are read-only except Delete.

## Decisions

### 1. Draft mode on the routine page

The selected routine's blocks are edited as a local draft. Add, edit and delete change
the draft only; no request is sent. While the draft differs from the saved blocks:

- a prominent **Save** and a **Discard** appear at the top of the page;
- leaving the page (route change or tab close) asks for confirmation.

Routine **name** and **note** keep saving immediately — they never affect the calendar.

### 2. The scope dialog

**Save** on the **active** routine opens a dialog with three choices:

| Choice | Range applied |
|---|---|
| Everything, past and future | first → last day holding any routine event |
| From today on | today (inclusive) → last day holding any routine event |
| Custom | user-picked start and end dates, inclusive; two date inputs appear |

Custom requires `end >= start`; the confirm button stays disabled otherwise.

**Save** on a **non-active** routine saves the blocks directly with no dialog — that
routine has no events on the calendar to change.

### 3. One endpoint, one transaction

```
PUT /api/routines/{routine_id}/blocks
{
  "blocks": [ { "id": 5, ...fields }, { ...fields, no id = new } ],
  "apply":  { "scope": "all" | "from_today" | "range", "start"?: "YYYY-MM-DD", "end"?: "YYYY-MM-DD" } | null
}
→ { "routine": RoutineOut, "applied": { "start", "end", "deleted", "created" } | null }
```

`blocks` is the complete desired set: an entry with an `id` updates that block, one
without creates a block, and any existing block absent from the list is deleted. Every
`id` must belong to this routine (422 otherwise). `apply` is only accepted when the
routine is active (422 otherwise).

Replacing the blocks and regenerating the events happen in **one transaction**. A
failure leaves both the routine and the calendar exactly as they were — never a routine
that changed with a calendar that did not.

### 4. Regeneration rule

Within the resolved range:

- A week (Mon–Sun) counts as **materialized** if it holds at least one routine event
  (from any routine version). Only materialized weeks are touched. Unmaterialized
  weeks are left alone; they will materialize lazily from the new routine anyway.
- For each day in the range that falls inside a materialized week: delete every
  `source=routine` event that **starts** on that day **and is not detached**, then
  create the saved blocks' events for that day — regardless of any other events on
  that day — **except** a block that has a skip or a detached occurrence on that day
  (decision 5).
- Day ownership is by start time, matching `materialize_week` and `_days_with_events`,
  so a block crossing midnight (Rest 23:00→07:00) belongs to the day it starts.
- Tags follow `materialize_week`: the block's own tags, else the inherited-tag fallback.
- Non-routine events (manual, agent, Google, Lark) are never read or changed.
- A range containing no materialized week saves the blocks and reports
  `deleted: 0, created: 0`. That is not an error.

"Everything" rewrites routine events from **older** routine versions too. That is what
"past and future, everything" means.

### 5. Deleted and changed occurrences are left alone

Decided in review: **an occurrence the user deleted or changed stays exactly as it
is** when a routine change is applied. Existing behaviour is otherwise kept — the UI
still offers Delete on an occurrence, and the API still accepts edits to one (the
agent reaches occurrences through `avery_events`).

Both are recorded at the moment they happen, because neither can be reconstructed
afterwards:

- **Deleted** — `DELETE /events/{id}` on a `source=routine` event with a
  `routine_block_id` writes a **skip**: a row in a new `routine_skips` table keyed
  `(user_id, routine_block_id, day)`, unique. The event row itself is still deleted.
- **Changed** — a successful `PATCH`, `move`, `complete` or `uncomplete` on a
  `source=routine` event sets a new `events.routine_detached` boolean to true. The row
  keeps `source=routine` and its `routine_block_id`, so it still displays and filters
  as a routine occurrence; it is only exempt from regeneration.

Regeneration (decision 4) then neither deletes a detached occurrence nor creates a
block on a day where that block has a skip or a detached occurrence — so a skipped gym
session is not recreated, and an edited one is not duplicated.

`materialize_week` honours skips too. A skip can only exist on a day that was already
materialized, but if every event of that day is later deleted the day reads as empty
again, and materializing it must not bring the skipped occurrence back.

**Limitation:** deletions and edits made *before* this ships were never recorded, and
cannot be inferred — an occurrence missing from a past day is indistinguishable from a
block added after that day was materialized, which is precisely what applying should
fill in. An apply reaching back over older dates may therefore recreate occurrences
deleted before this change. "From today on" avoids almost all of that history.

## Edge cases

- **Removed block:** its events in range are deleted and none are recreated. Events
  *outside* the range keep a `routine_block_id` pointing at a block that no longer
  exists. The event page's "Edit routine block" link already handles that: the routine
  page consumes `?block=<id>` even when the block is gone and simply opens without the
  edit modal (`RoutinePage.tsx`, the `blockParam` effect). No change needed.
- **Range edge inside a week:** only the days inside the range change. "From today" on
  a Tuesday leaves Monday's occurrences as they were.
- **Size:** "Everything" over today's data is ~800 deletes and ~800 inserts in one
  transaction — fine for SQLite and Postgres.

## Frontend shape

- `lib/routineDraft.ts` — pure functions: build a draft from saved blocks; add / edit
  / remove; `isDirty`; `toBlocksPayload`. Unit-tested in vitest's node environment.
- `lib/applyScope.ts` — pure mapping from the dialog's state to `apply` (or `null` for
  a non-active routine), including custom-range validation.
- `RoutinePage` swaps the three block mutations for the draft; adds Save / Discard;
  guards navigation with react-router's `useBlocker` plus `beforeunload`.
- `ApplyScopeDialog` — the three-way choice with the custom date inputs.
- After a successful save, invalidate routine, week, month and event queries.

## Testing

**Backend (pytest):** block replacement (update / create / delete-by-absence, foreign
ids rejected); each scope's resolved range; only materialized weeks touched; days
outside the range untouched; non-routine events untouched; midnight-crossing blocks;
`apply` on a non-active routine rejected; atomicity — a forced failure mid-regeneration
leaves blocks and events unchanged. Skips and detachment: deleting an occurrence writes
a skip and apply does not recreate it; PATCH / move / complete / uncomplete each
detach an occurrence and apply neither deletes nor duplicates it; a skip survives an
edit to its block; `materialize_week` honours skips.

**Frontend (vitest):** draft reducer and dirty tracking; scope-to-request mapping and
custom-range validation. Then the full flow in the browser against the dev server.

## Follow-ups

- Activating a different routine version has the same gap; it should reuse this
  endpoint's regeneration with the newly activated routine's blocks.
