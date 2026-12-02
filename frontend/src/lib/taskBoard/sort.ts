import type { SortSpec, Task } from '../../api/types'
import { dueDate, startTime, type BoardContext } from './derive'
import type { BoardField } from './fields'

const PRIORITY_RANK = { low: 0, normal: 1, high: 2 } as const

const byOrderThenId = (a: Task, b: Task) => a.sort_order - b.sort_order || a.id - b.id

/** The sortable value of a task for a field; null means empty (sorts last in both directions). */
function sortValue(task: Task, field: BoardField, ctx: BoardContext): number | string | null {
  switch (field.key) {
    case 'start':
      return startTime(task, ctx)
    case 'due':
      return dueDate(task, ctx)
    case 'priority':
      return PRIORITY_RANK[task.priority]
    case 'estimate':
      return task.est_minutes
    case 'created':
      return task.created_at
    case 'completed':
      return task.completed_at
    case 'modified':
      return task.updated_at
    case 'id':
      return task.id
    case 'category':
      return null
    default: {
      const v = task.custom_fields[field.key.slice(3)]
      switch (field.kind) {
        case 'checkbox':
          return v === true ? 1 : 0 // unchecked is a value, not an empty
        case 'single_select': {
          if (typeof v !== 'string') return null
          const i = (field.custom?.options ?? []).findIndex((o) => o.id === v)
          return i < 0 ? null : i
        }
        case 'text':
          return typeof v === 'string' && v !== '' ? v.toLowerCase() : null
        case 'number':
          return typeof v === 'number' ? v : null
        default:
          return null
      }
    }
  }
}

function compare(a: number | string, b: number | string): number {
  return a < b ? -1 : a > b ? 1 : 0
}

/** Returns a new array; the input is untouched. Unknown/unsortable keys fall back to `custom`. */
export function sortTasks(tasks: Task[], sort: SortSpec, fields: BoardField[], ctx: BoardContext): Task[] {
  const field = sort.key === 'custom' ? undefined : fields.find((f) => f.key === sort.key && f.sortable)
  if (!field) return [...tasks].sort(byOrderThenId)
  const sign = sort.dir === 'desc' ? -1 : 1
  const keyed = tasks.map((task) => ({ task, v: sortValue(task, field, ctx) }))
  keyed.sort((x, y) => {
    if (x.v === null && y.v === null) return byOrderThenId(x.task, y.task)
    if (x.v === null) return 1
    if (y.v === null) return -1
    return sign * compare(x.v, y.v) || byOrderThenId(x.task, y.task)
  })
  return keyed.map((k) => k.task)
}
