import type { FilterCondition, FilterOp, StatusFilter, Task } from '../../api/types'
import { isCompleteDateValue, resolveDateValue } from './dates'
import { dueDate, startTime, type BoardContext } from './derive'
import type { BoardField, FieldKind } from './fields'

export function applyStatus(tasks: Task[], status: StatusFilter): Task[] {
  return tasks.filter((t) => {
    if (t.status === 'archived') return false
    if (status === 'ongoing') return t.status === 'todo' || t.status === 'doing'
    if (status === 'completed') return t.status === 'done'
    return true
  })
}

/** Spec limit on a text filter value. */
export const MAX_TEXT_FILTER_LENGTH = 2000

const DATE_OPS: FilterOp[] = ['is', 'before', 'after', 'empty', 'not_empty']
const SELECT_OPS: FilterOp[] = ['any_of', 'none_of', 'empty', 'not_empty']

export function operatorsFor(kind: FieldKind): FilterOp[] {
  switch (kind) {
    case 'date':
      return [...DATE_OPS]
    case 'priority':
      return ['any_of', 'none_of']
    case 'category':
    case 'single_select':
      return [...SELECT_OPS]
    case 'multi_select':
      return ['contains_any', 'contains_none', 'empty', 'not_empty']
    case 'text':
      return ['contains', 'not_contains', 'empty', 'not_empty']
    case 'number':
      return ['eq', 'ne', 'gt', 'lt', 'empty', 'not_empty']
    case 'checkbox':
      return ['checked', 'unchecked']
    case 'id':
      return []
  }
}

const datePart = (s: string | null | undefined): string | null => (s ? s.slice(0, 10) : null)

function rawValue(task: Task, field: BoardField, ctx: BoardContext): unknown {
  switch (field.key) {
    case 'start':
      return datePart(startTime(task, ctx))
    case 'due':
      return dueDate(task, ctx)
    case 'category':
      return task.tag_ids.length > 0 ? task.tag_ids[0] : null
    case 'priority':
      return task.priority
    case 'estimate':
      return task.est_minutes
    case 'created':
      return datePart(task.created_at)
    case 'completed':
      return datePart(task.completed_at)
    case 'modified':
      return datePart(task.updated_at)
    case 'id':
      return task.id
    default: {
      const v = task.custom_fields[field.key.slice(3)]
      return v === undefined ? null : v
    }
  }
}

function isEmpty(v: unknown): boolean {
  return v === null || v === undefined || v === '' || v === false || (Array.isArray(v) && v.length === 0)
}

function nonEmptyArray(v: unknown): v is unknown[] {
  return Array.isArray(v) && v.length > 0
}

/** Returns a predicate, or null when the condition is incomplete/unsupported (and so ignored). */
function predicate(
  cond: FilterCondition,
  field: BoardField,
  ctx: BoardContext,
): ((task: Task) => boolean) | null {
  if (!operatorsFor(field.kind).includes(cond.op)) return null
  const get = (t: Task) => rawValue(t, field, ctx)
  const { op, value } = cond

  if (op === 'empty') return (t) => isEmpty(get(t))
  if (op === 'not_empty') return (t) => !isEmpty(get(t))

  switch (field.kind) {
    case 'date': {
      if (!isCompleteDateValue(value)) return null
      const { from, to } = resolveDateValue(value, ctx.today)
      return (t) => {
        const d = get(t) as string | null
        if (d === null) return false
        if (op === 'is') return d >= from && d <= to
        if (op === 'before') return d < from
        return d > to
      }
    }
    case 'priority':
    case 'category':
    case 'single_select': {
      if (!nonEmptyArray(value)) return null
      return (t) => {
        const v = get(t)
        const hit = v !== null && value.includes(v)
        return op === 'any_of' ? hit : !hit
      }
    }
    case 'multi_select': {
      if (!nonEmptyArray(value)) return null
      return (t) => {
        const v = get(t)
        const hit = Array.isArray(v) && v.some((x) => value.includes(x))
        return op === 'contains_any' ? hit : !hit
      }
    }
    case 'text': {
      if (typeof value !== 'string' || value === '' || value.length > MAX_TEXT_FILTER_LENGTH) return null
      const needle = value.toLowerCase()
      return (t) => {
        const v = get(t)
        const hit = typeof v === 'string' && v.toLowerCase().includes(needle)
        return op === 'contains' ? hit : !hit
      }
    }
    case 'number': {
      if (typeof value !== 'number' || !Number.isFinite(value)) return null
      return (t) => {
        const v = get(t)
        if (typeof v !== 'number') return op === 'ne'
        if (op === 'eq') return v === value
        if (op === 'ne') return v !== value
        if (op === 'gt') return v > value
        return v < value
      }
    }
    case 'checkbox':
      return (t) => (get(t) === true) === (op === 'checked')
    default:
      return null
  }
}

/** AND of all conditions. A condition on an unknown field, or with an incomplete value, is ignored. */
export function applyFilters(
  tasks: Task[],
  conditions: FilterCondition[],
  fields: BoardField[],
  ctx: BoardContext,
): Task[] {
  const preds: Array<(t: Task) => boolean> = []
  for (const c of conditions) {
    const field = fields.find((f) => f.key === c.field)
    if (!field) continue
    const p = predicate(c, field, ctx)
    if (p) preds.push(p)
  }
  return preds.length === 0 ? tasks : tasks.filter((t) => preds.every((p) => p(t)))
}

/** True when the engine would apply this condition (known field, valid operator, complete value). */
export function isActiveCondition(c: FilterCondition, fields: BoardField[], ctx: BoardContext): boolean {
  const field = fields.find((f) => f.key === c.field)
  return field !== undefined && predicate(c, field, ctx) !== null
}
