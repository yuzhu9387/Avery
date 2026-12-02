import type { ReactNode } from 'react'

import type { Task } from '../../api/types'
import { useTagMap } from '../../hooks/useTags'
import { dueDate, isPastDue, startTime, type BoardContext } from '../../lib/taskBoard/derive'
import { formatDay, formatEstimate, formatStamp } from '../../lib/taskBoard/display'
import type { BoardField } from '../../lib/taskBoard/fields'
import { TagChip } from '../TagChip'
import { OptionChip } from './OptionChip'

const EMPTY = <span className="text-ink-faint">—</span>

/** Hidden options a task already holds still render by name and colour. */
function optionChips(task: Task, field: BoardField): ReactNode {
  const raw = task.custom_fields[String(field.custom?.id)]
  const ids = Array.isArray(raw) ? raw : typeof raw === 'string' ? [raw] : []
  const options = field.custom?.options ?? []
  const chips = ids.flatMap((id) => {
    const o = options.find((x) => x.id === id)
    return o ? [<OptionChip key={id} name={o.name} color={o.color} />] : []
  })
  return chips.length ? <span className="flex flex-wrap gap-1">{chips}</span> : EMPTY
}

function displayValue(task: Task, field: BoardField, ctx: BoardContext, tagMap: ReturnType<typeof useTagMap>): ReactNode {
  switch (field.key) {
    case 'start': {
      const s = startTime(task, ctx)
      return s ? formatStamp(s) : EMPTY
    }
    case 'due': {
      const d = dueDate(task, ctx)
      if (!d) return EMPTY
      return <span style={isPastDue(task, ctx) ? { color: 'var(--over)' } : undefined}>{formatDay(d)}</span>
    }
    case 'category': {
      if (task.tag_ids.length === 0) return EMPTY
      const extra = task.tag_ids.length - 1
      return (
        <span className="flex items-center gap-1">
          <TagChip tag={tagMap.get(task.tag_ids[0])} size="xs" />
          {extra > 0 && <span className="text-xs text-ink-faint">+{extra}</span>}
        </span>
      )
    }
    case 'priority':
      return task.priority[0].toUpperCase() + task.priority.slice(1)
    case 'estimate':
      return task.est_minutes === null ? EMPTY : formatEstimate(task.est_minutes)
    case 'created':
      return formatStamp(task.created_at)
    case 'completed':
      return task.completed_at ? formatStamp(task.completed_at) : EMPTY
    case 'modified':
      return formatStamp(task.updated_at)
    case 'id':
      return String(task.id)
  }
  const v = task.custom_fields[String(field.custom?.id)]
  switch (field.kind) {
    case 'single_select':
    case 'multi_select':
      return optionChips(task, field)
    case 'date':
      return typeof v === 'string' ? formatDay(v) : EMPTY
    case 'number':
      return typeof v === 'number' ? String(v) : EMPTY
    case 'text':
      return typeof v === 'string' && v !== '' ? v : EMPTY
    case 'checkbox':
      return v === true ? '✓' : EMPTY
    default:
      return EMPTY
  }
}

/** A field's read-only value as the List shows it. With `wrap`, an unset value renders
 *  nothing at all and a set one is passed through `wrap` (a card line adds its label). */
export function FieldValue({
  task,
  field,
  ctx,
  wrap,
}: {
  task: Task
  field: BoardField
  ctx: BoardContext
  wrap?: (value: ReactNode) => ReactNode
}) {
  const value = displayValue(task, field, ctx, useTagMap())
  if (!wrap) return <>{value}</>
  return value === EMPTY ? null : <>{wrap(value)}</>
}
