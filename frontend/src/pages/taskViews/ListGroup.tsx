import { InsertionLine } from '../../components/taskBoard/InsertionLine'
import { NewTaskInput } from '../../components/taskBoard/NewTaskInput'
import type { BoardContext } from '../../lib/taskBoard/derive'
import type { BoardField } from '../../lib/taskBoard/fields'
import type { TaskGroup } from '../../lib/taskBoard/group'
import type { DragState } from '../../hooks/useBoardDrag'
import { ListRow } from './ListRow'

/** The grid row holding the group's inline New task control. */
function NewTaskRow({ group, template, line }: { group: TaskGroup; template: string; line: boolean }) {
  return (
    <div
      role="row"
      data-board-group={group.key}
      className="relative grid border-b border-line"
      style={{ gridTemplateColumns: template }}
    >
      {line && <InsertionLine at="before" />}
      <div className="sticky left-0 z-10 bg-surface px-2 py-1">
        <NewTaskInput group={group} />
      </div>
    </div>
  )
}

/** A collapsible group: header (dot, label, count), its rows, then the New task row. */
export function ListGroup({
  group,
  columns,
  ctx,
  template,
  collapsed,
  onToggle,
  drag,
  dragProps,
  dropError,
}: {
  group: TaskGroup
  columns: BoardField[]
  ctx: BoardContext
  template: string
  collapsed: boolean
  onToggle: () => void
  drag: DragState | null
  dragProps: (taskId: number, groupKey: string) => { onPointerDown: (e: React.PointerEvent) => void }
  /** A failed drop, shown under the row it concerns. */
  dropError: { taskId: number; message: string } | null
}) {
  // The insertion point, only while the pointer is over this group and may drop here.
  const over = drag?.over?.group === group.key && drag.over.allowed ? drag.over : null
  const at = over ? (over.index ?? group.tasks.length) : null
  return (
    <section aria-label={group.label} className={group.muted ? 'opacity-60' : undefined}>
      <div
        data-board-group={group.key}
        data-board-edge={collapsed ? undefined : 'start'}
        className="border-b border-line bg-[var(--bg)]"
      >
        <button
          type="button"
          aria-expanded={!collapsed}
          onClick={onToggle}
          className="sticky left-0 z-10 flex w-fit items-center gap-2 bg-[var(--bg)] px-2 py-1.5 text-left text-sm font-medium text-ink"
        >
          <span className="w-3 text-xs text-ink-faint" aria-hidden>
            {collapsed ? '▸' : '▾'}
          </span>
          {group.colorVar && (
            <span className="size-2 shrink-0 rounded-full" style={{ background: group.colorVar }} aria-hidden />
          )}
          <span style={group.overdue ? { color: 'var(--over)' } : undefined}>{group.label}</span>
          <span className="text-xs font-normal text-ink-faint">{group.tasks.length}</span>
        </button>
      </div>
      {!collapsed && (
        <>
          {group.tasks.map((task, i) => (
            <ListRow
              key={task.id}
              task={task}
              columns={columns}
              ctx={ctx}
              template={template}
              groupKey={group.key}
              index={i}
              dragProps={dragProps(task.id, group.key)}
              lifted={drag?.taskId === task.id}
              line={at === i ? 'before' : at === group.tasks.length && i === group.tasks.length - 1 ? 'after' : null}
              dropError={dropError?.taskId === task.id ? dropError.message : null}
            />
          ))}
          {!group.muted && <NewTaskRow group={group} template={template} line={at === 0 && group.tasks.length === 0} />}
        </>
      )}
    </section>
  )
}
