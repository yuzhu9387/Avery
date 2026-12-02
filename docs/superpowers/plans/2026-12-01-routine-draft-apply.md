# Routine Draft & Apply Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Routine edits become a draft with an explicit Save that, for the active routine, applies the change to already-generated calendar weeks over a chosen range — leaving occurrences the user deleted or changed exactly as they are.

**Architecture:** The backend records deleted occurrences (a `routine_skips` table) and changed ones (`events.routine_detached`) as they happen. A new `PUT /api/routines/{id}/blocks` replaces a routine's whole block set and regenerates its events over the range in one transaction. The frontend keeps the blocks as a local draft (pure functions in `lib/`) and saves through that one endpoint.

**Tech Stack:** FastAPI, SQLAlchemy 2 async, Alembic, pytest; React 19, react-router 7 (data router — `useBlocker` available), TanStack Query, vitest (node environment — pure logic only).

**Spec:** `docs/superpowers/specs/2026-12-01-routine-draft-apply-design.md`

## Global Constraints

- **Day ownership is by start time**: an event belongs to `start_at.date()`, as in `materialize_week` and `_days_with_events`.
- **Materialized week** = a Monday–Sunday week holding ≥ 1 `source="routine"` event of this user (any routine version, detached or not). Only materialized weeks are regenerated.
- **Scopes:** `all` = first → last day holding any routine event; `from_today` = `today` → that last day; `range` = `start` → `end` inclusive, `end >= start`.
- **Never touched by regeneration:** non-routine events; detached routine events; a block on a day where that block has a skip or a detached occurrence.
- **One transaction:** replacing blocks and regenerating either both happen or neither does.
- `apply` is accepted only for the **active** routine (422 otherwise).
- The UI keeps today's per-occurrence behaviour: read-only except Delete. The API keeps accepting edits.
- UI copy is English, verbatim from Task 8.
- Backend tests: `cd backend && arch -arm64 .venv/bin/pytest -q`. Frontend: `cd frontend && arch -arm64 npx vitest run` and `arch -arm64 npx tsc -b`. `arch -arm64` is mandatory on this machine.
- Commit after every task with the `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` trailer.

## Review Focus

1. **Switching to another routine version with unsaved changes** must ask before discarding, never drop the draft silently — Task 8's browser check.
2. **A double-clicked Save** must not send two applies — Save is disabled while the request is pending (Task 8).
3. **A custom range with nothing generated in it** (for example entirely in the future) saves the blocks and reports nothing applied, without an error — Task 4's `test_range_with_no_materialized_week_saves_blocks_only`.
4. **A block that crosses midnight at the range's edges**: one that *started* the day before the range and spills into it is not deleted; one starting on the last day is regenerated — Task 4's `test_midnight_block_at_range_edges`.
5. **A malformed block set** — an id belonging to another routine or a duplicated id — is rejected and changes nothing — Task 4's `test_foreign_or_duplicate_block_ids_rejected`.

---

## File Structure

| File | Responsibility |
|---|---|
| `backend/alembic/versions/<rev>_routine_skips_and_detached.py` | CREATE — `routine_skips` table, `events.routine_detached` column |
| `backend/app/models/routine.py` | MODIFY — `RoutineSkip` model |
| `backend/app/models/event.py` | MODIFY — `routine_detached` column |
| `backend/app/services/events.py` | MODIFY — record skips on delete, detach on edit |
| `backend/app/services/routines.py` | MODIFY — `materialize_week` honours skips; shared event builder; `replace_blocks` |
| `backend/app/schemas/routine.py` | MODIFY — draft / apply request and response schemas |
| `backend/app/routers/routines.py` | MODIFY — `PUT /api/routines/{routine_id}/blocks` |
| `backend/tests/test_routine_apply.py` | CREATE |
| `frontend/src/lib/routineDraft.ts` (+ `.test.ts`) | CREATE — pure draft model |
| `frontend/src/lib/applyScope.ts` (+ `.test.ts`) | CREATE — dialog state → request |
| `frontend/src/api/client.ts`, `api/routines.ts`, `api/types.ts`, `hooks/useRoutine.ts` | MODIFY — `PUT` support, client call, `useReplaceBlocks` |
| `frontend/src/components/ApplyScopeDialog.tsx` | CREATE |
| `frontend/src/pages/RoutinePage.tsx` | MODIFY — draft, Save / Discard, guards |

