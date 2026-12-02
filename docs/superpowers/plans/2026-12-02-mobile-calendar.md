# Mobile calendar Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** On phones, scrolling the calendar never creates or moves anything; creating goes through a placeholder tap, a long press, or a floating "+"; the phone gets a full-width 1/3/7-day grid with the sidebar in a drawer. Desktop (mouse) is unchanged.

**Architecture:** Gesture decisions are pure functions in `lib/` (tested in node), wired into `WeekGrid`/`useCardGestures` by `pointerType`. Layout switches on a `(max-width: 767px)` media query. `WeekGrid` takes a start day and a day count; a new `useDays` merges the `/weeks/{monday}` payloads a range touches.

**Tech Stack:** React 19, TypeScript, react-query 5, react-router 7, Tailwind 4, vitest (node env).

**Spec:** `docs/superpowers/specs/2026-12-02-mobile-calendar-design.md`

## Global Constraints

- Mouse (`pointerType === 'mouse'`) behaviour is byte-for-byte unchanged: press on empty column opens the quick-create popover at once; >6px move drags a card; edge handles resize; double-click completes.
- `touch` and `pen` use the touch rules. Long press = 500ms, touch slop = 8px.
- Phone layout below 768px (`(max-width: 767px)`).
- UI copy stays English: `Day`, `3 Days`, `Week`, `Month`, `New`, `Today`.
- No backend or API change. Query keys stay `qk.week(monday)`.
- Existing `?week=MON` links keep working; day/3-day use `?date=YYYY-MM-DD` and also keep `week` in sync.
- Selected phone view persists in `localStorage['avery.calendar.span']`; default 3; desktop always 7.

## Review Focus

- A touch press then `pointercancel` (browser took over to scroll) must create nothing and leave no placeholder — tested in `slotGesture` (Task 1).
- A `click` that follows a mouse press must not also drop a placeholder (mouse already opened the popover) — tested in `slotGesture` (Task 1).
- After a long press opened the sheet, the trailing `click` must not drop a placeholder — tested in `slotGesture` (Task 1).
- A 3-day range across a week boundary must show events from both weeks once each (an event crossing Sunday midnight is in both payloads) — tested in `mergeWeekPayloads` (Task 3).
- A `focus` link to a Friday event opened in 3-day view must land on Friday, not on Monday/today — handled in WeekPage (Task 6), start resolution tested in `visibleStart` (Task 3).

---

### Task 1: Touch gesture decisions (pure)

**Files:**
- Create: `frontend/src/lib/touchGesture.ts`
- Test: `frontend/src/lib/touchGesture.test.ts`

**Interfaces — Produces:**
- `LONG_PRESS_MS = 500`, `TOUCH_SLOP_PX = 8`
- `isMousePointer(pointerType: string): boolean`
- `type SlotGestureState = { kind: 'idle' } | { kind: 'pressing'; x: number; y: number } | { kind: 'released' } | { kind: 'longPressed' }`
- `type SlotGestureEvent = { type: 'down'; pointerType: string; x: number; y: number } | { type: 'move'; x: number; y: number } | { type: 'up' } | { type: 'cancel' } | { type: 'longPress' } | { type: 'click' }`
- `type SlotEffect = 'none' | 'createNow' | 'placeholder' | 'openAtPress'`
- `slotGesture(state, event): { state: SlotGestureState; effect: SlotEffect }`
- `cardMoveDecision(pointerType: string, dx: number, dy: number, longPressed: boolean): 'drag' | 'abandon' | 'wait'` — mouse: past 6px → drag; touch: lifted → (caller already dragging), not lifted and past 8px → abandon, else wait.

- [ ] Tests: mouse down → `createNow`, state idle; mouse down then click → click effect `none`; touch down → `none`, state pressing; touch down, up, click → `placeholder`; touch down, move 9px → state idle, then click → `none`; touch down, cancel, click → `none`; touch down, longPress → `openAtPress`, then up, click → `none`; longPress while idle → `none`; `cardMoveDecision('mouse',7,0,false)` = drag, `('mouse',5,0,false)` = wait, `('touch',9,0,false)` = abandon, `('touch',5,0,false)` = wait, `('pen',0,9,false)` = abandon.
- [ ] Run `npx vitest run src/lib/touchGesture.test.ts` → FAIL (module missing). Implement. → PASS. Commit.

