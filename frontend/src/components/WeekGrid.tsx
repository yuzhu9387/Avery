import { useCallback, useEffect, useRef, useState } from 'react'

import type { Tag } from '../api/types'
import type { CalendarItem, StripEntry } from '../lib/calendarItems'
import type { Task } from '../api/types'
import { TaskStrip } from './TaskStrip'
import type { DragDraft } from '../hooks/useEventDrag'
import type { GestureOrigin } from '../hooks/useCardGestures'
import { useCardGestures } from '../hooks/useCardGestures'
import { useSlotGesture } from '../hooks/useSlotGesture'
import { isDragLocked, noteGridScroll } from '../lib/dragLock'
import { isMousePointer } from '../lib/touchGesture'
import { tint } from '../lib/color'
import { addDays, formatDate, parseLocal } from '../lib/datetime'
import {
  GRID,
  GRID_MINUTES,
  gridHeightPx,
  hourMarks,
  minutesToPx,
  pxToMinutes,
  segmentsForEvent,
  snapMinutes,
  type Segment,
} from '../lib/geometry'
import { layoutSegments, type LaidOutSegment } from '../lib/overlap'
import { CARD_RIGHT_GUTTER_PX, EventCard, cardColumnStyle } from './EventCard'
import { useIsNarrow } from '../hooks/useIsNarrow'
import { useNow } from '../hooks/useNow'

const DAY_NAMES = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
const GUTTER_PX = 56
/** A card's free right-hand strip in the phone's seven-column week. */
const TIGHT_RIGHT_GUTTER_PX = 3
/** How long a new item starts out, and so how tall the placeholder block is. */
const PLACEHOLDER_MINUTES = 60

export interface SlotClick {
  day: Date
  /** Minutes from midnight, snapped to the grid's 15-minute slots. */
  minutes: number
  x: number
  y: number
}

/** One card plus its resize handles. A real component, not a function called in a
 *  loop — `useCardGestures` is a hook, and hooks cannot be called inside `map`. */
