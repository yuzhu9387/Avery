import type { Task } from '../api/types'
import { parseLocal } from './datetime'

const MONTH_SHORT = [
  'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec',
]
const WEEKDAY_SHORT = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']

function isActiveTask(task: Task): boolean {
  return task.status !== 'done' && task.status !== 'archived'
}

function isDoneTask(task: Task): boolean {
  return task.status === 'done'
}

/** Completed tasks, most recently completed first. A task somehow marked `done`
 *  without a `completed_at` sorts as if completed at the epoch, so it falls to the
 *  bottom rather than throwing off the order of everything with a real timestamp. */
export function doneTasksSorted(tasks: Task[], limit?: number): Task[] {
  const done = tasks.filter(isDoneTask)
  done.sort((a, b) => (b.completed_at ?? '').localeCompare(a.completed_at ?? ''))
  return typeof limit === 'number' ? done.slice(0, limit) : done
}

export interface Page<T> {
  items: T[]
  /** Clamped into `[1, pageCount]` — always a page that actually exists. */
  page: number
  pageCount: number
}

/** Generic, stable client-side slicing: page 1 is always `items[0..pageSize)`,
 *  page 2 is always the next `pageSize`, and so on — independent of how many pages
 *  were requested previously, so re-requesting the same page number is idempotent. */
export function paginate<T>(items: T[], page: number, pageSize: number): Page<T> {
  const pageCount = Math.max(1, Math.ceil(items.length / pageSize))
  const clamped = Math.min(Math.max(1, Math.trunc(page) || 1), pageCount)
  const start = (clamped - 1) * pageSize
  return { items: items.slice(start, start + pageSize), page: clamped, pageCount }
}

export interface PlannedGroup {
  /** 'overdue', the planned date, or 'unscheduled' — unique, so a React key. */
  key: string
  /** The section's planned day; null for the Overdue and Unscheduled sections. */
  plannedDate: string | null
  tasks: Task[]
  overdue: boolean
}

/** Active (not done, not archived) tasks by planned date: one Overdue section first
 *  (planned before `today`, oldest first), then each planned day ascending, then
 *  Unscheduled (no planned date) last. Empty sections are omitted. */
export function groupActiveTasksByPlannedDate(tasks: Task[], today: string): PlannedGroup[] {
  const active = tasks.filter(isActiveTask)
  const overdue = active
    .filter((t) => t.planned_date !== null && t.planned_date < today)
    .sort((a, b) => a.planned_date!.localeCompare(b.planned_date!) || a.id - b.id)
  const byDate = new Map<string, Task[]>()
  for (const t of active) {
    if (t.planned_date === null || t.planned_date < today) continue
    byDate.set(t.planned_date, [...(byDate.get(t.planned_date) ?? []), t])
  }
  const unscheduled = active.filter((t) => t.planned_date === null)
  const groups: PlannedGroup[] = []
  if (overdue.length) groups.push({ key: 'overdue', plannedDate: null, tasks: overdue, overdue: true })
  for (const date of [...byDate.keys()].sort()) {
    const list = byDate.get(date)!.sort(
      (a, b) => (a.planned_time ?? '99').localeCompare(b.planned_time ?? '99') || a.id - b.id,
    )
    groups.push({ key: date, plannedDate: date, tasks: list, overdue: false })
  }
  if (unscheduled.length) groups.push({ key: 'unscheduled', plannedDate: null, tasks: unscheduled, overdue: false })
  return groups
}

export interface PagedPlannedGroups {
  groups: PlannedGroup[]
  page: number
  pageCount: number
  totalActive: number
}

/** The Tasks page's active list, paginated over the flattened section order. A
 *  section straddling a page boundary is split between the pages rather than kept
 *  whole, so every page shows exactly `pageSize` tasks (except the last). */
export function paginateActiveTasksByPlannedDate(
  tasks: Task[],
  today: string,
  page: number,
  pageSize = 20,
): PagedPlannedGroups {
  const flat = groupActiveTasksByPlannedDate(tasks, today).flatMap((g) => g.tasks)
  const sliced = paginate(flat, page, pageSize)
  return {
    groups: groupActiveTasksByPlannedDate(sliced.items, today),
    page: sliced.page,
    pageCount: sliced.pageCount,
    totalActive: flat.length,
  }
}

export function formatDueDate(dueDate: string): string {
  const d = parseLocal(dueDate)
  return `${MONTH_SHORT[d.getMonth()]} ${d.getDate()}, ${WEEKDAY_SHORT[d.getDay()]}`
}
