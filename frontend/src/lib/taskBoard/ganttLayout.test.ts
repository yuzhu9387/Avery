import { describe, it, expect } from 'vitest'
import { timelineColumns } from './gantt'
import { barRect, barLabels, dayCenter, daySpan, flattenRows, initialScrollLeft, tableNaturalWidth, titleSide, COLUMN_WIDTH, TABLE_COLUMN_WIDTH, TABLE_TITLE_WIDTH } from './ganttLayout'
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
  it('keeps the duration inside and the title outside when the duration fits', () => {
    expect(barLabels('Write', '3 days', 500, false)).toEqual({ inside: '3 days', outside: 'Write' })
  })
  it('moves the duration outside, ahead of the title, on a bar too short for it', () => {
    expect(barLabels('Write', '1 day', 36, false)).toEqual({ inside: '', outside: '1 day · Write' })
    expect(barLabels('Write', '1 day', 20, false)).toEqual({ inside: '', outside: '1 day · Write' })
  })
  it('fit boundary: 5 chars need 5 * 6.5 + 16 = 48.5px', () => {
    expect(barLabels('T', '1 day', 48.5, false).inside).toBe('1 day')
    expect(barLabels('T', '1 day', 48, false).inside).toBe('')
  })
  it('timeline mode joins title and duration inside when they fit', () => {
    expect(barLabels('Write', '3 days', 500, true)).toEqual({ inside: 'Write · 3 days', outside: '' })
  })
  it('timeline mode falls back to duration inside, title outside', () => {
    expect(barLabels('Write the quarterly report', '3 days', 80, true)).toEqual({ inside: '3 days', outside: 'Write the quarterly report' })
  })
  it('timeline mode on a very short bar puts "Title · duration" outside', () => {
    expect(barLabels('Write', '1 day', 36, true)).toEqual({ inside: '', outside: 'Write · 1 day' })
  })
  it('flips the outside text to the left when there is no room on the right', () => {
    expect(titleSide(100, 1000, 'Write')).toBe('right')
    expect(titleSide(980, 1000, 'Write')).toBe('left')
  })
})

describe('tableNaturalWidth', () => {
  it('is the title column plus one per field', () => {
    expect(tableNaturalWidth(0)).toBe(TABLE_TITLE_WIDTH)
    expect(tableNaturalWidth(3)).toBe(TABLE_TITLE_WIDTH + 3 * TABLE_COLUMN_WIDTH)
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
