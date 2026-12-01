# Task Board (Lark-style) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn Avery's Tasks page into a Lark-style task board — List, Kanban, Gantt and Date views over one task set, with Lark's toolbar, custom fields, manual drag order and per-account view settings.

**Architecture:** Lark's documented model: field definitions are their own table (`task_fields`, options nested), values live on the task row (`tasks.custom_fields` JSON, select values are option ids), manual order is server data (`tasks.sort_order`), and the list endpoint returns tasks in that order. Filtering, sorting and grouping run in the browser in pure, unit-tested functions shared by all four views. View settings are one JSON document per user on the server.

**Tech Stack:** FastAPI + async SQLAlchemy 2 + Alembic + pytest/pytest-asyncio (backend); React 19 + TypeScript + Vite + Tailwind 4 + TanStack Query 5 + vitest (frontend). No new dependencies.

**Spec:** `docs/superpowers/specs/2026-12-01-task-board-design.md` — read it in full before Task 1. Where this plan and the spec disagree, the spec wins; say so in your report.

## Global Constraints

- **Do not start until the task-card merge (`docs/superpowers/specs/2026-12-01-task-card-merge-design.md`) is on `main`.** Branch from `main` after it lands. `cd backend && arch -arm64 .venv/bin/alembic heads` must print exactly one head; that head is Task 1's `down_revision`.
- Backend tests: `cd backend && arch -arm64 .venv/bin/pytest -q` (the `arch -arm64` prefix is mandatory on Apple Silicon).
- Frontend checks: `cd frontend && npx vitest run && npx tsc -b && npm run lint`.
- Naive local date-times everywhere via `frontend/src/lib/datetime.ts` (`formatLocal`, `formatDate`, `parseLocal`, `addDays`, `mondayOf`). Never `toISOString()`. Weeks start Monday.
- No new frontend dependencies. Colours only through CSS variables defined in `frontend/src/theme.css`.
- Every new route is authenticated and user-scoped; another user's field, task or settings is a **404**, never a 403.
- Custom field types, exactly: `text`, `number`, `date`, `single_select`, `multi_select`, `checkbox`. A field's type never changes after creation.
- Fields and select options are **never hard-deleted**; they have `hidden: bool`. A PATCH that drops an existing option id is a 422.
- Limits: field name 1–64 chars; option name 1–64 chars; ≤ 100 options per field; text value ≤ 2000 chars; relative-date `n` 1–365.
- Colour indexes (select options and the Gantt display colour) are integers `0..7` — eight colours, one palette constant on the frontend (`TASK_COLOR_VARS`, Task 7) and `Field(ge=0, lt=8)` on the backend.
- Field keys used in settings and the board: built-ins `start`, `due`, `category`, `priority`, `estimate`, `created`, `completed`, `modified`, `id`; custom fields `cf:<field_id>`.
- Filter operators (backend validates membership in this set; the frontend validates which apply to which field):
  `is`, `before`, `after`, `empty`, `not_empty`, `any_of`, `none_of`, `contains_any`, `contains_none`, `contains`, `not_contains`, `eq`, `ne`, `gt`, `lt`, `checked`, `unchecked`.
- Relative date values: `today`, `tomorrow`, `yesterday`, `this_week`, `last_week`, `next_week`, `this_month`, `last_month`, `next_month`, `past_n_days`, `next_n_days` (the last two carry `n`).
- MCP: no new tool; `test_mcp_security.py`'s exact eleven-tool list and forbidden-parameter walk must stay green; ids stay `int`; no model-supplied string is interpolated into a URL path.
- Archived tasks never appear in any view.

## Review Focus

1. **A task whose first category is archived** must stay visible: it gets its own trailing group marked archived, never disappears from the board. → Task 9 test `groups archived-category tasks into a trailing archived group`.
2. **Moving relative to a neighbour that no longer exists** (stale UI) returns 404 and leaves the moved task's `sort_order` unchanged; the UI refetches. → Task 2 test `test_move_with_missing_neighbour_is_404_and_changes_nothing`.
3. **A task scheduled to start after its due date** draws a one-day bar on the due date, not a negative-length bar. → Task 11 test `start after due falls back to a one-day bar on the due date`.
4. **Inline New Task with a blank or whitespace title** creates nothing. → Task 15 test `normalizeNewTitle rejects blank titles`.
5. **Two devices saving view settings** — last write wins, the second GET returns the second document, no error. → Task 5 test `test_last_put_wins`.

---

## File Structure

**Backend**

| File | Responsibility |
|---|---|
| `backend/app/models/task.py` (modify) | `sort_order`, `custom_fields`, `updated_at` columns |
| `backend/app/models/task_field.py` (create) | `TaskField` model |
| `backend/app/models/task_view_settings.py` (create) | `TaskViewSettings` model |
| `backend/alembic/versions/<rev>_task_board.py` (create) | Schema + backfill SQL constants |
| `backend/app/services/task_order.py` (create) | Manual-order placement and renumbering |
| `backend/app/schemas/task_field.py`, `services/task_fields.py`, `routers/task_fields.py` (create) | Field definitions |
| `backend/app/services/task_values.py` (create) | Custom-field value validation and merge |
| `backend/app/schemas/task.py`, `services/tasks.py`, `routers/tasks.py` (modify) | Values, order, `move` route |
| `backend/app/schemas/task_view_settings.py`, `services/task_view_settings.py`, `routers/task_view_settings.py` (create) | Settings document |
| `backend/mcp_server/tools/tasks.py` (modify) | `custom_fields` + `fields` action |

**Frontend**

