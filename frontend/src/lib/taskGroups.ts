import type { AveryEvent, Task } from '../api/types'
import { formatDate, parseLocal } from './datetime'

const MONTH_SHORT = [
  'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec',
]
const WEEKDAY_SHORT = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']

/** The `YYYY-MM-DD` of the latest of a set of events' `end_at`, or `null` when
 *  there are none — the fallback due date for a task whose own `due_date` is
 *  `null` but that has already been scheduled onto the calendar. */
export function latestEventEndDate(events: AveryEvent[]): string | null {
  if (events.length === 0) return null
  const latest = events.reduce((a, b) => (a.end_at > b.end_at ? a : b))
  return formatDate(parseLocal(latest.end_at))
}

/** A task's `due_date` when it has one; otherwise the latest end date among its own
 *  events (via `eventsByTask`, keyed by `task_id`), so a scheduled-but-undated task
 *  groups under a real date instead of always falling to "No due date"; `null` when
 *  neither is available (or no event lookup was given at all). */
export function effectiveDueDate(task: Task, eventsByTask: Map<number, AveryEvent[]> | undefined): string | null {
  if (task.due_date !== null) return task.due_date
  if (!eventsByTask) return null
  return latestEventEndDate(eventsByTask.get(task.id) ?? [])
}

/** `"Aug 12, Wed"` — deliberately not `toLocaleDateString`, whose weekday/month
 *  order and abbreviations vary by locale; this format is fixed regardless of the
 *  viewer's locale, matching the rest of the app's date labels (see `WeekPage`'s
 *  `rangeLabel`). */
export function formatDueDate(dueDate: string): string {
  const d = parseLocal(dueDate)
  return `${MONTH_SHORT[d.getMonth()]} ${d.getDate()}, ${WEEKDAY_SHORT[d.getDay()]}`
}

/** The earliest of a task's events that hasn't started yet (`start_at >= now`) —
 *  the one row of times worth showing next to a task name. Falls back to the most
 *  recently *started* past event when nothing is upcoming, so a task whose events
 *  already happened still shows something instead of a bare dash; `null` only when
 *  the task has no events at all. `now` is injected (a `formatLocal`-shaped string)
 *  so this stays pure and testable rather than reaching for `new Date()` itself. */
export function nextUpcomingEvent(events: AveryEvent[], now: string): AveryEvent | null {
  if (events.length === 0) return null
  const sorted = [...events].sort((a, b) => a.start_at.localeCompare(b.start_at))
  const upcoming = sorted.find((e) => e.start_at >= now)
  return upcoming ?? sorted[sorted.length - 1]
}
