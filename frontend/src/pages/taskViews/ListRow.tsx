import { Link } from 'react-router-dom'

import type { Task } from '../../api/types'
import { PlanChip } from '../../components/plans/PlanChip'
import { CompletionCircle } from '../../components/taskBoard/CompletionCircle'
import { InsertionLine } from '../../components/taskBoard/InsertionLine'
import { FieldCell } from '../../components/taskBoard/FieldCell'
import { FieldError } from '../../components/taskBoard/FieldError'
import { useToggleDone } from '../../hooks/useToggleDone'
import type { BoardContext } from '../../lib/taskBoard/derive'
import type { BoardField } from '../../lib/taskBoard/fields'

/** One task row: the title cell (completion circle + link) then one cell per column.
 *  Draggable from anywhere except its buttons, inputs and editors. */
export function ListRow({
  task,
  columns,
  ctx,
  template,
  groupKey,
  index,
  dragProps,
  lifted,
  line,
  dropError,
}: {
  task: Task
  columns: BoardField[]
  ctx: BoardContext
  /** The shared `grid-template-columns`, so every row lines up with the header. */
  template: string
  groupKey: string
  /** Position within the group: where the drag layer finds this row. */
  index: number
  dragProps: { onPointerDown: (e: React.PointerEvent) => void }
  /** This row is the one being dragged. */
  lifted: boolean
  /** Where the insertion line shows, if the drag would land beside this row. */
  line: 'before' | 'after' | null
  dropError: string | null
}) {
  const toggle = useToggleDone(task)
  const done = toggle.done
  return (
    <div
      role="row"
      data-board-group={groupKey}
      data-board-index={index}
      {...dragProps}
      className={`relative grid items-center border-b border-line ${lifted ? 'opacity-50' : ''}`}
      style={{ gridTemplateColumns: template }}
    >
      {line && <InsertionLine at={line} />}
      <div className="sticky left-0 z-10 min-w-0 bg-surface px-2 py-1">
        <div className="flex items-center gap-2">
          <CompletionCircle name={task.name} done={done} pending={toggle.pending} onToggle={toggle.toggle} />
          <Link
            to={`/tasks/${task.id}`}
            draggable={false}
            className={`min-w-0 flex-auto truncate text-sm hover:underline ${
              done ? 'text-ink-faint line-through' : 'text-ink'
            }`}
          >
            {task.name}
          </Link>
          <PlanChip planId={task.plan_id} />
        </div>
        <FieldError message={toggle.error ?? dropError ?? null} />
      </div>
      {columns.map((field) => (
        <div key={field.key} className={`min-w-0 ${done ? 'opacity-60' : ''}`}>
          <FieldCell task={task} field={field} ctx={ctx} />
        </div>
      ))}
    </div>
  )
}
