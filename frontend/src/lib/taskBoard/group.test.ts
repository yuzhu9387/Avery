import { describe, expect, it } from 'vitest'
import type { Tag, TaskField } from '../../api/types'
import type { updateTask } from '../../api/tasks'
import { boardFields } from './fields'
import { dropPatch, groupTasks, visibleGroups } from './group'
import { mkCtx, mkEvent, mkTask } from './helpers.testutil'

const tag = (id: number, over: Partial<Tag> = {}): Tag => ({
  id,
  name: `T${id}`,
  color: '#aabbcc',
  icon: null,
  sort_order: id,
  archived: false,
  ...over,
})
const sel: TaskField = {
  id: 7,
  name: 'Stage',
  type: 'single_select',
  options: [
    { id: 'a', name: 'A', color: 2, hidden: false },
    { id: 'b', name: 'B', color: 3, hidden: false },
    { id: 'h', name: 'Old', color: 4, hidden: true },
    { id: 'h2', name: 'Unused', color: 4, hidden: true },
  ],
  sort_order: 0,
  hidden: false,
  created_at: '2026-01-01T00:00:00',
}
const fields = boardFields([sel])
const ctx = mkCtx('2026-12-02') // Wednesday
const base = { tags: [tag(2), tag(1), tag(3, { archived: true }), tag(4, { archived: true })], fields, ctx }
const keys = (gs: { key: string }[]) => gs.map((g) => g.key)

describe('visibleGroups', () => {
  const gs = groupTasks([mkTask({ id: 1, tag_ids: [2] }), mkTask({ id: 2 })], 'category', base)
  it('keeps empty groups when no filter is applied, so tasks can be added or dropped there', () => {
    expect(keys(visibleGroups(gs, false))).toEqual(['tag:1', 'tag:2', 'uncategorised'])
  })
  it('hides groups with no tasks while a filter is applied', () => {
    expect(keys(visibleGroups(gs, true))).toEqual(['tag:2', 'uncategorised'])
  })
  it('hides every group when the filter matches nothing', () => {
    expect(visibleGroups(groupTasks([], 'category', base), true)).toEqual([])
  })
})