| File | Responsibility |
|---|---|
| `src/api/types.ts`, `api/tasks.ts`, `api/keys.ts` (modify); `api/taskFields.ts`, `api/taskViews.ts` (create) | Types and HTTP |
| `src/hooks/useTaskFields.ts`, `hooks/useViewSettings.ts` (create); `hooks/useTasks.ts` (modify) | Queries and mutations |
| `src/lib/taskBoard/palette.ts` | `TASK_COLOR_VARS` |
| `src/lib/taskBoard/fields.ts`, `derive.ts`, `dates.ts`, `filter.ts` | Field catalogue, derived values, relative dates, filtering |
| `src/lib/taskBoard/sort.ts`, `group.ts` | Sorting, grouping, drop patches |
| `src/lib/taskBoard/dateView.ts` | Date view timeline with week/month separators |
| `src/lib/taskBoard/gantt.ts` | Bars, durations, timeline columns |
| `src/lib/taskBoard/drag.ts` | Drop-position and drag-permission rules |
| `src/components/taskBoard/*` | Toolbar, menus, panels, field editors |
| `src/pages/TasksPage.tsx` (rewrite) + `src/pages/taskViews/{ListView,KanbanView,GanttView,DateView}.tsx` | Shell and the four views |
| `src/pages/TaskDetailPage.tsx` (modify) | Fields section |

---

## Backend

### Task 1: Schema — new task columns, field and settings tables

**Files:**
- Modify: `backend/app/models/task.py`, `backend/app/models/__init__.py`
- Create: `backend/app/models/task_field.py`, `backend/app/models/task_view_settings.py`, `backend/alembic/versions/<rev>_task_board.py`
- Test: `backend/tests/test_task_board_migration.py`

**Interfaces:**
- Produces:
  - `Task.sort_order: float` (not null, default `0.0`), `Task.custom_fields: dict` (JSON, not null, default `{}`), `Task.updated_at: datetime` (not null, `default=datetime.now`, `onupdate=datetime.now`).
  - `TaskField(id, user_id, name: str(64), type: str(16), options: list (JSON), sort_order: float, hidden: bool, created_at)`, table `task_fields`, `user_id` FK users `ondelete=CASCADE`, indexed.
  - `TaskViewSettings(user_id PK FK users CASCADE, settings: dict JSON, updated_at)`, table `task_view_settings`.
  - Migration module constants `BACKFILL_SORT_ORDER_SQL: str`, `BACKFILL_UPDATED_AT_SQL: str`.

`onupdate` means every ORM update of a task row — including the task-card completion path in `services/events.py` and `archive_task` — bumps `updated_at` with no per-path code. Reordering counts as a modification.

- [ ] **Step 1: Write the failing tests** in `test_task_board_migration.py`, loading the migration module by path exactly as `tests/test_task_cleanup.py` does:

```python
async def test_sort_order_backfill_numbers_each_users_tasks_by_creation(session):
    # user A: tasks created t1 < t2 < t3 ; user B: one task at t2
    # after BACKFILL_SORT_ORDER_SQL: A -> 1.0, 2.0, 3.0 in created_at order; B -> 1.0
    # equal created_at breaks ties by id

async def test_updated_at_backfill_takes_the_later_of_created_and_completed(session):
    # not completed -> created_at ; completed after creation -> completed_at

async def test_renaming_a_task_bumps_updated_at(client):
    t = (await client.post("/api/tasks", json={"name": "a"})).json()
    r = (await client.patch(f"/api/tasks/{t['id']}", json={"name": "b"})).json()
    assert r["updated_at"] > t["updated_at"]

async def test_completing_a_task_card_bumps_its_tasks_updated_at(client):
    # create kind="task" event, POST /api/events/{id}/complete, GET the task: updated_at advanced
```

(`updated_at` is not yet on `TaskOut` — add it to `TaskOut` in this task so these assertions can run; Task 4 adds the other two fields.)

- [ ] **Step 2: Run** `cd backend && arch -arm64 .venv/bin/pytest tests/test_task_board_migration.py -q` — expect FAIL (missing module / attribute).
- [ ] **Step 3: Implement.** Models as listed. Migration: `down_revision` = the single current head; `batch_alter_table("tasks")` adds the three columns with server defaults (`'0'`, `'{}'`, `CURRENT_TIMESTAMP`), creates both tables, then executes the two backfill constants. `BACKFILL_SORT_ORDER_SQL` must be portable across SQLite and Postgres — a correlated `COUNT(*)` of the user's tasks ordered at-or-before this row by `(created_at, id)`, not a window function. Downgrade drops both tables and the three columns.
- [ ] **Step 4: Run** the test file, then `arch -arm64 .venv/bin/alembic upgrade head` against a scratch copy of `data/avery.db` (copy it to the scratchpad first; never migrate the real file in place) and `alembic downgrade -1` — both succeed. Full suite green.
- [ ] **Step 5: Commit** `feat(tasks): columns and tables for the task board`.

### Task 2: Manual order and the `move` route

**Files:**
- Create: `backend/app/services/task_order.py`
- Modify: `backend/app/schemas/task.py`, `backend/app/services/tasks.py`, `backend/app/routers/tasks.py`
- Test: `backend/tests/test_task_order.py`; add cases to `backend/tests/test_cross_user_isolation.py`

**Interfaces:**
- Consumes: Task 1 columns.
- Produces:
  - `task_order.next_sort_order(session, user_id: int) -> float` — `max + 1`, or `1.0` when the user has no tasks.
  - `task_order.place(session, user_id: int, task: Task, *, after: Task | None, before: Task | None) -> None` — sets `task.sort_order` strictly between `after` and `before`. With only `after`, the upper bound is the next task (by `sort_order`, then id) after `after`, or `after + 1` if none; mirror for only `before`. If the gap is `< 1e-6`, renumber all the user's tasks `1.0..n` in current order (with `task` at its intended position) in the same transaction.
  - Schema `TaskMove(after_id: int | None = None, before_id: int | None = None)`, at least one set, neither equal to the moved id → else 422.
  - Route `POST /api/tasks/{task_id}/move` → `TaskOut`. Neighbours that don't exist or belong to another user → **404** `"task {id} not found"`.
  - `TaskCreate.after_id: int | None = None` — create places the new task right after that task; otherwise `next_sort_order`.
  - `list_tasks` orders by `(sort_order, id)` instead of `created_at desc`.

- [ ] **Step 1: Write the failing tests**

