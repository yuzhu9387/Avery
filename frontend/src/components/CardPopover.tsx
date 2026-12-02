import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef } from 'react'
import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'

import { errorMessage } from '../api/client'
import { deleteEvent } from '../api/events'
import { qk } from '../api/keys'
import { getTask } from '../api/tasks'
import { invalidateCalendar } from '../api/invalidate'
import { useEventMutations } from '../hooks/useEventMutations'
import { useArchiveTask, useUpdateTask } from '../hooks/useTasks'
import { useTagMap } from '../hooks/useTags'
import type { CalendarItem } from '../lib/calendarItems'
import { popoverRows, sourceLabel, whenLine } from '../lib/cardPopover'
import { formatDate } from '../lib/datetime'
import { formatDueDate } from '../lib/taskGroups'
import { AnchoredPanel } from './AnchoredPanel'
import { IconTrash } from './icons'
import { StatusBar } from './StatusBar'
import { TagChip } from './TagChip'

const STATUS_LABEL = { todo: 'Todo', doing: 'Doing', done: 'Done', archived: 'Archived' } as const

function IconButton({ label, onClick, children, danger }: {
  label: string
  onClick: () => void
  children: ReactNode
  danger?: boolean
}) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      onClick={onClick}
      className={`flex items-center rounded-[6px] px-1.5 py-1 leading-none transition-colors hover:bg-[var(--pale)]/60 ${
        danger ? 'opacity-55 hover:opacity-100' : ''
      }`}
      style={{ color: danger ? 'var(--over)' : 'var(--ink-muted)' }}
    >
      {children}
    </button>
  )
}

function Row({ icon, label, children }: { icon: string; label: string; children: ReactNode }) {
  return (
    <div className="flex items-start gap-2 text-sm">
      <span aria-hidden className="w-4 shrink-0 text-center text-ink-faint">{icon}</span>
      <span className="sr-only">{label}</span>
      <div className="min-w-0 flex-1">{children}</div>
    </div>
  )
}

/**
 * A card's quick view, Lark-style: what it is, when, its details, and the one or
 * two actions worth taking without leaving the calendar. Viewing only — every
 * field is edited on the full page behind "More details".
 *
 * One shell, two variants: an event (time on the calendar) and a timed task drawn
 * on the grid (a thing to do — its own status, due date and page).
 */
