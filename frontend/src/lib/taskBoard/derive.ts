import type { AveryEvent, Task } from '../../api/types'
import { effectiveDueDate } from '../taskGroups'

export interface BoardContext {
  eventsByTask: Map<number, AveryEvent[]>
  /** `YYYY-MM-DD` */
  today: string
}

/** Earliest `start_at` among the task's events; null when never scheduled. */
export function startTime(task: Task, ctx: BoardContext): string | null {
  const events = ctx.eventsByTask.get(task.id) ?? []
  if (events.length === 0) return null
  return events.reduce((min, e) => (e.start_at < min ? e.start_at : min), events[0].start_at)
}

export function dueDate(task: Task, ctx: BoardContext): string | null {
  return effectiveDueDate(task, ctx.eventsByTask)
}

export function isOverdue(task: Task, ctx: BoardContext): boolean {
  const due = dueDate(task, ctx)
  return due !== null && due < ctx.today && task.status !== 'done'
}
