# Calendar Card Popover Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A single click on a calendar card (week or month) opens a Lark-style
popover beside it, with the essentials, Mark done / Undo and Delete. **More
details** opens the existing full page.

**Architecture:**
- Pure helpers in `lib/cardPopover.ts` decide what the popover says.
- `components/CardPopover.tsx` renders one shell with an event variant and a
  task variant (peers: a timed task on the grid is not an event). The shell
  sits inside `AnchoredPanel`, anchored by `[data-event-id]`.
- `WeekPage` and `MonthPage` replace `onOpen → navigate` with "toggle the
  popover for this item". `useCardGestures` already waits out the double-click
  window before calling `onOpen`.

**Tech Stack:** React 18, React Query, Vitest (node env, no DOM), Tailwind tokens.

**Spec:** `docs/superpowers/specs/2026-12-02-calendar-card-popover-design.md`
(the "if peers lands first" section applies: peers phase 1 is merged).

## Global Constraints

- About 360px wide. Prefer the right of the card, flip left, clamp
  vertically (`AnchoredPanel` already does this).
- No field editing inside the popover. The full pages `/events/:id` and
  `/tasks/:id` are unchanged.
- Double-click toggles completion and never shows the popover. Drag and resize
  behave exactly as now, and starting a drag closes the popover.
- Escape closes only the popover, via `listenEscape(document, …)`, so
  `CalendarOverlayShell` does not also react.
- One popover at a time:
  - clicking another card swaps it;
  - clicking the same card closes it;
  - an outside click closes it.
- After Delete or Archive, the popover closes. After Mark done, it stays open
  and shows the new state, because the item is re-read from the live query by
  id.
- Copy:
  - `More details ›`, `Mark done`, `Undo`;
  - source labels `Manual`, `Routine`, `Agent`, `Google Calendar`,
    `Lark Calendar`;
  - all-day line `· All day`;
  - an untimed task's line `· No time`.
- Routine events offer no Mark done, the same as the event page. Delete
  follows the event page and has no confirmation.

## Review Focus

1. A double-click on a card toggles completion and the popover never flashes
   open. This is checked in the browser in Task 3.
2. A card that disappears while its popover is open (deleted, or filtered out
   by the tag toggles) closes the popover instead of anchoring to nothing.
   Pinned in Task 3: when the item is not found, the page clears the state.
3. An event crossing midnight shows both dates. Pinned in Task 1.
4. Escape inside the popover does not also close a calendar overlay (Tasks or
   Routine panel) underneath. Pinned in Task 2 (`listenEscape` on `document`).
5. A month chip (no `data-event-id` today) anchors correctly. Pinned in Task 3.

---

### Task 1: Popover helpers

**Files:**
- Create: `frontend/src/lib/cardPopover.ts`, `frontend/src/lib/cardPopover.test.ts`

**Interfaces:**
- Produces:
  - `whenLine(item: CalendarItem): string`
    - Timed: `Tue, Dec 1, 1:00 – 2:00 PM`.
    - Crossing midnight: `Tue, Dec 1, 11:00 PM – Wed, Dec 2, 1:00 AM`.
    - An all-day event: `Tue, Dec 1 · All day`.
    - An untimed task item: `Tue, Dec 1 · No time`.
  - `sourceLabel(source: EventSource): string`
  - `popoverRows(item: CalendarItem): ('categories' | 'source' | 'notes' | 'task')[]`
    - Categories when there are tags.
    - Source for events only.
    - Notes when non-empty.
    - Task for an event with `task_id`.

- [ ] Write failing tests: `whenLine timed / midnight / all-day / untimed
  task`, `sourceLabel covers every source`, `popoverRows hides empty rows and
  source on tasks`.
- [ ] Run `arch -arm64 npx vitest run src/lib/cardPopover.test.ts`. Expected:
  FAIL (no module).
- [ ] Implement. Times use 12-hour `h:mm AM/PM`, dropping the first meridiem
  when both ends share it (`1:00 – 2:00 PM`).
- [ ] Run again. Expected: PASS. Commit: `feat(frontend): card popover
  helpers`.

### Task 2: AnchoredPanel closes alone on Escape

**Files:**
- Modify: `frontend/src/components/AnchoredPanel.tsx`: Escape via
  `listenEscape(document, onClose)`; optional `width` (already) and
  `initialFocus` ref support.

- [ ] There is no DOM in tests. `listenEscape`'s stop-propagation is already
  covered by `lib/escapeClose.test.ts`, so this change is wiring plus a
  browser check in Task 3. Replace the `window` keydown listener with
  `listenEscape(document, onClose)`.
- [ ] Run `npx tsc -b` and `npx vitest run`. Expected: green. Commit with
  Task 3.

### Task 3: CardPopover and page wiring

**Files:**
- Create: `frontend/src/components/CardPopover.tsx`
- Modify:
  - `frontend/src/pages/WeekPage.tsx`
  - `frontend/src/pages/MonthPage.tsx`
  - `frontend/src/components/MonthChip.tsx`: root gets `data-event-id`.
  - `EventCard.tsx` and `MonthChip.tsx`: root gets `data-panel-anchor`, so
    the panel's outside-click ignores cards and the page decides whether to
    swap or close.

**Interfaces:**
- Consumes: Task 1's helpers, `AnchoredPanel`, `StatusBar`,
  `useEventMutations`, `useUpdateTask`, `useArchiveTask`, `useTask`.
- Produces: `CardPopover({ item, onClose })`.
  - **Event variant:**
    - toolbar: Edit (→ `/events/:id`), Delete, ×;
    - title (struck through when done);
    - when line;
    - rows: categories (chips), source, notes clamped to three lines, and Task
      (name linking to `/tasks/:id`, plus its status);
    - footer: Mark done / Undo (hidden for routine) and `More details ›`.
  - **Task variant:**
    - toolbar: Edit (→ `/tasks/:id`), Archive, ×;
    - when line;
    - `StatusBar`;
    - rows: categories, due date (red when past and unfinished), notes;
    - footer: `More details ›`.
  - Focus moves to × on open and back to the card on close.
- Page state: `popoverId: number | null`.
  - `onOpen(item)` toggles: the same id closes, another id swaps.
  - The rendered item is looked up from the current visible items. When it
    isn't found, the state is cleared.
  - `beginMove` and resize close it first.

- [ ] Implement, then run `npx tsc -b` and `npx vitest run`.
- [ ] **Browser checks** (QA account, week and month):
  - a click opens the popover beside the card, flipping left near the right
    edge;
  - a double-click toggles without a popover;
  - a drag closes it;
  - Escape and an outside click close it, and Escape inside the Tasks overlay
    leaves the overlay open;
  - More details goes to the full page, and the Task row goes to the task;
  - Delete removes the card;
  - Mark done and Undo update the card and the popover;
  - the task variant's status bar changes the status.
- [ ] Commit: `feat(frontend): Lark-style card popover on the week and month
  views`.
