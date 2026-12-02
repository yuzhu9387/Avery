import { describe, expect, it } from 'vitest'

import type { RepeatSpec } from '../api/types'
import {
  addDaysIso,
  datesBetween,
  defaultSpec,
  describeRepeat,
  isoWeekday,
  matches,
  nextDates,
  specError,
  type Pattern,
} from './recurrence'

const P = (over: Partial<Pattern> = {}): Pattern => ({
  freq: 'daily',
  interval: 1,
  weekdays: [],
  month_day: null,
  until: null,
  starts_on: '2026-12-02',
  ...over,
})

describe('date arithmetic on ISO days', () => {
  it('knows weekdays (1 = Mon .. 7 = Sun)', () => {
    expect(isoWeekday('2026-12-02')).toBe(3)
    expect(isoWeekday('2026-12-06')).toBe(7)
    expect(isoWeekday('2026-12-07')).toBe(1)
  })

  it('adds days across months, years and leap days', () => {
    expect(addDaysIso('2026-12-31', 1)).toBe('2027-01-01')
    expect(addDaysIso('2028-02-28', 1)).toBe('2028-02-29')
    expect(addDaysIso('2027-03-01', -1)).toBe('2027-02-28')
  })
})

describe('datesBetween / matches (mirrors backend app/services/recurrence.py)', () => {
  it('daily every day', () => {
    expect(datesBetween(P(), '2026-12-01', '2026-12-06')).toEqual([
      '2026-12-02', '2026-12-03', '2026-12-04', '2026-12-05',
    ])
  })

  it('daily every three days, phase anchored on the start', () => {
    expect(datesBetween(P({ interval: 3 }), '2026-12-06', '2026-12-12')).toEqual(['2026-12-08', '2026-12-11'])
  })

  it('weekly on chosen weekdays', () => {
    expect(datesBetween(P({ freq: 'weekly', weekdays: [1, 3, 5] }), '2026-11-30', '2026-12-14')).toEqual([
      '2026-12-02', '2026-12-04', '2026-12-07', '2026-12-09', '2026-12-11',
    ])
  })

  it('weekly every two weeks counts from the start week Monday', () => {
    expect(datesBetween(P({ freq: 'weekly', interval: 2, weekdays: [1, 3] }), '2026-11-01', '2027-01-05')).toEqual([
      '2026-12-02', '2026-12-14', '2026-12-16', '2026-12-28', '2026-12-30',
    ])
  })

  it('monthly on the 31st skips short months', () => {
    const p = P({ freq: 'monthly', month_day: 31, starts_on: '2026-01-31' })
    expect(datesBetween(p, '2026-01-01', '2027-01-01')).toEqual([
      '2026-01-31', '2026-03-31', '2026-05-31', '2026-07-31', '2026-08-31', '2026-10-31', '2026-12-31',
    ])
  })

  it('monthly on the 29th: leap Februaries only', () => {
    const got = datesBetween(P({ freq: 'monthly', month_day: 29, starts_on: '2027-01-29' }), '2027-01-01', '2028-04-01')
    expect(got).not.toContain('2027-02-28')
    expect(got).toContain('2028-02-29')
    expect(got).toHaveLength(14)
  })

  it('monthly every two months', () => {
    const p = P({ freq: 'monthly', interval: 2, month_day: 15, starts_on: '2026-11-15' })
    expect(datesBetween(p, '2026-11-01', '2027-06-01')).toEqual(['2026-11-15', '2027-01-15', '2027-03-15', '2027-05-15'])
  })

  it('until is inclusive and the window half-open', () => {
    const p = P({ until: '2026-12-04' })
    expect(datesBetween(p, '2026-12-01', '2027-01-01')).toEqual(['2026-12-02', '2026-12-03', '2026-12-04'])
    expect(matches(p, '2026-12-04')).toBe(true)
    expect(matches(p, '2026-12-05')).toBe(false)
    expect(datesBetween(P(), '2026-12-03', '2026-12-03')).toEqual([])
  })

  it('never before the start', () => {
    expect(matches(P({ freq: 'weekly', weekdays: [1] }), '2026-11-30')).toBe(false)
    expect(matches(P({ freq: 'weekly', weekdays: [1] }), '2026-12-07')).toBe(true)
  })

  it('matches agrees with datesBetween day by day', () => {
    const patterns = [
      P(),
      P({ interval: 4 }),
      P({ freq: 'weekly', interval: 3, weekdays: [2, 6] }),
      P({ freq: 'monthly', month_day: 30, starts_on: '2026-01-30' }),
      P({ freq: 'monthly', interval: 5, month_day: 2, until: '2028-01-01' }),
    ]
    for (const p of patterns) {
      const listed = new Set(datesBetween(p, '2025-12-01', '2028-03-01'))
      for (let d = '2025-12-01'; d < '2028-03-01'; d = addDaysIso(d, 1)) {
        expect(matches(p, d)).toBe(listed.has(d))
      }
    }
  })

  it('nextDates takes the first n on or after a day', () => {
    expect(nextDates(P({ freq: 'weekly', weekdays: [5] }), '2026-12-05', 3)).toEqual([
      '2026-12-11', '2026-12-18', '2026-12-25',
    ])
    expect(nextDates(P({ until: '2026-12-03' }), '2026-12-01', 5)).toEqual(['2026-12-02', '2026-12-03'])
  })
})

describe('defaultSpec', () => {
  it('fills the weekday or month day from the item’s own date', () => {
    expect(defaultSpec('weekly', '2026-12-02')).toEqual({ freq: 'weekly', interval: 1, weekdays: [3], month_day: null, until: null })
    expect(defaultSpec('monthly', '2026-12-02')).toEqual({ freq: 'monthly', interval: 1, weekdays: [], month_day: 2, until: null })
    expect(defaultSpec('daily', '2026-12-02').weekdays).toEqual([])
  })
})

describe('describeRepeat', () => {
  const S = (over: Partial<RepeatSpec>): RepeatSpec => ({ freq: 'daily', interval: 1, weekdays: [], month_day: null, until: null, ...over })
  it('reads like a sentence', () => {
    expect(describeRepeat(S({}))).toBe('Every day')
    expect(describeRepeat(S({ interval: 3 }))).toBe('Every 3 days')
    expect(describeRepeat(S({ freq: 'weekly', weekdays: [3, 1] }))).toBe('Weekly on Mon, Wed')
    expect(describeRepeat(S({ freq: 'weekly', interval: 2, weekdays: [7] }))).toBe('Every 2 weeks on Sun')
    expect(describeRepeat(S({ freq: 'monthly', month_day: 15 }))).toBe('Monthly on day 15')
    expect(describeRepeat(S({ freq: 'monthly', interval: 3, month_day: 31 }))).toBe('Every 3 months on day 31')
    expect(describeRepeat(S({ until: '2026-12-31' }))).toBe('Every day, until Dec 31, 2026')
  })
})

describe('specError', () => {
  const S = (over: Partial<RepeatSpec>): RepeatSpec => ({ freq: 'weekly', interval: 1, weekdays: [1], month_day: null, until: null, ...over })
  it('names what is wrong, or null', () => {
    expect(specError(S({}), '2026-12-02')).toBeNull()
    expect(specError(S({ weekdays: [] }), '2026-12-02')).toMatch(/day/)
    expect(specError(S({ interval: 0 }), '2026-12-02')).toMatch(/every/i)
    expect(specError(S({ until: '2026-12-01' }), '2026-12-02')).toMatch(/end/i)
    expect(specError(S({ freq: 'monthly', month_day: 32 }), '2026-12-02')).toMatch(/day/)
  })
})