describe('groupTasks', () => {
  it('category groups include empty categories, uncategorised last', () => {
    const gs = groupTasks([mkTask({ id: 1, tag_ids: [2] }), mkTask({ id: 2 })], 'category', base)
    expect(keys(gs)).toEqual(['tag:1', 'tag:2', 'uncategorised'])
    expect(gs[0].tasks).toEqual([])
    expect(gs[1].tasks.map((t) => t.id)).toEqual([1])
    expect(gs[2].drop).toEqual({ kind: 'category', tagId: null })
    expect(gs[0].colorVar).toBe('#aabbcc')
  })

  it('groups archived-category tasks into a trailing archived group', () => {
    const gs = groupTasks([mkTask({ id: 1, tag_ids: [3] }), mkTask({ id: 2 })], 'category', base)
    expect(keys(gs)).toEqual(['tag:1', 'tag:2', 'tag:3', 'uncategorised'])
    const g = gs[2]
    expect(g.muted).toBe(true)
    expect(g.label).toBe('T3 (archived)')
    expect(g.tasks.map((t) => t.id)).toEqual([1])
  })

  it('keeps the input order inside a group', () => {
    const gs = groupTasks([mkTask({ id: 5 }), mkTask({ id: 3 })], 'category', base)
    expect(gs[gs.length - 1].tasks.map((t) => t.id)).toEqual([5, 3])
  })

  it('select groups: hidden option in use gets a trailing muted group', () => {
    const gs = groupTasks(
      [mkTask({ id: 1, custom_fields: { '7': 'h' } }), mkTask({ id: 2, custom_fields: { '7': 'a' } }), mkTask({ id: 3 })],
      'cf:7',
      base,
    )
    expect(keys(gs)).toEqual(['opt:a', 'opt:b', 'opt:none', 'opt:h'])
    expect(gs[3].muted).toBe(true)
    expect(gs[0].colorVar).toBe('var(--sage)')
    expect(gs[2].drop).toEqual({ kind: 'option', fieldId: 7, optionId: null })
    expect(gs[0].drop).toEqual({ kind: 'option', fieldId: 7, optionId: 'a' })
  })

  it('priority groups are High, Normal, Low', () => {
    const gs = groupTasks([mkTask({ id: 1, priority: 'low' })], 'priority', base)
    expect(keys(gs)).toEqual(['priority:high', 'priority:normal', 'priority:low'])
    expect(gs[2].tasks).toHaveLength(1)
    expect(gs[0].drop).toEqual({ kind: 'priority', priority: 'high' })
  })

  it('due buckets: done task due last week is earlier, not overdue', () => {
    const gs = groupTasks(
      [
        mkTask({ id: 1, due_date: '2026-11-25', status: 'done' }),
        mkTask({ id: 2, due_date: '2026-11-25' }),
        mkTask({ id: 3, due_date: '2026-12-02' }),
        mkTask({ id: 4 }),
      ],
      'due',
      base,
    )
    expect(keys(gs)).toEqual(['overdue', 'earlier', 'today', 'none'])
    expect(gs[0].tasks.map((t) => t.id)).toEqual([2])
    expect(gs[0].overdue).toBe(true)
    expect(gs[1].tasks.map((t) => t.id)).toEqual([1])
    expect(gs.every((g) => g.drop === null)).toBe(true)
  })

  it('due falls back to the latest event end', () => {
    const c = mkCtx('2026-12-02', [mkEvent(1, '2026-12-03T09:00:00', '2026-12-03T10:00:00')])
    const gs = groupTasks([mkTask({ id: 1 })], 'due', { ...base, ctx: c })
    expect(keys(gs)).toEqual(['this_week'])
  })

  it('weeks start Monday for this_week / next_week buckets', () => {
    // today Wed 2026-12-02; Sunday 12-06 is this week, Monday 12-07 is next week, 12-14 is later
    const ts = [
      mkTask({ id: 1, due_date: '2026-12-06' }),
      mkTask({ id: 2, due_date: '2026-12-07' }),
      mkTask({ id: 3, due_date: '2026-12-13' }),
      mkTask({ id: 4, due_date: '2026-12-14' }),
    ]
    const gs = groupTasks(ts, 'due', base)
    expect(gs.map((g) => [g.key, g.tasks.map((t) => t.id)])).toEqual([
      ['this_week', [1]],
      ['next_week', [2, 3]],
      ['later', [4]],
    ])
  })

  it('start buckets use the earliest event start date', () => {
    const c = mkCtx('2026-12-02', [
      mkEvent(1, '2026-12-01T23:00:00', '2026-12-02T01:00:00'),
      mkEvent(2, '2026-12-02T09:00:00', '2026-12-02T10:00:00'),
      mkEvent(3, '2026-12-20T09:00:00', '2026-12-20T10:00:00'),
    ])
    const gs = groupTasks([1, 2, 3, 4].map((id) => mkTask({ id })), 'start', { ...base, ctx: c })
    expect(keys(gs)).toEqual(['past', 'today', 'later', 'none'])
  })
})

describe('dropPatch', () => {
  it('to a category keeps secondary tags; to uncategorised clears all', () => {
    const t = mkTask({ tag_ids: [1, 5, 6] })
    expect(dropPatch(t, { kind: 'category', tagId: 2 })).toEqual({ tag_ids: [2, 5, 6] })
    expect(dropPatch(t, { kind: 'category', tagId: 6 })).toEqual({ tag_ids: [6, 5] })
    expect(dropPatch(mkTask(), { kind: 'category', tagId: 2 })).toEqual({ tag_ids: [2] })
    expect(dropPatch(t, { kind: 'category', tagId: null })).toEqual({ tag_ids: [] })
  })

  it('option and priority', () => {
    const t = mkTask({ custom_fields: { '3': 'x', '7': 'a' } })
    expect(dropPatch(t, { kind: 'option', fieldId: 7, optionId: 'b' })).toEqual({
      custom_fields: { '7': 'b' },
    })
    expect(dropPatch(t, { kind: 'option', fieldId: 7, optionId: null }).custom_fields).toEqual({ '7': null })
    expect(dropPatch(t, { kind: 'priority', priority: 'high' })).toEqual({ priority: 'high' })
  })

  it('is assignable to the updateTask body (type-level guard)', () => {
    const body: Parameters<typeof updateTask>[1] = dropPatch(mkTask(), { kind: 'option', fieldId: 3, optionId: null })
    expect(body.custom_fields).toEqual({ '3': null })
  })
})
