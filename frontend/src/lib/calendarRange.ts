import type { AveryEvent, Task } from '../api/types'
import { addDays, formatDate, mondayOf, parseLocal } from './datetime'

/** How many days the time grid shows: the day view, the 3-day view (the phone's
 *  default), or the week. The month view is its own page, not a span. */
export type Span = 1 | 3 | 7

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

export function parseSpan(raw: string | null): Span | null {
  return raw === '1' ? 1 : raw === '3' ? 3 : raw === '7' ? 7 : null
}

const startOfDay = (day: Date) => new Date(day.getFullYear(), day.getMonth(), day.getDate())

/** A `YYYY-MM-DD` param as a local date, or null when missing or unparseable —
 *  `?week=garbage` must not turn into an Invalid Date in every query key. */
function dateParam(raw: string | null): Date | null {
  if (!raw || !/^\d{4}-\d{2}-\d{2}$/.test(raw)) return null
  const parsed = parseLocal(raw)
  return Number.isNaN(parsed.getTime()) ? null : parsed
}

/**
 * The first day on screen. The week view keeps reading `?week` (every existing link
 * says only that) and snaps to its Monday. The day and 3-day views read `?date`; a
 * bare `?week` — a panel closing, an old link — starts on today when today is in
 * that week, so the phone opens on today rather than on a Monday in the past.
 */
export function visibleStart(
  span: Span,
  p: { date: string | null; week: string | null; today: Date },
): Date {
  const date = dateParam(p.date)
  const week = dateParam(p.week)
  if (span === 7) return mondayOf(week ?? date ?? p.today)
  if (date) return startOfDay(date)
  if (week) {
    const monday = mondayOf(week)
    const today = startOfDay(p.today)
    const inWeek = today >= monday && today < addDays(monday, 7)
    return inWeek ? today : monday
  }
  return startOfDay(p.today)
}

export function visibleDays(start: Date, span: Span): Date[] {
  return Array.from({ length: span }, (_, i) => addDays(start, i))
}

/** ‹ and ›: a whole view at a time. */
export function stepStart(start: Date, span: Span, dir: -1 | 1): Date {
  if (span === 7) return addDays(mondayOf(start), 7 * dir)
  return addDays(start, span * dir)
}

export function todayStart(span: Span, today: Date): Date {
  return span === 7 ? mondayOf(today) : startOfDay(today)
}

/** The Mondays whose `/weeks/{monday}` payloads together cover the range. */
export function weeksCovering(start: Date, span: Span): Date[] {
  const seen = new Map<string, Date>()
  for (const day of visibleDays(start, span)) {
    const monday = mondayOf(day)
    seen.set(formatDate(monday), monday)
  }
  return [...seen.values()]
}

/** Where the view should start so `day` is on screen, or null when it already is. */
export function startShowing(day: Date, start: Date, span: Span): Date | null {
  const key = formatDate(day)
  if (visibleDays(start, span).some((d) => formatDate(d) === key)) return null
  return span === 7 ? mondayOf(day) : startOfDay(day)
}

/** The phone's title: "Dec 2026", "Nov – Dec 2026", "Dec 2026 – Jan 2027". */
export function rangeTitle(start: Date, span: Span): string {
  const end = addDays(start, span - 1)
  const first = MONTHS[start.getMonth()]
  const last = MONTHS[end.getMonth()]
  if (start.getFullYear() !== end.getFullYear()) {
    return `${first} ${start.getFullYear()} – ${last} ${end.getFullYear()}`
  }
  if (start.getMonth() !== end.getMonth()) return `${first} – ${last} ${end.getFullYear()}`
  return `${first} ${start.getFullYear()}`
}

const LATEST_DEFAULT_MINUTES = 23 * 60
const MORNING_MINUTES = 9 * 60

/** Where the floating "+" proposes a new item: the next whole hour today when today
 *  is on screen (never past 23:00), otherwise 9:00 on the first day shown. */
export function defaultCreateSlot(days: Date[], now: Date): { day: Date; minutes: number } {
  const todayKey = formatDate(now)
  const today = days.find((day) => formatDate(day) === todayKey)
  if (today) {
    const nextHour = (now.getHours() + 1) * 60
    return { day: startOfDay(today), minutes: Math.min(nextHour, LATEST_DEFAULT_MINUTES) }
  }
  return { day: startOfDay(days[0]), minutes: MORNING_MINUTES }
}

/** A link that lands on `day`: its week for the week view, the day itself for the
 *  day and 3-day views. */
export function dayLink(day: Date): string {
  return `/?week=${formatDate(mondayOf(day))}&date=${formatDate(day)}`
}

/** Joins the week payloads a range spans. An event crossing Sunday midnight, or a
 *  task one week carries as overdue, comes back in both — keep the first. */
export function mergeWeekPayloads(
  payloads: { events: AveryEvent[]; tasks: Task[] }[],
): { events: AveryEvent[]; tasks: Task[] } {
  const events = new Map<number, AveryEvent>()
  const tasks = new Map<number, Task>()
  for (const payload of payloads) {
    for (const event of payload.events) if (!events.has(event.id)) events.set(event.id, event)
    for (const task of payload.tasks) if (!tasks.has(task.id)) tasks.set(task.id, task)
  }
  return { events: [...events.values()], tasks: [...tasks.values()] }
}

/**
 * The window to mirror from Google / Lark for what is on screen: the whole week (or
 * weeks) the visible days fall in, never just the days. Stepping a 1- or 3-day view
 * through one week then keeps the same window, so it syncs once per week reached
 * rather than on every ‹ ›. A 3-day view straddling a Sunday covers both weeks.
 * `end` is exclusive (the Monday after), as `weekRange` has it.
 */
export function syncWindow(start: Date, span: Span): { start: string; end: string } {
  const first = mondayOf(start)
  const lastDay = addDays(startOfDay(start), span - 1)
  const end = addDays(mondayOf(lastDay), 7)
  return { start: `${formatDate(first)}T00:00:00`, end: `${formatDate(end)}T00:00:00` }
}
