import type { AveryEvent, RepeatFreq, RepeatRule, RepeatSpec, SeriesScope, Task } from '../api/types'
import { addDaysIso, defaultSpec, isoWeekday } from './recurrence'

/** The Repeat row's frequency picker: None or a frequency. */
export type RepeatChoice = 'none' | RepeatFreq

/** Picking a frequency: None clears the repeat; a different frequency starts
 *  fresh from the item's own day (keeping any end date); the same one is a no-op. */
export function chooseFreq(spec: RepeatSpec | null, choice: RepeatChoice, day: string): RepeatSpec | null {
  if (choice === 'none') return null
  if (spec && spec.freq === choice) return spec
  return { ...defaultSpec(choice, day), until: spec?.until ?? null }
}

/** Toggle a weekday (1 = Mon .. 7 = Sun); the last one left can't be removed. */
export function toggleWeekday(spec: RepeatSpec, iso: number): RepeatSpec {
  const has = spec.weekdays.includes(iso)
  if (has && spec.weekdays.length === 1) return spec
  const weekdays = has ? spec.weekdays.filter((d) => d !== iso) : [...spec.weekdays, iso]
  return { ...spec, weekdays: weekdays.sort((a, b) => a - b) }
}

const clampInt = (raw: string, lo: number, hi: number) => {
  const n = Math.floor(Number(raw))
  if (!Number.isFinite(n) || raw.trim() === '') return lo
  return Math.min(hi, Math.max(lo, n))
}

/** "Every N": a whole number from 1 to 366 (junk reads as 1). */
export function setInterval_(spec: RepeatSpec, raw: string): RepeatSpec {
  return { ...spec, interval: clampInt(raw, 1, 366) }
}

export function setMonthDay(spec: RepeatSpec, raw: string): RepeatSpec {
  return { ...spec, month_day: clampInt(raw, 1, 31) }
}

/** An empty date input means "never ends". */
export function setUntil(spec: RepeatSpec, raw: string): RepeatSpec {
  return { ...spec, until: raw || null }
}

export function specFromRule(rule: RepeatRule | null | undefined): RepeatSpec | null {
  if (!rule) return null
  return { freq: rule.freq, interval: rule.interval, weekdays: rule.weekdays, month_day: rule.month_day, until: rule.until }
}

export function sameSpec(a: RepeatSpec | null, b: RepeatSpec | null): boolean {
  if (a === null || b === null) return a === b
  const days = (s: RepeatSpec) => [...s.weekdays].sort((x, y) => x - y).join(',')
  return (
    a.freq === b.freq &&
    a.interval === b.interval &&
    days(a) === days(b) &&
    a.month_day === b.month_day &&
    a.until === b.until
  )
}

/** Only events the user made repeat; the routine and synced calendars own theirs. */
export function canRepeatEvent(event: Pick<AveryEvent, 'source'>): boolean {
  return event.source === 'manual' || event.source === 'agent'
}

/** Whether an edit to a series occurrence should ask how far it reaches. A status
 *  change is always the occurrence's own, and moving it to another day can only be
 *  "only this" — neither asks. */
export function needsScope(inSeries: boolean, body: Partial<Task> | Partial<AveryEvent>): boolean {
  if (!inSeries) return false
  const keys = Object.keys(body)
  if (keys.includes('planned_date')) return false
  return keys.some((k) => k !== 'status')
}

export const SCOPE_OPTIONS: { scope: SeriesScope; label: string }[] = [
  { scope: 'this', label: 'Only this' },
  { scope: 'following', label: 'This and following' },
  { scope: 'all', label: 'All' },
]

/** The week view at an occurrence. Calendar items for tasks carry the negated task
 *  id, so that is what `focus` names for a task. */
export function seriesLink(kind: 'event' | 'task', id: number, day: string): string {
  const monday = addDaysIso(day, 1 - isoWeekday(day))
  return `/?week=${monday}&focus=${kind === 'task' ? -id : id}`
}

/** One row of a detail page's Upcoming / Past lists. */
export interface SeriesEntry {
  id: number
  /** "YYYY-MM-DD" */
  day: string
  /** "HH:MM", or null for an untimed task. */
  time: string | null
  done: boolean
  href: string
}

export function taskSeriesEntry(task: Task): SeriesEntry {
  const day = task.planned_date ?? task.repeat_index_date ?? ''
  return {
    id: task.id,
    day,
    time: task.planned_time ? task.planned_time.slice(0, 5) : null,
    done: task.status === 'done',
    href: seriesLink('task', task.id, day),
  }
}

export function eventSeriesEntry(event: AveryEvent): SeriesEntry {
  const day = event.start_at.slice(0, 10)
  return {
    id: event.id,
    day,
    time: event.start_at.slice(11, 16),
    done: event.completed_at !== null,
    href: seriesLink('event', event.id, day),
  }
}
