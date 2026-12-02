import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'

import type { AveryEvent, Task } from '../../api/types'
import { TagChip } from '../../components/TagChip'
import { useTagMap } from '../../hooks/useTags'
import { useUpdateTask } from '../../hooks/useTasks'
import { formatLocal, formatDate, formatTimeRange, parseLocal } from '../../lib/datetime'
import {
  doneTasksSorted,
  formatDueDate,
  nextUpcomingEvent,
  paginateActiveTasksByDueDate,
} from '../../lib/taskGroups'
import type { TaskViewProps } from './types'

const PAGE_SIZE = 20
const DONE_CAP = 20

/** Today's date-grouped list, moved here unchanged; Task 19 rebuilds it. */
export function DateView({ tasks, ctx }: TaskViewProps) {
  const [page, setPage] = useState(1)
  const tagMap = useTagMap()
  const eventsByTask = ctx.eventsByTask
  const today = ctx.today
  const now = useMemo(() => formatLocal(new Date()), [])

  const paged = useMemo(
    () => paginateActiveTasksByDueDate(tasks, today, page, PAGE_SIZE, eventsByTask),
    [tasks, today, page, eventsByTask],
  )
  const done = useMemo(() => doneTasksSorted(tasks, DONE_CAP), [tasks])
  const totalDone = useMemo(() => tasks.filter((t) => t.status === 'done').length, [tasks])

  const updateTask = useUpdateTask()
  const toggleDone = (task: Task) => {
    updateTask.mutate({ id: task.id, body: { status: task.status === 'done' ? 'todo' : 'done' } })
  }

  return (
    <div>
      {paged.groups.length === 0 ? (
        <p className="text-sm text-ink-faint">No active tasks.</p>
      ) : (
        <div className="flex flex-col gap-6">
          {paged.groups.map((group) => (
            <section key={group.key}>
              <h2
                className="mb-2 text-xs font-bold uppercase tracking-wide"
                style={{ color: group.overdue ? 'var(--over)' : 'var(--ink-faint)' }}
              >
                {group.dueDate ? formatDueDate(group.dueDate) : 'No due date'}
              </h2>
              <ul className="rounded-[12px] border border-line bg-surface">
                {group.tasks.map((task) => (
                  <TaskRow
                    key={task.id}
                    task={task}
                    tagMap={tagMap}
                    event={nextUpcomingEvent(eventsByTask.get(task.id) ?? [], now)}
                    today={today}
                    overdue={group.overdue}
                    onToggleDone={toggleDone}
                  />
                ))}
              </ul>
            </section>
          ))}
        </div>
      )}

      {paged.pageCount > 1 && (
        <div className="mt-4 flex items-center justify-center gap-4 text-sm">
          <button
            type="button"
            aria-label="Previous page"
            disabled={paged.page <= 1}
            onClick={() => setPage((p) => p - 1)}
            className="rounded-full px-2 py-1 text-ink-muted transition-colors hover:bg-[var(--pale)]/50 hover:text-ink disabled:opacity-30"
          >
            ‹
          </button>
          <span className="text-ink-muted">
            Page {paged.page} of {paged.pageCount}
          </span>
          <button
            type="button"
            aria-label="Next page"
            disabled={paged.page >= paged.pageCount}
            onClick={() => setPage((p) => p + 1)}
            className="rounded-full px-2 py-1 text-ink-muted transition-colors hover:bg-[var(--pale)]/50 hover:text-ink disabled:opacity-30"
          >
            ›
          </button>
        </div>
      )}

      <section className="mt-8 border-t border-line pt-6">
        <h2 className="mb-2 text-xs font-bold uppercase tracking-wide text-ink-faint">Done</h2>
        {done.length === 0 ? (
          <p className="text-sm text-ink-faint">Nothing done yet.</p>
        ) : (
          <>
            <ul className="rounded-[12px] border border-line bg-surface">
              {done.map((task) => (
                <DoneRow key={task.id} task={task} tagMap={tagMap} onToggleDone={toggleDone} />
              ))}
            </ul>
            {totalDone > DONE_CAP && (
              <p className="mt-2 text-xs text-ink-faint">
                Showing the {DONE_CAP} most recently completed of {totalDone}.
              </p>
            )}
          </>
        )}
      </section>
    </div>
  )
}

