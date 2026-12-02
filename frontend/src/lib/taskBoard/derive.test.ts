import { describe, expect, it } from 'vitest'
import { boardFields } from './fields'
import { dueDate, isPastDue, startTime } from './derive'
import { mkCtx, mkTask } from './helpers.testutil'
import type { TaskField } from '../../api/types'

describe('derive', () => {
  it('startTime is the planned day and time, a bare day when untimed, null when unscheduled', () => {
    expect(startTime(mkTask({ planned_date: '2026-12-02', planned_time: '09:00:00' }))).toBe('2026-12-02T09:00:00')
    expect(startTime(mkTask({ planned_date: '2026-12-02' }))).toBe('2026-12-02')
    expect(startTime(mkTask())).toBeNull()
  })

  it('dueDate is the task\'s own deadline, never derived from events', () => {
    expect(dueDate(mkTask({ due_date: '2026-12-09' }))).toBe('2026-12-09')
    expect(dueDate(mkTask({ planned_date: '2026-12-04' }))).toBeNull()
  })

  it('isPastDue needs a past due date and an unfinished status', () => {
    const ctx = mkCtx('2026-12-01')
    expect(isPastDue(mkTask({ due_date: '2026-11-30' }), ctx)).toBe(true)
    expect(isPastDue(mkTask({ due_date: '2026-12-01' }), ctx)).toBe(false)
    expect(isPastDue(mkTask({ due_date: '2026-11-30', status: 'done' }), ctx)).toBe(false)
    expect(isPastDue(mkTask({ due_date: '2026-11-30', status: 'archived' }), ctx)).toBe(false)
    expect(isPastDue(mkTask(), ctx)).toBe(false)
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
