import { useState } from 'react'

import type { Task } from '../../api/types'
import type { BoardContext } from '../../lib/taskBoard/derive'
import type { BoardField } from '../../lib/taskBoard/fields'
import { FieldValue } from './fieldDisplay'
import { FieldEditor } from './FieldEditor'

/** One List cell: the read-only value, and for editable fields a click opens `FieldEditor`. */
export function FieldCell({ task, field, ctx }: { task: Task; field: BoardField; ctx: BoardContext }) {
  const [anchor, setAnchor] = useState<{ left: number; top: number } | null>(null)
  const [editing, setEditing] = useState(false)
  const base = 'flex min-h-9 min-w-0 items-center px-2 py-1 text-sm text-ink-muted'

  if (!field.editable) return <div className={`${base} truncate`}><FieldValue task={task} field={field} ctx={ctx} /></div>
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
        {(field.kind === 'single_select' || field.kind === 'multi_select') && <FieldValue task={task} field={field} ctx={ctx} />}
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
      <FieldValue task={task} field={field} ctx={ctx} />
    </button>
  )
}