```python
async def test_new_tasks_append_in_creation_order(client)            # ids returned by GET /api/tasks in creation order
async def test_move_between_two_neighbours(client)                    # a,b,c,d ; move d after a before b -> a,d,b,c
async def test_move_with_only_after_goes_directly_after_it(client)    # a,b,c ; move a after b -> b,a,c
async def test_move_with_only_before_goes_directly_before_it(client)  # a,b,c ; move c before a -> c,a,b
async def test_repeated_inserts_at_one_spot_renumber_and_keep_order(client)  # 60 moves into the same gap; final order exact, all sort_order distinct
async def test_move_with_missing_neighbour_is_404_and_changes_nothing(client)  # Review Focus 2
async def test_move_requires_a_neighbour_and_not_itself(client)       # {} -> 422 ; after_id == own id -> 422
async def test_create_after_id_places_the_task_after_it(client)
```

Isolation (`test_cross_user_isolation.py`): moving relative to another user's task → 404; moving another user's task → 404.

- [ ] **Step 2: Run** — expect FAIL.
- [ ] **Step 3: Implement** the interfaces above.
- [ ] **Step 4: Run** the new tests and the full suite — PASS. (Existing tests that assumed `created_at desc` list order must be updated to the new order; name each one you change in your report.)
- [ ] **Step 5: Commit** `feat(tasks): server-side manual order and POST /tasks/{id}/move`.

### Task 3: Custom field definitions — `/api/task-fields`

**Files:**
- Create: `backend/app/schemas/task_field.py`, `backend/app/services/task_fields.py`, `backend/app/routers/task_fields.py`
- Modify: `backend/app/main.py` (include router)
- Test: `backend/tests/test_task_fields.py`; add cases to `test_cross_user_isolation.py`

**Interfaces:**
- Consumes: Task 1 `TaskField`.
- Produces:
  - `FieldType = Literal["text","number","date","single_select","multi_select","checkbox"]`
  - `FieldOptionIn(id: str | None = None, name: str[1..64], color: int[0..7] = 0, hidden: bool = False)`; `FieldOptionOut(id: str, name, color, hidden)`
  - `TaskFieldCreate(name: str[1..64], type: FieldType, options: list[FieldOptionIn] = [])`
  - `TaskFieldUpdate(name?, sort_order?, hidden?, options?: list[FieldOptionIn])` — `extra="forbid"` (so `type` cannot be patched), explicit null rejected.
  - `TaskFieldOut(id, name, type, options: list[FieldOptionOut], sort_order: float, hidden: bool, created_at)`
  - Service: `list_fields(session, user_id) -> list[TaskField]` (by `sort_order, id`, hidden included); `get_field(session, field_id, user_id) -> TaskField | None`; `create_field(session, data, user_id) -> TaskField`; `update_field(session, field_id, data, user_id) -> TaskField | None`. Raise `FieldConflict` (→ 409) for a name already used by a non-hidden field of the user; `FieldInvalid(detail)` (→ 422) for options on a non-select type, > 100 options, duplicate names among non-hidden options, or an update that drops an existing option id.
  - New option ids are generated server-side when `id` is null, unique within the field, never reused (Spec leaves the format to the builder: short, opaque).
  - Routes: `GET /api/task-fields`, `POST /api/task-fields` (201), `PATCH /api/task-fields/{field_id}`. No DELETE.

- [ ] **Step 1: Write the failing tests**

```python
async def test_create_each_type(client)                       # six types; selects keep option order; ids assigned
async def test_options_rejected_on_non_select(client)         # 422
async def test_more_than_100_options_rejected(client)         # 422
async def test_duplicate_visible_field_name_conflicts(client) # 409 ; allowed again once the first is hidden
async def test_patch_cannot_change_type(client)               # {"type": ...} -> 422 (extra=forbid)
async def test_patch_can_add_rename_recolour_reorder_hide_options(client)
async def test_patch_dropping_an_option_is_rejected(client)   # omit an existing id -> 422, field unchanged
async def test_hidden_option_id_is_never_reused(client)       # hide o1, add a new option: new id != o1
async def test_no_delete_route(client)                        # DELETE /api/task-fields/{id} -> 405
```

Isolation: GET/PATCH another user's field → 404; list excludes them.

- [ ] **Step 2–4:** run (FAIL), implement, run (PASS + full suite).
- [ ] **Step 5: Commit** `feat(tasks): custom field definitions`.

### Task 4: Custom field values on tasks

**Files:**
- Create: `backend/app/services/task_values.py`
- Modify: `backend/app/schemas/task.py`, `backend/app/services/tasks.py`, `backend/app/routers/tasks.py`
- Test: `backend/tests/test_task_custom_fields.py`; add cases to `test_cross_user_isolation.py`

**Interfaces:**
- Consumes: Task 3 `get_field`/`list_fields`; Task 1 `Task.custom_fields`.
- Produces:
  - `TaskCreate.custom_fields: dict[str, Any] = {}`; `TaskUpdate.custom_fields: dict[str, Any] | None` (merge semantics; explicit top-level null → 422, add it to the existing `reject_explicit_null` list).
  - `TaskOut` gains `custom_fields: dict[str, Any]`, `sort_order: float` (`updated_at` added in Task 1).
  - `task_values.merge_custom_fields(session, user_id: int, current: dict, patch: dict) -> dict` — returns the new dict; raises `CustomFieldInvalid(detail)` → 422.

Rules (spec "Value shapes"): key must be the decimal string of a non-hidden field owned by the user; `null` deletes the key; text: `str` ≤ 2000; number: finite `int`/`float`, not `bool`; date: `"YYYY-MM-DD"` that `date.fromisoformat` accepts; single select: an existing, non-hidden option id; multi select: non-empty list of distinct existing non-hidden option ids; checkbox: `true` stores `true`, `false` deletes the key. Keys of hidden fields already on the task are preserved by a merge that doesn't mention them.

- [ ] **Step 1: Write the failing tests**

```python
async def test_set_and_read_each_type(client)
async def test_merge_leaves_unmentioned_keys(client)
async def test_null_clears_a_key(client)
async def test_checkbox_false_clears(client)
async def test_wrong_type_rejected(client)                     # e.g. number "5", date "2026-13-01", bool for number
async def test_text_over_2000_rejected(client)
async def test_unknown_or_hidden_field_rejected(client)
async def test_hidden_option_cannot_be_newly_set_but_existing_value_survives(client)
async def test_multi_select_empty_or_duplicate_rejected(client)
async def test_hiding_a_field_keeps_task_values(client)        # hide, unhide -> value back
```

