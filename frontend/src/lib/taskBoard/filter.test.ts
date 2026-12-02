import { describe, expect, it } from 'vitest'
import type { FilterCondition, TaskField } from '../../api/types'
import { boardFields } from './fields'
import { applyFilters, applyStatus, isActiveCondition, operatorsFor } from './filter'
import { mkCtx, mkEvent, mkTask } from './helpers.testutil'

const customs: TaskField[] = (
  [
    [1, 'text'], [2, 'number'], [3, 'date'], [4, 'single_select'], [5, 'multi_select'], [6, 'checkbox'],
  ] as const
).map(([id, type]) => ({ id, name: `F${id}`, type, options: [], sort_order: id, hidden: false, created_at: '' }))
const fields = boardFields(customs)
const ctx = mkCtx('2026-12-01')
const ids = (ts: { id: number }[]) => ts.map((t) => t.id)
const run = (tasks: ReturnType<typeof mkTask>[], c: FilterCondition, cx = ctx) =>
  ids(applyFilters(tasks, [c], fields, cx))

describe('applyStatus', () => {
  const tasks = [
    mkTask({ id: 1, status: 'todo' }), mkTask({ id: 2, status: 'doing' }),
    mkTask({ id: 3, status: 'done' }), mkTask({ id: 4, status: 'archived' }),
  ]
  it('ongoing = todo + doing, completed = done', () => {
    expect(ids(applyStatus(tasks, 'ongoing'))).toEqual([1, 2])
    expect(ids(applyStatus(tasks, 'completed'))).toEqual([3])
  })
  it('applyStatus never returns archived tasks', () => {
    expect(ids(applyStatus(tasks, 'all'))).toEqual([1, 2, 3])
  })
})

describe('operatorsFor', () => {
  it('follows the spec table', () => {
    expect(operatorsFor('priority')).toEqual(['any_of', 'none_of'])
    expect(operatorsFor('checkbox')).toEqual(['checked', 'unchecked'])
    expect(operatorsFor('date')).toEqual(['is', 'before', 'after', 'empty', 'not_empty'])
    expect(operatorsFor('number')).toEqual(['eq', 'ne', 'gt', 'lt', 'empty', 'not_empty'])
    expect(operatorsFor('multi_select')).toContain('contains_none')
    expect(operatorsFor('text')).toContain('not_contains')
  })
})

describe('date filters', () => {
  const tasks = [
    mkTask({ id: 1, due_date: '2026-11-30' }),
    mkTask({ id: 2, due_date: '2026-12-01' }),
    mkTask({ id: 3, due_date: '2026-12-05' }),
    mkTask({ id: 4 }),
  ]
  const thisWeek = { kind: 'relative', value: 'this_week' }
  it('is/before/after use the resolved range', () => {
    expect(run(tasks, { field: 'due', op: 'is', value: thisWeek })).toEqual([1, 2, 3])
    expect(run(tasks, { field: 'due', op: 'before', value: { kind: 'relative', value: 'today' } })).toEqual([1])
    expect(run(tasks, { field: 'due', op: 'after', value: { kind: 'exact', date: '2026-12-01' } })).toEqual([3])
  })
  it('empty / not_empty', () => {
    expect(run(tasks, { field: 'due', op: 'empty' })).toEqual([4])
    expect(run(tasks, { field: 'due', op: 'not_empty' })).toEqual([1, 2, 3])
  })
  it('created_at compares by date part', () => {
    const ts = [
      mkTask({ id: 1, created_at: '2026-12-01T23:59:59' }),
      mkTask({ id: 2, created_at: '2026-12-02T00:00:00' }),
    ]
    expect(run(ts, { field: 'created', op: 'is', value: { kind: 'relative', value: 'today' } })).toEqual([1])
  })
  it('start uses the earliest event start date', () => {
    const cx = mkCtx('2026-12-01', [mkEvent(1, '2026-12-01T08:00:00', '2026-12-01T09:00:00')])
    const ts = [mkTask({ id: 1 }), mkTask({ id: 2 })]
    expect(run(ts, { field: 'start', op: 'is', value: { kind: 'relative', value: 'today' } }, cx)).toEqual([1])
    expect(run(ts, { field: 'start', op: 'empty' }, cx)).toEqual([2])
  })
  it('custom date field', () => {
    const ts = [mkTask({ id: 1, custom_fields: { '3': '2026-12-02' } }), mkTask({ id: 2 })]
    expect(run(ts, { field: 'cf:3', op: 'after', value: { kind: 'exact', date: '2026-12-01' } })).toEqual([1])
  })
})

