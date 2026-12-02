import { Link, useNavigate } from 'react-router-dom'

import { PlanChip } from '../../components/plans/PlanChip'
import { CompletionCircle } from '../../components/taskBoard/CompletionCircle'
import { FieldValue } from '../../components/taskBoard/fieldDisplay'
import { useToggleDone } from '../../hooks/useToggleDone'
import type { Task } from '../../api/types'
import type { BoardContext } from '../../lib/taskBoard/derive'
import type { BoardField } from '../../lib/taskBoard/fields'
import {
  HEADER_ROW_HEIGHT,
  ROW_HEIGHT,
  TABLE_COLUMN_WIDTH,
  TABLE_TITLE_WIDTH,
  tableNaturalWidth,
  type GanttRow,
} from '../../lib/taskBoard/ganttLayout'

const templateFor = (n: number) => `${TABLE_TITLE_WIDTH}px repeat(${n}, ${TABLE_COLUMN_WIDTH}px)`

function TaskRow({ task, columns, ctx, template }: { task: Task; columns: BoardField[]; ctx: BoardContext; template: string }) {
  const navigate = useNavigate()
  const toggle = useToggleDone(task)
  const done = toggle.done
  return (
    <div
      role="row"
      onClick={(e) => {
        if (!(e.target as HTMLElement).closest('a,button')) navigate(`/tasks/${task.id}`)
      }}
      className="grid cursor-pointer items-center border-b border-line"
      style={{ gridTemplateColumns: template, height: ROW_HEIGHT, width: tableNaturalWidth(columns.length) }}
    >
      <div className="sticky left-0 z-[1] flex min-w-0 items-center gap-2 bg-surface px-2">
        <CompletionCircle name={task.name} done={done} pending={toggle.pending} onToggle={toggle.toggle} />
        <Link
          to={`/tasks/${task.id}`}
          draggable={false}
          title={toggle.error ?? undefined}
          className={`min-w-0 flex-auto truncate text-sm hover:underline ${done ? 'text-ink-faint line-through' : 'text-ink'}`}
        >
          {task.name}
        </Link>
        <PlanChip planId={task.plan_id} />
      </div>
      {columns.map((field) => (
        <div key={field.key} className={`min-w-0 truncate px-2 text-sm text-ink-muted ${done ? 'opacity-60' : ''}`}>
          <FieldValue task={task} field={field} ctx={ctx} />
        </div>
      ))}
    </div>
  )
}

/** The table's header row. Clipped by its parent, whose scrollLeft follows the body's. */
export function GanttTableHeader({ columns, onCollapse }: { columns: BoardField[]; onCollapse: () => void }) {
  return (
    <div
      role="row"
      className="grid items-end border-b border-line bg-surface text-xs font-medium uppercase tracking-wide text-ink-faint"
      style={{ gridTemplateColumns: templateFor(columns.length), height: HEADER_ROW_HEIGHT * 2, width: tableNaturalWidth(columns.length) }}
    >
      <div className="sticky left-0 z-[1] flex items-center justify-between bg-surface px-2 py-1.5">
        Task title
        <button
          type="button"
          aria-label="Collapse table"
          title="Collapse table"
          onClick={onCollapse}
          className="rounded px-1.5 text-sm normal-case text-ink-muted hover:bg-[var(--pale)]/50 hover:text-ink"
        >
          «
        </button>
      </div>
      {columns.map((f) => (
        <div key={f.key} className="truncate px-2 py-1.5">
          {f.label}
        </div>
      ))}
    </div>
  )
}

/** The table body: one fixed-height row per group header or task. */
export function GanttTableBody({
  rows,
  columns,
  ctx,
  onToggleGroup,
}: {
  rows: GanttRow[]
  columns: BoardField[]
  ctx: BoardContext
  onToggleGroup: (key: string) => void
}) {
  const template = templateFor(columns.length)
  return (
    <div role="table" aria-label="Tasks" style={{ width: tableNaturalWidth(columns.length) }}>
      {rows.map((row) =>
        row.kind === 'group' ? (
          <section key={`g:${row.group.key}`} aria-label={row.group.label} className={row.group.muted ? 'opacity-60' : undefined}>
            <div className="flex items-center border-b border-line bg-[var(--bg)]" style={{ height: ROW_HEIGHT }}>
              <button
                type="button"
                aria-expanded={!row.collapsed}
                onClick={() => onToggleGroup(row.group.key)}
                className="sticky left-0 flex items-center gap-2 bg-[var(--bg)] px-2 text-left text-sm font-medium text-ink"
              >
                <span className="w-3 text-xs text-ink-faint" aria-hidden>
                  {row.collapsed ? '▸' : '▾'}
                </span>
                {row.group.colorVar && (
                  <span className="size-2 shrink-0 rounded-full" style={{ background: row.group.colorVar }} aria-hidden />
                )}
                <span style={row.group.overdue ? { color: 'var(--over)' } : undefined}>{row.group.label}</span>
                <span className="text-xs font-normal text-ink-faint">{row.group.tasks.length}</span>
              </button>
            </div>
          </section>
        ) : (
          <div key={`t:${row.task.id}`} className={row.group.muted ? 'opacity-60' : undefined}>
            <TaskRow task={row.task} columns={columns} ctx={ctx} template={template} />
          </div>
        ),
      )}
    </div>
  )
}