### Task 2: Grid geometry for any day count

**Files:** Modify `frontend/src/lib/geometry.ts` (`segmentsForEvent`), test `frontend/src/lib/geometry.test.ts`.

- [ ] Test: `segmentsForEvent(start, end, gridStart, pxPerHour, 3)` returns no segment for a day 4 after `gridStart`; default (no 5th arg) still covers 7 days.
- [ ] Add `dayCount = 7` parameter; loop `dayIndex < dayCount`. Run → PASS. Commit.

### Task 3: Visible range, titles, default slot, merged weeks (pure)

**Files:** Create `frontend/src/lib/calendarRange.ts`, test `frontend/src/lib/calendarRange.test.ts`.

**Interfaces — Produces:**
- `type Span = 1 | 3 | 7`; `parseSpan(raw: string | null): Span | null`
- `visibleStart(span: Span, p: { date: string | null; week: string | null; today: Date }): Date` — 7: `mondayOf(week ?? date ?? today)`; 1/3: `date` if valid; else `week` → today if today is in that week, else that Monday; else today. Invalid strings are ignored.
- `visibleDays(start: Date, span: Span): Date[]`
- `stepStart(start: Date, span: Span, dir: -1 | 1): Date` — 7 steps whole weeks from `mondayOf(start)`.
- `todayStart(span: Span, today: Date): Date`
- `weeksCovering(start: Date, span: Span): Date[]` — distinct Mondays, ascending.
- `rangeTitle(start: Date, span: Span): string` — `Dec 2026`; `Nov – Dec 2026`; `Dec 2026 – Jan 2027`.
- `defaultCreateSlot(days: Date[], now: Date): { day: Date; minutes: number }` — today visible: next whole hour, capped at 23:00 (1380); else first day 9:00 (540).
- `dayLink(day: Date): string` → `/?week=MON&date=DAY`
- `mergeWeekPayloads(payloads: WeekPayload[]): { events: AveryEvent[]; tasks: Task[] }` — dedupe by `id`, first wins.

- [ ] Tests for each, including: 3-day with `week=2026-11-30`, today 2026-12-02 → start Dec 2; with `week=2026-11-23` → Nov 23; `date` wins over `week`; `stepStart(Sat Nov 28, 3, 1)` → Dec 1; `weeksCovering(Sat Nov 28, 3)` → [Nov 23, Nov 30]; merge dedupes an event present in both weeks; `defaultCreateSlot` at 22:40 → 1380, at 14:10 → 900, today not visible → 540.
- [ ] FAIL → implement → PASS. Commit.

### Task 4: Hooks — narrow screen, span, days

**Files:** Create `frontend/src/hooks/useIsNarrow.ts`, `frontend/src/hooks/useCalendarSpan.ts`, `frontend/src/hooks/useDays.ts`.

- `useIsNarrow(): boolean` — `useSyncExternalStore` on `matchMedia('(max-width: 767px)')`; server/fallback false.
- `useCalendarSpan(narrow: boolean): [Span, (s: Span) => void]` — wide → 7 always; narrow → localStorage value (`parseSpan`) or 3; setter writes localStorage.
- `useDays(start: Date, span: Span)` → `{ data: { events, tasks } | undefined; isLoading; isError; isSuccess }` via `useQueries` over `weeksCovering`, keys `qk.week(formatDate(monday))`, fn `getWeek`.
- [ ] `npx tsc -b` clean. Commit.

### Task 5: Touch-safe WeekGrid and card gestures

**Files:** Modify `frontend/src/components/WeekGrid.tsx`, `frontend/src/hooks/useCardGestures.ts`, `frontend/src/hooks/useEventDrag.ts`; create `frontend/src/lib/dragLock.ts` (`setDragLock(v: boolean)`, `isDragLocked(): boolean`).

