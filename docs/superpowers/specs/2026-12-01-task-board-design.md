# Task Board (Lark-style) — Design

**Date:** 2026-12-01
**Status:** Awaiting the user's approval (builder check done; its questions are
answered below)

## Intent

The user manages project work in a Lark task list ("2026 - Last 2 Months - Task
List", grouped by project: AlphaX System, Interior Design Flow, FDE) and wants
Avery's Tasks page to work the same way: the same views, the same toolbar, the
same data concepts, built the way Lark builds them. The current Tasks page (a
single list grouped by due date) stays as one of the views, improved with week
and month separators.

The user asked twice for Lark's way specifically. Where Lark's public Task v2
API documents a behaviour, this design copies it (see "Lark parity" below).
Where Lark's docs are silent, the call is recorded here as a design decision.

## Goals

1. Four views of the same task set, switchable from tabs: **List**, **Kanban**,
   **Gantt**, **Date**.
2. A toolbar matching Lark's: status filter, condition filter, sort, group-by,
   field customisation, and a **New Task** split button whose dropdown holds
   **New Group**. Gantt adds its settings gear and a Timeline-mode toggle.
3. **Grouping by category.** Lark's "custom group" maps to Avery's existing
   categories (tags). The user decided this explicitly.
4. **Custom (manual) order.** Tasks can be dragged into an order that the
   server remembers.
5. **Custom fields** of six types: text, number, date, single select,
   multi select, checkbox (the user picked this set, "option B").
6. **Date view with week and month separators.** Today you cannot tell where
   one week or month ends.
7. View settings follow the account across devices.

## Non-goals

These appear in Lark's UI but the user excluded them, or they have no meaning
in a single-user app:

- Subtasks and the subtask-progress column.
- Owner, creator, assigned-by, subscriber, "created from" — everywhere: columns,
  filters, sort, group-by.
- Task dependencies, dependency management, critical-path highlighting.
- Custom field types beyond the six: member, link, attachment, formula.
- Multiple task lists. Avery has one task set per user.
- Multiple saved views per view type (e.g. two differently-filtered Kanbans).
- Dragging Gantt bars to change dates. Dates are edited on the task.
- Creating or editing field *definitions* through MCP. Fields are set up in the
  UI; MCP reads definitions and reads/writes values (see MCP section).

## Anti-goals (failure even if it "works")

- **Must not change the meaning of past time totals.** Moving a task to another
  category column changes the task's category only. Ratio and report maths read
  each *event's* own `tag_ids` (`app/services/analytics.py`), so events already
  on the calendar keep the category they were logged under. Do not add any
  "propagate to events" behaviour. This holds after the task-card merge too:
  `2026-12-01-task-card-merge-design.md` keeps `tag_ids` on the card's event row
  and pins "changing the task's tags does not change an existing card's tags"
  with a test. Visible consequence, accepted: after a task is moved to a new
  category, cards already on the calendar keep the old category's colour; cards
  created afterwards start with the new one. This is today's behaviour.
- **Must not lose custom-field data.** Following Lark, field definitions and
  select options are hidden, never hard-deleted, so every stored value stays
  readable.
- **Must not regress the calendar.** Task cards on the week grid, roll-over,
  double-click-to-complete and the task detail page keep working unchanged.
- **Must not reopen the MCP security hole.** No new tool, no account-identifier
  parameter, no unvalidated string interpolated into a URL path.
- **Must not feel slower than today** for a few hundred tasks. Toolbar changes
  are instant; they never wait on the network.

## Constraints

- **Prerequisite (done):** `main`'s MCP code was replaced with the reviewed
  version in `ba92dd7` (path-traversal validators, `clear_dismissed`, shared
  test harness `backend/tests/mcp_helpers.py`, and the rest). This design's
  `tasks.py` changes are written against that version.
- **Build after the task-card merge lands on `main`.** That work
  (`2026-12-01-task-card-merge-design.md`, in progress on
  `feat/routine-apply-card-merge`) changes how an event's title, notes and
  completion are read, and this board reads events to derive start time and the
  Date view's rows. Building on top of it avoids reworking those reads, and keeps
  the two features' Alembic migrations in a single order (card merge first).
- Keep Avery's colour theme, font and the full-bleed sub-window
  (`CalendarOverlayShell`) the Tasks page already opens in.
- No new frontend dependencies (the frontend currently has no UI libraries;
  drag reuses the hand-written pointer gestures already in
  `frontend/src/hooks/useCardGestures.ts`).
- Naive local date-times everywhere, per the existing `lib/datetime.ts`
  helpers. Never `toISOString()`.
- Production is Postgres (Cloud SQL), local is SQLite. JSON columns already work
  on both (`tasks.tag_ids`). Migrations run at container start via Alembic.
- Every API route stays authenticated and user-scoped; another user's field,
  task or view settings read as 404, as `tests/test_cross_user_isolation.py`
  already enforces for existing resources.

## Lark parity (from the Lark/Feishu Task v2 API docs)

What Lark's documentation shows, and how it maps here:

| Lark | Avery |
|---|---|
| A custom field definition is its own resource. Select options live inside the definition, each with an id, name, colour and `is_hidden`. | `task_fields` table; options are a JSON list inside the definition. |
| Field values are part of the task object (`task.custom_fields`), one entry per field, typed per field type. Single/multi select store **option ids**, not names. Dates are day-precision. | `tasks.custom_fields` JSON object, values typed per field type, select values are option ids. |
| Options cannot be deleted, only hidden, because values reference them. Hidden options cannot be newly set. There is no field delete; removing a field from its list is "equivalent to deletion". | Options and fields have a `hidden` flag; no hard delete endpoint. Hidden options keep displaying where already set but cannot be chosen. |
| A task is in exactly one section per list; there is an undeletable default section. | A task's group is its **first** category (`tag_ids[0]`, the rule the week grid and month view already use). Untagged tasks fall into an **Uncategorised** group, which cannot be renamed or removed. |
| The list endpoint returns tasks in the server's custom drag order; it has no sort or group-by parameters, and filters only by completion and creation time. | `tasks.sort_order` is server data; `GET /api/tasks` returns tasks ordered by it. Filter, sort and group-by are computed in the browser. |
| Saved views are not in the public API. | Decision: view settings are stored server-side per user so they follow the account across devices. |

## Approaches considered

1. **Definitions table + typed values on the task row; filter/sort/group in
   the browser; hand-written drag and Gantt.** Matches Lark's documented model
   (above). Toolbar changes are instant; no new dependencies; reuses the
   calendar's drag gestures.
2. **Values in their own table (task × field rows); filter/sort server-side.**
   Most normalised and scales to tens of thousands of tasks, but every toolbar
   click becomes a round-trip and the backend work roughly doubles. Not Lark's
   documented model, and unneeded at one user's scale.
3. **Approach 1 with dnd-kit and a Gantt library.** Faster to build drag edge
   cases, but a Gantt library brings its own styling to fight, and it would be
   the frontend's first UI dependency.

**Picked: approach 1**, which is what "Lark's way" resolves to. The user asked
to follow Lark; approach 1 is the one whose data model and server/browser split
match Lark's documentation.

## Data model

### `tasks` — three new columns

| Column | Type | Notes |
|---|---|---|
| `sort_order` | float, not null | Manual order. Backfill existing rows by `created_at` ascending (1.0, 2.0, …). New tasks get `max + 1`. Moves set it to the midpoint of the neighbours; if the gap falls below `1e-6`, renumber that user's tasks 1.0…n in one transaction. |
| `custom_fields` | JSON object, not null, default `{}` | Keys are field ids as strings. An absent key means empty. |
| `updated_at` | datetime, not null | Set on create and on every mutation of the task, including status changes caused by completing a task-card event and archiving. Backfill = `completed_at` or `created_at`, whichever is later. |

### `task_fields` — new table

| Column | Type | Notes |
|---|---|---|
| `id` | int PK | |
| `user_id` | FK users, cascade | Scope. |
| `name` | string(64) | Unique per user among non-hidden fields. |
| `type` | string | `text` \| `number` \| `date` \| `single_select` \| `multi_select` \| `checkbox`. Immutable after creation (Lark does not convert types either; changing type would orphan values). |
| `options` | JSON list | Select types only: `[{id, name, color, hidden}]`. `id` is a short opaque string generated server-side, never reused. `color` is an index into the existing theme palette. Max 100 options (Lark's limit). |
| `sort_order` | float | Column order in the field picker. |
| `hidden` | bool | Lark-style "deleted". |
| `created_at` | datetime | |

### Value shapes in `tasks.custom_fields`

| Field type | Stored value | Empty |
|---|---|---|
| text | string, max 2000 chars | key absent |
| number | JSON number (finite) | key absent |
| date | `"YYYY-MM-DD"` | key absent |
| single_select | option id string | key absent |
| multi_select | non-empty list of distinct option ids | key absent |
| checkbox | `true` | key absent (unchecked is absence, so "unchecked" and "never set" filter the same) |

Server-side validation on every write: the field exists, belongs to the user,
is not hidden; the value matches the type; option ids exist on that field and
are not hidden. A write of `null` for a key clears it. Writes merge: keys not
mentioned are untouched.

When a field is hidden, its values stay in the JSON and are ignored by the UI.
Unhiding brings them back.

### `task_view_settings` — new table, one row per user

`user_id` (PK, FK users) and `settings` (JSON). Shape, validated by a Pydantic
model with `extra="forbid"`:

```
{
  "active_view": "list" | "kanban" | "gantt" | "date",
  "status": "ongoing" | "completed" | "all",          // shared by all views
  "views": {
    "list":   { filters, sort, group_by, columns, collapsed_groups },
    "kanban": { filters, sort, group_by, card_fields },
    "gantt":  { filters, sort, group_by, columns, color, working_days_only,
                timeline_mode, scale, table_collapsed },
    "date":   { filters }
  }
}
```

Each view keeps its own filter, sort, grouping and visible columns, because
Lark's toolbar sits inside each view and the Date view cannot be re-grouped.
The status filter is shared: it reads as a page-level switch. Unknown field ids
referenced in saved settings (e.g. after a field is hidden) are dropped on read,
not rejected.

## API

All under `/api`, authenticated, user-scoped.

| Method & path | Purpose |
|---|---|
| `GET /api/tasks` | Existing. Now ordered by `sort_order`; returns `custom_fields`, `sort_order`, `updated_at`. |
| `POST /api/tasks`, `PATCH /api/tasks/{id}` | Existing. Accept `custom_fields` (merge semantics above). Create may take an optional `after_id` to place the new task directly after another (for inline New Task inside a group); default is the end. |
| `POST /api/tasks/{id}/move` | New. Body `{before_id?, after_id?}`: places the task between those neighbours in manual order. Exactly one neighbour may be omitted (top/bottom of a group). Neighbours must belong to the user. Changing the task's group is a separate `PATCH` (category, field value or due date) sent by the client in the same gesture. |
| `GET/POST /api/task-fields` | List (including hidden, flagged) / create. |
| `PATCH /api/task-fields/{id}` | Rename, reorder, hide/unhide, edit options. Options may be added, renamed, recoloured, reordered or hidden; a PATCH that *drops* an existing option id is rejected with 422 (Lark: options are never deleted). |
| `GET/PUT /api/task-view-settings` | Read / replace the user's settings document. `GET` returns defaults when no row exists. |

No delete endpoints for fields or options, by design.

## Derived values

- **Group (category):** `tag_ids[0]`, else Uncategorised.
- **Start time:** the earliest `start_at` among the task's events (events with
  `task_id` = this task). None if never scheduled. Read-only; it changes when
  the task is scheduled on the calendar.
- **Due date:** `due_date`, falling back to the latest end date of the task's
  events — the rule `lib/taskGroups.ts` already applies. Overdue = due date
  before today and status not done; shown in the theme's over colour.
- **Completed:** status `done`. Archived tasks never appear in any view.

## The page

The Tasks page keeps its sub-window. Header:

```
[List] [Kanban] [Gantt] [Date]        ☑ ⛉ ⇅ ▤ ⚙  (Gantt only: Timeline ◯  ⚙)   [+ New Task ▾]
```

### Toolbar

| Control | Behaviour |
|---|---|
| **Status** ☑ | Ongoing (todo + doing) / Completed (done) / All tasks. Default All. |
| **Filter** ⛉ | Panel titled "Filter" with "Clear all". Rows of *If [field] [operator] [value]*, an "Add condition" button, each row removable. Conditions combine with AND. Fields: Start time, Due date, Created at, Completed at, Last modified at, Category, every non-hidden custom field. Operators per type below. |
| **Sort** ⇅ | Custom (manual) / Start time / Due date / Priority / Estimate / Created at / Last modified at / Completed at / any custom field of type text, number, date, single select (option order) or checkbox. Each non-custom choice has ↑/↓. Empty values sort last in both directions. |
| **Group by** ▤ | Custom group (category) / Start time / Due date / Priority / any single-select custom field. Not offered in Date view. |
| **Fields** ⚙ | "Customize" panel: "Add custom field ›" opens a create form (name, type, options for selects with colours). Below, every built-in and custom field with an eye toggle for visibility and a drag handle for column order. Built-ins: Start time, Due date, Category, Priority, Estimate (`est_minutes`), Created at, Completed at, Last modified at, Task ID. Priority and Estimate are Avery attributes Lark lacks; they are built-in fields (decision), so nobody has to recreate Priority as a custom field that duplicates the column `TaskForm` already writes. The `doing` status keeps showing only through the status filter (Ongoing includes it); `is_floating` is not shown. Hidden (deleted) custom fields are listed in a collapsed "Hidden fields" section with an unhide action. Fields can be renamed or hidden from a field's own menu here. |
| **New Task ▾** | Button opens the existing `TaskForm` modal. Dropdown: **New Group**, which opens the existing `CategoryEditor` to create a category. |

Filter operators:

| Type | Operators |
|---|---|
| Date-like (start, due, created, completed, modified, date fields) | is, is before, is after, is empty, is not empty — the value is either an exact date or a relative one (today, tomorrow, yesterday, this week, last week, next week, this month, last month, next month, past N days, next N days), resolved against today each time the view renders, so a saved filter never goes stale. Stored as `{"kind": "exact", "date": "YYYY-MM-DD"}` or `{"kind": "relative", "value": "this_week"}` / `{"kind": "relative", "value": "next_n_days", "n": 7}`. |
| Priority | is any of, is none of |
| Category, single select | is any of, is none of, is empty, is not empty |
| Multi select | contains any of, contains none of, is empty, is not empty |
| Text | contains, does not contain, is empty, is not empty |
| Number | =, ≠, >, <, is empty, is not empty |
| Checkbox | is checked, is not checked |

### Grouping buckets

- **Category:** one group per non-archived category in the categories' own
  sidebar order, then Uncategorised. Groups with no tasks still show (as in
  Lark, so you can add into them), except archived categories.
- **Single-select field:** one group per non-hidden option in option order,
  then "No value". Hidden options that are still in use get their own group at
  the end, marked hidden.
- **Due date:** Overdue (before today, not done) / Earlier (before today, done)
  / Today / This week / Next week / Later / No date.
- **Start time:** Past / Today / This week / Next week / Later / Not scheduled.
- Weeks start Monday, as in the rest of the app.
- **Priority:** High / Normal / Low.

### List view

Collapsible group headers with a count (`AlphaX System 7`). Columns: Task title
(always) plus the visible fields in the chosen order. The title cell has the
completion circle: click toggles done; done rows show a green check, struck
through, muted. A "New task" row at the bottom of each group creates a task
inline (title only, Enter to save) pre-set to that group's value (category,
select option; date buckets pre-set nothing). A "+ New group" row at the very
bottom, same as the toolbar's New Group. Clicking a title opens the task's
detail page.