---

### Task 1: Record deleted and changed occurrences

**Files:**
- Create: `backend/alembic/versions/<rev>_routine_skips_and_detached.py`
- Modify: `backend/app/models/routine.py`, `backend/app/models/__init__.py`, `backend/app/models/event.py`, `backend/app/services/events.py`
- Test: `backend/tests/test_routine_apply.py`

**Interfaces:**
- Produces:
  - `RoutineSkip` (`__tablename__ = "routine_skips"`): `id` PK; `user_id` FK `users.id` `ondelete="CASCADE"`, indexed; `routine_block_id: int` (no FK — a skip for a deleted block is harmless); `day: date`; `UniqueConstraint("user_id", "routine_block_id", "day")`. Exported from `app.models`.
  - `Event.routine_detached: Mapped[bool]` — `default=False`, `nullable=False`, `server_default=sa.false()` in the migration.

- [ ] **Step 1: Write the failing tests.** Helper `_routine_week(client)` creates an active routine (`POST /api/routines {"name": "R"}`), adds one block `{"days": [1,2,3,4,5], "start_time": "09:00:00", "end_time": "10:00:00", "task_name": "Gym", "tag_ids": []}`, materializes week `2026-08-03` (`POST /api/weeks/2026-08-03/materialize`), and returns `(routine_id, block_id, {day_iso: event_id})` for Mon–Fri.

```python
async def test_deleting_an_occurrence_records_a_skip(client, session):
    _, block_id, ev = await _routine_week(client)
    await client.delete(f"/api/events/{ev['2026-08-04']}")
    skips = (await session.scalars(select(RoutineSkip))).all()
    assert [(s.routine_block_id, s.day) for s in skips] == [(block_id, date(2026, 8, 4))]

@pytest.mark.parametrize("call", ["patch", "move", "complete", "uncomplete"])
async def test_changing_an_occurrence_detaches_it(client, session, call):
    _, _, ev = await _routine_week(client)
    eid = ev["2026-08-05"]
    req = {
        "patch": ("PATCH", f"/api/events/{eid}", {"title": "Gym (short)"}),
        "move": ("POST", f"/api/events/{eid}/move", {"start_at": "2026-08-05T11:00:00"}),
        "complete": ("POST", f"/api/events/{eid}/complete", None),
        "uncomplete": ("POST", f"/api/events/{eid}/uncomplete", None),
    }[call]
    assert (await client.request(req[0], req[1], json=req[2])).status_code == 200
    row = await session.get(Event, eid); await session.refresh(row)
    assert row.routine_detached is True and row.source == "routine"

async def test_plain_events_never_detach_or_skip(client, session):
    e = (await client.post("/api/events", json={"title": "Lunch",
         "start_at": "2026-08-04T12:00:00", "end_at": "2026-08-04T13:00:00", "tag_ids": []})).json()
    await client.patch(f"/api/events/{e['id']}", json={"title": "Long lunch"})
    row = await session.get(Event, e["id"]); await session.refresh(row)
    assert row.routine_detached is False
    await client.delete(f"/api/events/{e['id']}")
    assert (await session.scalars(select(RoutineSkip))).all() == []
```

- [ ] **Step 2: Run to verify they fail** — `cd backend && arch -arm64 .venv/bin/pytest tests/test_routine_apply.py -q` → `ImportError` on `RoutineSkip`.

- [ ] **Step 3: Write the migration.** Run `arch -arm64 .venv/bin/alembic heads`; set `down_revision` to the single head (the card-merge migration if that plan shipped first, otherwise `b3f8c1d47e02`). **More than one head → stop and ask.** `upgrade` creates `routine_skips` and adds `events.routine_detached` (`batch_alter_table`, as `b3f8c1d47e02` does); `downgrade` reverses both.

