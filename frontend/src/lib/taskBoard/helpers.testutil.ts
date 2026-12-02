import type { Task } from '../../api/types'
import type { BoardContext } from './derive'

export function mkTask(over: Partial<Task> = {}): Task {
  return {
    id: 1,
    name: 't',
    tag_ids: [],
    notes: '',
    status: 'todo',
    due_date: null,
    est_minutes: null,
    planned_date: null,
    planned_time: null,
    priority: 'normal',
    created_at: '2026-11-01T09:00:00',
    completed_at: null,
    updated_at: '2026-11-02T09:00:00',
    sort_order: 0,
    custom_fields: {},
    ...over,
  }
}

export function mkCtx(today = '2026-12-01'): BoardContext {
  return { today }
}