function GridCard({
  event,
  segment,
  tag,
  title,
  columnIndex,
  columnCount,
  columnSpan,
  isDragging,
  dragOffset,
  onOpen,
  onToggleComplete,
  onDragStart,
  onPointerDownResize,
  rightGutterPx,
}: {
  event: CalendarItem
  segment: Segment
  tag: Tag | undefined
  title: string
  /** Which of `columnCount` side-by-side slots this card sits in, when it
   *  conflicts in time with another event. */
  columnIndex: number
  columnCount: number
  /** How many of `columnCount` slots, starting at `columnIndex`, this card
   *  actually draws across — see `layoutSegments` in `lib/overlap.ts`. */
  columnSpan: number
  isDragging: boolean
  dragOffset?: { dx: number; dy: number }
  onOpen: (event: CalendarItem) => void
  onToggleComplete: (event: CalendarItem, point: { x: number; y: number }) => void
  onDragStart: (event: CalendarItem, origin: GestureOrigin) => void
  onPointerDownResize?: (e: React.PointerEvent, edge: 'start' | 'end') => void
  rightGutterPx: number
}) {
  // Open and toggle-complete are deferred (up to DOUBLE_CLICK_MS after pointer-up),
  // and a long press waits LONG_PRESS_MS before it resolves — `invalidateCalendar`
  // refetches on every mutation, so a new `event` object (and new `onOpen` etc.
  // identities) can arrive mid-gesture. A plain closure over the press-start values
  // would run the deferred callback against whatever was current when the press
  // began; this ref is written every render so the callbacks below always read the
  // latest, regardless of when in the gesture they actually fire.
  const latest = useRef({ event, onOpen, onToggleComplete, onDragStart })
  latest.current = { event, onOpen, onToggleComplete, onDragStart }

  const { onPointerDown } = useCardGestures({
    onOpen: useCallback(() => latest.current.onOpen(latest.current.event), []),
    onToggleComplete: useCallback(
      (p: { x: number; y: number }) => latest.current.onToggleComplete(latest.current.event, p),
      [],
    ),
    onDragStart: useCallback(
      (o: GestureOrigin) => latest.current.onDragStart(latest.current.event, o),
      [],
    ),
  })
  // The circle's own click bypasses gesture arbitration entirely (it stops the
  // pointer event before `onPointerDown` above ever sees it), so it needs its own
  // binding — but it must go through the same latest ref as the gestures do, or a
  // refetch mid-gesture could fire it against a stale event just the same.
  const onGlyphToggleComplete = useCallback(
    (p: { x: number; y: number }) => latest.current.onToggleComplete(latest.current.event, p),
    [],
  )

  // Resize handles are hit targets laid directly over the card's own top/bottom
  // edge, so they must track the same column slot the card itself occupies —
  // otherwise a handle would stretch across a sibling card sharing the row.
  const handleStyle = cardColumnStyle(columnIndex, columnCount, columnSpan, rightGutterPx)

  return (
    // Neither the press nor the tap's trailing click belongs to the empty column:
    // the column's slot gesture must never see a card.
    <div
      className="contents"
      onPointerDown={(e) => e.stopPropagation()}
      onClick={(e) => e.stopPropagation()}
    >
      <EventCard
        event={event}
        segment={segment}
        tag={tag}
        title={title}
        columnIndex={columnIndex}
        columnCount={columnCount}
        columnSpan={columnSpan}
        onPointerDown={onPointerDown}
        onToggleComplete={onGlyphToggleComplete}
        isDragging={isDragging}
        dragOffset={dragOffset}
        rightGutterPx={rightGutterPx}
      />
      {onPointerDownResize && segment.isStart && (
        <div
          className="absolute z-10 h-1.5 cursor-ns-resize"
          style={{ top: segment.topPx, ...handleStyle }}
          onPointerDown={(e) => {
            e.stopPropagation()
            // A 6px strip is no target for a finger, and a scroll that starts on
            // one must not stretch the card.
            if (isMousePointer(e.pointerType)) onPointerDownResize(e, 'start')
          }}
        />
      )}
      {onPointerDownResize && segment.isEnd && (
        <div
          className="absolute z-10 h-1.5 cursor-ns-resize"
          style={{
            top: segment.topPx + segment.heightPx - 6,
            ...handleStyle,
          }}
          onPointerDown={(e) => {
            e.stopPropagation()
            if (isMousePointer(e.pointerType)) onPointerDownResize(e, 'end')
          }}
        />
      )}
    </div>
  )
}

/** "6" -> "6 AM", "13" -> "1 PM", "24" (midnight, the grid's floor label for the next
 *  day) -> "12 AM". */
/** The current time beside the now line: "11:38 AM", or "11:38" in a phone's
 *  narrower gutter. */
function nowLabel(now: Date, short: boolean): string {
  const h = now.getHours()
  const m = String(now.getMinutes()).padStart(2, '0')
  if (short) return `${h}:${m}`
  return `${h % 12 === 0 ? 12 : h % 12}:${m} ${h < 12 ? 'AM' : 'PM'}`
}

function hourLabel(hour: number): string {
  const h = hour % 24
  const period = h < 12 ? 'AM' : 'PM'
  const display = h % 12 === 0 ? 12 : h % 12
  return `${display} ${period}`
}