- [ ] **Step 4: Implement.** Add the model and column. In `services/events.py`: `delete_event` inserts a `RoutineSkip(user_id, routine_block_id, day=event.start_at.date())` before deleting a `source == "routine"` event with a `routine_block_id`, tolerating an existing identical skip; `update_event`, `move_event`, `complete_event`, `uncomplete_event` set `routine_detached = True` on a `source == "routine"` event as part of the same commit.

- [ ] **Step 5: Run the full suite, then upgrade/downgrade on a copy** — `cp ../data/avery.db /tmp/avery-mig.db && DATABASE_URL=sqlite+aiosqlite:////tmp/avery-mig.db arch -arm64 .venv/bin/alembic upgrade head && DATABASE_URL=sqlite+aiosqlite:////tmp/avery-mig.db arch -arm64 .venv/bin/alembic downgrade -1`. Expected: all green, both directions succeed.

- [ ] **Step 6: Commit** — `feat(backend): record skipped and edited routine occurrences`

---

### Task 2: `materialize_week` honours skips

**Files:**
- Modify: `backend/app/services/routines.py`
- Test: `backend/tests/test_routine_apply.py`

**Interfaces:**
- Consumes: `RoutineSkip` (Task 1)
- Produces: `async def _build_occurrence(session, block: RoutineBlock, day: date, user_id: int, tag_cache: dict[str, list[int]]) -> Event` — the event construction currently inline in `materialize_week` (midnight crossing, tags with inherited fallback, `source=ROUTINE`, `routine_block_id`), extracted unchanged so Task 4 builds occurrences identically.

- [ ] **Step 1: Write the failing test**

```python
async def test_materialize_does_not_resurrect_a_skipped_occurrence(client):
    _, _, ev = await _routine_week(client)
    # empty Tuesday entirely: its only event is the Gym occurrence
    await client.delete(f"/api/events/{ev['2026-08-04']}")
    await client.post("/api/weeks/2026-08-03/materialize")   # Tuesday now reads as empty
    tue = (await client.get("/api/events?start=2026-08-04T00:00:00&end=2026-08-05T00:00:00")).json()
    assert tue == []
```

- [ ] **Step 2: Run** → FAIL: the occurrence is recreated.
- [ ] **Step 3: Implement** — extract `_build_occurrence`; `materialize_week` loads the user's skips within `[monday, next_monday)` once and skips any `(block.id, day)` present.
- [ ] **Step 4: Run the full suite** → green (existing materialize tests prove the extraction is behaviour-preserving).
- [ ] **Step 5: Commit** — `feat(backend): materializing a week respects skipped occurrences`

---

### Task 3: Schemas for the replace-and-apply request

**Files:**
- Modify: `backend/app/schemas/routine.py`
- Test: `backend/tests/test_routine_apply.py`

**Interfaces:**
- Produces (all in `app/schemas/routine.py`):
  - `RoutineBlockDraft(RoutineBlockCreate)` — adds `id: int | None = None`
  - `ApplyScope` — `scope: Literal["all", "from_today", "range"]`, `start: date | None = None`, `end: date | None = None`; validator: `range` requires both and `end >= start` (message `"end must be on or after start"`); `all` / `from_today` ignore `start` / `end`
  - `RoutineBlocksReplace` — `blocks: list[RoutineBlockDraft]`, `apply: ApplyScope | None = None`
  - `AppliedRange` — `start: date | None`, `end: date | None`, `deleted: int`, `created: int` (`start`/`end` are `None` when nothing generated fell in the range)
  - `RoutineBlocksReplaced` — `routine: RoutineOut`, `applied: AppliedRange | None`

- [ ] **Step 1: Write the failing tests** — `ApplyScope(scope="range", start=date(2026,8,5), end=date(2026,8,4))` raises `ValidationError` matching `"on or after start"`; `scope="range"` with `end` missing raises; `ApplyScope(scope="all")` validates.
- [ ] **Step 2: Run** → `ImportError`. **Step 3: Implement.** **Step 4: Run** → green.
- [ ] **Step 5: Commit** — `feat(backend): schemas for replacing a routine's blocks`

---

### Task 4: `replace_blocks` — replace the set, regenerate the range, one transaction

**Files:**
- Modify: `backend/app/services/routines.py`
- Test: `backend/tests/test_routine_apply.py`

