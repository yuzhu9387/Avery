# Calendar card popover — design

**Date:** 2026-12-02
**Status:** draft, awaiting the user's approval. Approach chosen by the user: a
Lark-style popover. To be built by the session that owns `feat/detail-ui-polish`
and the "tasks and events as peers" design (user decision: option C), since it
already has `AnchoredPanel` and is editing the same files.

## Intent

Clicking a card on the calendar today jumps to a full-screen page, which hides
the calendar. The user wants it to work like Lark Calendar: a single click opens
a small popover beside the card with the essentials and a few quick actions, and
a **More details** link opens the existing full-screen page.

Reference: Lark Calendar's event card. It has an icon toolbar top right (edit,
share, delete, more, close), a colour square and title, the date and time line,
then one icon row per detail (video meeting, reminder, calendar owner). Avery
keeps that shape with its own details.

## Goals

1. **Week and Month views:** a single click on a card opens the popover beside
   that card.
2. **More details** (and the Edit icon) open the existing full page,
   `/events/:id`. That page is unchanged.
3. Quick actions in the popover:
   - **Mark done / Undo** (`completeEvent` / `uncompleteEvent`).
   - **Delete**, with the same confirmation behaviour as the event page.
4. **Closing:** the × button, Escape, or a click outside. Clicking another card
   swaps the content.

## Non-goals and anti-goals

- No editing of fields inside the popover (title, time, categories, notes).
  That stays on the full page, as in Lark.
- The full-screen event and task pages do not change.
- **Anti-goal:** double-click (toggle completion) and drag/resize must behave
  exactly as now. A double-click must never flash the popover open.

## Content, top to bottom

```
+---------------------------------------------+
|                         [Edit] [Delete] [x] |
| [#] Team sync                               |
|     Tue, Dec 1, 1:00 - 2:00 PM              |
|                                             |
|     Categories   Work  Study                |
|     Source       Lark calendar              |
|     Notes        first lines of notes...    |
|     Task         Prepare slides  (Doing)    |
|                                             |
| [ Mark done ]                More details > |
+---------------------------------------------+
```

- **Toolbar** (top right): Edit (pencil, goes to the full page), Delete (trash),
  Close (×).
- **Colour square and title.** The square uses the first category's colour, or
  neutral when there is none. The title is struck through when done.
- **Date and time line:**
  - Timed: `Tue, Dec 1, 1:00 – 2:00 PM`.
  - All-day: `Tue, Dec 1 · All day`.
  - An event crossing midnight shows both dates.
- **Detail rows**, each with an icon and shown only when it has a value:
  - **Categories:** chips.
  - **Source:** Manual, Routine, Agent, Google Calendar or Lark Calendar.
  - **Notes:** the first three lines, clamped.
  - **Task:** only on a card linked to a task (`task_id` set). Shows the task
    name, linking to `/tasks/:id`, and its status.
- **Footer:** Mark done on the left (Undo once done), **More details ›** on the
  right.

## Behaviour

- **Placement:** reuse `AnchoredPanel` from `feat/detail-ui-polish` (f31205f,
  tests in 42b151a).
  - Prefer the right of the card; flip to the left when there is no room.
  - Clamp vertically to the viewport.
  - About 360px wide.
- **Opening** goes through the existing single-click path. `useCardGestures`
  already waits out the double-click window before calling `onOpen`, so:
  - change `onOpen` in `WeekPage` and `MonthPage` from `navigate('/events/:id')`
    to "open the popover anchored to this card";
  - double-click keeps toggling completion without opening anything.
- **One popover at a time.**
  - Clicking another card replaces it.
  - Clicking the same card again closes it.
  - Starting a drag on any card closes it.
- **Escape** closes only the popover. Use `listenEscape` from
  `lib/escapeClose.ts`, as `Popover` and `Modal` do on main, so
  `CalendarOverlayShell` does not also react.
- **After an action:**
  - After Delete, the popover closes and the card disappears.
  - After Mark done, the popover stays open and shows the new state.
- **Mirrored events** (source `google` or `lark`): offer only the actions the
  event page allows for them.
- **Data:**
  - The event comes from the week or month query already loaded; there is no
    extra fetch.
  - The linked task's name and status come from the tasks cache, or `getTask`
    when it is not loaded.
- **Focus:** moves to the popover's close button on open and back to the card
  on close.

## If "tasks and events as peers" lands first

A task drawn on the grid at its planned time is not an event. For those, the
same popover shell shows the task instead:
- a status control (Todo · Doing · Done) instead of Mark done;
- the planned time, due date and categories;
- **More details ›** going to `/tasks/:id`.

Event cards keep the layout above. So build one popover shell with an event
variant and a task variant.

## Testing

- **Unit tests** (vitest, node env, no DOM) for the pure helpers:
  - the date/time line (timed, all-day, crossing midnight);
  - which detail rows show;
  - the source labels.
- **Browser checks:**
  - A click opens the popover beside the card, and it flips left near the right
    edge.
  - Double-click still toggles completion and never shows the popover.
  - Drag and resize still work and close an open popover.
  - Escape and an outside click close it; Escape does not close the page under
    it.
  - More details and Edit open `/events/:id`; the Task row opens `/tasks/:id`.
  - Delete removes the card; Mark done and Undo update both the card and the
    popover.
  - All of the above in the Month view too.

## Left to the builder

- The icons, and the exact spacing and typography within the app's existing
  tokens.
- Whether Notes renders as plain text or with line breaks kept.
- Delete for routine-materialized events: follow whatever the event page does
  today.