Isolation: a `custom_fields` key naming another user's field id → 422 (indistinguishable from unknown).

- [ ] **Step 2–4:** run (FAIL), implement, run (PASS + full suite).
- [ ] **Step 5: Commit** `feat(tasks): typed custom field values on tasks`.

### Task 5: View settings — `/api/task-view-settings`

**Files:**
- Create: `backend/app/schemas/task_view_settings.py`, `backend/app/services/task_view_settings.py`, `backend/app/routers/task_view_settings.py`
- Modify: `backend/app/main.py`
- Test: `backend/tests/test_task_view_settings.py`; add cases to `test_cross_user_isolation.py`

**Interfaces:**
- Consumes: Task 1 `TaskViewSettings`; Task 3 `list_fields`.
- Produces Pydantic models, all `extra="forbid"`:
  - `ExactDate(kind: Literal["exact"], date: date)`; `RelativeDate(kind: Literal["relative"], value: <relative values>, n: int[1..365] | None)` — `n` required for `past_n_days`/`next_n_days`, forbidden otherwise.
  - `FilterCondition(field: str, op: <operator set>, value: Any = None)`; `field` matches `^(start|due|category|priority|estimate|created|completed|modified|id|cf:\d+)$`.
  - `SortSpec(key: str, dir: Literal["asc","desc"] = "asc")`; key is `custom` or a field key.
  - `GroupBy = str` matching `^(category|start|due|priority|cf:\d+)$`.
  - `ListViewSettings(filters=[], sort=SortSpec(key="custom"), group_by="category", columns=["start","due"], collapsed_groups: list[str]=[])`
  - `KanbanViewSettings(filters=[], sort=custom, group_by="category", card_fields=["due"])`
  - `GanttViewSettings(filters=[], sort=custom, group_by="category", columns=["due"], color: int[0..7]=0, working_days_only=False, timeline_mode=False, scale: Literal["days","weeks","months"]="days", table_collapsed=False)`
  - `DateViewSettings(filters=[])`
  - `TaskViewSettingsDoc(active_view: Literal["list","kanban","gantt","date"]="list", status: Literal["ongoing","completed","all"]="all", views: {list, kanban, gantt, date})`
  - Service `get_settings(session, user_id) -> TaskViewSettingsDoc` (defaults when no row; then prune `cf:<id>` references to fields that are missing or hidden from filters, sort, group_by, columns, card_fields — a pruned sort resets to `custom`, a pruned group_by to `category`); `put_settings(session, user_id, doc) -> TaskViewSettingsDoc` (upsert, returns the pruned doc).
  - Routes `GET /api/task-view-settings`, `PUT /api/task-view-settings`.

- [ ] **Step 1: Write the failing tests**

```python
async def test_defaults_when_nothing_saved(client)
async def test_round_trip(client)
async def test_unknown_key_rejected(client)                    # extra="forbid" -> 422
async def test_relative_n_rules(client)                        # next_n_days without n -> 422 ; today with n -> 422 ; n=366 -> 422
async def test_unknown_operator_rejected(client)
async def test_hidden_field_references_pruned_on_read(client)  # save cf:<id> everywhere, hide field, GET -> gone, sort custom, group category
async def test_last_put_wins(client)                           # Review Focus 5
```

Isolation: user B's GET returns defaults after user A saves; a `cf:<id>` naming A's field in B's PUT is pruned.

- [ ] **Step 2–4:** run (FAIL), implement, run (PASS + full suite).
- [ ] **Step 5: Commit** `feat(tasks): per-account task board view settings`.

### Task 6: MCP — custom field values and the `fields` action

**Files:**
- Modify: `backend/mcp_server/tools/tasks.py`
- Test: `backend/tests/test_mcp_tools_tasks.py` (use `tests/mcp_helpers._install`; it records `(method, path, params, body)`)

**Interfaces:**
- Consumes: Task 3 and Task 4 routes.
- Produces: `avery_tasks` gains parameter `custom_fields: dict[str, Any] | None` (passed through on `create` and `update`) and action `"fields"` → `GET /api/task-fields`, returning only non-hidden definitions with option ids and names.

The tool description must state: values are keyed by field id (as a string) from `action="fields"`; select values are option **ids**, not names; `null` clears a value.

- [ ] **Step 1: Write the failing tests**

```python
async def test_create_passes_custom_fields_through()     # body[3]["custom_fields"] == {"3": "o_ab"}
async def test_update_passes_custom_fields_through()
async def test_fields_action_lists_visible_definitions()  # GET /api/task-fields ; hidden filtered out of the result
async def test_fields_action_issues_no_body_and_no_params()
```

- [ ] **Step 2: Run** — FAIL.
- [ ] **Step 3: Implement.** No new tool; `_ACTIONS` gains `"fields"`.
- [ ] **Step 4: Run** `pytest tests/test_mcp_tools_tasks.py tests/test_mcp_security.py -q` — PASS (security tests unchanged and green). Full suite green.
- [ ] **Step 5: Commit** `feat(mcp): custom field values and field list in avery_tasks`.

---

## Frontend

### Task 7: Types, API calls, hooks, palette

**Files:**
- Modify: `src/api/types.ts`, `src/api/tasks.ts`, `src/api/keys.ts`, `src/hooks/useTasks.ts`
- Create: `src/api/taskFields.ts`, `src/api/taskViews.ts`, `src/hooks/useTaskFields.ts`, `src/hooks/useViewSettings.ts`, `src/lib/taskBoard/palette.ts`

