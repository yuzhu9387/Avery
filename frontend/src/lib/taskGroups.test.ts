import { describe, expect, it } from 'vitest'

import type { Task } from '../api/types'
import {
  doneTasksSorted,
  formatDueDate,
  groupActiveTasksByPlannedDate,
  paginate,
  paginateActiveTasksByPlannedDate,
} from './taskGroups'

/** Every field a `Task` needs, with sane defaults — tests override only what they
 *  care about, so a grouping test that doesn't care about `notes` doesn't have to
 *  spell it out. */
function makeTask(overrides: Partial<Task> & { id: number }): Task {
  return {
    name: `Task ${overrides.id}`,
    tag_ids: [],
    notes: '',
    status: 'todo',
    due_date: null,
    est_minutes: null,
    planned_date: null,
    planned_time: null,
    priority: 'normal',
    created_at: '2026-08-01T00:00:00',
    completed_at: null,
    ...overrides,
  }
}

describe('doneTasksSorted', () => {
  it('sorts by completed_at descending', () => {
    const tasks = [
      makeTask({ id: 1, status: 'done', completed_at: '2026-08-01T00:00:00' }),
      makeTask({ id: 2, status: 'done', completed_at: '2026-08-10T00:00:00' }),
      makeTask({ id: 3, status: 'done', completed_at: '2026-08-05T00:00:00' }),
    ]
    expect(doneTasksSorted(tasks).map((t) => t.id)).toEqual([2, 3, 1])
  })

  it('excludes anything not done', () => {
    const tasks = [
      makeTask({ id: 1, status: 'todo' }),
      makeTask({ id: 2, status: 'archived' }),
      makeTask({ id: 3, status: 'done', completed_at: '2026-08-05T00:00:00' }),
    ]
    expect(doneTasksSorted(tasks).map((t) => t.id)).toEqual([3])
  })

  it('caps the result when a limit is given', () => {
    const tasks = Array.from({ length: 25 }, (_, i) =>
      makeTask({ id: i, status: 'done', completed_at: `2026-08-${String(i + 1).padStart(2, '0')}T00:00:00` }),
    )
    expect(doneTasksSorted(tasks, 20)).toHaveLength(20)
    // Latest completions first.
    expect(doneTasksSorted(tasks, 20)[0].id).toBe(24)
  })
})

describe('paginate', () => {
  it('slices stably across consecutive pages with no gaps or overlaps', () => {
    const items = Array.from({ length: 45 }, (_, i) => i)
    const page1 = paginate(items, 1, 20)
    const page2 = paginate(items, 2, 20)
    const page3 = paginate(items, 3, 20)
    expect(page1.items).toEqual(items.slice(0, 20))
    expect(page2.items).toEqual(items.slice(20, 40))
    expect(page3.items).toEqual(items.slice(40, 45))
    expect(page1.pageCount).toBe(3)
    expect([...page1.items, ...page2.items, ...page3.items]).toEqual(items)
  })

  it('clamps a page below 1 up to 1', () => {
    const items = [1, 2, 3]
    expect(paginate(items, 0, 20).page).toBe(1)
    expect(paginate(items, -5, 20).page).toBe(1)
  })

  it('clamps a page past the end down to the last page', () => {
    const items = Array.from({ length: 25 }, (_, i) => i)
    const result = paginate(items, 99, 20)
    expect(result.page).toBe(2)
    expect(result.items).toEqual(items.slice(20, 25))
  })

  it('reports a single page of 1 for an empty list, with no items', () => {
    const result = paginate([], 1, 20)
    expect(result.pageCount).toBe(1)
    expect(result.items).toEqual([])
  })
})


describe('formatDueDate', () => {
  it('formats as "Mon D, Ddd"', () => {
    expect(formatDueDate('2026-08-12')).toBe('Aug 12, Wed')
  })

  it('handles a different month/weekday combination', () => {
    expect(formatDueDate('2026-01-01')).toBe('Jan 1, Thu')
  })
})


describe('groupActiveTasksByPlannedDate', () => {
  const TODAY = '2026-12-02'
  it('groups by planned date with overdue first and Unscheduled last', () => {
    const tasks = [
      makeTask({ id: 1, name: 'later', planned_date: '2026-12-05' }),
      makeTask({ id: 2, name: 'loose' }),
      makeTask({ id: 3, name: 'late b', planned_date: '2026-11-30' }),
      makeTask({ id: 4, name: 'today', planned_date: TODAY }),
      makeTask({ id: 5, name: 'late a', planned_date: '2026-11-20' }),
      makeTask({ id: 6, name: 'done', planned_date: TODAY, status: 'done' }),
    ]
    const groups = groupActiveTasksByPlannedDate(tasks, TODAY)
    expect(groups.map((g) => [g.key, g.plannedDate, g.overdue, g.tasks.map((t) => t.id)])).toEqual([
      ['overdue', null, true, [5, 3]],
      [TODAY, TODAY, false, [4]],
      ['2026-12-05', '2026-12-05', false, [1]],
      ['unscheduled', null, false, [2]],
    ])
  })
})

describe('paginateActiveTasksByPlannedDate', () => {
  it('splits a section across pages without dropping or duplicating tasks', () => {
    const tasks = Array.from({ length: 5 }, (_, i) => makeTask({ id: i + 1, planned_date: '2026-12-05' }))
    const one = paginateActiveTasksByPlannedDate(tasks, '2026-12-02', 1, 3)
    const two = paginateActiveTasksByPlannedDate(tasks, '2026-12-02', 2, 3)
    expect(one.groups.flatMap((g) => g.tasks.map((t) => t.id))).toEqual([1, 2, 3])
    expect(two.groups.flatMap((g) => g.tasks.map((t) => t.id))).toEqual([4, 5])
    expect([one.pageCount, one.totalActive]).toEqual([2, 5])
  })
})