**Interfaces:**
- Consumes: `_build_occurrence` (Task 2), `RoutineSkip` / `routine_detached` (Task 1), Task 3 schemas
- Produces:
  - `class BlockSetRejected(Exception)` — foreign, unknown or duplicated block ids; message names them
  - `class ApplyRequiresActiveRoutine(Exception)`
  - `async def replace_blocks(session, routine_id: int, data: RoutineBlocksReplace, user_id: int, today: date) -> tuple[Routine, AppliedRange | None] | None` — `None` when the routine is not the user's. `today` is a parameter so `from_today` is testable; the router passes `date.today()`.

Algorithm (the part the signature does not determine):
1. Validate before mutating: every non-null `id` is unique and belongs to this routine, else `BlockSetRejected`; `apply` on an inactive routine → `ApplyRequiresActiveRoutine`; tag ids via `tag_service.assert_tags_exist`.
2. Update blocks by id, create id-less ones, delete existing ones absent from the list; `flush` to obtain new ids; `touch_routine`.
3. If `apply`: resolve `[start, end]` from the user's `source="routine"` events per the Global Constraints. Load routine events for `[monday(start), monday(end) + 7 days)` once; materialized weeks = Mondays present. Load skips and detached `(routine_block_id, day)` pairs for the range.
4. For each day `d` in `[start, end]` whose Monday is materialized: delete non-detached routine events starting on `d`; for each block whose `days` contains `d.isoweekday()` and whose `(block.id, d)` is neither skipped nor detached, add `_build_occurrence(...)`.
5. One `commit`. On any exception after step 1, `await session.rollback()` and re-raise.

- [ ] **Step 1: Write the failing tests** (`replace_blocks` called directly with the `session` fixture, except where noted). Fixture: active routine with blocks Gym (Mon–Fri 09:00–10:00) and Rest (Mon–Sun 23:00–07:00), weeks `2026-08-03` and `2026-08-10` materialized.

```python
async def test_apply_all_rewrites_every_materialized_week(...):
    # change Gym to 18:00-19:00 → every Gym occurrence in both weeks now starts at 18:00;
    # applied == AppliedRange(start=2026-08-03, end=2026-08-16, deleted=…, created=…)

async def test_from_today_leaves_earlier_days_alone(...):  # today=2026-08-12 (Wed)
    # Mon/Tue 2026-08-10/11 Gym still 09:00; Wed onward 18:00; week of 08-03 untouched

async def test_custom_range_is_inclusive(...):  # range 2026-08-04 .. 2026-08-05
    # exactly Tue and Wed of week 1 change

async def test_unmaterialized_weeks_are_not_created(...):
    # apply all → no events appear in week 2026-08-17

async def test_skipped_occurrence_stays_deleted(...):
    # delete Gym on 2026-08-05 via the API, apply all → still no Gym that day

async def test_detached_occurrence_is_kept_and_not_duplicated(...):
    # PATCH Gym on 2026-08-06 title "Gym (short)", apply all → that day has exactly one
    # Gym-block event, titled "Gym (short)", at its original time

async def test_non_routine_events_untouched(...):
    # a manual event on 2026-08-04 survives apply all unchanged

async def test_removed_block_loses_its_occurrences_in_range(...):
    # drop Rest from the set, range 2026-08-10..2026-08-16 → no Rest there; week 1 Rest kept

async def test_midnight_block_at_range_edges(...):
    # range 2026-08-11..2026-08-12: Rest starting 08-10 23:00 (spills into 08-11) is kept;
    # Rest starting 08-12 23:00 is regenerated

async def test_range_with_no_materialized_week_saves_blocks_only(...):
    # range 2026-09-01..2026-09-07 → blocks updated; applied.start is None, deleted == created == 0

async def test_foreign_or_duplicate_block_ids_rejected(...):
    # an id from another routine → BlockSetRejected; the same id twice → BlockSetRejected;
    # blocks and events unchanged afterwards

async def test_apply_on_inactive_routine_rejected(...):  # → ApplyRequiresActiveRoutine

async def test_failure_mid_regeneration_changes_nothing(session, monkeypatch, ...):
    # monkeypatch routines._build_occurrence to raise on its 3rd call, apply all →
    # exception propagates; block set and every event identical to before
```