export function WeekGrid({
  weekStart,
  dayCount = 7,
  gutterPx = GUTTER_PX,
  events,
  tagMap,
  onOpen,
  onToggleComplete,
  onDragStart,
  onEventPointerDownResize,
  onEmptyClick,
  onSlotPlaceholder,
  onSlotLongPress,
  placeholder,
  onPlaceholderTap,
  draft,
  pxPerHour,
  columnPx,
  scrollRef,
  strip,
  onStripToggle,
  onStripOpen,
}: {
  /** The first day shown: a Monday for the week view, any day for 1 or 3 days. */
  weekStart: Date
  /** How many days, from `weekStart`. */
  dayCount?: number
  /** Width of the hour-label column. */
  gutterPx?: number
  events: CalendarItem[]
  /** Untimed / overdue / late-finished tasks per day ("YYYY-MM-DD"), shown in a
   *  fixed-height strip under the date. Omitted or empty: no strip at all. */
  strip?: Map<string, StripEntry[]>
  onStripToggle?: (task: Task, point: { x: number; y: number }) => void
  onStripOpen?: (task: Task) => void
  tagMap: Map<number, Tag>
  /** Opens the detail page for a card after a single, un-repeated press. */
  onOpen: (event: CalendarItem) => void
  /** Toggles completion; `point` is the viewport coordinate the confetti burst
   *  should originate from. */
  onToggleComplete: (event: CalendarItem, point: { x: number; y: number }) => void
  /** A press held past the long-press threshold — the card has lifted into a drag. */
  onDragStart: (event: CalendarItem, origin: GestureOrigin) => void
  onEventPointerDownResize?: (
    event: CalendarItem,
  ) => (e: React.PointerEvent, edge: 'start' | 'end') => void
  /** A MOUSE press that reached the empty column — including the gutter strip every
   *  card leaves free down its right side — rather than a card or resize handle. */
  onEmptyClick?: (slot: SlotClick) => void
  /** A finger TAP on the empty column (never a press, never a scroll). */
  onSlotPlaceholder?: (slot: SlotClick) => void
  /** A finger held still on the empty column for the long-press time. */
  onSlotLongPress?: (slot: SlotClick) => void
  /** Where a tap left the "+ New" block, if anywhere. */
  placeholder?: { day: Date; minutes: number } | null
  /** The placeholder block itself was tapped. */
  onPlaceholderTap?: () => void
  /** The event mid-drag, if any, and its live pixel offset. */
  draft?: DragDraft | null
  /** Pixels per hour at the current zoom. */
  pxPerHour: number
  /** Minimum width of one day column at the current zoom. */
  columnPx: number
  /** The scroll container, so the page can position it and zoom can anchor to it. A
   *  `React.Ref` (object or callback) rather than a plain `RefObject`: the page hands
   *  down a callback ref backed by state so it can react to the node appearing,
   *  changing, or disappearing across mounts. */
  scrollRef?: React.Ref<HTMLDivElement>
}) {
  const marks = hourMarks()
  // Every day gets the same strip height (or none), so the header row stays even.
  const showStrip = !!strip && strip.size > 0
  const days = Array.from({ length: dayCount }, (_, i) => addDays(weekStart, i))
  const now = useNow()
  const todayKey = formatDate(now)
  const todayIndex = days.findIndex((d) => formatDate(d) === todayKey)
  // The phone's week is seven ~47px columns: cards there keep only a sliver free on
  // their right instead of the usual 12px, which would leave no room for text.
  const narrow = useIsNarrow()
  const rightGutterPx = narrow && dayCount >= 5 ? TIGHT_RIGHT_GUTTER_PX : CARD_RIGHT_GUTTER_PX

  const nowMinutes = now.getHours() * 60 + now.getMinutes() - GRID.startHour * 60
  // Only when the days on screen include today — another week has no "now".
  const showNowLine = todayIndex >= 0 && nowMinutes >= 0 && nowMinutes <= GRID_MINUTES

  // Routine blocks are the allocation, not appointments: they render as full-width
  // background bands and stay OUT of the overlap layout, so a real event placed on
  // top of "Work" does not split into columns against it — the band is the ground
  // the day is drawn on, the events are what actually happened.
  const backgroundByDay: { event: CalendarItem; segment: Segment }[][] = Array.from(
    { length: dayCount },
    () => [],
  )
  const segmentsByDay: { event: CalendarItem; segment: Segment }[][] = Array.from(
    { length: dayCount },
    () => [],
  )
  const allDayByDay: CalendarItem[][] = Array.from({ length: dayCount }, () => [])
  for (const event of events) {
    if (event.all_day) {
      // A day marker, not allocated time: pin it as a banner instead of a block —
      // rendered as a 24h pillar it swallows the column and buries the day.
      const dayIndex = Math.round(
        (parseLocal(event.start_at).setHours(0, 0, 0, 0) -
          new Date(weekStart).setHours(0, 0, 0, 0)) /
          86_400_000,
      )
      if (dayIndex >= 0 && dayIndex < dayCount) allDayByDay[dayIndex].push(event)
      continue
    }
    const target = event.source === 'routine' ? backgroundByDay : segmentsByDay
    const segments = segmentsForEvent(
      parseLocal(event.start_at),
      parseLocal(event.end_at),
      weekStart,
      pxPerHour,
      dayCount,
    )
    for (const segment of segments) {
      target[segment.dayIndex].push({ event, segment })
    }
  }

  // Lay out each day independently: conflicts on Monday have no bearing on
  // Tuesday's columns. `layoutSegments` returns its results in the same order
  // it was given them, so this zips back onto `event` positionally rather than
  // by any id.

  const laidOutByDay: { event: CalendarItem; segment: LaidOutSegment }[][] = segmentsByDay.map(
    (dayEntries) => {
      const laidOut = layoutSegments(dayEntries.map((entry) => entry.segment))
      return dayEntries.map((entry, i) => ({ event: entry.event, segment: laidOut[i] }))
    },
  )

  // Routine bands share the ground layer with each other the same way real events
  // share the foreground: a second, independent `layoutSegments` pass over just the
  // background segments. This never touches `segmentsByDay`/`laidOutByDay` above, so
  // a real event laid on top of a routine block still renders full-span — only two
  // routine blocks overlapping *each other* now split width instead of drawing on
  // top of one another.
  const laidOutBackgroundByDay: { event: CalendarItem; segment: LaidOutSegment }[][] =
    backgroundByDay.map((dayEntries) => {
      const laidOut = layoutSegments(dayEntries.map((entry) => entry.segment))
      return dayEntries.map((entry, i) => ({ event: entry.event, segment: laidOut[i] }))
    })

  const heightPx = gridHeightPx(pxPerHour)

  const slotGesture = useSlotGesture({
    onCreateNow: (slot) => onEmptyClick?.(slot),
    onPlaceholder: (slot) => onSlotPlaceholder?.(slot),
    onLongPress: (slot) => onSlotLongPress?.(slot),
  })

  // The scroller is needed here too (for the touch-drag guard below) as well as by
  // the page, which hands down a callback ref of its own.
  const [scrollEl, setScrollEl] = useState<HTMLDivElement | null>(null)
  const setScrollRefs = useCallback(
    (node: HTMLDivElement | null) => {
      setScrollEl(node)
      if (typeof scrollRef === 'function') scrollRef(node)
      else if (scrollRef) (scrollRef as React.RefObject<HTMLDivElement | null>).current = node
    },
    [scrollRef],
  )
  // While a finger drags a card (after a long press) the page must not scroll under
  // it, or the browser takes the gesture over and cancels the drag. Attached for the
  // grid's whole life, not only during a drag: a listener added mid-gesture is not
  // consulted for that gesture, so it could not cancel anything.
  // Also: when the grid last moved, so a finger landing mid-fling is read as
  // stopping the scroll rather than as a press (see `pressCatchesScroll`).
  useEffect(() => {
    if (!scrollEl) return
    const guard = (e: TouchEvent) => {
      if (isDragLocked() && e.cancelable) e.preventDefault()
    }
    const onScroll = () => noteGridScroll(performance.now())
    scrollEl.addEventListener('touchmove', guard, { passive: false })
    scrollEl.addEventListener('scroll', onScroll, { passive: true })
    return () => {
      scrollEl.removeEventListener('touchmove', guard)
      scrollEl.removeEventListener('scroll', onScroll)
    }
  }, [scrollEl])

  return (
    <div
      ref={setScrollRefs}
      // `manipulation`: panning and pinching stay, double-tap-to-zoom goes (a double
      // tap on a card means done). No text selection or iOS callout on a long press.
      className="h-full min-h-0 select-none overflow-auto [-webkit-touch-callout:none]"
      style={{ touchAction: 'manipulation' }}
    >
      <div
        className="grid"
        style={{
          gridTemplateColumns: `${gutterPx}px repeat(${dayCount}, minmax(0, 1fr))`,
          // When the columns' minimum exceeds the container the grid overflows and the
          // container scrolls horizontally; below that the 1fr columns just fill it.
          minWidth: gutterPx + dayCount * columnPx,
        }}
      >
        {/* corner: sticky on both axes so it covers the gutter under the header.
            z-index stack (back to front): resting cards/gridlines (auto/0) < now-line
            (10) < a dragging EventCard (20, set in EventCard.tsx) < gutter (30) <
            day headers (40) < this corner (50). The day-column divs have no z-index of
            their own, so a dragging card's z-20 is compared directly against these
            sticky siblings in the same stacking context — it must stay under all
            three, which is why they sit at 30/40/50 rather than 10/20/30. */}
        <div className="sticky left-0 top-0 z-50 border-b border-line bg-surface" />
        {days.map((d, i) => {
          const isToday = i === todayIndex
          return (
            <div
              key={i}
              className="@container sticky top-0 z-40 flex flex-col border-b border-l border-line bg-surface px-2 py-2 text-center @max-[64px]:px-0.5"
            >
              <div className="text-[11px] uppercase tracking-wide text-ink-faint">
                {DAY_NAMES[(d.getDay() + 6) % 7]}
              </div>
              <div
                className={
                  isToday
                    ? 'mx-auto mt-0.5 flex size-7 items-center justify-center rounded-full text-sm font-bold'
                    : 'mt-0.5 text-sm font-medium text-ink-muted'
                }
                style={
                  isToday
                    ? { background: 'var(--rose-deep)', color: 'var(--surface-raised)' }
                    : undefined
                }
              >
                {d.getDate()}
              </div>
              {/* Day markers (all-day externals) live in the header: pinned to the
               *  day itself rather than to midnight, which the grid scrolls past.
               *  Bottom-aligned (mt-auto in a flex column): today's date is a 28px
               *  circle against 20px plain text elsewhere, so top-flowing banners sat
               *  8px lower under today. Header cells in a grid row share one height,
               *  so pinning to the bottom lines every day's markers up regardless of
               *  what sits above them. */}
              <div className="mt-auto">
              {allDayByDay[i].map((event) => (
                <button
                  key={`allday-${event.id}`}
                  type="button"
                  // The popover anchors here, and a second click closes it rather
                  // than counting as an outside click.
                  data-event-id={event.id}
                  data-panel-anchor=""
                  onClick={() => onOpen(event)}
                  className="mt-0.5 block w-full truncate rounded-[4px] px-1 text-left text-[9px] font-medium leading-[14px] text-white @max-[64px]:line-clamp-2 @max-[64px]:whitespace-normal @max-[64px]:px-0.5 @max-[64px]:leading-[11px] @max-[64px]:[overflow-wrap:anywhere]"
                  style={{
                    background:
                      event.source === 'google'
                        ? 'var(--external-google)'
                        : event.source === 'lark'
                          ? 'var(--external-lark)'
                          : 'var(--line-strong)',
                  }}
                  title={`${event.title} · all day`}
                >
                  {event.title}
                </button>
              ))}
              </div>
              {showStrip && (
                <TaskStrip
                  entries={strip?.get(formatDate(d)) ?? []}
                  onToggle={(task, point) => onStripToggle?.(task, point)}
                  onOpen={(task) => onStripOpen?.(task)}
                />
              )}
            </div>
          )
        })}

        <div
          className="sticky left-0 z-30 bg-surface"
          style={{ height: heightPx }}
        >
          {showNowLine && (
            // The device's own clock, as a red tag against the line (Lark-style),
            // covering the hour label it lands on.
            <div
              className="absolute right-0.5 z-10 -translate-y-1/2 whitespace-nowrap rounded-[5px] px-1 py-px text-[10px] font-bold leading-[14px] tabular-nums text-white"
              style={{ top: minutesToPx(nowMinutes, pxPerHour), background: 'var(--now)' }}
            >
              {nowLabel(now, gutterPx < GUTTER_PX)}
            </div>
          )}
          {marks.map((h) => (
            <div
              key={h}
              className="absolute right-0 w-full -translate-y-1/2 pr-2 text-right text-[11px] text-ink-faint"
              style={{ top: minutesToPx((h - GRID.startHour) * 60, pxPerHour) }}
            >
              {h === GRID.startHour ? '' : hourLabel(h)}
            </div>
          ))}
        </div>

        {days.map((_, dayIndex) => {
          const isToday = dayIndex === todayIndex
          return (
            <div
              key={dayIndex}
              // Read by `useEventDrag` to size a day column while dragging. Marked
              // explicitly because the card is not a direct child: it sits inside a
              // `display: contents` wrapper, which generates no box at all, so
              // measuring `parentElement` yielded a zero-width column and silently
              // pinned every cross-day drag to zero days.
              data-day-column={dayIndex}
              className="relative border-l border-line"
              style={{ height: heightPx }}
              onPointerDown={(e) => {
                // Cards and resize handles stop propagation, so reaching here means
                // the press landed on empty column — including the gutter strip that
                // every card deliberately leaves free down its right-hand side. A
                // mouse creates here at once; a finger only might (useSlotGesture).
                const rect = e.currentTarget.getBoundingClientRect()
                slotGesture.onPointerDown(e, {
                  day: days[dayIndex],
                  minutes: snapMinutes(pxToMinutes(e.clientY - rect.top, pxPerHour)),
                  x: e.clientX,
                  y: e.clientY,
                })
              }}
              onClick={slotGesture.onClick}
            >
              {isToday && (
                <div
                  className="pointer-events-none absolute inset-0"
                  style={{ background: 'var(--pale)', opacity: 0.28 }}
                />
              )}
              {marks
                .filter((h) => h !== GRID.startHour)
                .map((h) => (
                  <div
                    key={h}
                    className="pointer-events-none absolute inset-x-0 border-t border-line"
                    style={{ top: minutesToPx((h - GRID.startHour) * 60, pxPerHour) }}
                  />
                ))}
              {showNowLine && (
                // One solid line across every day on screen, like Lark, over the
                // cards; a dot marks where today begins.
                <div
                  aria-hidden
                  className="pointer-events-none absolute inset-x-0 z-10"
                  style={{
                    top: minutesToPx(nowMinutes, pxPerHour) - 1,
                    height: 2,
                    background: 'var(--now)',
                  }}
                >
                  {isToday && (
                    <span
                      className="absolute -left-[5px] -top-[4px] size-[10px] rounded-full"
                      style={{ background: 'var(--now)' }}
                    />
                  )}
                </div>
              )}
              {placeholder && formatDate(placeholder.day) === formatDate(days[dayIndex]) && (
                <PlaceholderBlock
                  minutes={placeholder.minutes}
                  pxPerHour={pxPerHour}
                  onTap={() => onPlaceholderTap?.()}
                />
              )}
              {laidOutBackgroundByDay[dayIndex].map(({ event, segment }, i) => (
                <RoutineBand
                  key={`bg-${event.id}-${i}`}
                  event={event}
                  segment={segment}
                  columnIndex={segment.columnIndex}
                  columnCount={segment.columnCount}
                  columnSpan={segment.columnSpan}
                  tagMap={tagMap}
                />
              ))}
              {laidOutByDay[dayIndex].map(({ event, segment }) => {
                const isDragging = draft?.eventId === event.id
                let renderSegment: LaidOutSegment = segment
                let dragOffset: { dx: number; dy: number } | undefined

                if (isDragging && draft) {
                  if (draft.kind === 'move') {
                    dragOffset = { dx: draft.dx, dy: draft.dy }
                  } else if (draft.edge === 'end') {
                    const heightPx = Math.max(GRID.minBlockPx, segment.heightPx + draft.dy)
                    renderSegment = { ...segment, heightPx }
                  } else {
                    const heightPx = Math.max(GRID.minBlockPx, segment.heightPx - draft.dy)
                    const topPx = segment.topPx + (segment.heightPx - heightPx)
                    renderSegment = { ...segment, topPx, heightPx }
                  }
                }

                return (
                  <GridCard
                    key={`${event.id}-${segment.dayIndex}`}
                    event={event}
                    segment={renderSegment}
                    tag={tagMap.get(event.tag_ids[0])}
                    title={event.title}
                    columnIndex={segment.columnIndex}
                    columnCount={segment.columnCount}
                    columnSpan={segment.columnSpan}
                    isDragging={isDragging}
                    dragOffset={dragOffset}
                    onOpen={onOpen}
                    onToggleComplete={onToggleComplete}
                    onDragStart={onDragStart}
                    onPointerDownResize={onEventPointerDownResize?.(event)}
                    rightGutterPx={rightGutterPx}
                  />
                )
              })}
            </div>
          )
        })}
      </div>
    </div>
  )
}

