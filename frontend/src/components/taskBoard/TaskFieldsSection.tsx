import type { Task } from '../../api/types'
import { useTaskFields } from '../../hooks/useTaskFields'
import type { BoardContext } from '../../lib/taskBoard/derive'
import { boardFields } from '../../lib/taskBoard/fields'
import { FieldCell } from './FieldCell'

// Custom fields never read events or today, so an empty context is enough here.
const NO_CONTEXT: BoardContext = { eventsByTask: new Map(), today: '' }

/** The task's non-hidden custom fields, each edited the way a List cell is. Renders nothing without any. */
export function TaskFieldsSection({ task }: { task: Task }) {
  const fields = useTaskFields()
  const custom = boardFields(fields.data ?? []).filter((f) => f.custom)
  if (custom.length === 0) return null
  return (
    <section className="mb-3">
      <h2 className="mb-2 text-xs font-medium uppercase tracking-wide text-ink-faint">Fields</h2>
      <div className="flex flex-col rounded-[8px] border border-line bg-surface">
        {custom.map((field) => (
          <div key={field.key} className="grid grid-cols-[10rem_minmax(0,1fr)] items-center border-b border-line last:border-b-0">
            <span className="truncate px-2 text-sm text-ink-muted">{field.label}</span>
            <FieldCell task={task} field={field} ctx={NO_CONTEXT} />
          </div>
        ))}
      </div>
    </section>
  )
}
