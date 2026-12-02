import { useEffect, useState } from 'react'

import { addDays, formatDate } from '../lib/datetime'
import { gridDays, isWeekVisibleIn } from '../lib/miniMonth'

const DAY_INITIALS = ['M', 'T', 'W', 'T', 'F', 'S', 'S']
const MONTH_NAMES = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
]

export function MiniMonth({
  selectedWeekStart,
  onPick,
  initialMonth,
}: {
  selectedWeekStart: Date
  onPick: (day: Date) => void
  /** Which month to open on, when not the selected week's own: the phone's picker
   *  opens on the month of the days it is showing (a Mon Nov 30 week reads "Dec"). */
  initialMonth?: Date
}) {
  const [cursor, setCursor] = useState(() => new Date(initialMonth ?? selectedWeekStart))
  const days = gridDays(cursor)
  const todayKey = formatDate(new Date())
  const weekEnd = addDays(selectedWeekStart, 6)

  // Sync cursor only when the selected week is not visible in the current grid.
  // Paging the mini month (‹ › arrows) is deliberate exploration and must not be interrupted.
  // Only re-sync when the main grid navigates (selectedWeekStart changes).
  useEffect(() => {
    setCursor((prev) => (isWeekVisibleIn(gridDays(prev), selectedWeekStart) ? prev : new Date(selectedWeekStart)))
  }, [selectedWeekStart])

  // The whole block is a "back to this week" target: a click on any blank part of
  // it (the month title, the gaps between cells, the margins) picks today, which
  // the parent's onPick turns into "land on the week view at the current week" from
  // whatever page is open. Day cells and the ‹ › arrows stop their own clicks from
  // bubbling here, so they keep meaning "that day's week" and "page the month".
  // Not role="button": the block contains real buttons, and nesting interactive
  // roles is invalid. Keyboard users have the week view's own Today control.
  return (
    <div
      className="cursor-pointer"
      title="Go to this week"
      onClick={() => onPick(new Date())}
    >
      <div className="mb-2 flex items-center justify-between">
        <span className="text-xs font-bold uppercase tracking-wide text-ink-faint">
          {MONTH_NAMES[cursor.getMonth()]} {cursor.getFullYear()}
        </span>
        <span className="flex gap-1">
          <button
            type="button"
            aria-label="Previous month"
            className="cursor-pointer px-1 text-ink-muted"
            onClick={(e) => {
              e.stopPropagation()
              setCursor((c) => new Date(c.getFullYear(), c.getMonth() - 1, 1))
            }}
          >
            ‹
          </button>
          <button
            type="button"
            aria-label="Next month"
            className="cursor-pointer px-1 text-ink-muted"
            onClick={(e) => {
              e.stopPropagation()
              setCursor((c) => new Date(c.getFullYear(), c.getMonth() + 1, 1))
            }}
          >
            ›
          </button>
        </span>
      </div>

      <div className="grid grid-cols-7 gap-y-0.5 text-center">
        {DAY_INITIALS.map((d, i) => (
          <span key={i} className="text-[9px] text-ink-faint">
            {d}
          </span>
        ))}
        {days.map((day) => {
          const key = formatDate(day)
          const inMonth = day.getMonth() === cursor.getMonth()
          const inSelectedWeek = day >= selectedWeekStart && day <= weekEnd
          const isToday = key === todayKey
          return (
            <button
              key={key}
              type="button"
              className="mx-auto grid size-5 cursor-pointer place-items-center rounded-full text-[10px] tabular-nums"
              style={{
                background: isToday
                  ? 'var(--rose-deep)'
                  : inSelectedWeek
                    ? 'var(--pale)'
                    : 'transparent',
                color: isToday
                  ? 'var(--surface-raised)'
                  : inMonth
                    ? 'var(--ink)'
                    : 'var(--ink-faint)',
                fontWeight: isToday || inSelectedWeek ? 700 : 500,
              }}
              onClick={(e) => {
                e.stopPropagation()
                onPick(day)
              }}
            >
              {day.getDate()}
            </button>
          )
        })}
      </div>
    </div>
  )
}
