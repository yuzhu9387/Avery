import { describe, it, expect } from 'vitest'
import { ganttBar, barDays, durationLabel, timelineRange, timelineColumns, monthHeaders, groupSpan } from './gantt'
import { mkTask, mkEvent, mkCtx } from './helpers.testutil'

describe('ganttBar', () => {
  it('due only gives a one-day bar on the due date', () => {
    const t = mkTask({ due_date: '2026-12-04' })
    expect(ganttBar(t, mkCtx())).toEqual({ start: '2026-12-04', end: '2026-12-04' })
    expect(barDays({ start: '2026-12-04', end: '2026-12-04' }, false)).toBe(1)
  })
  it('start on or before due spans start..due', () => {
    const t = mkTask({ id: 5, due_date: '2026-12-04' })
    const ctx = mkCtx('2026-12-01', [mkEvent(5, '2026-12-02T09:00:00', '2026-12-02T10:00:00')])
    expect(ganttBar(t, ctx)).toEqual({ start: '2026-12-02', end: '2026-12-04' })
  })
  it('start after due falls back to a one-day bar on the due date', () => {
    const t = mkTask({ id: 5, due_date: '2026-12-02' })
    const ctx = mkCtx('2026-12-01', [mkEvent(5, '2026-12-05T09:00:00', '2026-12-05T10:00:00')])
    expect(ganttBar(t, ctx)).toEqual({ start: '2026-12-02', end: '2026-12-02' })
  })
  it('no due date gives no bar', () => {
    expect(ganttBar(mkTask(), mkCtx())).toBeNull()
  })
})

describe('barDays', () => {
  it('counts inclusively', () => {
    expect(barDays({ start: '2026-12-01', end: '2026-12-07' }, false)).toBe(7)
  })
  it('working days only skips weekends; Sat..Sun bar is still 1 day', () => {
    expect(barDays({ start: '2026-12-01', end: '2026-12-07' }, true)).toBe(5)
    expect(barDays({ start: '2026-12-05', end: '2026-12-06' }, true)).toBe(1)
  })
})

it('durationLabel singular and plural', () => {
  expect(durationLabel(1)).toBe('1 day')
  expect(durationLabel(3)).toBe('3 days')
})

describe('timeline', () => {
  it('range covers bars and today with one day of padding', () => {
    expect(timelineRange([{ start: '2026-12-03', end: '2026-12-05' }, null], '2026-12-01')).toEqual({
      from: '2026-11-30',
      to: '2026-12-06',
    })
  })
  it('range with no bars is centred on today', () => {
    expect(timelineRange([], '2026-12-01')).toEqual({ from: '2026-11-30', to: '2026-12-02' })
  })
  it('days scale marks weekends', () => {
    const cols = timelineColumns({ from: '2026-12-04', to: '2026-12-07' }, 'days')
    expect(cols.map((c) => [c.label, c.weekend])).toEqual([
      ['4', false],
      ['5', true],
      ['6', true],
      ['7', false],
    ])
  })
  it('weeks scale starts columns on Mondays', () => {
    const cols = timelineColumns({ from: '2026-12-02', to: '2026-12-09' }, 'weeks')
    expect(cols).toEqual([
      { key: '2026-11-30', label: 'Nov 30', start: '2026-11-30', end: '2026-12-06' },
      { key: '2026-12-07', label: 'Dec 7', start: '2026-12-07', end: '2026-12-13' },
    ])
  })
  it('months scale gives one column per calendar month', () => {
    const cols = timelineColumns({ from: '2026-11-28', to: '2027-01-02' }, 'months')
    expect(cols.map((c) => [c.label, c.start, c.end])).toEqual([
      ['Nov', '2026-11-01', '2026-11-30'],
      ['Dec', '2026-12-01', '2026-12-31'],
      ['Jan', '2027-01-01', '2027-01-31'],
    ])
  })
  it('monthHeaders clips to the range', () => {
    expect(monthHeaders({ from: '2026-11-28', to: '2026-12-03' })).toEqual([
      { key: '2026-11', label: 'November 2026', start: '2026-11-28', end: '2026-11-30' },
      { key: '2026-12', label: 'December 2026', start: '2026-12-01', end: '2026-12-03' },
    ])
  })
})

describe('groupSpan', () => {
  it('min start / max end, ignoring nulls', () => {
    expect(
      groupSpan([null, { start: '2026-12-03', end: '2026-12-04' }, { start: '2026-12-01', end: '2026-12-02' }]),
    ).toEqual({ start: '2026-12-01', end: '2026-12-04' })
  })
  it('null when no bars', () => {
    expect(groupSpan([null])).toBeNull()
  })
})
