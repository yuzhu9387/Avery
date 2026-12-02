import { useState, type ReactNode } from 'react'

import type { Task } from '../../api/types'
import { useTagMap } from '../../hooks/useTags'
import { dueDate, isOverdue, startTime, type BoardContext } from '../../lib/taskBoard/derive'
import { formatDay, formatEstimate, formatStamp } from '../../lib/taskBoard/display'
import type { BoardField } from '../../lib/taskBoard/fields'
import { taskColor } from '../../lib/taskBoard/palette'
import { TagChip } from '../TagChip'
import { FieldEditor } from './FieldEditor'

const EMPTY = <span className="text-ink-faint">—</span>

function OptionChip({ name, color }: { name: string; color: number }) {
  return (
    <span
      className="inline-flex max-w-full items-center truncate rounded-full px-2 py-px text-xs text-ink"
      style={{ background: taskColor(color) }}
    >
      {name}
    </span>
  )
}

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

function display(task: Task, field: BoardField, ctx: BoardContext, tagMap: ReturnType<typeof useTagMap>): ReactNode {
  switch (field.key) {
    case 'start': {
      const s = startTime(task, ctx)
      return s ? formatStamp(s) : EMPTY
    }
    case 'due': {
      const d = dueDate(task, ctx)
      if (!d) return EMPTY
      return <span style={isOverdue(task, ctx) ? { color: 'var(--over)' } : undefined}>{formatDay(d)}</span>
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
    default:
      return EMPTY
  }
}

/** One List cell: the read-only value, and for editable fields a click opens `FieldEditor`. */
export function FieldCell({ task, field, ctx }: { task: Task; field: BoardField; ctx: BoardContext }) {
  const tagMap = useTagMap()
  const [anchor, setAnchor] = useState<{ left: number; top: number } | null>(null)
  const [editing, setEditing] = useState(false)
  const base = 'flex min-h-9 min-w-0 items-center px-2 py-1 text-sm text-ink-muted'

  if (!field.editable) return <div className={`${base} truncate`}>{display(task, field, ctx, tagMap)}</div>
  // A checkbox is its own control: no separate edit mode.
  if (field.kind === 'checkbox') {
    return (
      <div className={base}>
        <FieldEditor task={task} field={field} />
      </div>
    )
  }
  if (editing) {
    return (
      <div className={base}>
        {/* A select's panel floats, so the cell keeps showing the value under it. */}
        {(field.kind === 'single_select' || field.kind === 'multi_select') && display(task, field, ctx, tagMap)}
        <div className="min-w-0 flex-1">
          <FieldEditor task={task} field={field} anchor={anchor} onClose={() => setEditing(false)} />
        </div>
      </div>
    )
  }
  return (
    <button
      type="button"
      aria-label={`Edit ${field.label}`}
      onClick={(e) => {
        const r = e.currentTarget.getBoundingClientRect()
        setAnchor({ left: r.left, top: r.bottom + 4 })
        setEditing(true)
      }}
      className={`${base} w-full truncate text-left transition-colors hover:bg-[var(--pale)]/50`}
    >
      {display(task, field, ctx, tagMap)}
    </button>
  )
}