/** "+ New": where a finger tapped empty time. Tapping it again opens quick-create
 *  there — a single tap only ever proposes, so a scroll can never create anything.
 *  Its own press and click stop here and never reach the column's gesture. */
function PlaceholderBlock({
  minutes,
  pxPerHour,
  onTap,
}: {
  minutes: number
  pxPerHour: number
  onTap: () => void
}) {
  const hours = Math.floor(minutes / 60) % 24
  const label = `${hours % 12 === 0 ? 12 : hours % 12}:${String(minutes % 60).padStart(2, '0')} ${hours < 12 ? 'AM' : 'PM'}`
  return (
    <button
      type="button"
      aria-label={`New at ${label}`}
      data-placeholder=""
      className="absolute inset-x-0.5 z-10 flex flex-col items-start overflow-hidden rounded-[6px] px-1.5 py-0.5 text-left text-[11px] font-bold leading-tight"
      style={{
        top: minutesToPx(minutes, pxPerHour),
        height: minutesToPx(PLACEHOLDER_MINUTES, pxPerHour),
        border: '2px dashed var(--rose-deep)',
        background: 'color-mix(in srgb, var(--rose) 18%, transparent)',
        color: 'var(--rose-deep)',
      }}
      onPointerDown={(e) => e.stopPropagation()}
      onClick={(e) => {
        e.stopPropagation()
        onTap()
      }}
    >
      <span>+ New</span>
      <span className="font-medium">{label}</span>
    </button>
  )
}

