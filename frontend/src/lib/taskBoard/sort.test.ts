import { describe, expect, it } from 'vitest'
import type { TaskField } from '../../api/types'
import { boardFields } from './fields'
import { sortTasks } from './sort'
import { mkCtx, mkTask } from './helpers.testutil'

const sel: TaskField = {
  id: 7,
  name: 'Stage',
  type: 'single_select',
  options: [
    { id: 'b', name: 'B', color: 0, hidden: false },
    { id: 'a', name: 'A', color: 1, hidden: false },
  ],
  sort_order: 0,
  hidden: false,
  created_at: '2026-01-01T00:00:00',
}
const chk: TaskField = { ...sel, id: 8, name: 'Done?', type: 'checkbox', options: [] }
const fields = boardFields([sel, chk])
const ctx = mkCtx()
const ids = (ts: { id: number }[]) => ts.map((t) => t.id)

describe('sortTasks', () => {
  it('custom sort follows sort_order, ties by id', () => {
    const ts = [mkTask({ id: 3, sort_order: 2 }), mkTask({ id: 2, sort_order: 1 }), mkTask({ id: 1, sort_order: 1 })]
    expect(ids(sortTasks(ts, { key: 'custom', dir: 'asc' }, fields, ctx))).toEqual([1, 2, 3])
  })

  it('empties sort last ascending and descending', () => {
    const ts = [
      mkTask({ id: 1, due_date: null }),
      mkTask({ id: 2, due_date: '2026-12-05' }),
      mkTask({ id: 3, due_date: '2026-12-02' }),
    ]
    expect(ids(sortTasks(ts, { key: 'due', dir: 'asc' }, fields, ctx))).toEqual([3, 2, 1])
    expect(ids(sortTasks(ts, { key: 'due', dir: 'desc' }, fields, ctx))).toEqual([2, 3, 1])
  })

  it('priority ascending is low, normal, high', () => {
    const ts = [
      mkTask({ id: 1, priority: 'high' }),
      mkTask({ id: 2, priority: 'low' }),
      mkTask({ id: 3, priority: 'normal' }),
    ]
    expect(ids(sortTasks(ts, { key: 'priority', dir: 'asc' }, fields, ctx))).toEqual([2, 3, 1])
  })

  it('single select sorts by option order', () => {
    const ts = [
      mkTask({ id: 1, custom_fields: { '7': 'a' } }),
      mkTask({ id: 2, custom_fields: { '7': 'b' } }),
      mkTask({ id: 3 }),
    ]
    expect(ids(sortTasks(ts, { key: 'cf:7', dir: 'asc' }, fields, ctx))).toEqual([2, 1, 3])
  })

  it('checkbox: checked > unchecked', () => {
    const ts = [mkTask({ id: 1 }), mkTask({ id: 2, custom_fields: { '8': true } })]
    expect(ids(sortTasks(ts, { key: 'cf:8', dir: 'asc' }, fields, ctx))).toEqual([1, 2])
    expect(ids(sortTasks(ts, { key: 'cf:8', dir: 'desc' }, fields, ctx))).toEqual([2, 1])
  })

  it('ties fall back to (sort_order, id) in both directions; start uses the planned time', () => {
    const ts = [
      mkTask({ id: 1, sort_order: 2, planned_date: '2026-12-03', planned_time: '09:00:00' }),
      mkTask({ id: 2, sort_order: 1 }),
      mkTask({ id: 3, sort_order: 0 }),
    ]
    const c = mkCtx('2026-12-01')
    expect(ids(sortTasks(ts, { key: 'start', dir: 'asc' }, fields, c))).toEqual([1, 3, 2])
    expect(ids(sortTasks(ts, { key: 'id', dir: 'desc' }, fields, c))).toEqual([3, 2, 1])
    expect(ids(sortTasks(ts, { key: 'estimate', dir: 'desc' }, fields, c))).toEqual([3, 2, 1])
  })

  it('does not mutate its input', () => {
    const ts = [mkTask({ id: 2, sort_order: 2 }), mkTask({ id: 1, sort_order: 1 })]
    sortTasks(ts, { key: 'custom', dir: 'asc' }, fields, ctx)
    expect(ids(ts)).toEqual([2, 1])
  })
})
