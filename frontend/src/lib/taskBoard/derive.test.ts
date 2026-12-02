import { describe, expect, it } from 'vitest'
import { boardFields } from './fields'
import { dueDate, isOverdue, startTime } from './derive'
import { mkCtx, mkEvent, mkTask } from './helpers.testutil'
import type { TaskField } from '../../api/types'

describe('derive', () => {
  it('startTime is the earliest event start, null when unscheduled', () => {
    const ctx = mkCtx('2026-12-01', [
      mkEvent(1, '2026-12-03T10:00:00', '2026-12-03T11:00:00'),
      mkEvent(1, '2026-12-02T09:00:00', '2026-12-02T10:00:00'),
    ])
    expect(startTime(mkTask({ id: 1 }), ctx)).toBe('2026-12-02T09:00:00')
    expect(startTime(mkTask({ id: 2 }), ctx)).toBeNull()
  })

  it('dueDate falls back to the latest event end date', () => {
    const ctx = mkCtx('2026-12-01', [mkEvent(1, '2026-12-02T09:00:00', '2026-12-04T10:00:00')])
    expect(dueDate(mkTask({ id: 1 }), ctx)).toBe('2026-12-04')
    expect(dueDate(mkTask({ id: 1, due_date: '2026-12-09' }), ctx)).toBe('2026-12-09')
    expect(dueDate(mkTask({ id: 3 }), ctx)).toBeNull()
  })

  it('isOverdue needs a past due date and a not-done status', () => {
    const ctx = mkCtx('2026-12-01')
    expect(isOverdue(mkTask({ due_date: '2026-11-30' }), ctx)).toBe(true)
    expect(isOverdue(mkTask({ due_date: '2026-12-01' }), ctx)).toBe(false)
    expect(isOverdue(mkTask({ due_date: '2026-11-30', status: 'done' }), ctx)).toBe(false)
    expect(isOverdue(mkTask(), ctx)).toBe(false)
  })
})

describe('boardFields', () => {
  const cf = (id: number, sort_order: number, type: TaskField['type'], hidden = false): TaskField => ({
    id, name: `F${id}`, type, options: [], sort_order, hidden, created_at: '2026-11-01T00:00:00',
  })

  it('lists built-ins then visible custom fields by sort_order', () => {
    const f = boardFields([cf(5, 2, 'text'), cf(6, 1, 'single_select'), cf(7, 0, 'number', true)])
    expect(f.map((x) => x.key)).toEqual([
      'start', 'due', 'category', 'priority', 'estimate', 'created', 'completed', 'modified', 'id', 'cf:6', 'cf:5',
    ])
  })

  it('sets editable, sortable and groupable flags', () => {
    const f = Object.fromEntries(
      boardFields([cf(1, 0, 'multi_select'), cf(2, 1, 'single_select')]).map((x) => [x.key, x]),
    )
    expect(['due', 'priority', 'estimate', 'cf:1', 'cf:2'].every((k) => f[k].editable)).toBe(true)
    expect(['start', 'category', 'created', 'completed', 'modified', 'id'].some((k) => f[k].editable)).toBe(false)
    expect(['category', 'cf:1', 'id'].some((k) => f[k].sortable)).toBe(false)
    expect(f.due.sortable && f['cf:2'].sortable).toBe(true)
    expect(Object.values(f).filter((x) => x.groupable).map((x) => x.key)).toEqual([
      'start', 'due', 'category', 'priority', 'cf:2',
    ])
    expect(f['cf:2'].custom?.id).toBe(2)
  })
})
