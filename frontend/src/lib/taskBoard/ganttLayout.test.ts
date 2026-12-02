import { describe, it, expect } from 'vitest'
import { timelineColumns } from './gantt'
import { barRect, barLabels, dayCenter, daySpan, flattenRows, initialScrollLeft, titleSide, COLUMN_WIDTH } from './ganttLayout'
import type { TaskGroup } from './group'
import { mkTask } from './helpers.testutil'

const range = { from: '2026-11-30', to: '2026-12-13' }

describe('daySpan / barRect', () => {
  it('days scale: one column per day', () => {
    const cols = timelineColumns(range, 'days')
    const w = COLUMN_WIDTH.days
    expect(daySpan(cols, '2026-12-02', 'days')).toEqual({ x: 2 * w, w })
    expect(barRect(cols, { start: '2026-12-01', end: '2026-12-03' }, 'days')).toEqual({ left: w, width: 3 * w })
    expect(dayCenter(cols, '2026-11-30', 'days')).toBe(w / 2)
  })
  it('weeks scale: positions by day fraction within the week', () => {
    const cols = timelineColumns(range, 'weeks')
    const w = COLUMN_WIDTH.weeks
    expect(daySpan(cols, '2026-12-02', 'weeks').x).toBeCloseTo((2 / 7) * w)
    expect(daySpan(cols, '2026-12-07', 'weeks').x).toBe(w)
    const r = barRect(cols, { start: '2026-11-30', end: '2026-12-06' }, 'weeks')
    expect(r.left).toBe(0)
    expect(r.width).toBeCloseTo(w)
  })
  it('months scale: fractions follow the month length', () => {
    const cols = timelineColumns({ from: '2026-11-30', to: '2026-12-31' }, 'months')
    const w = COLUMN_WIDTH.months
    expect(daySpan(cols, '2026-12-01', 'months').x).toBe(w)
    const r = barRect(cols, { start: '2026-12-01', end: '2026-12-31' }, 'months')
    expect(r.left).toBe(w)
    expect(r.width).toBeCloseTo(w)
  })
  it('clamps a date outside the columns', () => {
    const cols = timelineColumns(range, 'days')
    expect(daySpan(cols, '2020-01-01', 'days').x).toBe(0)
    expect(daySpan([], '2026-12-01', 'days').x).toBe(0)
  })
})

describe('initialScrollLeft', () => {
  it('puts the target a third in from the left, never negative', () => {
    expect(initialScrollLeft(900, 600)).toBe(700)
    expect(initialScrollLeft(100, 600)).toBe(0)
  })
})

describe('barLabels / titleSide', () => {
  it('outside timeline mode the bar shows the duration and the title is outside', () => {
    expect(barLabels('Write', '3 days', 500, false)).toEqual({ inside: '3 days', titleOutside: true })
  })
  it('timeline mode joins title and duration when they fit', () => {
    expect(barLabels('Write', '3 days', 500, true)).toEqual({ inside: 'Write · 3 days', titleOutside: false })
  })
  it('timeline mode puts the title outside on a narrow bar', () => {
    expect(barLabels('Write the quarterly report', '1 day', 36, true)).toEqual({ inside: '1 day', titleOutside: true })
  })
  it('flips the title to the left when there is no room on the right', () => {
    expect(titleSide(100, 1000, 'Write')).toBe('right')
    expect(titleSide(980, 1000, 'Write')).toBe('left')
  })
})

describe('flattenRows', () => {
  const g = (key: string, ids: number[]): TaskGroup => ({
    key,
    label: key,
    tasks: ids.map((id) => mkTask({ id })),
    drop: null,
  })
  it('emits a header then its tasks; a collapsed group keeps only its header', () => {
    const rows = flattenRows([g('a', [1, 2]), g('b', [3])], new Set(['b']))
    expect(rows.map((r) => (r.kind === 'group' ? `g:${r.group.key}` : `t:${r.task.id}`))).toEqual(['g:a', 't:1', 't:2', 'g:b'])
    expect(rows[3]).toMatchObject({ kind: 'group', collapsed: true })
  })
})
