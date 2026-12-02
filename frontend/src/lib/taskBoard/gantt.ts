import type { Task } from '../../api/types'
import { addDays, formatDate, mondayOf, parseLocal } from '../datetime'
import { dueDate, startTime, type BoardContext } from './derive'

export interface GanttBar {
  start: string
  end: string
}
export interface DateRange {
  from: string
  to: string
}
export type GanttScale = 'days' | 'weeks' | 'months'
export interface TimelineColumn {
  key: string
  label: string
  start: string
  end: string
  weekend?: boolean
}
export interface MonthHeader {
  key: string
  label: string
  start: string
  end: string
}

const SHORT_MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
const LONG_MONTHS = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
]

/** Start is the first event's date when not after the due date; otherwise a one-day bar on the due date. */
export function ganttBar(task: Task, ctx: BoardContext): GanttBar | null {
  const end = dueDate(task, ctx)
  if (end === null) return null
  const st = startTime(task, ctx)
  const startDate = st === null ? null : st.slice(0, 10)
  return { start: startDate !== null && startDate <= end ? startDate : end, end }
}

/** Whole days since the epoch for a `YYYY-MM-DD`, in UTC so DST never enters and with
 *  the full year honoured (`Date.UTC` would map years 0-99 to 19xx). */
function dayNumber(date: string): number {
  const [y, m, d] = date.split('-').map(Number)
  const t = new Date(0)
  t.setUTCFullYear(y, m - 1, d)
  return Math.round(t.getTime() / 86_400_000)
}

/** Inclusive day count; with `workingDaysOnly` Sat/Sun are skipped (minimum 1).
 *  Arithmetic, not a per-day loop: whole weeks count 5, the remainder is walked. */
export function barDays(bar: GanttBar, workingDaysOnly: boolean): number {
  const first = dayNumber(bar.start)
  const total = dayNumber(bar.end) - first + 1
  if (total < 1) return 1
  if (!workingDaysOnly) return total
  // 1970-01-01 (day 0) was a Thursday (4).
  const startDow = (((first + 4) % 7) + 7) % 7
  let count = Math.floor(total / 7) * 5
  for (let i = 0, rem = total % 7; i < rem; i++) {
    const dow = (startDow + i) % 7
    if (dow !== 0 && dow !== 6) count++
  }
  return Math.max(1, count)
}

export function durationLabel(days: number): string {
  return days === 1 ? '1 day' : `${days} days`
}

/** How far from today the timeline may stretch, each way. A due date beyond it is
 *  clamped to the window's edge instead of growing the timeline. */
export const GANTT_WINDOW_YEARS = 2

/** Today plus/minus `GANTT_WINDOW_YEARS`: the outer limit of the timeline. */
export function ganttWindow(today: string): DateRange {
  const t = parseLocal(today)
  return {
    from: formatDate(new Date(t.getFullYear() - GANTT_WINDOW_YEARS, t.getMonth(), t.getDate())),
    to: formatDate(new Date(t.getFullYear() + GANTT_WINDOW_YEARS, t.getMonth(), t.getDate())),
  }
}

export interface ClippedBar extends GanttBar {
  /** The bar continues before the window's start. */
  before: boolean
  /** The bar continues after the window's end. */
  after: boolean
}

/** A bar limited to the window. A bar wholly outside is pinned to the nearest edge
 *  as a one-day bar, so its task stays findable. */
export function clipBar(bar: GanttBar, window: DateRange): ClippedBar {
  const clamp = (d: string) => (d < window.from ? window.from : d > window.to ? window.to : d)
  return {
    start: clamp(bar.start),
    end: clamp(bar.end),
    before: bar.start < window.from,
    after: bar.end > window.to,
  }
}

/** Covers every bar (clamped to the window around today) and today, plus one day of
 *  padding each side. */
export function timelineRange(bars: (GanttBar | null)[], today: string): DateRange {
  const window = ganttWindow(today)
  let from = today
  let to = today
  for (const b of bars) {
    if (b === null) continue
    const c = clipBar(b, window)
    if (c.start < from) from = c.start
    if (c.end > to) to = c.end
  }
  return {
    from: formatDate(addDays(parseLocal(from), -1)),
    to: formatDate(addDays(parseLocal(to), 1)),
  }
}

/** The least the timeline reaches either side of today, in days, per scale: enough
 *  that it is wider than a screen, so there is always room to scroll. */
export const MIN_REACH_DAYS: Record<GanttScale, { before: number; after: number }> = {
  days: { before: 30, after: 90 },
  weeks: { before: 91, after: 273 },
  months: { before: 365, after: 730 },
}

/** `range` widened to at least `MIN_REACH_DAYS` around today, inside the window. */
export function withMinimumReach(range: DateRange, today: string, scale: GanttScale): DateRange {
  const t = parseLocal(today)
  const window = ganttWindow(today)
  const lo = formatDate(addDays(t, -MIN_REACH_DAYS[scale].before))
  const hi = formatDate(addDays(t, MIN_REACH_DAYS[scale].after))
  const from = lo < window.from ? window.from : lo
  const to = hi > window.to ? window.to : hi
  return { from: range.from < from ? range.from : from, to: range.to > to ? range.to : to }
}

function monthStart(d: Date): Date {
  return new Date(d.getFullYear(), d.getMonth(), 1)
}
function monthEnd(d: Date): Date {
  return new Date(d.getFullYear(), d.getMonth() + 1, 0)
}
function nextMonth(d: Date): Date {
  return new Date(d.getFullYear(), d.getMonth() + 1, 1)
}

export function timelineColumns(range: DateRange, scale: GanttScale): TimelineColumn[] {
  const cols: TimelineColumn[] = []
  const to = parseLocal(range.to)
  if (scale === 'days') {
    for (let d = parseLocal(range.from); d <= to; d = addDays(d, 1)) {
      const s = formatDate(d)
      cols.push({ key: s, label: String(d.getDate()), start: s, end: s, weekend: d.getDay() === 0 || d.getDay() === 6 })
    }
  } else if (scale === 'weeks') {
    for (let d = mondayOf(parseLocal(range.from)); d <= to; d = addDays(d, 7)) {
      const s = formatDate(d)
      cols.push({ key: s, label: `${SHORT_MONTHS[d.getMonth()]} ${d.getDate()}`, start: s, end: formatDate(addDays(d, 6)) })
    }
  } else {
    for (let d = monthStart(parseLocal(range.from)); d <= to; d = nextMonth(d)) {
      const s = formatDate(d)
      cols.push({ key: s, label: SHORT_MONTHS[d.getMonth()], start: s, end: formatDate(monthEnd(d)) })
    }
  }
  return cols
}

/** One header per calendar month the range touches, clipped to the range. */
export function monthHeaders(range: DateRange): MonthHeader[] {
  const out: MonthHeader[] = []
  const to = parseLocal(range.to)
  for (let d = monthStart(parseLocal(range.from)); d <= to; d = nextMonth(d)) {
    const s = formatDate(d)
    const e = formatDate(monthEnd(d))
    out.push({
      key: s.slice(0, 7),
      label: `${LONG_MONTHS[d.getMonth()]} ${d.getFullYear()}`,
      start: s < range.from ? range.from : s,
      end: e > range.to ? range.to : e,
    })
  }
  return out
}

export function groupSpan(bars: (GanttBar | null)[]): GanttBar | null {
  const present = bars.filter((b): b is GanttBar => b !== null)
  if (present.length === 0) return null
  return {
    start: present.reduce((m, b) => (b.start < m ? b.start : m), present[0].start),
    end: present.reduce((m, b) => (b.end > m ? b.end : m), present[0].end),
  }
}
