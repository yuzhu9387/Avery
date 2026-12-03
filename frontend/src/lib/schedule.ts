import type { AveryEvent, Task } from '../api/types'
import { eventItem, monthTasksByDay, type CalendarItem } from './calendarItems'
import { addDays, formatDate, parseLocal } from './datetime'

/** How many days the Schedule view lists at a time, and how far ‹ › and "Show
 *  more" move. Four weeks reads as "what's coming" without an endless page. */
export const SCHEDULE_DAYS = 28

export interface ScheduleEntry {
  item: CalendarItem
  /** A task shown on today because it was planned for an earlier day: that day. */
  overdueFrom: string | null
}

export interface ScheduleDay {
  day: string
  entries: ScheduleEntry[]
}

/** The `YYYY-MM-DD` days from `start`, `count` of them. */
export function scheduleRange(start: string, count: number): string[] {
  const first = parseLocal(`${start}T00:00:00`)
  return Array.from({ length: count }, (_, i) => formatDate(addDays(first, i)))
}

/** All-day first, then by start time; at the same time an event before a task. */
function compare(a: ScheduleEntry, b: ScheduleEntry): number {
  return (
    Number(b.item.all_day) - Number(a.item.all_day) ||
    a.item.start_at.localeCompare(b.item.start_at) ||
    (a.item.kind === b.item.kind ? 0 : a.item.kind === 'event' ? -1 : 1) ||
    a.item.title.localeCompare(b.item.title)
  )
}

/**
 * The Schedule view's list: events and tasks day by day over `days`, like the
 * agenda in Google Calendar. Only days with something on them are listed, plus
 * today (so "nothing today" is said rather than skipped).
 *
 * Events sit on the day they start; one already running when the window opens
 * sits on its first day. Tasks are placed exactly as on the week and month views
 * (`monthTasksByDay`): timed and untimed on their day, overdue on today, finished
 * late on the day they were finished.
 */
export function scheduleDays({
  days,
  events,
  tasks,
  today,
}: {
  days: string[]
  events: AveryEvent[]
  tasks: Task[]
  today: string
}): ScheduleDay[] {
  if (days.length === 0) return []
  const first = days[0]
  const inRange = new Set(days)
  const byDay = new Map<string, ScheduleEntry[]>()
  const put = (day: string, entry: ScheduleEntry) => byDay.set(day, [...(byDay.get(day) ?? []), entry])

  for (const event of events) {
    const startDay = event.start_at.slice(0, 10)
    const day = startDay < first ? first : startDay
    if (inRange.has(day)) put(day, { item: eventItem(event), overdueFrom: null })
  }

  const taskById = new Map(tasks.map((t) => [t.id, t]))
  for (const [day, items] of monthTasksByDay(tasks, days, today)) {
    for (const item of items) {
      const planned = item.taskId !== null ? taskById.get(item.taskId)?.planned_date ?? null : null
      const overdueFrom = item.completed_at === null && planned !== null && planned < day ? planned : null
      put(day, { item, overdueFrom })
    }
  }

  return days
    .filter((day) => byDay.has(day) || day === today)
    .map((day) => ({ day, entries: (byDay.get(day) ?? []).sort(compare) }))
}