export function CardPopover({ item, onClose }: { item: CalendarItem; onClose: () => void }) {
  const queryClient = useQueryClient()
  const tagMap = useTagMap()
  const closeRef = useRef<HTMLButtonElement>(null)
  const isTask = item.kind === 'task' && item.taskId !== null
  const linkedTaskId = isTask ? item.taskId : item.task_id
  // The task variant's own task, or the event's linked task: from the cache when the
  // task pages have loaded it, else one fetch. Nothing to fetch for a plain event.
  const task = useQuery({
    queryKey: qk.task(linkedTaskId ?? -1),
    queryFn: () => getTask(linkedTaskId!),
    enabled: linkedTaskId !== null,
  })
  const taskData = linkedTaskId !== null ? task.data : undefined

  const { complete, uncomplete } = useEventMutations()
  const updateTask = useUpdateTask()
  const archiveTask = useArchiveTask()
  const remove = useMutation({
    mutationFn: () => deleteEvent(item.id),
    onSuccess: () => {
      invalidateCalendar(queryClient)
      onClose()
    },
  })

  useEffect(() => closeRef.current?.focus(), [item.id])

  const done = isTask ? taskData?.status === 'done' : item.completed_at !== null
  const isRoutine = item.source === 'routine'
  const page = isTask ? `/tasks/${item.taskId}` : `/events/${item.id}`
  const color = tagMap.get(item.tag_ids[0])?.color ?? 'var(--line-strong)'
  const rows = popoverRows(item)
  const error = complete.error ?? uncomplete.error ?? remove.error ?? updateTask.error ?? archiveTask.error
  const today = formatDate(new Date())

  return (
    <AnchoredPanel
      anchor={`[data-event-id="${item.id}"]`}
      width={360}
      label={item.title}
      onClose={onClose}
      consumeOutsideClick
    >
      <div className="-mt-1 mb-2 flex justify-end gap-0.5">
        {isTask ? (
          <IconButton
            label="Archive"
            danger
            onClick={() => archiveTask.mutate(item.taskId!, { onSuccess: onClose })}
          >
            <IconTrash width={13} height={13} />
          </IconButton>
        ) : (
          <IconButton label="Delete" danger onClick={() => remove.mutate()}>
            <IconTrash width={13} height={13} />
          </IconButton>
        )}
        <button
          ref={closeRef}
          type="button"
          aria-label="Close"
          onClick={onClose}
          className="rounded-[6px] px-1.5 py-1 text-[15px] leading-none text-ink-muted transition-colors hover:bg-[var(--pale)]/60 hover:text-ink"
        >
          ×
        </button>
      </div>

      <div className="flex items-start gap-2">
        <span aria-hidden className="mt-1.5 size-3 shrink-0 rounded-[3px]" style={{ background: color }} />
        <div className="min-w-0 flex-1">
          <h2
            className="break-words text-base font-semibold leading-snug text-ink"
            style={done ? { textDecoration: 'line-through' } : undefined}
          >
            {item.title}
          </h2>
          <p className="mt-0.5 text-xs text-ink-muted">{whenLine(item)}</p>
        </div>
      </div>

      {isTask && taskData && taskData.status !== 'archived' && (
        <div className="mt-3 pl-5">
          <StatusBar
            status={taskData.status}
            disabled={updateTask.isPending}
            onChange={(status) => updateTask.mutate({ id: taskData.id, body: { status } })}
          />
        </div>
      )}

      <div className="mt-3 flex flex-col gap-2 pl-0.5">
        {rows.includes('categories') && (
          <Row icon="◆" label="Categories">
            <span className="flex flex-wrap gap-1">
              {item.tag_ids.map((id) => (
                <TagChip key={id} tag={tagMap.get(id)} size="xs" />
              ))}
            </span>
          </Row>
        )}
        {isTask && taskData?.due_date && (
          <Row icon="⚑" label="Due">
            <span
              style={{
                color: taskData.due_date < today && taskData.status !== 'done' ? 'var(--over)' : undefined,
              }}
            >
              Due {formatDueDate(taskData.due_date)}
            </span>
          </Row>
        )}
        {rows.includes('source') && (
          <Row icon="◎" label="Source">
            <span className="text-ink-muted">{sourceLabel(item.source)}</span>
          </Row>
        )}
        {rows.includes('notes') && (
          <Row icon="≡" label="Notes">
            <p className="line-clamp-3 whitespace-pre-line text-ink-muted">{item.notes}</p>
          </Row>
        )}
        {rows.includes('task') && (
          <Row icon="✓" label="Task">
            <Link to={`/tasks/${item.task_id}`} className="text-ink hover:underline">
              {taskData?.name ?? 'Linked task'}
            </Link>
            {taskData && <span className="ml-1.5 text-xs text-ink-faint">({STATUS_LABEL[taskData.status]})</span>}
          </Row>
        )}
      </div>

      {error && (
        <p className="mt-2 text-xs" style={{ color: 'var(--over)' }}>
          {errorMessage(error)}
        </p>
      )}

      <div className="mt-4 flex items-center justify-between">
        {!isTask && !isRoutine ? (
          <button
            type="button"
            onClick={() => (done ? uncomplete.mutate(item.id) : complete.mutate(item.id))}
            disabled={complete.isPending || uncomplete.isPending}
            className="rounded-[8px] px-3 py-1.5 text-sm font-bold disabled:opacity-60"
            style={{ background: 'var(--pale)' }}
          >
            {done ? 'Undo' : 'Mark done'}
          </button>
        ) : (
          <span />
        )}
        <Link to={page} className="text-sm text-ink-muted hover:text-ink">
          More details ›
        </Link>
      </div>
    </AnchoredPanel>
  )
}