**Interfaces:**
- Produces:
  - `type CustomFieldValue = string | number | boolean | string[]`; `Task` gains `custom_fields: Record<string, CustomFieldValue>`, `sort_order: number`, `updated_at: string`.
  - `type FieldType = 'text'|'number'|'date'|'single_select'|'multi_select'|'checkbox'`; `interface FieldOption { id: string; name: string; color: number; hidden: boolean }`; `interface TaskField { id: number; name: string; type: FieldType; options: FieldOption[]; sort_order: number; hidden: boolean; created_at: string }`.
  - `type FilterOp` = the union of the Global Constraints operator set; `type RelativeDateValue` = the union of the relative date values.
  - View settings types mirroring Task 5 exactly: `DateFilterValue`, `FilterCondition`, `SortSpec`, `ListViewSettings`, `KanbanViewSettings`, `GanttViewSettings`, `DateViewSettings`, `TaskViewSettingsDoc`, `type ViewName = 'list'|'kanban'|'gantt'|'date'`, `type StatusFilter = 'ongoing'|'completed'|'all'`.
  - `listTaskFields()`, `createTaskField(body)`, `updateTaskField(id, body)`; `getViewSettings()`, `putViewSettings(doc)`; `moveTask(id, body: { after_id?: number; before_id?: number })`.
  - `qk.taskFields = ['task-fields']`, `qk.taskViewSettings = ['task-view-settings']`.
  - `useTaskFields()`, `useCreateTaskField()`, `useUpdateTaskField()` (invalidate task fields, tasks and view settings); `useMoveTask()` (invalidate tasks; on error also invalidate tasks so a stale UI refetches — Review Focus 2).
  - `useViewSettings(): { settings: TaskViewSettingsDoc | undefined; update: (fn: (d: TaskViewSettingsDoc) => TaskViewSettingsDoc) => void }` — applies locally at once and saves with a debounced PUT (debounce length is the builder's choice).
  - `TASK_COLOR_VARS: readonly string[]` — exactly eight CSS variable names from `theme.css` (the six palette tokens `--pale`, `--blush`, `--sage`, `--clay`, `--rose`, `--rose-deep`, plus two you add to `theme.css` in every theme block it defines), and `taskColor(index: number): string` returning `var(--…)`.

- [ ] **Step 1:** Write the types and functions.
- [ ] **Step 2: Run** `npx tsc -b && npm run lint` — PASS (existing call sites of `Task` that build literals may need the new fields; fix them).
- [ ] **Step 3: Commit** `feat(tasks): frontend types and data hooks for the task board`.

### Task 8: Field catalogue, derived values, relative dates, filtering

**Files:**
- Create: `src/lib/taskBoard/fields.ts`, `derive.ts`, `dates.ts`, `filter.ts`
- Modify: `src/lib/taskGroups.ts` (export `effectiveDueDate`)
- Test: `src/lib/taskBoard/derive.test.ts`, `dates.test.ts`, `filter.test.ts`

**Interfaces:**
- Consumes: Task 7 types.
- Produces:
  - `type FieldKey = 'start'|'due'|'category'|'priority'|'estimate'|'created'|'completed'|'modified'|'id'|\`cf:${number}\``
  - `type FieldKind = 'date'|'category'|'priority'|'number'|'text'|'single_select'|'multi_select'|'checkbox'|'id'`
  - `interface BoardField { key: FieldKey; label: string; kind: FieldKind; editable: boolean; sortable: boolean; groupable: boolean; custom?: TaskField }`
  - `boardFields(custom: TaskField[]): BoardField[]` — built-ins in the order above, then non-hidden custom fields by `sort_order`. Editable: `due`, `priority`, `estimate`, all custom. Groupable: `category`, `start`, `due`, `priority`, `single_select`. Not sortable: `category`, `multi_select`, `id`.
  - `interface BoardContext { eventsByTask: Map<number, AveryEvent[]>; today: string }` (`today` is `YYYY-MM-DD`)
  - `startTime(task, ctx): string | null` — earliest `start_at` of the task's events.
  - `dueDate(task, ctx): string | null` — `effectiveDueDate`.
  - `isOverdue(task, ctx): boolean` — due before today and status not `done`.
  - `resolveDateValue(v: DateFilterValue, today: string): { from: string; to: string }` — inclusive range; `this_week` = Monday..Sunday containing today; `past_n_days` = `[today-(n-1), today]`; `next_n_days` = `[today, today+(n-1)]`; exact = that single day.
  - `applyStatus(tasks: Task[], status: StatusFilter): Task[]` — ongoing = `todo`+`doing`; completed = `done`; archived always dropped.
  - `operatorsFor(kind: FieldKind): FilterOp[]` — per the spec's operator table (priority: `any_of`, `none_of`).
  - `applyFilters(tasks, conditions: FilterCondition[], fields: BoardField[], ctx): Task[]` — AND; a condition whose field is not in `fields` is ignored. Date-time fields compare by their date part; `is` = within the range, `before` = before `from`, `after` = after `to`.

- [ ] **Step 1: Write the failing tests** — at minimum:

```ts
it('startTime is the earliest event start, null when unscheduled')
it('resolves every relative value against an injected today, incl. a Sunday and a month end')
it('past_n_days(7) on 2026-12-01 is 2026-11-25..2026-12-01')
it('applyStatus never returns archived tasks')
it('date is/before/after use the resolved range; created_at compares by date part')
it('category any_of matches tag_ids[0] only; empty means no tags')
it('multi contains_any / contains_none / empty')
it('text contains is case-insensitive')
it('number gt/lt ignore tasks without a value; empty/not_empty')
it('checkbox checked means value true, unchecked means absent')
it('conditions combine with AND; a condition on a removed field is ignored')
```

- [ ] **Step 2: Run** `npx vitest run src/lib/taskBoard` — FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** — PASS; `npx tsc -b` clean.
- [ ] **Step 5: Commit** `feat(tasks): board field catalogue and filtering`.

### Task 9: Sorting, grouping, drop patches

**Files:**
- Create: `src/lib/taskBoard/sort.ts`, `group.ts`
- Test: `sort.test.ts`, `group.test.ts`

**Interfaces:**
- Consumes: Task 8.
- Produces:
  - `sortTasks(tasks, sort: SortSpec, fields: BoardField[], ctx): Task[]` — `custom`: `(sort_order, id)`. Otherwise by the field, empties last in **both** directions, ties by `(sort_order, id)`. Priority ascending = low, normal, high. Single select by option order. Checkbox: checked > unchecked.
  - `type GroupDrop = { kind: 'category'; tagId: number | null } | { kind: 'option'; fieldId: number; optionId: string | null } | { kind: 'priority'; priority: Priority }`
  - `interface TaskGroup { key: string; label: string; colorVar?: string; tasks: Task[]; drop: GroupDrop | null; muted?: boolean; overdue?: boolean }` — `drop` null means not a drop target (date buckets).
  - `groupTasks(tasks, groupBy: string, opts: { tags: Tag[]; fields: BoardField[]; ctx: BoardContext }): TaskGroup[]`
    - category: one group per non-archived tag in tag `sort_order`, shown even when empty; then archived tags that still have tasks (`muted`, label suffixed "(archived)"); then `Uncategorised` (key `uncategorised`, always shown, `tagId: null`).
    - single select: non-hidden options in order (shown even when empty), `No value`, then hidden options still in use (`muted`).
    - priority: High, Normal, Low.
    - due: `overdue`, `earlier`, `today`, `this_week`, `next_week`, `later`, `none` — empty buckets omitted, `drop: null`.
    - start: `past`, `today`, `this_week`, `next_week`, `later`, `none` — same.
  - `dropPatch(task: Task, drop: GroupDrop): Partial<Task>` — category: replace `tag_ids[0]`, keep the rest; `tagId: null` → `tag_ids: []`. option: `custom_fields: { [fieldId]: optionId }` (null clears). priority: `{ priority }`.

- [ ] **Step 1: Write the failing tests** — at minimum:

```ts
it('custom sort follows sort_order')
it('empties sort last ascending and descending')
it('category groups include empty categories, uncategorised last')
it('groups archived-category tasks into a trailing archived group')   // Review Focus 1
it('select groups: hidden option in use gets a trailing muted group')
it('due buckets: done task due last week is earlier, not overdue')
it('weeks start Monday for this_week / next_week buckets')
it('dropPatch to a category keeps secondary tags; to uncategorised clears all')
```

- [ ] **Step 2–4:** run (FAIL), implement, run (PASS).
- [ ] **Step 5: Commit** `feat(tasks): board sorting and grouping`.

### Task 10: Date view model with week and month separators

**Files:**
- Create: `src/lib/taskBoard/dateView.ts`
- Test: `dateView.test.ts`

**Interfaces:**
- Consumes: Task 8 (`dueDate`, `applyStatus`), `formatDueDate` from `lib/taskGroups.ts`.
- Produces:
  - `type TimelineItem = { type: 'month'; key: string; label: string } | { type: 'week'; key: string; label: string } | { type: 'day'; key: string; date: string | null; label: string; overdue: boolean; tasks: Task[] }`
  - `buildTimeline(entries: { date: string | null; task: Task }[], today: string): TimelineItem[]` — days ascending, an undated bucket last. A `week` item precedes the first day of every week (label `"Nov 30 – Dec 6"`, en dash, Monday–Sunday). A `month` item (label `"December 2026"`) precedes the first day of each new month; when a month and a week both start at the same day, the month item comes first; a month change in mid-week puts the month item between that week's days.
  - `dateViewModel(tasks, status: StatusFilter, ctx): { timeline: TimelineItem[]; done: { tasks: Task[]; total: number; capped: boolean } | null }` —
    - `ongoing`: active tasks by `dueDate`, `done: null`.
    - `completed`: done tasks keyed by the date of `completed_at`, grouped into the same timeline, uncapped, `done: null`.
    - `all`: active tasks by date + `done` = the 20 most recent by `completed_at`, `capped` when more exist.

- [ ] **Step 1: Write the failing tests**

```ts
it('inserts a week divider before each Monday-start week')
it('labels a week spanning two months "Nov 30 – Dec 6"')
it('puts the month heading before the first day of the month, mid-week if needed')
it('undated tasks go last with no separators after them')
it('completed status groups by completion date, uncapped')
it('all status caps the done section at 20 and reports capped')
```

- [ ] **Step 2–4:** run, implement, run.
- [ ] **Step 5: Commit** `feat(tasks): date view model with week and month separators`.

### Task 11: Gantt geometry

**Files:**
- Create: `src/lib/taskBoard/gantt.ts`
- Test: `gantt.test.ts`

**Interfaces:**
- Consumes: Task 8 (`startTime`, `dueDate`).
- Produces:
  - `ganttBar(task, ctx): { start: string; end: string } | null` — `start` = date of `startTime` when it is on or before the due date, else the due date; `end` = due date; `null` without a due date.
  - `barDays(bar, workingDaysOnly: boolean): number` — inclusive day count; with the flag, Saturdays and Sundays don't count, minimum 1.
  - `durationLabel(days: number): string` — `"1 day"`, `"n days"`.
  - `timelineRange(bars, today: string): { from: string; to: string }` — covers every bar and today with one unit of padding each side.
  - `timelineColumns(range, scale: 'days'|'weeks'|'months'): { key: string; label: string; start: string; end: string; weekend?: boolean }[]` and `monthHeaders(range)`.
  - `groupSpan(bars): { start: string; end: string } | null` — min start / max end of a group's bars.

- [ ] **Step 1: Write the failing tests**

```ts
it('due only gives a one-day bar on the due date')
it('start after due falls back to a one-day bar on the due date')   // Review Focus 3
it('no due date gives no bar')
it('working days only skips weekends; Sat..Sun bar is still 1 day')
it('durationLabel singular and plural')
it('weeks scale starts columns on Mondays')
```

- [ ] **Step 2–4:** run, implement, run.
- [ ] **Step 5: Commit** `feat(tasks): gantt bar and timeline geometry`.

### Task 12: Page shell, view tabs, toolbar menus, New Task split button

**Files:**
- Rewrite: `src/pages/TasksPage.tsx` (shell)
- Create: `src/pages/taskViews/DateView.tsx` (move today's list JSX here unchanged for now), `src/components/taskBoard/{Popover,ViewTabs,Toolbar,StatusMenu,SortMenu,GroupMenu,NewTaskButton}.tsx`

**Interfaces:**
- Consumes: Task 7 hooks, Task 8/9 catalogue and functions.
- Produces:
  - `TasksPage` reads `useViewSettings()`, `useTasks({include_archived:false})`, `useTaskFields()`, `useTags()`, events (as today), builds `BoardContext` and `fields`, applies `applyStatus` → `applyFilters` → `sortTasks`, and renders the active view with props `{ tasks: Task[]; fields: BoardField[]; ctx: BoardContext; settings: <that view's settings>; onSettings: (patch) => void }`.
  - `Popover({ anchor, open, onClose, children })` — closes on outside click and Escape.
  - Toolbar icons in this order, Lark's: status ☑, filter ⛉, sort ⇅, group ▤, fields ⚙; then, in Gantt only, a Timeline-mode toggle and the settings gear; then `NewTaskButton`.
  - `StatusMenu`: Ongoing / Completed / All tasks with a check on the active one (shared `status`).
  - `SortMenu`: Custom, then every sortable field; ↑/↓ on non-custom rows.
  - `GroupMenu`: Custom group (category), Start time, Due date, Priority, each single-select field. Hidden in Date view.
  - `NewTaskButton`: main part opens the existing `TaskForm` modal (create via `useCreateTask`); the ▾ part opens a menu with "New Group" → existing `CategoryEditor` in create mode.
  - Unbuilt views render an empty placeholder until their task lands.

- [ ] **Step 1:** Build the shell and menus.
- [ ] **Step 2: Run** `npx tsc -b && npm run lint && npx vitest run` — PASS.
- [ ] **Step 3: Verify in the browser** (dev server via `.claude/launch.json`): tabs switch; status/sort/group selections persist across a reload; New Group creates a category that appears in the sidebar.
- [ ] **Step 4: Commit** `feat(tasks): task board shell and toolbar menus`.

### Task 13: Filter panel

**Files:**
- Create: `src/components/taskBoard/FilterPanel.tsx`, `src/components/taskBoard/DateValueInput.tsx`

**Interfaces:**
- Consumes: Task 8 `operatorsFor`, `boardFields`; Task 12 `Popover`, `onSettings`.
- Produces: panel titled "Filter" with "Clear all"; rows `If [field ▾] [operator ▾] [value]` with a remove ×; "Add condition". Value editor by kind: `DateValueInput` (exact date or relative choice, `n` input 1–365 for past/next N days), multi-pick of categories/options/priorities, text, number, none for `empty`/`not_empty`/`checked`/`unchecked`. Changing the field resets operator and value. Incomplete rows (no field or no value where one is needed) are not saved.

- [ ] **Step 1:** Build it.
- [ ] **Step 2: Run** tsc/lint/vitest — PASS.
- [ ] **Step 3: Verify in the browser:** a "Due date is this week" filter survives a reload and still means this week on a later day (set the system date or reason from the stored `{"kind":"relative"}` in the PUT body); a filter on a field you then hide disappears.
- [ ] **Step 4: Commit** `feat(tasks): task board filter panel`.

### Task 14: Fields panel and custom field management

**Files:**
- Create: `src/components/taskBoard/FieldsPanel.tsx`, `src/components/taskBoard/FieldForm.tsx`, `src/components/taskBoard/OptionListEditor.tsx`

**Interfaces:**
- Consumes: Task 7 field hooks, `TASK_COLOR_VARS`; Task 12 `Popover`.
- Produces: "Customize" panel: "Add custom field ›" opens `FieldForm` (name, type — six types, options with colour swatches for selects); a list of every field with an eye toggle (writes the active view's `columns`, or `card_fields` in Kanban) and a drag handle to reorder visible columns; each custom field row has rename / edit options / hide; a collapsed "Hidden fields" section with unhide. `OptionListEditor` can add, rename, recolour, reorder and hide options but never remove one. Type is not editable after creation.

- [ ] **Step 1:** Build it.
- [ ] **Step 2: Run** tsc/lint/vitest — PASS.
- [ ] **Step 3: Verify in the browser:** create one field of each type; hide and unhide a field and see its values return; hiding an option keeps it shown on tasks that already use it.
- [ ] **Step 4: Commit** `feat(tasks): custom field management panel`.

### Task 15: List view and field editors

**Files:**
- Create: `src/pages/taskViews/ListView.tsx`, `src/components/taskBoard/FieldCell.tsx`, `src/components/taskBoard/FieldEditor.tsx`, `src/lib/taskBoard/inputs.ts`
- Test: `src/lib/taskBoard/inputs.test.ts`

**Interfaces:**
- Consumes: Tasks 8–9, 12, 14.
- Produces:
  - `normalizeNewTitle(raw: string): string | null` — trimmed title, `null` when blank.
  - `parseNumberInput(raw: string): number | null | 'invalid'` — empty → `null`; `"1.5"`/`"-2"` → number; `"1,5"`, `"abc"`, `"Infinity"` → `'invalid'`.
  - `FieldEditor({ task, field, onChange })` — one editor per kind (text, number, date, single select, multi select, checkbox, due date, priority, estimate); writes through `useUpdateTask` (`custom_fields: {[id]: value|null}` for custom fields).
  - `ListView`: collapsible group headers with counts (`collapsed_groups` persisted); columns = title + `settings.columns`; completion circle toggles `todo`↔`done`, done rows struck through with a green check and muted; overdue due dates in the over colour; title click → `/tasks/:id`; editable cells open `FieldEditor`; read-only cells for start/created/completed/modified/id; a "New task" row per group creating `{ name, ...group preset }` with `after_id` = the group's last task (presets: category → `tag_ids:[tagId]`, option → `custom_fields`, priority → `priority`, date buckets → none); a "+ New group" row at the bottom.

- [ ] **Step 1: Write the failing tests**

```ts
it('normalizeNewTitle rejects blank titles')       // Review Focus 4: '', '   ', '\n' -> null
it('parseNumberInput accepts decimals and negatives, rejects commas and non-finite')
```

- [ ] **Step 2–4:** run (FAIL), implement, run (PASS); tsc/lint clean.
- [ ] **Step 5: Verify in the browser:** grouped by category, groups collapse and stay collapsed after reload; complete/uncomplete; inline new task lands in its group; every field type edits inline.
- [ ] **Step 6: Commit** `feat(tasks): list view`.

### Task 16: Drag — reorder and move between groups

**Files:**
- Create: `src/lib/taskBoard/drag.ts`, `src/hooks/useBoardDrag.ts`
- Modify: `src/pages/taskViews/ListView.tsx`
- Test: `src/lib/taskBoard/drag.test.ts`

**Interfaces:**
- Consumes: Task 9 `TaskGroup`, `dropPatch`; Task 7 `useMoveTask`, `useUpdateTask`.
- Produces:
  - `canReorder(sort: SortSpec): boolean` — only `custom`.
  - `canMoveBetween(groupBy: string, fields: BoardField[]): boolean` — category, priority, single select.
  - `dropNeighbours(groupTaskIds: number[], draggedId: number, insertIndex: number): { after_id?: number; before_id?: number } | null` — neighbours in the target group excluding the dragged task; `null` when the drop puts it back where it was.
  - `useBoardDrag({ onDrop })` — pointer-based, starts after the same 6px movement tolerance as `useCardGestures` (`MOVE_TOLERANCE_PX`) so clicks stay clicks; drop targets are found through `data-board-group` / `data-board-index` attributes; Escape or a drop outside any group cancels with no request.
  - On drop: if the group changed, `PATCH dropPatch(...)`; if `canReorder`, `move` with `dropNeighbours`. Disallowed drops show a not-allowed cursor and do nothing.

- [ ] **Step 1: Write the failing tests**

```ts
it('dropNeighbours at top, middle, bottom of a group')
it('dropNeighbours returns null for a no-op drop')
it('canReorder only for custom sort; canMoveBetween not for date groupings')
```

- [ ] **Step 2–4:** run, implement, run.
- [ ] **Step 5: Verify in the browser:** reorder within a group survives reload; move between categories updates the category; under a date sort rows don't reorder; Escape mid-drag cancels.
- [ ] **Step 6: Commit** `feat(tasks): drag to reorder and regroup`.

### Task 17: Kanban view

**Files:**
- Create: `src/pages/taskViews/KanbanView.tsx`, `src/components/taskBoard/TaskCard.tsx`

**Interfaces:**
- Consumes: Tasks 9, 15 (`FieldCell` for read-only field lines), 16.
- Produces: one column per `TaskGroup`, header label + count; `TaskCard`: circle + title (struck through when done), then one line per `card_fields` entry (due shown as `Due: Nov 25`, over colour when overdue); "New task" at each column foot (same presets as List); trailing "+ New group" column; same drag rules as List; card click → `/tasks/:id`. Columns scroll horizontally inside the sub-window.

- [ ] **Step 1:** Build it.
- [ ] **Step 2: Run** tsc/lint/vitest — PASS.
- [ ] **Step 3: Verify in the browser:** drag a card across columns (category and a single-select grouping); reorder within a column under Custom sort.
- [ ] **Step 4: Commit** `feat(tasks): kanban view`.

### Task 18: Gantt view

**Files:**
- Create: `src/pages/taskViews/GanttView.tsx`, `src/components/taskBoard/GanttSettings.tsx`

**Interfaces:**
- Consumes: Task 11, Task 9 groups, Task 15 `FieldCell`.
- Produces: left table (title + `columns`, grouped, collapsible, « collapses it → `table_collapsed`); right timeline with scale selector (Days/Weeks/Months → `scale`), month headers, shaded weekends, today line and dot; one row per task aligned with the table; group header rows with a thin `groupSpan` bar; bars in `taskColor(settings.color)`, lighter when done, label `durationLabel(barDays(...))` inside and the title to the right; `GanttSettings` gear: eight colour swatches and "Calculate working days only"; the Timeline-mode toggle hides the table and moves the title into the bar label. Bars are display-only; clicking a bar or row opens the task.

- [ ] **Step 1:** Build it.
- [ ] **Step 2: Run** tsc/lint/vitest — PASS.
- [ ] **Step 3: Verify in the browser:** a due-only task shows "1 day"; working-days toggle changes a weekend-spanning bar's label; colour persists across reload; timeline mode hides the table.
- [ ] **Step 4: Commit** `feat(tasks): gantt view`.

### Task 19: Date view

**Files:**
- Modify: `src/pages/taskViews/DateView.tsx`

**Interfaces:**
- Consumes: Task 10 `dateViewModel`; today's row rendering (time range + category chip, overdue colour) kept.
- Produces: renders `timeline` items — month headings, week dividers with the date range, day headers, task rows; then the Done section when present, with "Show all completed" switching status to Completed when `capped`. Pagination is removed. Sort and group menus are hidden in this view (Task 12); its own filters apply.

- [ ] **Step 1:** Rebuild the view on `dateViewModel`.
- [ ] **Step 2: Run** tsc/lint/vitest — PASS.
- [ ] **Step 3: Verify in the browser** with tasks across at least two months: dividers and headings land where Task 10's tests say; Completed status shows completion-week grouping.
- [ ] **Step 4: Commit** `feat(tasks): date view with week and month separators`.

### Task 20: Fields section on the task detail page

**Files:**
- Modify: `src/pages/TaskDetailPage.tsx`

**Interfaces:**
- Consumes: Task 15 `FieldEditor`, Task 7 `useTaskFields`.
- Produces: a "Fields" section after Notes listing every non-hidden custom field with its `FieldEditor`. Nothing else on the page changes behaviour.

- [ ] **Step 1:** Add the section.
- [ ] **Step 2: Run** tsc/lint/vitest — PASS.
- [ ] **Step 3: Verify in the browser:** set each field type from the detail page and see it in List and Kanban.
- [ ] **Step 4: Commit** `feat(tasks): custom fields on the task detail page`.

### Task 21: Whole-board verification and docs

**Files:**
- Modify: `README.md` (Features → Tasks: the four views, toolbar, custom fields; MCP section: `avery_tasks` `fields` action and `custom_fields`)

- [ ] **Step 1:** Run the full backend suite and frontend checks — all green.
- [ ] **Step 2: Verify in the browser** end to end: every view, every toolbar control, drag, inline create/edit, settings surviving reload, the week grid's task cards, roll-over and double-click completion unchanged (spec anti-goal).
- [ ] **Step 3:** Update README.
- [ ] **Step 4: Commit** `docs: task board`.
- [ ] **Step 5 (after merge to `main`, with the user's go-ahead):** refresh the pinned MCP copy the Lark bots run: `git -C ~/avery-mcp checkout --detach main`, then `cd ~/avery-mcp/backend && arch -arm64 .venv/bin/pip install -q -e ".[dev]"`.
