import type { AveryEvent, Task } from '../../api/types'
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
    is_floating: false,
    priority: 'normal',
    created_at: '2026-11-01T09:00:00',
    completed_at: null,
    updated_at: '2026-11-02T09:00:00',
    sort_order: 0,
    custom_fields: {},
    ...over,
  }
}

export function mkEvent(task_id: number, start_at: string, end_at: string): AveryEvent {
  return {
    id: Math.floor(Math.random() * 1e6),
    task_id,
    title: 'e',
    start_at,
    end_at,
    tag_ids: [],
    source: 'manual',
    routine_block_id: null,
    external_id: null,
    all_day: false,
    notes: '',
    kind: 'task',
    completed_at: null,
  }
}

export function mkCtx(today = '2026-12-01', events: AveryEvent[] = []): BoardContext {
  const eventsByTask = new Map<number, AveryEvent[]>()
  for (const e of events) {
    if (e.task_id === null) continue
    eventsByTask.set(e.task_id, [...(eventsByTask.get(e.task_id) ?? []), e])
  }
  return { eventsByTask, today }
}