Inline editing in list cells: due date, priority, estimate, and custom fields
of every type, are editable in place (click the cell). Start time,
created/completed/modified and task id are read-only. Category is edited by
moving the row between groups or on the detail page.

**Task detail page** (decision): gains a **Fields** section listing every
non-hidden custom field with an editor per type, like Lark's task panel, so
values can be set from Kanban and Gantt (which open the detail page on click)
without switching to List. The `TaskForm` create modal does not gain custom
fields; values are set after creation. "Must not regress the calendar" means
the detail page's existing behaviour is unchanged, not that the file is
untouched.

Drag (pointer, using the calendar's gesture rules — movement past the existing
threshold starts a drag, a click is still a click):

- Reorder within a group: only when sort is Custom. In any other sort, rows
  cannot be dragged within a group.
- Move between groups: allowed when grouped by category or a single-select
  field, in any sort. It PATCHes the group value; if sort is Custom it also
  calls `move` for the drop position. Not allowed when grouped by date buckets
  (a bucket is a range, so a drop has no single date to assign).
- Moving to a category: replace `tag_ids[0]` with the target category, keeping
  any further tags. Moving to Uncategorised: clear `tag_ids` entirely (otherwise
  the second tag would become first and the task would land in that group
  instead).

### Kanban view

One column per group, header with count, cards with: completion circle and
title (struck through when done), then one line per visible card field (due
date shown as "Due: Nov 25", in the over colour when overdue). "New task" at the
foot of each column (same inline create as List). A trailing "+ New group"
column. The same drag rules as List: cards move between columns when grouped by
category or single select; reorder within a column only in Custom sort. Click a
card to open the task.

