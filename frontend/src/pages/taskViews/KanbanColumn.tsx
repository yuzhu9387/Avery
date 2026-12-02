import { InsertionLine } from '../../components/taskBoard/InsertionLine'
import { NewTaskInput } from '../../components/taskBoard/NewTaskInput'
import { TaskCard } from '../../components/taskBoard/TaskCard'
import type { DragState } from '../../hooks/useBoardDrag'
import type { BoardContext } from '../../lib/taskBoard/derive'
import type { BoardField } from '../../lib/taskBoard/fields'
import type { TaskGroup } from '../../lib/taskBoard/group'

export const COLUMN_WIDTH = 272

/** One Kanban column: header (dot, label, count), its cards, then the New task foot.
 *  The header and the body are both drop zones, so an empty column can take a card. */
export function KanbanColumn({
  group,
  cardFields,
  ctx,
  drag,
  dragProps,
  dropError,
}: {
  group: TaskGroup
  cardFields: BoardField[]
  ctx: BoardContext
  drag: DragState | null
  dragProps: (taskId: number, groupKey: string) => { onPointerDown: (e: React.PointerEvent) => void }
  dropError: { taskId: number; message: string } | null
}) {
  // The insertion point, only while the pointer is over this column and may drop here.
  const over = drag?.over?.group === group.key && drag.over.allowed ? drag.over : null
  const at = over ? (over.index ?? group.tasks.length) : null
  const last = group.tasks.length - 1
  return (
    <section
      aria-label={group.label}
      className={`flex min-h-0 shrink-0 flex-col rounded-[10px] bg-[var(--bg)] ${group.muted ? 'opacity-60' : ''}`}
      style={{ width: COLUMN_WIDTH }}
    >
      <div
        data-board-group={group.key}
        data-board-edge="start"
        className="flex shrink-0 items-center gap-2 px-3 py-2 text-sm font-medium text-ink"
      >
        {group.colorVar && <span className="size-2 shrink-0 rounded-full" style={{ background: group.colorVar }} aria-hidden />}
        <span className="min-w-0 truncate" style={group.overdue ? { color: 'var(--over)' } : undefined}>
          {group.label}
        </span>
        <span className="text-xs font-normal text-ink-faint">{group.tasks.length}</span>
      </div>
      <div
        data-board-group={group.key}
        className="relative flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto overscroll-y-contain px-2 pb-2"
      >
        {at === 0 && group.tasks.length === 0 && <InsertionLine at="before" />}
        {group.tasks.map((task, i) => (
          <TaskCard
            key={task.id}
            task={task}
            fields={cardFields}
            ctx={ctx}
            groupKey={group.key}
            index={i}
            dragProps={dragProps(task.id, group.key)}
            lifted={drag?.taskId === task.id}
            line={at === i ? 'before' : at === group.tasks.length && i === last ? 'after' : null}
            dropError={dropError?.taskId === task.id ? dropError.message : null}
          />
        ))}
        {!group.muted && (
          <div className="px-1 pt-1">
            <NewTaskInput group={group} />
          </div>
        )}
      </div>
    </section>
  )
}
