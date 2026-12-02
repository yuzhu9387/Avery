import { describe, expect, it } from 'vitest'
import type { TaskField } from '../../api/types'
import { canMoveBetween, canReorder, dropAllowed, dropNeighbours, planDrop, type DropTarget } from './drag'
import { boardFields } from './fields'
import { mkTask } from './helpers.testutil'

const sel: TaskField = {
  id: 7,
  name: 'Stage',
  type: 'single_select',
  options: [{ id: 'a', name: 'A', color: 2, hidden: false }],
  sort_order: 0,
  hidden: false,
  created_at: '2026-01-01T00:00:00',
}
const fields = boardFields([sel])
const custom = { key: 'custom', dir: 'asc' as const }
const byDue = { key: 'due', dir: 'asc' as const }

describe('dropNeighbours', () => {
  const ids = [1, 2, 3, 4]
  it('at top, middle, bottom of a group', () => {
    expect(dropNeighbours(ids, 9, 0)).toEqual({ before_id: 1 })
    expect(dropNeighbours(ids, 9, 2)).toEqual({ after_id: 2, before_id: 3 })
    expect(dropNeighbours(ids, 9, 4)).toEqual({ after_id: 4 })
  })
  it('excludes the dragged task when it is already in the group', () => {
    expect(dropNeighbours(ids, 1, 3)).toEqual({ after_id: 3, before_id: 4 })
    expect(dropNeighbours(ids, 4, 0)).toEqual({ before_id: 1 })
    expect(dropNeighbours(ids, 2, 4)).toEqual({ after_id: 4 })
  })
  it('returns null for a no-op drop', () => {
    expect(dropNeighbours(ids, 2, 1)).toBeNull() // just above itself
    expect(dropNeighbours(ids, 2, 2)).toBeNull() // just below itself
    expect(dropNeighbours(ids, 1, 0)).toBeNull()
    expect(dropNeighbours(ids, 4, 4)).toBeNull()
    expect(dropNeighbours([5], 5, 0)).toBeNull()
  })
  it('returns null when an empty target has no neighbour to place against', () => {
    expect(dropNeighbours([], 9, 0)).toBeNull()
  })
})

describe('canReorder / canMoveBetween', () => {
  it('canReorder only for custom sort', () => {
    expect(canReorder(custom)).toBe(true)
    expect(canReorder(byDue)).toBe(false)
  })
  it('canMoveBetween not for date groupings or no grouping', () => {
    expect(canMoveBetween('category', fields)).toBe(true)
    expect(canMoveBetween('priority', fields)).toBe(true)
    expect(canMoveBetween('cf:7', fields)).toBe(true)
    expect(canMoveBetween('due', fields)).toBe(false)
    expect(canMoveBetween('start', fields)).toBe(false)
    expect(canMoveBetween('all', fields)).toBe(false)
    expect(canMoveBetween('cf:99', fields)).toBe(false)
  })
})

describe('planDrop', () => {
  const task = mkTask({ id: 2, tag_ids: [1, 5] })
  const t1: DropTarget = { key: 'tag:1', drop: { kind: 'category', tagId: 1 }, taskIds: [1, 2, 3] }
  const t3: DropTarget = { key: 'tag:3', drop: { kind: 'category', tagId: 3 }, taskIds: [7, 8] }
  const base = { task, fromKey: 'tag:1', groupBy: 'category', fields }

  it('same group, custom sort: only a move', () => {
    expect(planDrop({ ...base, to: t1, index: 3, sort: custom })).toEqual({ move: { after_id: 3 } })
  })
  it('same group, custom sort, no-op drop sends nothing', () => {
    expect(planDrop({ ...base, to: t1, index: 2, sort: custom })).toBeNull()
  })
  it('same group, other sort: nothing', () => {
    expect(planDrop({ ...base, to: t1, index: 3, sort: byDue })).toBeNull()
  })
  it('other group, custom sort: patch then move; category replaces the first tag only', () => {
    expect(planDrop({ ...base, to: t3, index: 1, sort: custom })).toEqual({
      patch: { tag_ids: [3, 5] },
      move: { after_id: 7, before_id: 8 },
    })
  })
  it('other group, other sort: patch only', () => {
    expect(planDrop({ ...base, to: t3, index: 1, sort: byDue })).toEqual({ patch: { tag_ids: [3, 5] } })
  })
  it('null index means the end of the group', () => {
    expect(planDrop({ ...base, to: t3, index: null, sort: custom })).toEqual({
      patch: { tag_ids: [3, 5] },
      move: { after_id: 8 },
    })
  })
  it('moving into an empty group patches and has nothing to move against', () => {
    const empty: DropTarget = { key: 'uncategorised', drop: { kind: 'category', tagId: null }, taskIds: [] }
    expect(planDrop({ ...base, to: empty, index: null, sort: custom })).toEqual({ patch: { tag_ids: [] } })
  })
  it('no drop target or no-move grouping: nothing', () => {
    const date: DropTarget = { key: 'today', drop: null, taskIds: [9] }
    expect(planDrop({ ...base, to: date, index: 0, sort: custom })).toBeNull()
    expect(planDrop({ ...base, groupBy: 'due', to: t3, index: 0, sort: custom })).toBeNull()
  })
})

describe('dropAllowed', () => {
  const t3: DropTarget = { key: 'tag:3', drop: { kind: 'category', tagId: 3 }, taskIds: [] }
  it('reorder needs custom sort; regroup needs a drop target and a movable grouping', () => {
    expect(dropAllowed({ fromKey: 'a', to: { ...t3, key: 'a' }, sort: custom, groupBy: 'category', fields })).toBe(true)
    expect(dropAllowed({ fromKey: 'a', to: { ...t3, key: 'a' }, sort: byDue, groupBy: 'category', fields })).toBe(false)
    expect(dropAllowed({ fromKey: 'a', to: t3, sort: byDue, groupBy: 'category', fields })).toBe(true)
    expect(dropAllowed({ fromKey: 'a', to: { ...t3, drop: null }, sort: custom, groupBy: 'category', fields })).toBe(false)
    expect(dropAllowed({ fromKey: 'a', to: t3, sort: custom, groupBy: 'due', fields })).toBe(false)
  })
})
