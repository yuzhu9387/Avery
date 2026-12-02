import type { RepeatFreq, RepeatSpec } from '../api/types'

/**
 * Which days a repeat rule produces — the client's copy of the backend's
 * `app/services/recurrence.py` (keep the two in step). Days are ISO strings
 * ("YYYY-MM-DD") and the arithmetic is on whole UTC days, so no local timezone or
 * DST shift can move a date.
 *
 * - daily: every `interval` days from `starts_on`.
 * - weekly: on ISO `weekdays` (1 = Mon .. 7 = Sun), every `interval` weeks counted
 *   from the Monday of the start's week.
 * - monthly: on `month_day`, every `interval` months; a month without that day is
 *   skipped.
 * - Nothing before `starts_on`, nothing after `until` (inclusive).
 */
export interface Pattern extends RepeatSpec {
  starts_on: string
}

const DAY_MS = 86_400_000

function toDays(day: string): number {
  const [y, m, d] = day.split('-').map(Number)
  return Math.round(Date.UTC(y, m - 1, d) / DAY_MS)
}

function fromDays(n: number): string {
  const dt = new Date(n * DAY_MS)
  const pad = (v: number) => String(v).padStart(2, '0')
  return `${dt.getUTCFullYear()}-${pad(dt.getUTCMonth() + 1)}-${pad(dt.getUTCDate())}`
}

export function addDaysIso(day: string, n: number): string {
  return fromDays(toDays(day) + n)
}

/** 1 = Monday .. 7 = Sunday. */
export function isoWeekday(day: string): number {
  // Day 0 of the epoch (1970-01-01) was a Thursday (4).
  return ((((toDays(day) + 3) % 7) + 7) % 7) + 1
}

const mondayDays = (day: string) => toDays(day) - (isoWeekday(day) - 1)
const monthIndex = (day: string) => {
  const [y, m] = day.split('-').map(Number)
  return y * 12 + m - 1
}
const daysInMonth = (year: number, month0: number) => new Date(Date.UTC(year, month0 + 1, 0)).getUTCDate()

export function matches(p: Pattern, day: string): boolean {
  if (day < p.starts_on || (p.until !== null && day > p.until)) return false
  if (p.freq === 'daily') return (toDays(day) - toDays(p.starts_on)) % p.interval === 0
  if (p.freq === 'weekly') {
    const weeks = (mondayDays(day) - mondayDays(p.starts_on)) / 7
    return weeks % p.interval === 0 && p.weekdays.includes(isoWeekday(day))
  }
  const months = monthIndex(day) - monthIndex(p.starts_on)
  return months % p.interval === 0 && Number(day.slice(8, 10)) === p.month_day
}

/** Every day the pattern produces in [start, endExclusive), ascending. */
export function datesBetween(p: Pattern, start: string, endExclusive: string): string[] {
  const lo = start > p.starts_on ? start : p.starts_on
  let hi = endExclusive
  if (p.until !== null) {
    const afterUntil = addDaysIso(p.until, 1)
    if (afterUntil < hi) hi = afterUntil
  }
  if (lo >= hi) return []
  const out: string[] = []
  if (p.freq === 'daily') {
    const offset = toDays(lo) - toDays(p.starts_on)
    let n = toDays(p.starts_on) + Math.ceil(offset / p.interval) * p.interval
    for (; fromDays(n) < hi; n += p.interval) out.push(fromDays(n))
    return out
  }
  if (p.freq === 'weekly') {
    const anchor = mondayDays(p.starts_on)
    const days = [...new Set(p.weekdays)].sort((a, b) => a - b)
    for (let week = mondayDays(lo); fromDays(week) < hi; week += 7) {
      if (((week - anchor) / 7) % p.interval !== 0) continue
      for (const iso of days) {
        const d = fromDays(week + iso - 1)
        if (d >= lo && d < hi) out.push(d)
      }
    }
    return out
  }
  const anchor = monthIndex(p.starts_on)
  for (let index = monthIndex(lo); ; index++) {
    const year = Math.floor(index / 12)
    const month0 = index % 12
    const first = `${year}-${String(month0 + 1).padStart(2, '0')}-01`
    if (first >= hi) break
    if ((index - anchor) % p.interval !== 0 || p.month_day === null) continue
    if (p.month_day > daysInMonth(year, month0)) continue
    const d = `${year}-${String(month0 + 1).padStart(2, '0')}-${String(p.month_day).padStart(2, '0')}`
    if (d >= lo && d < hi) out.push(d)
  }
  return out
}

/** The first `n` days the pattern produces on or after `from`. */
export function nextDates(p: Pattern, from: string, n: number): string[] {
  const span = Math.max(400, p.interval * 31 * 4 + 62)
  return datesBetween(p, from, addDaysIso(from, span)).slice(0, n)
}

/** A fresh spec for `freq`, taking the weekday or day of month from `day`. */
export function defaultSpec(freq: RepeatFreq, day: string): RepeatSpec {
  return {
    freq,
    interval: 1,
    weekdays: freq === 'weekly' ? [isoWeekday(day)] : [],
    month_day: freq === 'monthly' ? Number(day.slice(8, 10)) : null,
    until: null,
  }
}

export const WEEKDAY_SHORT = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
const MONTH_SHORT = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

/** "Every 2 weeks on Mon, Wed, until Dec 31, 2026". Fixed English, like the rest of the UI copy. */
export function describeRepeat(spec: RepeatSpec): string {
  const n = spec.interval
  let text: string
  if (spec.freq === 'daily') text = n === 1 ? 'Every day' : `Every ${n} days`
  else if (spec.freq === 'weekly') {
    const days = [...spec.weekdays].sort((a, b) => a - b).map((d) => WEEKDAY_SHORT[d - 1]).join(', ')
    text = `${n === 1 ? 'Weekly' : `Every ${n} weeks`} on ${days}`
  } else text = `${n === 1 ? 'Monthly' : `Every ${n} months`} on day ${spec.month_day}`
  if (spec.until) {
    const [y, m, d] = spec.until.split('-').map(Number)
    text += `, until ${MONTH_SHORT[m - 1]} ${d}, ${y}`
  }
  return text
}

/** What is wrong with a spec for a series starting on `startsOn`, or null. */
export function specError(spec: RepeatSpec, startsOn: string): string | null {
  if (!Number.isInteger(spec.interval) || spec.interval < 1) return 'Repeat every 1 or more.'
  if (spec.freq === 'weekly' && spec.weekdays.length === 0) return 'Pick at least one day.'
  if (spec.freq === 'monthly' && (spec.month_day === null || spec.month_day < 1 || spec.month_day > 31))
    return 'Pick a day of the month (1–31).'
  if (spec.until !== null && spec.until < startsOn) return 'The end date is before the series starts.'
  return null
}