/** Horizontal breathing room between two side-by-side overlapping routine bands, so
 *  two read as two rather than one wide one — the background-layer counterpart of
 *  `CARD_GAP_PX` in `EventCard.tsx`. */
const BAND_GAP_PX = 3

/**
 * Horizontal placement for a routine band occupying `columnSpan` of `columnCount`
 * equal slots, mirroring `cardColumnStyle` in `EventCard.tsx` — same algebra, but
 * for a band whose *outer* edges have no inset at all (a lone band runs edge to
 * edge in the day column via the plain `inset-x-0` class), instead of the card's
 * left inset and right gutter. Splitting only ever eats into the band's own span,
 * never that outer edge.
 *
 * At `columnCount` 1 this returns `{}`, so the caller keeps using the bare
 * `inset-x-0` class it always has — a day with no routine overlaps renders
 * byte-identical to before this feature existed.
 */
export function bandColumnStyle(
  columnIndex: number,
  columnCount: number,
  columnSpan: number,
): { left?: string; width?: string } {
  if (columnCount <= 1) return {}

  const fixedPx = (columnCount - 1) * BAND_GAP_PX
  const slotWidthPxOffset = fixedPx / columnCount
  const leftPercent = (columnIndex / columnCount) * 100
  const leftPxOffset = columnIndex * (BAND_GAP_PX - slotWidthPxOffset)

  const widthPercent = (100 / columnCount) * columnSpan
  const widthPxOffset = slotWidthPxOffset * columnSpan - (columnSpan - 1) * BAND_GAP_PX

  return {
    left: `calc(${leftPercent}% + ${leftPxOffset}px)`,
    width: `calc(${widthPercent}% - ${widthPxOffset}px)`,
  }
}

