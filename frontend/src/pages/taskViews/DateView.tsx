import { useMemo } from 'react'
import { Link } from 'react-router-dom'

import type { DateViewSettings, StatusFilter, Task } from '../../api/types'
import { PlanChip } from '../../components/plans/PlanChip'
import { CompletionCircle } from '../../components/taskBoard/CompletionCircle'
import { FieldValue } from '../../components/taskBoard/fieldDisplay'
import { useToggleDone } from '../../hooks/useToggleDone'
import type { BoardContext } from '../../lib/taskBoard/derive'
import type { BoardField } from '../../lib/taskBoard/fields'
import { dateViewModel, type TimelineItem } from '../../lib/taskBoard/dateView'
import type { TaskViewProps } from './types'

interface DateViewProps extends TaskViewProps<DateViewSettings> {
  status: StatusFilter
  /** The shared status filter lives above the view, so "Show all completed" needs its setter. */
  onStatus: (status: StatusFilter) => void
}

/** Active tasks by due date (completion date under Completed), with month headings and
 *  week dividers from `dateViewModel`, then the capped Done section under All. Each row
 *  shows the fields chosen in Customize (`settings.columns`), in that order. */
export function DateView({ tasks, fields, ctx, settings, status, onStatus }: DateViewProps) {
  const model = useMemo(() => dateViewModel(tasks, status, ctx), [tasks, status, ctx])
  // Row fields that no longer exist are skipped.
  const rowFields = useMemo(
    () =>
      settings.columns.flatMap((key) => {
        const f = fields.find((x) => x.key === key)
        return f ? [f] : []
      }),
    [settings.columns, fields],
  )

  const undatedLabel = status === 'completed' ? 'No completion date' : 'No due date'
  const empty = model.timeline.length === 0 && (model.done?.tasks.length ?? 0) === 0

  if (empty) return <p className="text-sm text-ink-faint">No tasks match.</p>

  return (
    <div>
      <div className="flex flex-col gap-4">
        {model.timeline.map((item) => (
          <TimelineEntry
            key={item.key}
            item={item}
            undatedLabel={undatedLabel}
            fields={rowFields}
            ctx={ctx}
          />
        ))}
      </div>

      {model.done && model.done.tasks.length > 0 && (
        <section className="mt-8 border-t border-line pt-6">
          <h2 className="mb-2 text-xs font-bold uppercase tracking-wide text-ink-faint">Done</h2>
          <ul className="rounded-[12px] border border-line bg-surface">
            {model.done.tasks.map((task) => (
              <TaskRow key={task.id} task={task} fields={rowFields} ctx={ctx} overdue={false} />
            ))}
          </ul>
          {model.done.capped && (
            <button
              type="button"
              onClick={() => onStatus('completed')}
              className="mt-2 text-xs text-ink-muted underline hover:text-ink"
            >
              Show all completed ({model.done.total})
            </button>
          )}
        </section>
      )}
    </div>
  )
}

function TimelineEntry({
  item,
  undatedLabel,
  fields,
  ctx,
}: {
  item: TimelineItem
  undatedLabel: string
  fields: BoardField[]
  ctx: BoardContext
}) {
  if (item.type === 'month') {
    return <h2 className="mt-4 text-xl font-bold text-ink first:mt-0">{item.label}</h2>
  }
  if (item.type === 'week') {
    return (
      <div className="flex items-center gap-3 pt-1">
        <span className="text-[11px] font-medium text-ink-faint">{item.label}</span>
        <div className="h-px flex-1 bg-line" />
      </div>
    )
  }
  return (
    <section>
      <h3
        className="mb-2 text-xs font-bold uppercase tracking-wide"
        style={{ color: item.overdue ? 'var(--over)' : 'var(--ink-faint)' }}
      >
        {item.date === null ? undatedLabel : item.label}
      </h3>
      <ul className="rounded-[12px] border border-line bg-surface">
        {item.tasks.map((task) => (
          <TaskRow key={task.id} task={task} fields={fields} ctx={ctx} overdue={item.overdue} />
        ))}
      </ul>
    </section>
  )
}

/** One task: completion circle, title, the Overdue tag, then one value per row field
 *  (an em dash when unset), rendered as the List renders that field. */
function TaskRow({
  task,
  fields,
  ctx,
  overdue,
}: {
  task: Task
  fields: BoardField[]
  ctx: BoardContext
  overdue: boolean
}) {
  const { done, pending, toggle } = useToggleDone(task)

  return (
    <li
      className={`flex items-center gap-3 border-b border-line px-3 py-2 last:border-b-0 ${done ? 'opacity-60' : ''}`}
      // A left bar rather than a red row, plus the "Overdue" word: colour alone isn't a signal everyone can read.
      style={overdue ? { boxShadow: 'inset 3px 0 0 0 var(--over)' } : undefined}
    >
      <CompletionCircle name={task.name} done={done} pending={pending} onToggle={toggle} />
      <Link
        to={`/tasks/${task.id}`}
        draggable={false}
        className={`min-w-0 flex-auto truncate text-sm text-ink hover:underline ${done ? 'line-through' : ''}`}
      >
        {task.name}
      </Link>
      <PlanChip planId={task.plan_id} />
      {overdue && (
        <span
          className="shrink-0 rounded-full px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wide"
          style={{ background: 'var(--blush)', color: 'var(--over)' }}
        >
          Overdue
        </span>
      )}
      {fields.map((field) => (
        <span key={field.key} title={field.label} className="block max-w-[12rem] shrink-0 truncate text-xs text-ink-muted">
          <FieldValue task={task} field={field} ctx={ctx} />
        </span>
      ))}
    </li>
  )
}