describe('select-like filters', () => {
  it('category any_of matches tag_ids[0] only; empty means no tags', () => {
    const ts = [
      mkTask({ id: 1, tag_ids: [10, 20] }), mkTask({ id: 2, tag_ids: [20, 10] }), mkTask({ id: 3 }),
    ]
    expect(run(ts, { field: 'category', op: 'any_of', value: [10] })).toEqual([1])
    expect(run(ts, { field: 'category', op: 'none_of', value: [10] })).toEqual([2, 3])
    expect(run(ts, { field: 'category', op: 'empty' })).toEqual([3])
    expect(run(ts, { field: 'category', op: 'not_empty' })).toEqual([1, 2])
  })
  it('priority any_of / none_of', () => {
    const ts = [mkTask({ id: 1, priority: 'high' }), mkTask({ id: 2, priority: 'low' })]
    expect(run(ts, { field: 'priority', op: 'any_of', value: ['high'] })).toEqual([1])
    expect(run(ts, { field: 'priority', op: 'none_of', value: ['high'] })).toEqual([2])
  })
  it('single select uses option ids', () => {
    const ts = [mkTask({ id: 1, custom_fields: { '4': 'a' } }), mkTask({ id: 2, custom_fields: { '4': 'b' } }), mkTask({ id: 3 })]
    expect(run(ts, { field: 'cf:4', op: 'any_of', value: ['a'] })).toEqual([1])
    expect(run(ts, { field: 'cf:4', op: 'none_of', value: ['a'] })).toEqual([2, 3])
    expect(run(ts, { field: 'cf:4', op: 'empty' })).toEqual([3])
  })
  it('multi contains_any / contains_none / empty', () => {
    const ts = [
      mkTask({ id: 1, custom_fields: { '5': ['a', 'b'] } }),
      mkTask({ id: 2, custom_fields: { '5': ['c'] } }),
      mkTask({ id: 3, custom_fields: { '5': [] } }),
      mkTask({ id: 4 }),
    ]
    expect(run(ts, { field: 'cf:5', op: 'contains_any', value: ['b', 'c'] })).toEqual([1, 2])
    expect(run(ts, { field: 'cf:5', op: 'contains_none', value: ['b'] })).toEqual([2, 3, 4])
    expect(run(ts, { field: 'cf:5', op: 'empty' })).toEqual([3, 4])
    expect(run(ts, { field: 'cf:5', op: 'not_empty' })).toEqual([1, 2])
  })
})

describe('text, number, checkbox', () => {
  it('text contains is case-insensitive', () => {
    const ts = [mkTask({ id: 1, custom_fields: { '1': 'Hello World' } }), mkTask({ id: 2 })]
    expect(run(ts, { field: 'cf:1', op: 'contains', value: 'WORLD' })).toEqual([1])
    expect(run(ts, { field: 'cf:1', op: 'not_contains', value: 'world' })).toEqual([2])
    expect(run(ts, { field: 'cf:1', op: 'empty' })).toEqual([2])
  })
  it('number gt/lt ignore tasks without a value; empty/not_empty', () => {
    const ts = [
      mkTask({ id: 1, custom_fields: { '2': 5 } }), mkTask({ id: 2, custom_fields: { '2': 0 } }), mkTask({ id: 3 }),
    ]
    expect(run(ts, { field: 'cf:2', op: 'gt', value: -1 })).toEqual([1, 2])
    expect(run(ts, { field: 'cf:2', op: 'lt', value: 10 })).toEqual([1, 2])
    expect(run(ts, { field: 'cf:2', op: 'eq', value: 0 })).toEqual([2])
    expect(run(ts, { field: 'cf:2', op: 'empty' })).toEqual([3])
    expect(run(ts, { field: 'cf:2', op: 'not_empty' })).toEqual([1, 2])
  })
  it('estimate filters est_minutes', () => {
    const ts = [mkTask({ id: 1, est_minutes: 60 }), mkTask({ id: 2 })]
    expect(run(ts, { field: 'estimate', op: 'gt', value: 30 })).toEqual([1])
  })
  it('checkbox checked means value true, unchecked means absent', () => {
    const ts = [mkTask({ id: 1, custom_fields: { '6': true } }), mkTask({ id: 2 })]
    expect(run(ts, { field: 'cf:6', op: 'checked' })).toEqual([1])
    expect(run(ts, { field: 'cf:6', op: 'unchecked' })).toEqual([2])
  })
})

describe('combining', () => {
  it('conditions combine with AND; a condition on a removed field is ignored', () => {
    const ts = [
      mkTask({ id: 1, priority: 'high', due_date: '2026-12-01' }),
      mkTask({ id: 2, priority: 'high' }),
      mkTask({ id: 3, priority: 'low', due_date: '2026-12-01' }),
    ]
    const conds: FilterCondition[] = [
      { field: 'priority', op: 'any_of', value: ['high'] },
      { field: 'due', op: 'is', value: { kind: 'relative', value: 'today' } },
      { field: 'cf:99', op: 'checked' },
    ]
    expect(ids(applyFilters(ts, conds, fields, ctx))).toEqual([1])
  })
  it('incomplete conditions are ignored, not match-nothing', () => {
    const ts = [mkTask({ id: 1 }), mkTask({ id: 2 })]
    for (const c of [
      { field: 'priority', op: 'any_of' }, { field: 'priority', op: 'any_of', value: [] },
      { field: 'due', op: 'is' }, { field: 'due', op: 'is', value: { kind: 'relative', value: 'past_n_days' } },
      { field: 'estimate', op: 'gt' }, { field: 'cf:1', op: 'contains', value: '' },
      { field: 'priority', op: 'gt', value: 3 },
    ] as FilterCondition[]) {
      expect(run(ts, c)).toEqual([1, 2])
    }
  })
})

describe('isActiveCondition', () => {
  it('agrees with the engine: unknown field, bad operator or incomplete value is inactive', () => {
    const active = (c: FilterCondition) => isActiveCondition(c, fields, ctx)
    expect(active({ field: 'priority', op: 'any_of', value: ['high'] })).toBe(true)
    expect(active({ field: 'due', op: 'empty' })).toBe(true)
    expect(active({ field: 'due', op: 'is', value: { kind: 'relative', value: 'this_week' } })).toBe(true)
    expect(active({ field: 'cf:99', op: 'checked' })).toBe(false)
    expect(active({ field: 'priority', op: 'any_of', value: [] })).toBe(false)
    expect(active({ field: 'due', op: 'is' })).toBe(false)
    expect(active({ field: 'priority', op: 'gt', value: 3 })).toBe(false)
  })
})
