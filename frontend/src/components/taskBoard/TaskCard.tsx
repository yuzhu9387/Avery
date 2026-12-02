import { Link, useNavigate } from 'react-router-dom'

import type { Task } from '../../api/types'
import { useToggleDone } from '../../hooks/useToggleDone'
import { dueDate, isOverdue, type BoardContext } from '../../lib/taskBoard/derive'
import { formatShortDay } from '../../lib/taskBoard/display'
import type { BoardField } from '../../lib/taskBoard/fields'
import { CompletionCircle } from './CompletionCircle'
import { PlanChip } from '../plans/PlanChip'
import { FieldValue } from './fieldDisplay'
import { FieldError } from './FieldError'
import { InsertionLine } from './InsertionLine'

/** One card line per field that has a value; unset fields are skipped so cards stay compact. */
function CardLines({ task, fields, ctx }: { task: Task; fields: BoardField[]; ctx: BoardContext }) {
  return (
    <>
      {fields.map((field) => {
        if (field.key === 'due') {
          const due = dueDate(task, ctx)
          if (!due) return null
          return (
            <p key={field.key} className="truncate text-xs text-ink-muted" style={isOverdue(task, ctx) ? { color: 'var(--over)' } : undefined}>
              Due: {formatShortDay(due)}
            </p>
          )
        }
        return (
          <FieldValue
            key={field.key}
            task={task}
            field={field}
            ctx={ctx}
            wrap={(value) => (
              <div className="flex min-w-0 items-center gap-1 text-xs text-ink-muted">
                <span className="shrink-0">{field.label}:</span>
                <span className="min-w-0 truncate">{value}</span>
              </div>
            )}
          />
        )
      })}
    </>
  )
}

/** A Kanban card: completion circle and title, then one line per visible card field.
 *  Clicking it (outside its buttons) opens the task; it drags from anywhere else. */
export function TaskCard({
  task,
  fields,
  ctx,
  groupKey,
  index,
  dragProps,
  lifted,
  line,
  dropError,
}: {
  task: Task
  /** The card fields that still exist, in order. */
  fields: BoardField[]
  ctx: BoardContext
  groupKey: string
  /** Position within the column: where the drag layer finds this card. */
  index: number
  dragProps: { onPointerDown: (e: React.PointerEvent) => void }
  lifted: boolean
  line: 'before' | 'after' | null
  dropError: string | null
}) {
  const navigate = useNavigate()
  const toggle = useToggleDone(task)
  const { done } = toggle
  return (
    <div
      data-board-group={groupKey}
      data-board-index={index}
      {...dragProps}
      onClick={(e) => {
        if (!(e.target as HTMLElement).closest('a, button')) navigate(`/tasks/${task.id}`)
      }}
      className={`relative cursor-pointer rounded-[10px] border border-line bg-surface px-2.5 py-2 ${lifted ? 'opacity-50' : ''}`}
    >
      {line && <InsertionLine at={line} />}
      <div className="flex items-start gap-2">
        <CompletionCircle name={task.name} done={done} pending={toggle.pending} onToggle={toggle.toggle} />
        <Link
          to={`/tasks/${task.id}`}
          draggable={false}
          className={`min-w-0 flex-1 break-words text-sm hover:underline ${done ? 'text-ink-faint line-through' : 'text-ink'}`}
        >
          {task.name}
        </Link>
      </div>
      <div className={`mt-1 space-y-0.5 pl-7 ${done ? 'opacity-60' : ''}`}>
        <PlanChip planId={task.plan_id} />
        <CardLines task={task} fields={fields} ctx={ctx} />
      </div>
      <FieldError message={toggle.error ?? dropError ?? null} />
    </div>
  )
}
