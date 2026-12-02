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

/** Inclusive day count; with `workingDaysOnly` Sat/Sun are skipped (minimum 1). Calendar-day stepping, no hour maths (DST). */
export function barDays(bar: GanttBar, workingDaysOnly: boolean): number {
  let count = 0
  const last = parseLocal(bar.end)
  for (let d = parseLocal(bar.start); d <= last; d = addDays(d, 1)) {
    const dow = d.getDay()
    if (!workingDaysOnly || (dow !== 0 && dow !== 6)) count++
  }
  return Math.max(1, count)
}

export function durationLabel(days: number): string {
  return days === 1 ? '1 day' : `${days} days`
}

/** Covers every bar and today, plus one day of padding each side. */
export function timelineRange(bars: (GanttBar | null)[], today: string): DateRange {
  let from = today
  let to = today
  for (const b of bars) {
    if (b === null) continue
    if (b.start < from) from = b.start
    if (b.end > to) to = b.end
  }
  return {
    from: formatDate(addDays(parseLocal(from), -1)),
    to: formatDate(addDays(parseLocal(to), 1)),
  }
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