### Gantt view

Left: a table (Task title, plus the view's visible columns), grouped and
collapsible like List, with a « button to collapse the table. Right: the
timeline.

- Scale selector: Days / Weeks / Months (top right of the timeline).
- Month/year header above the unit columns; weekends shaded; a vertical line
  and dot for today.
- One row per task, aligned with the table. A group header row draws a thin
  summary bar spanning its tasks' bars.
- Bar: from start time's date to due date. With only a due date, a one-day bar
  on the due date. With no due date, no bar. Label inside the bar is the
  duration ("1 day", "3 days"), with the title to the right. Done tasks' bars
  are lighter.
- **Settings gear:** Display colour (eight swatches, as in Lark), "Calculate
  working days only" (durations skip Saturday and Sunday). Dependency management
  and critical path are omitted (non-goals).
- **Timeline mode toggle:** hides the left table so the timeline uses the full
  width; the title moves into the bar label. (Lark's docs do not describe this
  mode; this is a decision.)
- Bars are display-only. Clicking a bar or a row opens the task.

### Date view

Today's view, kept: tasks under date headers ("DEC 2, WED"), each row with the
scheduled time range and category chip. Changes:

- A **month heading** ("December 2026") whenever the month changes.
- A **week divider** between weeks (Monday start), labelled with the week's date
  range ("Nov 30 – Dec 6").
- Honours the shared status filter and this view's own filters. Sort and
  group-by are disabled here (the view *is* the date ordering).
- Pagination is removed so weeks are never split across pages; the page renders
  all matching active tasks.
- **Done tasks** (decision): keep today's separate trailing **Done** section,
  sorted by completion time, rather than scattering finished work under old
  date headers. Status *Ongoing* hides the Done section; *Completed* shows only
  done tasks, grouped by **completion** week with the same week/month
  separators and no cap; *All* shows active tasks by date plus the Done section
  capped at the 20 most recent (today's cap), with a "Show all completed"
  link that switches status to Completed.

## MCP

`avery_tasks` (in `backend/mcp_server/tools/tasks.py`) changes; no new tool is
added, so `test_mcp_security.py`'s exact eleven-tool list stays true.

- `create` and `update` accept `custom_fields: dict[str, value]` (field id →
  value, `null` clears), passed through to the API, which validates.
- New read-only action `fields`: lists the user's non-hidden field definitions
  with option ids and names, so a model can find the ids it needs.
- `list`/`get` already return what the API returns, now including
  `custom_fields`.
- No path is built from model-supplied strings; ids stay `int`. The security
  test's forbidden-parameter walk must still pass (`custom_fields` is not on the
  forbidden list).
- The tool description must explain that select values are option *ids* from
  `action="fields"`, not names.

## Testing

- Backend (pytest): migration backfill; `sort_order` midpoint and renumber;
  `move` with each neighbour combination; custom-field validation for every
  type, hidden field, hidden option, foreign field id, dropped-option PATCH
  rejected; `updated_at` bumped by every mutation path including event
  completion and archive; view-settings defaults, round-trip, unknown-field
  pruning, `extra="forbid"`; cross-user isolation for fields, values, `move`
  neighbours and view settings.
- MCP: `custom_fields` pass-through, the `fields` action, existing security
  tests still green.
- Frontend (vitest, pure functions): filter per operator and type, sort with
  empties last, grouping buckets (including hidden options, Uncategorised,
  Monday weeks), start-time derivation, Gantt bar span and working-day
  durations, Date view week/month separators, move-to-category tag rewrite.
- Browser verification of each view, drag, inline create/edit, and settings
  persisting across a reload.

## Left to the builder

- Component and file breakdown of the page, as long as the filter/sort/group
  logic lives in pure, unit-tested functions shared by all four views.
- Exact styling within Avery's existing theme tokens; Lark screenshots are the
  reference for layout, not colours.
- Debounce strategy for saving view settings (each toolbar change saves; how it
  is batched is free).
- How the option id strings are generated, within "short, opaque, never reused".
- Keyboard support for drag, beyond keeping clicks and Enter working.