/** A routine block as the day's background: what this stretch of time is FOR, not a
 *  concrete appointment. Full width when nothing else at its time conflicts, tinted
 *  with its category colour, and `pointer-events-none` so every gesture — creating,
 *  dragging, completing — acts on the real events drawn over it (or, if nothing is
 *  drawn over it, falls straight through to the day column's own `onEmptyClick`, so
 *  the quick-create popover reaches hours a routine block covers too). A routine
 *  block is background allocation, full stop — it is not an event you interact with
 *  on the calendar; it stays reachable via `EventDetailPage`, just not by clicking
 *  the band (see `?block=<id>` on the Routine page, and the read-only detail route
 *  routine occurrences already open through elsewhere). When another routine block
 *  overlaps it in time, the two split the column between them via
 *  `columnIndex`/`columnCount`/`columnSpan` — the same `layoutSegments` clustering
 *  the foreground events use, run as an independent pass over just the background
 *  layer so it never affects real events. */
function RoutineBand({
  event,
  segment,
  columnIndex,
  columnCount,
  columnSpan,
  tagMap,
}: {
  event: CalendarItem
  segment: Segment
  /** Which of `columnCount` side-by-side slots this band sits in, when it
   *  overlaps another routine block in time. */
  columnIndex: number
  columnCount: number
  /** How many of `columnCount` slots, starting at `columnIndex`, this band
   *  actually draws across — see `layoutSegments` in `lib/overlap.ts`. */
  columnSpan: number
  tagMap: Map<number, Tag>
}) {
  const tag = tagMap.get(event.tag_ids[0])
  const color = tag?.color ?? 'var(--pale)'
  const bandStyle = bandColumnStyle(columnIndex, columnCount, columnSpan)
  return (
    <div
      // Clipped to its own box (labels used to run into the next day), and a size
      // container so a narrow band drops the caps and letter-spacing to fit.
      className={
        columnCount <= 1
          ? '@container pointer-events-none absolute inset-x-0 overflow-hidden'
          : '@container pointer-events-none absolute overflow-hidden'
      }
      style={{
        top: segment.topPx,
        height: segment.heightPx,
        ...bandStyle,
        // Alpha on the BACKGROUND, not `opacity` on the div: container opacity
        // multiplies onto every child, which is exactly how the name label became
        // invisible — 16% of ink is nothing.
        background: tint(color, 0.16),
        borderLeft: `2px solid ${tint(color, 0.45)}`,
      }}
      title={`${event.title} · routine`}
    >
      {segment.heightPx > 18 && (
        // The band itself sits at 0.16 opacity, so the label must NOT inherit that
        // wash: it renders in the app ink with the tag colour as a leading dot,
        // which stays readable on any band colour.
        <div className="flex items-center gap-1 px-1.5 pt-0.5 @max-[64px]:items-start @max-[64px]:px-1">
          <span
            aria-hidden
            className="h-1.5 w-1.5 shrink-0 rounded-full @max-[64px]:hidden"
            style={{ background: color }}
          />
          <span className="calendar-card-title min-w-0 text-[10px] font-medium uppercase tracking-wide text-ink-muted [overflow-wrap:anywhere] @max-[64px]:text-[9px] @max-[64px]:leading-[1.2] @max-[64px]:normal-case @max-[64px]:tracking-normal">
            {event.title}
          </span>
        </div>
      )}
    </div>
  )
}
