import { formatMinutes } from '../datetime'
import { formatDueDate } from '../taskGroups'

/** "Nov 1, Sun" for a `YYYY-MM-DD` date. */
export const formatDay = formatDueDate

/** A naive local timestamp as "Nov 1, Sun 09:00". */
export function formatStamp(value: string): string {
  // A bare date (an untimed planned task) has no time part to show.
  return `${formatDueDate(value.slice(0, 10))} ${value.slice(11, 16)}`.trimEnd()
}

/** An estimate in minutes as "1h 30m"; an em dash when unset. */
export function formatEstimate(minutes: number | null): string {
  return minutes === null ? '—' : formatMinutes(minutes)
}

/** "Nov 25" for a `YYYY-MM-DD` date: the short form used on Kanban cards. */
export function formatShortDay(date: string): string {
  return formatDueDate(date).split(',')[0]
}
