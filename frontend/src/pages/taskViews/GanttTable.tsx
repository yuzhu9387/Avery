import { Link, useNavigate } from 'react-router-dom'

import { CompletionCircle } from '../../components/taskBoard/CompletionCircle'
import { FieldValue } from '../../components/taskBoard/fieldDisplay'
import { useToggleDone } from '../../hooks/useToggleDone'
import type { Task } from '../../api/types'
import type { BoardContext } from '../../lib/taskBoard/derive'
import type { BoardField } from '../../lib/taskBoard/fields'
import { HEADER_ROW_HEIGHT, ROW_HEIGHT, type GanttRow } from '../../lib/taskBoard/ganttLayout'

const TABLE_TITLE_WIDTH = 260
const TABLE_COLUMN_WIDTH = 120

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
      className="grid cursor-pointer items-center border-b border-line hover:bg-[var(--pale)]/30"
      style={{ gridTemplateColumns: template, height: ROW_HEIGHT }}
    >
      <div className="flex min-w-0 items-center gap-2 px-2">
        <CompletionCircle name={task.name} done={done} pending={toggle.pending} onToggle={toggle.toggle} />
        <Link
          to={`/tasks/${task.id}`}
          draggable={false}
          title={toggle.error ?? undefined}
          className={`min-w-0 flex-1 truncate text-sm hover:underline ${done ? 'text-ink-faint line-through' : 'text-ink'}`}
        >
          {task.name}
        </Link>
      </div>
      {columns.map((field) => (
        <div key={field.key} className={`min-w-0 truncate px-2 text-sm text-ink-muted ${done ? 'opacity-60' : ''}`}>
          <FieldValue task={task} field={field} ctx={ctx} />
        </div>
      ))}
    </div>
  )
}

/** The Gantt table: sticky header, then one fixed-height row per group header or task. */
export function GanttTable({
  rows,
  columns,
  ctx,
  onToggleGroup,
  onCollapse,
}: {
  rows: GanttRow[]
  columns: BoardField[]
  ctx: BoardContext
  onToggleGroup: (key: string) => void
  onCollapse: () => void
}) {
  const template = `${TABLE_TITLE_WIDTH}px repeat(${columns.length}, ${TABLE_COLUMN_WIDTH}px)`
  return (
    <div role="table" aria-label="Tasks" className="shrink-0 border-r border-line-strong bg-surface">
      <div
        role="row"
        className="sticky top-0 z-10 grid items-end border-b border-line bg-surface text-xs font-medium uppercase tracking-wide text-ink-faint"
        style={{ gridTemplateColumns: template, height: HEADER_ROW_HEIGHT * 2 }}
      >
        <div className="flex items-center justify-between px-2 py-1.5">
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
      {rows.map((row) =>
        row.kind === 'group' ? (
          <section key={`g:${row.group.key}`} aria-label={row.group.label} className={row.group.muted ? 'opacity-60' : undefined}>
            <div className="flex items-center border-b border-line bg-[var(--bg)]" style={{ height: ROW_HEIGHT }}>
              <button
                type="button"
                aria-expanded={!row.collapsed}
                onClick={() => onToggleGroup(row.group.key)}
                className="flex items-center gap-2 px-2 text-left text-sm font-medium text-ink"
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