Each body asserts on events read back through `GET /api/events` for the stated days (or the `session`), with the exact times above.

- [ ] **Step 2: Run** → `ImportError` / `AttributeError` on `replace_blocks`.
- [ ] **Step 3: Implement** per the algorithm.
- [ ] **Step 4: Run the full suite** → green.
- [ ] **Step 5: Commit** — `feat(backend): replace a routine's blocks and regenerate a range atomically`

---

### Task 5: `PUT /api/routines/{routine_id}/blocks`

**Files:**
- Modify: `backend/app/routers/routines.py`
- Test: `backend/tests/test_routine_apply.py`

**Interfaces:**
- Consumes: `replace_blocks`, `BlockSetRejected`, `ApplyRequiresActiveRoutine` (Task 4)
- Produces: `PUT /api/routines/{routine_id}/blocks`, body `RoutineBlocksReplace`, response `RoutineBlocksReplaced`; 404 unknown routine, 422 for `BlockSetRejected` / `ApplyRequiresActiveRoutine` / unknown tags (same mapping the block routes already use).

- [ ] **Step 1: Write the failing tests** — a happy path through HTTP (`apply {"scope": "all"}` returns `applied.created > 0` and the week shows the new time); 404 for another user's routine (use `make_client` for a second user); 422 for `apply` on an inactive routine.
- [ ] **Step 2: Run** → 405 Method Not Allowed. **Step 3: Implement** (passes `date.today()`). **Step 4: Run the full suite** → green.
- [ ] **Step 5: Commit** — `feat(backend): PUT endpoint to save a routine and apply it`

---

### Task 6: Pure draft model

**Files:**
- Create: `frontend/src/lib/routineDraft.ts`, `frontend/src/lib/routineDraft.test.ts`

**Interfaces:**
- Produces:
  - `type BlockFields = Pick<RoutineBlock, 'days' | 'start_time' | 'end_time' | 'task_name' | 'tag_ids'>`
  - `interface RoutineDraft { saved: RoutineBlock[]; blocks: RoutineBlock[]; nextTempId: number }` — unsaved blocks carry **negative** temporary ids (`-1`, `-2`, …) so existing block components, keyed by `id`, render them unchanged
  - `draftFrom(saved: RoutineBlock[]): RoutineDraft` (`nextTempId = -1`)
  - `addBlock(d, fields: BlockFields, routineId: number): RoutineDraft`
  - `editBlock(d, id: number, fields: BlockFields): RoutineDraft`
  - `removeBlock(d, id: number): RoutineDraft`
  - `isDirty(d): boolean` — true if any temp id exists, a saved id is missing, or `diffBlock(saved, draft)` (from `hooks/useRoutine.ts`) is non-empty for any block
  - `toBlocksPayload(d): BlockPayload[]` where `BlockPayload = BlockFields & { id?: number; sort_order: number }` — `id` omitted for temp ids

- [ ] **Step 1: Write the failing tests**: a fresh draft is not dirty; add → dirty, payload has the new block without `id`; edit then edit back to the original values → not dirty; remove a saved block → dirty and absent from the payload; removing a temp block restores not-dirty; two adds get ids `-1`, `-2`; days compared unordered (`[1,2]` vs `[2,1]` is clean).
- [ ] **Step 2: Run** `cd frontend && arch -arm64 npx vitest run src/lib/routineDraft.test.ts` → fails (module missing). **Step 3: Implement.** **Step 4: Run** → green.
- [ ] **Step 5: Commit** — `feat(frontend): pure draft model for routine blocks`

---

### Task 7: Pure scope mapping, API client and hook

