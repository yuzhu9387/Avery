import { describe, it, expect } from 'vitest'
import { ganttBar, barDays, clipBar, ganttWindow, durationLabel, timelineRange, timelineColumns, monthHeaders, groupSpan, withMinimumReach } from './gantt'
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

describe('barDays on long spans', () => {
  // The previous per-day loop, kept here as the reference.
  function reference(start: string, end: string, workingOnly: boolean): number {
    let count = 0
    const last = new Date(end + 'T00:00:00')
    for (let d = new Date(start + 'T00:00:00'); d <= last; d.setDate(d.getDate() + 1)) {
      if (!workingOnly || (d.getDay() !== 0 && d.getDay() !== 6)) count++
    }
    return Math.max(1, count)
  }
  it('matches a day-by-day count for every start weekday and length up to three weeks', () => {
    for (let startOffset = 0; startOffset < 7; startOffset++) {
      const start = new Date(2026, 11, 1 + startOffset)
      for (let len = 0; len < 22; len++) {
        const end = new Date(2026, 11, 1 + startOffset + len)
        const f = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
        for (const wd of [false, true]) {
          expect(barDays({ start: f(start), end: f(end) }, wd)).toBe(reference(f(start), f(end), wd))
        }
      }
    }
  })
  it('matches a day-by-day count across years, DST changes and a leap day', () => {
    for (const [s, e] of [['2024-02-20', '2028-03-05'], ['2026-03-01', '2029-11-30'], ['2025-12-31', '2027-01-01']]) {
      expect(barDays({ start: s, end: e }, false)).toBe(reference(s, e, false))
      expect(barDays({ start: s, end: e }, true)).toBe(reference(s, e, true))
    }
  })
  it('handles a span of centuries without looping', () => {
    const days = barDays({ start: '0002-12-25', end: '2026-12-01' }, false)
    const work = barDays({ start: '0002-12-25', end: '2026-12-01' }, true)
    expect(days).toBe(739_228)
    expect(work).toBeLessThan(days)
    expect(work).toBeGreaterThan(days * (5 / 7) - 5)
    expect(work).toBeLessThan(days * (5 / 7) + 5)
  })
})

describe('window clamping', () => {
  it('ganttWindow is today plus and minus two years', () => {
    expect(ganttWindow('2026-12-01')).toEqual({ from: '2024-12-01', to: '2028-12-01' })
  })
  it('range is clamped when a bar is far in the past', () => {
    expect(timelineRange([{ start: '0002-12-25', end: '0002-12-25' }], '2026-12-01')).toEqual({
      from: '2024-11-30',
      to: '2026-12-02',
    })
  })
  it('range is clamped when a bar is far in the future', () => {
    expect(timelineRange([{ start: '2026-12-05', end: '9999-12-31' }], '2026-12-01')).toEqual({
      from: '2026-11-30',
      to: '2028-12-02',
    })
  })
  it('range still expands to a bar inside the window', () => {
    expect(timelineRange([{ start: '2025-06-10', end: '2027-02-03' }], '2026-12-01')).toEqual({
      from: '2025-06-09',
      to: '2027-02-04',
    })
  })
  it('a bar crossing an edge is clipped and flagged', () => {
    const w = ganttWindow('2026-12-01')
    expect(clipBar({ start: '2020-01-01', end: '2025-01-01' }, w)).toEqual({ start: '2024-12-01', end: '2025-01-01', before: true, after: false })
    expect(clipBar({ start: '2027-01-01', end: '2031-01-01' }, w)).toEqual({ start: '2027-01-01', end: '2028-12-01', before: false, after: true })
    expect(clipBar({ start: '2020-01-01', end: '2031-01-01' }, w)).toEqual({ start: '2024-12-01', end: '2028-12-01', before: true, after: true })
  })
  it('a bar wholly outside is pinned to the nearest edge as one day', () => {
    const w = ganttWindow('2026-12-01')
    expect(clipBar({ start: '0002-12-25', end: '0002-12-25' }, w)).toEqual({ start: '2024-12-01', end: '2024-12-01', before: true, after: false })
    expect(clipBar({ start: '9999-01-01', end: '9999-01-05' }, w)).toEqual({ start: '2028-12-01', end: '2028-12-01', before: false, after: true })
  })
  it('a bar inside is untouched', () => {
    expect(clipBar({ start: '2026-12-01', end: '2026-12-03' }, ganttWindow('2026-12-01'))).toEqual({ start: '2026-12-01', end: '2026-12-03', before: false, after: false })
  })
  it('a clamped range keeps the column count bounded', () => {
    const range = timelineRange([{ start: '0002-12-25', end: '9999-12-31' }], '2026-12-01')
    expect(timelineColumns(range, 'days').length).toBeLessThan(1500)
  })
})

describe('withMinimumReach', () => {
  it('widens a short range to a month back and three months ahead on the days scale', () => {
    const range = timelineRange([{ start: '2026-12-03', end: '2026-12-05' }], '2026-12-01')
    expect(withMinimumReach(range, '2026-12-01', 'days')).toEqual({ from: '2026-11-01', to: '2027-03-01' })
  })
  it('reaches further on coarser scales, inside the window', () => {
    expect(withMinimumReach({ from: '2026-11-30', to: '2026-12-02' }, '2026-12-01', 'months')).toEqual({
      from: '2025-12-01',
      to: '2028-11-30',
    })
  })
  it('keeps a range that already reaches further', () => {
    const wide = { from: '2025-06-09', to: '2027-08-04' }
    expect(withMinimumReach(wide, '2026-12-01', 'days')).toEqual(wide)
  })
  it('stays wider than a wide screen at every scale', () => {
    for (const [scale, px] of [['days', 36], ['weeks', 96], ['months', 120]] as const) {
      const range = withMinimumReach({ from: '2026-11-30', to: '2026-12-02' }, '2026-12-01', scale)
      expect(timelineColumns(range, scale).length * px).toBeGreaterThan(2560)
    }
  })
})