/** The one row of times worth showing: the task's next upcoming event, with its
 *  date prefixed only when that date isn't today — today's own time range doesn't
 *  need the date restated. An em dash stands in for "no events at all". */
function timeLabel(event: AveryEvent | null, today: string): string {
  if (!event) return '—'
  const eventDate = formatDate(parseLocal(event.start_at))
  const range = formatTimeRange(event.start_at, event.end_at)
  return eventDate === today ? range : `${formatDueDate(eventDate)} ${range}`
}

function TaskRow({
  task,
  tagMap,
  event,
  today,
  overdue,
  onToggleDone,
}: {
  task: Task
  tagMap: ReturnType<typeof useTagMap>
  event: AveryEvent | null
  today: string
  /** From the row's own due-date section, so "late" is decided in one place
   *  (`groupActiveTasksByDueDate`) rather than recomputed per row and risking a row
   *  that disagrees with the heading above it. */
  overdue: boolean
  onToggleDone: (task: Task) => void
}) {
  const extraTags = task.tag_ids.length - 1

  return (
    <li
      className="flex items-center gap-3 border-b border-line px-3 py-2 last:border-b-0"
      // A left bar rather than a red row: tinting the whole row would fight the
      // category chip for meaning, and colour alone is not a signal everyone can
      // read — hence the "Overdue" word as well.
      style={overdue ? { boxShadow: 'inset 3px 0 0 0 var(--over)' } : undefined}
    >
      <input
        type="checkbox"
        checked={task.status === 'done'}
        onChange={() => onToggleDone(task)}
        aria-label={`Mark ${task.name} done`}
      />
      <Link to={`/tasks/${task.id}`} className="flex-1 truncate text-sm text-ink hover:underline">
        {task.name}
      </Link>
      {overdue && (
        <span
          className="shrink-0 rounded-full px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wide"
          style={{ background: 'var(--blush)', color: 'var(--over)' }}
        >
          Overdue
        </span>
      )}
      <span
        className="shrink-0 text-xs"
        style={{ color: overdue ? 'var(--over)' : 'var(--ink-faint)' }}
      >
        {timeLabel(event, today)}
      </span>
      {task.tag_ids.length > 0 && (
        <div className="flex shrink-0 items-center gap-1">
          <TagChip tag={tagMap.get(task.tag_ids[0])} size="xs" />
          {extraTags > 0 && <span className="text-xs text-ink-faint">+{extraTags}</span>}
        </div>
      )}
    </li>
  )
}

function DoneRow({
  task,
  tagMap,
  onToggleDone,
}: {
  task: Task
  tagMap: ReturnType<typeof useTagMap>
  onToggleDone: (task: Task) => void
}) {
  const extraTags = task.tag_ids.length - 1

  return (
    <li className="flex items-center gap-3 border-b border-line px-3 py-2 opacity-60 last:border-b-0">
      <input
        type="checkbox"
        checked
        onChange={() => onToggleDone(task)}
        aria-label={`Mark ${task.name} not done`}
      />
      <Link to={`/tasks/${task.id}`} className="flex-1 truncate text-sm text-ink line-through hover:underline">
        {task.name}
      </Link>
      {task.tag_ids.length > 0 && (
        <div className="flex shrink-0 items-center gap-1">
          <TagChip tag={tagMap.get(task.tag_ids[0])} size="xs" />
          {extraTags > 0 && <span className="text-xs text-ink-faint">+{extraTags}</span>}
        </div>
      )}
    </li>
  )
}
