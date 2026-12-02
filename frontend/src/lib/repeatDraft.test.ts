import { describe, expect, it } from 'vitest'

import type { AveryEvent, RepeatRule, RepeatSpec, Task } from '../api/types'
import {
  SCOPE_OPTIONS,
  canRepeatEvent,
  chooseFreq,
  eventSeriesEntry,
  taskSeriesEntry,
  needsScope,
  sameSpec,
  seriesLink,
  setInterval_,
  setMonthDay,
  setUntil,
  specFromRule,
  toggleWeekday,
} from './repeatDraft'

const DAY = '2026-12-02' // a Wednesday
const weekly: RepeatSpec = { freq: 'weekly', interval: 1, weekdays: [3], month_day: null, until: null }

describe('chooseFreq', () => {
  it('none clears the repeat', () => {
    expect(chooseFreq(weekly, 'none', DAY)).toBeNull()
  })
  it('a new frequency starts from the item’s own day, keeping the end date', () => {
    expect(chooseFreq({ ...weekly, until: '2027-01-01' }, 'monthly', DAY)).toEqual({
      freq: 'monthly', interval: 1, weekdays: [], month_day: 2, until: '2027-01-01',
    })
    expect(chooseFreq(null, 'weekly', DAY)).toEqual(weekly)
  })
  it('the same frequency leaves the spec as it is', () => {
    const custom = { ...weekly, interval: 3, weekdays: [1, 5] }
    expect(chooseFreq(custom, 'weekly', DAY)).toBe(custom)
  })
})

describe('toggleWeekday', () => {
  it('adds and removes, kept sorted', () => {
    expect(toggleWeekday(weekly, 1).weekdays).toEqual([1, 3])
    expect(toggleWeekday({ ...weekly, weekdays: [1, 3] }, 1).weekdays).toEqual([3])
  })
  it('never empties the set', () => {
    expect(toggleWeekday(weekly, 3).weekdays).toEqual([3])
  })
})

describe('setInterval_ / setMonthDay / setUntil', () => {
  it('clamps every N to 1..366, treating junk as 1', () => {
    expect(setInterval_(weekly, '4').interval).toBe(4)
    expect(setInterval_(weekly, '0').interval).toBe(1)
    expect(setInterval_(weekly, '').interval).toBe(1)
    expect(setInterval_(weekly, 'x').interval).toBe(1)
    expect(setInterval_(weekly, '2.7').interval).toBe(2)
    expect(setInterval_(weekly, '999').interval).toBe(366)
  })
  it('clamps the day of the month to 1..31', () => {
    const monthly: RepeatSpec = { ...weekly, freq: 'monthly', weekdays: [], month_day: 2 }
    expect(setMonthDay(monthly, '31').month_day).toBe(31)
    expect(setMonthDay(monthly, '40').month_day).toBe(31)
    expect(setMonthDay(monthly, '0').month_day).toBe(1)
  })
  it('an empty end date means never', () => {
    expect(setUntil(weekly, '2027-02-01').until).toBe('2027-02-01')
    expect(setUntil({ ...weekly, until: '2027-02-01' }, '').until).toBeNull()
  })
})

describe('specFromRule / sameSpec', () => {
  const rule: RepeatRule = {
    id: 4, kind: 'event', freq: 'weekly', interval: 2, weekdays: [5, 1], month_day: null,
    until: null, starts_on: '2026-11-30', reminder_offsets: [],
  }
  it('keeps only the spec fields', () => {
    expect(specFromRule(rule)).toEqual({ freq: 'weekly', interval: 2, weekdays: [5, 1], month_day: null, until: null })
    expect(specFromRule(null)).toBeNull()
  })
  it('compares weekday sets, not their order', () => {
    expect(sameSpec(specFromRule(rule), { freq: 'weekly', interval: 2, weekdays: [1, 5], month_day: null, until: null })).toBe(true)
    expect(sameSpec(specFromRule(rule), null)).toBe(false)
    expect(sameSpec(null, null)).toBe(true)
    expect(sameSpec(weekly, { ...weekly, until: '2027-01-01' })).toBe(false)
  })
})

describe('canRepeatEvent', () => {
  it('only events the user made', () => {
    expect(canRepeatEvent({ source: 'manual' })).toBe(true)
    expect(canRepeatEvent({ source: 'agent' })).toBe(true)
    expect(canRepeatEvent({ source: 'routine' })).toBe(false)
    expect(canRepeatEvent({ source: 'google' })).toBe(false)
    expect(canRepeatEvent({ source: 'lark' })).toBe(false)
  })
})

describe('needsScope', () => {
  it('asks only for edits a series can share', () => {
    expect(needsScope(true, { name: 'x' })).toBe(true)
    expect(needsScope(false, { name: 'x' })).toBe(false)
    // Status is always this occurrence's own; moving a day is "only this".
    expect(needsScope(true, { status: 'done' } as Partial<Task>)).toBe(false)
    expect(needsScope(true, { planned_date: '2026-12-09' })).toBe(false)
    expect(needsScope(true, { planned_date: null, planned_time: null })).toBe(false)
  })
})

describe('SCOPE_OPTIONS', () => {
  it('reads Only this / This and following / All', () => {
    expect(SCOPE_OPTIONS.map((o) => [o.scope, o.label])).toEqual([
      ['this', 'Only this'],
      ['following', 'This and following'],
      ['all', 'All'],
    ])
  })
})

describe('series entries', () => {
  it('maps a task occurrence', () => {
    const t = { id: 5, planned_date: '2026-12-03', planned_time: '08:30:00', status: 'done', repeat_index_date: '2026-12-03' } as Task
    expect(taskSeriesEntry(t)).toEqual({ id: 5, day: '2026-12-03', time: '08:30', done: true, href: '/?week=2026-11-30&focus=-5' })
    const untimed = { ...t, planned_time: null, status: 'todo' } as Task
    expect(taskSeriesEntry(untimed)).toMatchObject({ time: null, done: false })
  })
  it('maps an event occurrence', () => {
    const e = { id: 8, start_at: '2026-12-07T09:15:00', completed_at: null } as AveryEvent
    expect(eventSeriesEntry(e)).toEqual({ id: 8, day: '2026-12-07', time: '09:15', done: false, href: '/?week=2026-12-07&focus=8' })
  })
})

describe('seriesLink', () => {
  it('opens the week at that occurrence; a task item is focused by its negated id', () => {
    expect(seriesLink('event', 12, '2026-12-03')).toBe('/?week=2026-11-30&focus=12')
    expect(seriesLink('task', 12, '2026-12-06')).toBe('/?week=2026-11-30&focus=-12')
  })
})
