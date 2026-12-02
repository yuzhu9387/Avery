import type { DateFilterValue } from '../../api/types'
import { addDays, formatDate, mondayOf, parseLocal } from '../datetime'

export interface DateRange {
  from: string
  to: string
}

/** True when the value has everything it needs (an exact date, or `n` for the N-day kinds). */
export function isCompleteDateValue(v: unknown): v is DateFilterValue {
  if (!v || typeof v !== 'object') return false
  const d = v as Partial<DateFilterValue> & { n?: unknown; date?: unknown; value?: unknown }
  if (d.kind === 'exact') return typeof d.date === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(d.date)
  if (d.kind === 'relative') {
    if (d.value === 'past_n_days' || d.value === 'next_n_days') {
      return typeof d.n === 'number' && Number.isInteger(d.n) && d.n >= 1 && d.n <= 365
    }
    return typeof d.value === 'string'
  }
  return false
}

/** Inclusive date range for a filter value, resolved against `today` (`YYYY-MM-DD`). */
export function resolveDateValue(v: DateFilterValue, today: string): DateRange {
  if (v.kind === 'exact') return { from: v.date, to: v.date }
  const t = parseLocal(today)
  const range = (a: Date, b: Date): DateRange => ({ from: formatDate(a), to: formatDate(b) })
  const day = (d: Date): DateRange => range(d, d)
  const week = (offset: number): DateRange => {
    const mon = addDays(mondayOf(t), 7 * offset)
    return range(mon, addDays(mon, 6))
  }
  const month = (offset: number): DateRange => {
    const first = new Date(t.getFullYear(), t.getMonth() + offset, 1)
    const last = new Date(t.getFullYear(), t.getMonth() + offset + 1, 0)
    return range(first, last)
  }
  const n = Math.min(365, Math.max(1, Math.trunc(v.n ?? 1)))
  switch (v.value) {
    case 'today':
      return day(t)
    case 'tomorrow':
      return day(addDays(t, 1))
    case 'yesterday':
      return day(addDays(t, -1))
    case 'this_week':
      return week(0)
    case 'last_week':
      return week(-1)
    case 'next_week':
      return week(1)
    case 'this_month':
      return month(0)
    case 'last_month':
      return month(-1)
    case 'next_month':
      return month(1)
    case 'past_n_days':
      return range(addDays(t, -(n - 1)), t)
    case 'next_n_days':
      return range(t, addDays(t, n - 1))
  }
}
