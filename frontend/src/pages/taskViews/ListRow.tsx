import { Link } from 'react-router-dom'

import { errorMessage } from '../../api/client'
import type { Task } from '../../api/types'
import { FieldCell } from '../../components/taskBoard/FieldCell'
import { FieldError } from '../../components/taskBoard/FieldError'
import { useUpdateTask } from '../../hooks/useTasks'
import type { BoardContext } from '../../lib/taskBoard/derive'
import type { BoardField } from '../../lib/taskBoard/fields'

/** The drop marker: a themed bar on a row's top or bottom edge. */
export function InsertionLine({ at }: { at: 'before' | 'after' }) {
  return (
    <div
      aria-hidden
      className={`pointer-events-none absolute inset-x-0 z-20 h-0.5 ${at === 'before' ? 'top-0' : 'bottom-0'}`}
      style={{ background: 'var(--rose-deep)' }}
    />
  )
}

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
  const update = useUpdateTask()
  const done = task.status === 'done'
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
          <button
            type="button"
            aria-label={done ? `Mark ${task.name} not done` : `Mark ${task.name} done`}
            aria-pressed={done}
            disabled={update.isPending}
            onClick={() => update.mutate({ id: task.id, body: { status: done ? 'todo' : 'done' } })}
            className="flex size-5 shrink-0 items-center justify-center rounded-full border text-[11px] leading-none"
            style={
              done
                ? { background: 'var(--pass)', borderColor: 'var(--pass)', color: 'var(--surface-raised)' }
                : { borderColor: 'var(--line-strong)' }
            }
          >
            {done ? '✓' : ''}
          </button>
          <Link
            to={`/tasks/${task.id}`}
            draggable={false}
            className={`min-w-0 flex-1 truncate text-sm hover:underline ${
              done ? 'text-ink-faint line-through' : 'text-ink'
            }`}
          >
            {task.name}
          </Link>
        </div>
        <FieldError message={update.error ? errorMessage(update.error) : (dropError ?? null)} />
      </div>
      {columns.map((field) => (
        <div key={field.key} className={`min-w-0 ${done ? 'opacity-60' : ''}`}>
          <FieldCell task={task} field={field} ctx={ctx} />
        </div>
      ))}
    </div>
  )
}
