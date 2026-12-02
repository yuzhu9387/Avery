import type { SortSpec, Task, TaskPatch } from '../../api/types'
import type { BoardField } from './fields'
import { dropPatch, type GroupDrop } from './group'

export interface MoveBody {
  after_id?: number
  before_id?: number
}

/** The group a drag ends over: its identity, what dropping on it assigns, and its
 *  task ids in display order. */
export interface DropTarget {
  key: string
  drop: GroupDrop | null
  taskIds: number[]
}

export interface DropPlan {
  patch?: TaskPatch
  move?: MoveBody
}

/** Rows reorder only in the manual (Custom) order. */
export function canReorder(sort: SortSpec): boolean {
  return sort.key === 'custom'
}

/** A drop can assign a single value only for category, priority and single-select
 *  groupings; a date bucket is a range, and "all" has no value to assign. */
export function canMoveBetween(groupBy: string, fields: BoardField[]): boolean {
  if (groupBy === 'category' || groupBy === 'priority') return true
  return fields.some((f) => f.key === groupBy && f.kind === 'single_select')
}

/**
 * The tasks a dragged one lands between. `insertIndex` counts positions in
 * `groupTaskIds` as displayed (the dragged task, if present, still occupies its
 * slot). Null when nothing needs sending: the drop leaves the task where it is, or
 * the target has no other task to place it against.
 */
export function dropNeighbours(groupTaskIds: number[], draggedId: number, insertIndex: number): MoveBody | null {
  const rest = groupTaskIds.filter((id) => id !== draggedId)
  const from = groupTaskIds.indexOf(draggedId)
  const at = Math.max(0, Math.min(from !== -1 && from < insertIndex ? insertIndex - 1 : insertIndex, rest.length))
  if (rest.length === 0 || at === from) return null
  const prev = rest[at - 1]
  const next = rest[at]
  return { ...(prev !== undefined ? { after_id: prev } : {}), ...(next !== undefined ? { before_id: next } : {}) }
}

interface DropContext {
  fromKey: string
  to: DropTarget
  sort: SortSpec
  groupBy: string
  fields: BoardField[]
}

/** Whether dropping over `to` is permitted at all (decides the not-allowed cursor). */
export function dropAllowed({ fromKey, to, sort, groupBy, fields }: DropContext): boolean {
  if (to.key === fromKey) return canReorder(sort)
  return to.drop !== null && canMoveBetween(groupBy, fields)
}

/** What to send for a drop: an optional PATCH of the group value, then an optional
 *  move. Null when nothing should be sent. `index` null means the end of the group. */
export function planDrop(ctx: DropContext & { task: Task; index: number | null }): DropPlan | null {
  if (!dropAllowed(ctx)) return null
  const { task, to, sort } = ctx
  const move = canReorder(sort) ? dropNeighbours(to.taskIds, task.id, ctx.index ?? to.taskIds.length) : null
  if (to.key === ctx.fromKey) return move ? { move } : null
  // dropAllowed guarantees a drop target for a group change.
  const patch = dropPatch(task, to.drop as GroupDrop)
  return move ? { patch, move } : { patch }
}