**Files:**
- Create: `frontend/src/lib/applyScope.ts`, `frontend/src/lib/applyScope.test.ts`
- Modify: `frontend/src/api/client.ts` (add `'PUT'` to `apiSend`'s method union), `frontend/src/api/routines.ts`, `frontend/src/api/types.ts`, `frontend/src/hooks/useRoutine.ts`

**Interfaces:**
- Produces:
  - `type ScopeChoice = { kind: 'all' } | { kind: 'from_today' } | { kind: 'range'; start: string; end: string }`
  - `interface ApplyRequest { scope: 'all' | 'from_today' | 'range'; start?: string; end?: string }`
  - `toApplyRequest(choice: ScopeChoice): ApplyRequest`
  - `rangeError(start: string, end: string): string | null` — `'Pick both dates.'` if either is empty; `'End must be on or after start.'` if `end < start`; else `null`
  - `replaceBlocks(routineId: number, body: { blocks: BlockPayload[]; apply: ApplyRequest | null }) => apiSend<ReplaceBlocksResult>('PUT', \`/routines/${routineId}/blocks\`, body)`
  - types `AppliedRange { start: string | null; end: string | null; deleted: number; created: number }`, `ReplaceBlocksResult { routine: Routine; applied: AppliedRange | null }`
  - `useReplaceBlocks()` — mutation over `replaceBlocks`; `onSuccess` calls the existing `invalidateRoutineEffects(queryClient)` **and** `invalidateCalendar(queryClient)` (applied events change the week, month, event and task views)

- [ ] **Step 1: Write the failing tests** for `toApplyRequest` (each kind; `range` carries start/end, the others carry neither) and `rangeError` (the three messages above).
- [ ] **Step 2: Run** → fails. **Step 3: Implement** all of the above. **Step 4: Run** vitest + `arch -arm64 npx tsc -b` → green.
- [ ] **Step 5: Commit** — `feat(frontend): apply-scope mapping and the replace-blocks client`

---

### Task 8: Routine page — draft, Save, dialog, guards

**Files:**
- Create: `frontend/src/components/ApplyScopeDialog.tsx`
- Modify: `frontend/src/pages/RoutinePage.tsx`

**Interfaces:**
- Consumes: Task 6 draft functions; Task 7 `ScopeChoice`, `toApplyRequest`, `rangeError`, `useReplaceBlocks`
- Produces: `ApplyScopeDialog({ pending: boolean; error: string | null; onConfirm(choice: ScopeChoice): void; onCancel(): void })`

Exact copy:
- Save bar: `Unsaved changes to this routine` · buttons `Discard` / `Save` (`Saving…` while pending)
- Dialog title `Apply routine changes`; options `Everything — past and future`, `From today on`, `Custom range` (reveals `Start` and `End` date inputs, `rangeError` shown beneath, confirm disabled while it returns a message); note `Occurrences you deleted or changed stay as they are.`; buttons `Cancel` / `Save and apply`
- Leave guard: `window.confirm("Discard unsaved changes to this routine?")`

Behaviour:
- The draft is rebuilt with `draftFrom(selected.blocks)` when the selected routine changes **and** after a successful save — never while dirty.
- The block modal's create / edit and the block delete call `addBlock` / `editBlock` / `removeBlock`; `grouped` reads `draft.blocks`. The three block mutation hooks are no longer used on this page.
- **Save:** active routine → open the dialog → `useReplaceBlocks` with `toApplyRequest(choice)`; non-active routine → `useReplaceBlocks` with `apply: null`, no dialog. Save and Save-and-apply are disabled while pending (Review Focus 2).
- **Guards:** `useBlocker(isDirty(draft))` → confirm; a `beforeunload` listener while dirty; selecting another version while dirty → same confirm, and the selection only changes if confirmed (Review Focus 1).
- Routine name and note keep saving immediately (unchanged).

- [ ] **Step 1: Baseline in the browser** (dev servers via `preview_start`): editing a block saves instantly and the already-generated week does not change.
- [ ] **Step 2: Implement** `ApplyScopeDialog` and the page changes.
- [ ] **Step 3: Verify in the browser, each path:** edit a block → Save bar appears, nothing saved yet; Discard restores; Save on the active routine → dialog; "From today on" → today and later show the change, earlier days do not; "Custom range" with end before start → confirm disabled with the message; a deleted occurrence stays deleted after apply; switching versions while dirty asks first; navigating away while dirty asks first; Save on a non-active version saves with no dialog. Then `arch -arm64 npx tsc -b && arch -arm64 npx vitest run && arch -arm64 npx oxlint src` → clean.
- [ ] **Step 4: Commit** — `feat(frontend): routine edits are a draft saved and applied explicitly`
