import { describe, expect, it } from 'vitest'
import type { DateFilterValue, RelativeDateValue } from '../../api/types'
import { isCompleteDateValue, resolveDateValue } from './dates'

const rel = (value: RelativeDateValue, n?: number): DateFilterValue => ({ kind: 'relative', value, n })

describe('resolveDateValue', () => {
  it('resolves every relative value against an injected today (Tuesday)', () => {
    const t = '2026-12-01'
    expect(resolveDateValue({ kind: 'exact', date: '2026-01-05' }, t)).toEqual({ from: '2026-01-05', to: '2026-01-05' })
    expect(resolveDateValue(rel('today'), t)).toEqual({ from: t, to: t })
    expect(resolveDateValue(rel('tomorrow'), t)).toEqual({ from: '2026-12-02', to: '2026-12-02' })
    expect(resolveDateValue(rel('yesterday'), t)).toEqual({ from: '2026-11-30', to: '2026-11-30' })
    expect(resolveDateValue(rel('this_week'), t)).toEqual({ from: '2026-11-30', to: '2026-12-06' })
    expect(resolveDateValue(rel('last_week'), t)).toEqual({ from: '2026-11-23', to: '2026-11-29' })
    expect(resolveDateValue(rel('next_week'), t)).toEqual({ from: '2026-12-07', to: '2026-12-13' })
    expect(resolveDateValue(rel('this_month'), t)).toEqual({ from: '2026-12-01', to: '2026-12-31' })
    expect(resolveDateValue(rel('last_month'), t)).toEqual({ from: '2026-11-01', to: '2026-11-30' })
    expect(resolveDateValue(rel('next_month'), t)).toEqual({ from: '2027-01-01', to: '2027-01-31' })
  })

  it('this_week on a Sunday is the Monday..Sunday ending that day', () => {
    expect(resolveDateValue(rel('this_week'), '2026-12-06')).toEqual({ from: '2026-11-30', to: '2026-12-06' })
  })

  it('handles month ends and leap February', () => {
    expect(resolveDateValue(rel('this_month'), '2028-02-29')).toEqual({ from: '2028-02-01', to: '2028-02-29' })
    expect(resolveDateValue(rel('next_month'), '2026-01-31')).toEqual({ from: '2026-02-01', to: '2026-02-28' })
    expect(resolveDateValue(rel('last_month'), '2026-03-31')).toEqual({ from: '2026-02-01', to: '2026-02-28' })
    expect(resolveDateValue(rel('next_month'), '2026-12-31')).toEqual({ from: '2027-01-01', to: '2027-01-31' })
  })

  it('past_n_days(7) on 2026-12-01 is 2026-11-25..2026-12-01', () => {
    expect(resolveDateValue(rel('past_n_days', 7), '2026-12-01')).toEqual({ from: '2026-11-25', to: '2026-12-01' })
  })

  it('next_n_days(7) is today..today+6', () => {
    expect(resolveDateValue(rel('next_n_days', 7), '2026-12-01')).toEqual({ from: '2026-12-01', to: '2026-12-07' })
  })

  it('isCompleteDateValue requires n for the N-day kinds', () => {
    expect(isCompleteDateValue(rel('past_n_days'))).toBe(false)
    expect(isCompleteDateValue(rel('past_n_days', 0))).toBe(false)
    expect(isCompleteDateValue(rel('next_n_days', 3))).toBe(true)
    expect(isCompleteDateValue(rel('today'))).toBe(true)
    expect(isCompleteDateValue({ kind: 'exact', date: '' })).toBe(false)
    expect(isCompleteDateValue(undefined)).toBe(false)
  })
})
