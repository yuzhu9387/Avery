import type { AppNotification, Reminder } from '../api/types'
import { parseLocal } from './datetime'

/** The choices in a Reminders row, in minutes before the target's start. */
export const REMINDER_PRESETS = [
  { offset: 0, label: 'At start' },
  { offset: 5, label: '5 min before' },
  { offset: 15, label: '15 min before' },
  { offset: 30, label: '30 min before' },
  { offset: 60, label: '1 hour before' },
  { offset: 1440, label: '1 day before' },
] as const

export type ReminderPreset = (typeof REMINDER_PRESETS)[number]

/** Presets not already set on this target — two "15 min before" chips are noise. */
export function presetsAvailable(existing: Reminder[]): ReminderPreset[] {
  const used = new Set(existing.map((r) => r.offset_minutes).filter((m): m is number => m !== null))
  return REMINDER_PRESETS.filter((p) => !used.has(p.offset))
}

const plural = (n: number, unit: string) => `${n} ${unit}${n === 1 ? '' : 's'}`

/** "At start", "15 min before", "2 hours before", "1 day before": the largest
 *  whole unit, so an offset set by an agent (90 minutes) still reads naturally. */
export function offsetLabel(minutes: number): string {
  if (minutes === 0) return 'At start'
  if (minutes % 1440 === 0) return `${plural(minutes / 1440, 'day')} before`
  if (minutes % 60 === 0) return `${plural(minutes / 60, 'hour')} before`
  return `${minutes} min before`
}

const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
const pad = (n: number) => String(n).padStart(2, '0')

/** "Thu Dec 3, 10:00", or "Thu Dec 3" when untimed; '' for no time at all. */
export function formatWhen(localIso: string | null, timed: boolean): string {
  if (!localIso) return ''
  const d = parseLocal(localIso)
  const day = `${WEEKDAYS[d.getDay()]} ${MONTHS[d.getMonth()]} ${d.getDate()}`
  return timed ? `${day}, ${pad(d.getHours())}:${pad(d.getMinutes())}` : day
}

/** A chip's text: the offset for a relative reminder, the time for a fixed one. */
export function reminderLabel(r: Reminder): string {
  return r.offset_minutes !== null ? offsetLabel(r.offset_minutes) : formatWhen(r.remind_at, true)
}

const MINUTE = 60_000
const HOUR = 60 * MINUTE
const DAY = 24 * HOUR

/** Whole calendar days from `now` to `at` (DST-proof: counted on UTC dates). */
function dayDiff(at: Date, now: Date): number {
  const a = Date.UTC(at.getFullYear(), at.getMonth(), at.getDate())
  const b = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate())
  return Math.round((a - b) / DAY)
}

/** "now", "in 15 min", "2h ago", "in 3d". An untimed target speaks in days:
 *  "today", "tomorrow", "yesterday", "in 4d", "4d ago". */
export function relativeLabel(at: Date, now: Date, timed = true): string {
  if (!timed) {
    const days = dayDiff(at, now)
    if (days === 0) return 'today'
    if (days === 1) return 'tomorrow'
    if (days === -1) return 'yesterday'
    return days > 0 ? `in ${days}d` : `${-days}d ago`
  }
  const diff = at.getTime() - now.getTime()
  const abs = Math.abs(diff)
  if (abs < MINUTE) return 'now'
  let text: string
  if (abs < HOUR) text = `${Math.min(59, Math.round(abs / MINUTE))} min`
  else if (abs < DAY) text = `${Math.floor(abs / HOUR)}h`
  else text = `${Math.floor(abs / DAY)}d`
  return diff > 0 ? `in ${text}` : `${text} ago`
}

/** Relative to the target's start ("the meeting is in 15 min"); a task with no
 *  planned day has none, so it falls back to when the reminder was delivered. */
export function notificationRelative(n: AppNotification, now: Date): string {
  if (n.target.start_at) return relativeLabel(parseLocal(n.target.start_at), now, n.target.timed)
  return relativeLabel(parseLocal(n.sent_at), now)
}

export function notificationHref(n: AppNotification): string {
  return n.target.kind === 'event' ? `/events/${n.target.id}` : `/tasks/${n.target.id}`
}

export function unreadCount(ns: AppNotification[]): number {
  return ns.filter((n) => n.read_at === null).length
}

/** '' hides the badge; more than nine reads as "9+". */
export function badgeLabel(count: number): string {
  if (count <= 0) return ''
  return count > 9 ? '9+' : String(count)
}
