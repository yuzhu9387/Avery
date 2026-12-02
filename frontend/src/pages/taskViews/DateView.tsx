import { useMemo } from 'react'
import { Link } from 'react-router-dom'

import type { AveryEvent, StatusFilter, Task } from '../../api/types'
import { TagChip } from '../../components/TagChip'
import { CompletionCircle } from '../../components/taskBoard/CompletionCircle'
import { useTagMap } from '../../hooks/useTags'
import { useToggleDone } from '../../hooks/useToggleDone'
import { formatLocal, formatDate, formatTimeRange, parseLocal } from '../../lib/datetime'
import { formatDueDate, nextUpcomingEvent } from '../../lib/taskGroups'
import { dateViewModel, type TimelineItem } from '../../lib/taskBoard/dateView'
import type { TaskViewProps } from './types'

interface DateViewProps extends TaskViewProps {
  status: StatusFilter
  /** The shared status filter lives above the view, so "Show all completed" needs its setter. */
  onStatus: (status: StatusFilter) => void
}

type TagMap = ReturnType<typeof useTagMap>

/** Active tasks by due date (completion date under Completed), with month headings and
 *  week dividers from `dateViewModel`, then the capped Done section under All. */
export function DateView({ tasks, ctx, status, onStatus }: DateViewProps) {
  const tagMap = useTagMap()
  const { today, eventsByTask } = ctx
  const now = useMemo(() => formatLocal(new Date()), [])
  const model = useMemo(() => dateViewModel(tasks, status, ctx), [tasks, status, ctx])

  const undatedLabel = status === 'completed' ? 'No completion date' : 'No due date'
  const empty = model.timeline.length === 0 && (model.done?.tasks.length ?? 0) === 0

  if (empty) return <p className="text-sm text-ink-faint">No tasks match.</p>

  const eventFor = (task: Task) => nextUpcomingEvent(eventsByTask.get(task.id) ?? [], now)

  return (
    <div>
      <div className="flex flex-col gap-4">
        {model.timeline.map((item) => (
          <TimelineEntry
            key={item.key}
            item={item}
            undatedLabel={undatedLabel}
            tagMap={tagMap}
            today={today}
            eventFor={eventFor}
          />
        ))}
      </div>

      {model.done && model.done.tasks.length > 0 && (
        <section className="mt-8 border-t border-line pt-6">
          <h2 className="mb-2 text-xs font-bold uppercase tracking-wide text-ink-faint">Done</h2>
          <ul className="rounded-[12px] border border-line bg-surface">
            {model.done.tasks.map((task) => (
              <TaskRow key={task.id} task={task} tagMap={tagMap} event={null} today={today} overdue={false} />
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
  tagMap,
  today,
  eventFor,
}: {
  item: TimelineItem
  undatedLabel: string
  tagMap: TagMap
  today: string
  eventFor: (task: Task) => AveryEvent | null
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
          <TaskRow
            key={task.id}
            task={task}
            tagMap={tagMap}
            event={eventFor(task)}
            today={today}
            overdue={item.overdue}
          />
        ))}
      </ul>
    </section>
  )
}

/** The one row of times worth showing: the task's next upcoming event, with its
 *  date prefixed only when that date isn't today. An em dash means no events. */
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
}: {
  task: Task
  tagMap: TagMap
  event: AveryEvent | null
  today: string
  overdue: boolean
}) {
  const { done, pending, toggle } = useToggleDone(task)
  const extraTags = task.tag_ids.length - 1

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
        className={`flex-1 truncate text-sm text-ink hover:underline ${done ? 'line-through' : ''}`}
      >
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
      {!done && (
        <span className="shrink-0 text-xs" style={{ color: overdue ? 'var(--over)' : 'var(--ink-faint)' }}>
          {timeLabel(event, today)}
        </span>
      )}
      {task.tag_ids.length > 0 && (
        <div className="flex shrink-0 items-center gap-1">
          <TagChip tag={tagMap.get(task.tag_ids[0])} size="xs" />
          {extraTags > 0 && <span className="text-xs text-ink-faint">+{extraTags}</span>}
        </div>
      )}
    </li>
  )
}