- WeekGrid props: replace `weekStart` with `start: Date` + `dayCount?: number` (default 7), add `gutterPx?: number` (56), `placeholder?: { day: Date; minutes: number } | null`, `onPlaceholderTap?: () => void`, `onSlotPlaceholder?: (slot: SlotClick) => void`, `onSlotLongPress?: (slot: SlotClick) => void`. Mouse keeps calling `onEmptyClick` on pointerdown. Day names from the real weekday.
- Empty-column press runs through `slotGesture`; touch down starts a `LONG_PRESS_MS` timer and window move/up/cancel listeners; column `onClick` feeds `click`.
- Placeholder: dashed `var(--rose-deep)` block, 1h tall, label `+ New`, stops pointerdown propagation, `onClick` → `onPlaceholderTap`.
- Scroll container: `touch-action: manipulation`, `select-none`, `-webkit-touch-callout: none`; non-passive `touchmove` listener that `preventDefault()`s when `isDragLocked()`.
- `useCardGestures`: touch/pen press starts a `LONG_PRESS_MS` timer that lifts (`onDragStart`); moves go through `cardMoveDecision`; timer cleared on abandon/up/cancel/unmount.
- `useEventDrag.beginMove`/resize: `setDragLock(true)` at start, `false` in `finish`.
- Resize handles: ignore non-mouse pointers (no stopPropagation side effects beyond the wrapper).
- [ ] `npx tsc -b`, `npx vitest run` green. Commit.

### Task 6: WeekPage on 1/3/7 days, phone bar, drawer, FAB, sheet

**Files:** Modify `frontend/src/pages/WeekPage.tsx`, `frontend/src/components/CalendarToolbar.tsx`, `frontend/src/components/CalendarSidebar.tsx`, `frontend/src/components/QuickCreatePopover.tsx`, `frontend/src/App.tsx`, `frontend/src/components/CalendarOverlayShell.tsx`, `frontend/src/pages/MonthPage.tsx`, `frontend/src/pages/TaskDetailPage.tsx`/`lib/repeatDraft.ts` untouched (focus handled in WeekPage). Create `frontend/src/components/MobileDrawer.tsx`, `frontend/src/components/CreateFab.tsx`.

- App header `hidden md:flex`. Overlay shell `left-0 md:left-64` when rail open; close keeps `date` if present.
- `CalendarToolbar` gains `onOpenMenu?`, `picker?: (close: () => void) => ReactNode`; when `useIsNarrow()` renders `☰  {title} ▾ … ‹ Today ›` with the picker dropdown under it.
- `CalendarSidebar` gains `variant?: 'rail' | 'drawer'` (drawer: full width, no MiniMonth) and `selectedDate?: Date` (carried in link context as `date`).
- `MobileDrawer({ open, onClose, active, onPick, children })`: backdrop + panel `w-[85%] max-w-[320px]`, logo row, view buttons `Day / 3 Days / Week / Month`, closes on backdrop and on any link click inside.
- `CreateFab({ onClick })`: fixed bottom-right 56px, `var(--rose-deep)`, `aria-label="New"`.
- WeekPage: `span` from `useCalendarSpan(isNarrow)`, `start = visibleStart(...)`, `useDays`; ratios on `mondayOf(start)`; `setStart` writes `week` (and `date` for 1/3, deletes it for 7); narrow → no inline rail, drawer instead, FAB, gutter 44, columnPx 0; placeholder state; `focus` in 1/3-day moves `date` to the focused item's day before scrolling.
- QuickCreatePopover: narrow → `fixed left-3 right-3 top-3`, inputs `text-base`.
- MonthPage: narrow → drawer + mobile bar; picker sets the month; pick day → `dayLink(day)`.
- [ ] `npx tsc -b`, `npx vitest run`, `npx oxlint` clean. Commit.

### Task 7: Verify in browser pane

- Mobile preset 375×812: screenshot week page (3-day), drawer, FAB sheet; dispatch `pointerdown`/`pointercancel` with `pointerType:'touch'` → no popover; touch down/up/click → placeholder; click placeholder → sheet.
- Desktop: screenshot; mouse click on empty → popover at once.
