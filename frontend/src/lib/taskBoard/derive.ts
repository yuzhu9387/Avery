import type { Task } from '../../api/types'

export interface BoardContext {
  /** `YYYY-MM-DD` */
  today: string
}

/** When the task is planned: `YYYY-MM-DDTHH:MM:SS` when it has a time, the bare
 *  `YYYY-MM-DD` when it has only a day, null when unscheduled. A task's time is its
 *  own (tasks and events are peers), never derived from events linked to it. */
export function startTime(task: Task, _ctx?: BoardContext): string | null {
  if (!task.planned_date) return null
  return task.planned_time ? `${task.planned_date}T${task.planned_time.slice(0, 8)}` : task.planned_date
}

/** The task's own deadline. */
export function dueDate(task: Task, _ctx?: BoardContext): string | null {
  return task.due_date
}

/** The deadline has passed and the task isn't finished. (Distinct from "overdue",
 *  which means the *planned* day has passed — see the calendar's task strip.) */
export function isPastDue(task: Task, ctx: BoardContext): boolean {
  const due = dueDate(task)
  return due !== null && due < ctx.today && task.status !== 'done' && task.status !== 'archived'
}
