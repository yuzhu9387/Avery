import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useNavigate, useParams } from 'react-router-dom'

import { qk } from '../api/keys'
import { createReminder, deleteReminder, listReminders, updateReminder } from '../api/reminders'
import { errorMessage } from '../api/client'
import { invalidateCalendar } from '../api/invalidate'
import { getTaskSeries, setTaskRepeat } from '../api/tasks'
import type { Channel, Priority, Reminder, RepeatSpec, Task } from '../api/types'
import { Modal } from '../components/Modal'
import { RepeatEditor, repeatEditorKey } from '../components/RepeatEditor'
import { SeriesLists } from '../components/SeriesLists'
import { useSeriesScope } from '../components/SeriesScopeDialog'
import { TagChip } from '../components/TagChip'
import { StatusBar } from '../components/StatusBar'
import { TaskFieldsSection } from '../components/taskBoard/TaskFieldsSection'
import { useArchiveTask, useTask, useTaskStats, useUpdateTask } from '../hooks/useTasks'
import { useTags } from '../hooks/useTags'
import { formatDate, formatLocal, formatMinutes, formatTimeRange, mondayOf, parseLocal } from '../lib/datetime'
import type { AveryEvent } from '../api/types'
import { needsScope, specFromRule, taskSeriesEntry } from '../lib/repeatDraft'

const PRIORITIES: Priority[] = ['low', 'normal', 'high']
const CHANNELS: Channel[] = ['inapp', 'lark', 'both']

const INPUT = 'rounded-[8px] border border-line bg-surface px-2 py-1.5 text-sm text-ink'

function remindAtLabel(s: string): string {
  const d = parseLocal(s)
  const hh = String(d.getHours()).padStart(2, '0')
  const mm = String(d.getMinutes()).padStart(2, '0')
  return `${formatDate(d)} ${hh}:${mm}`
}

export default function TaskDetailPage() {
  const params = useParams<{ taskId: string }>()
  // Two detail routes share one component instance under React Router — without a
  // key tied to the route param, `notes` typed for task A (and every other bit of
  // local state below) would survive a navigation straight into task B, and the
  // next blur would PATCH A's edits onto B. Keying by taskId forces a full remount
  // on every navigation between tasks instead.
  return <TaskDetail key={params.taskId} taskId={Number(params.taskId)} />
}

function TaskDetail({ taskId }: { taskId: number }) {
  const navigate = useNavigate()

  const taskQuery = useTask(taskId)
  const statsQuery = useTaskStats(taskId)
  const tagsQuery = useTags()

  const updateTask = useUpdateTask()
  const archiveTask = useArchiveTask()
  // Ticking another occurrence from Upcoming / Past: its own mutation, so its
  // pending/error state never reads as this task's.
  const tickOccurrence = useUpdateTask()
  const queryClient = useQueryClient()

  const inSeries = taskQuery.data?.repeat_rule_id != null
  // The series' rule (for the Repeat row) and its other occurrences (Upcoming / Past).
  const series = useQuery({ queryKey: qk.taskSeries(taskId), queryFn: () => getTaskSeries(taskId) })
  // Edits and the archive of a series occurrence ask how far they reach.
  const { ask, dialog } = useSeriesScope(inSeries, 'task')
  // Start, change (whole series) or stop the repeat. A change can remove the very
  // occurrence on screen; the server then names the nearest one to show instead.
  const setRepeat = useMutation({
    mutationFn: (spec: RepeatSpec | null) => setTaskRepeat(taskId, spec),
    onSuccess: (result) => {
      invalidateCalendar(queryClient)
      if (result.item_id !== taskId) navigate(result.item_id ? `/tasks/${result.item_id}` : '/tasks')
    },
  })

  const [archiveOpen, setArchiveOpen] = useState(false)
  // `null` = no draft, read live from the task (the same convention as the event page).
  const [name, setName] = useState<string | null>(null)
  const [notes, setNotes] = useState<string | null>(null)
  const [est, setEst] = useState<string | null>(null)

  const task = taskQuery.data
  if (taskQuery.isLoading) return <p className="p-6 text-sm text-ink-faint">Loading task…</p>
  if (taskQuery.isError || !task) return <p className="p-6 text-sm text-ink-faint">Couldn't load this task.</p>

  // A series occurrence asks how far an edit reaches; its status, and moving it to
  // another day, are always its own (see needsScope).
  const save = (body: Partial<Task>) => {
    if (!needsScope(inSeries, body)) updateTask.mutate({ id: task.id, body })
    else ask({ run: (scope) => updateTask.mutate({ id: task.id, body, scope }) })
  }
  const repeatDay = task.repeat_index_date ?? task.planned_date
  const archived = task.status === 'archived'
  const finished = task.status === 'done' || archived
  const today = formatDate(new Date())
  const displayName = name ?? task.name
  const displayNotes = notes ?? task.notes
  const displayEst = est ?? (task.est_minutes != null ? String(task.est_minutes) : '')

  const commitName = () => {
    const trimmed = displayName.trim()
    if (trimmed && trimmed !== task.name) save({ name: trimmed })
    setName(null)
  }
  const commitNotes = () => {
    if (displayNotes !== task.notes) save({ notes: displayNotes })
    setNotes(null)
  }
  const commitEst = () => {
    const value = displayEst.trim() === '' ? null : Math.max(1, Math.round(Number(displayEst)))
    if (value !== task.est_minutes && (value === null || Number.isFinite(value))) save({ est_minutes: value })
    setEst(null)
  }
  const toggleTag = (id: number) =>
    save({ tag_ids: task.tag_ids.includes(id) ? task.tag_ids.filter((t) => t !== id) : [...task.tag_ids, id] })

  const upcoming = statsQuery.data?.upcoming ?? []
  const recent = statsQuery.data?.recent ?? []

  return (
    <div className="mx-auto max-w-lg p-6">
      <Link to="/tasks" className="text-xs text-ink-muted">
        ‹ Back to tasks
      </Link>

      <input
        value={displayName}
        onChange={(e) => setName(e.target.value)}
        onBlur={commitName}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && !e.nativeEvent.isComposing) e.currentTarget.blur()
        }}
        aria-label="Task name"
        style={task.status === 'done' ? { textDecoration: 'line-through' } : undefined}
        className="mt-3 w-full border-none bg-transparent text-xl outline-none focus:ring-0"
      />

      <div className="mt-2">
        {archived ? (
          // Archived sits outside the progression: its own state, with the way back.
          <div className="flex items-center gap-2">
            <span className="rounded-full border border-line bg-surface px-2 py-0.5 text-xs text-ink-faint">
              archived
            </span>
            <button
              type="button"
              onClick={() => save({ status: 'todo' })}
              disabled={updateTask.isPending}
              className="text-xs font-medium text-ink-muted underline hover:text-ink disabled:opacity-50"
            >
              Restore
            </button>
          </div>
        ) : (
          <StatusBar status={task.status} disabled={updateTask.isPending} onChange={(status) => save({ status })} />
        )}
      </div>
      {updateTask.isError && (
        <p className="mt-1 text-xs" style={{ color: 'var(--over)' }}>
          {errorMessage(updateTask.error)}
        </p>
      )}

      <dl className="mt-4 grid grid-cols-[7rem_1fr] gap-y-2 text-sm">
        <dt className="text-ink-faint">When</dt>
        <dd className="flex flex-nowrap items-center gap-2 whitespace-nowrap">
          <input
            type="date"
            aria-label="Planned date"
            value={task.planned_date ?? ''}
            onChange={(e) =>
              save(e.target.value ? { planned_date: e.target.value } : { planned_date: null, planned_time: null })
            }
            className="rounded-[8px] px-2 py-1"
            style={{ background: 'var(--surface)' }}
          />
          <input
            type="time"
            step={60}
            aria-label="Planned time"
            value={task.planned_time?.slice(0, 5) ?? ''}
            disabled={!task.planned_date}
            onChange={(e) => save({ planned_time: e.target.value ? `${e.target.value}:00` : null })}
            className="rounded-[8px] px-2 py-1 disabled:opacity-50"
            style={{ background: 'var(--surface)' }}
          />
          <input
            type="number"
            min={1}
            aria-label="Duration in minutes"
            placeholder="30"
            value={displayEst}
            onChange={(e) => setEst(e.target.value)}
            onBlur={commitEst}
            className="w-14 rounded-[8px] px-2 py-1"
            style={{ background: 'var(--surface)' }}
          />
          <span className="text-ink-faint">min</span>
        </dd>

        <dt className="text-ink-faint">Repeat</dt>
        <dd>
          {!repeatDay ? (
            <span className="text-xs text-ink-faint">Give it a planned date to repeat it.</span>
          ) : series.isLoading ? (
            <span className="text-ink-faint">…</span>
          ) : (
            <RepeatEditor
              key={repeatEditorKey(specFromRule(series.data?.rule))}
              saved={specFromRule(series.data?.rule)}
              day={repeatDay}
              pending={setRepeat.isPending}
              error={setRepeat.isError ? errorMessage(setRepeat.error) : null}
              onSave={(spec) => setRepeat.mutate(spec)}
            />
          )}
        </dd>

        <dt className="text-ink-faint">Categories</dt>
        <dd className="flex flex-wrap items-center gap-1.5">
          {(tagsQuery.data ?? []).filter((t) => !t.archived || task.tag_ids.includes(t.id)).map((tag) => (
            <button
              key={tag.id}
              type="button"
              onClick={() => toggleTag(tag.id)}
              className="rounded-full transition-opacity"
              style={{ opacity: task.tag_ids.includes(tag.id) ? 1 : 0.4 }}
            >
              <TagChip tag={tag} size="xs" />
            </button>
          ))}
          {tagsQuery.isSuccess && (tagsQuery.data ?? []).length === 0 && (
            <span className="text-xs text-ink-faint">No tags yet.</span>
          )}
        </dd>

        <dt className="text-ink-faint">Notes</dt>
        <dd>
          <textarea
            value={displayNotes}
            onChange={(e) => setNotes(e.target.value)}
            onBlur={commitNotes}
            rows={3}
            aria-label="Notes"
            placeholder="Add notes…"
            className="w-full rounded-[8px] border border-line px-2.5 py-1.5 text-sm outline-none placeholder:text-ink-faint focus:border-ink-muted"
            style={{ background: 'var(--surface)' }}
          />
        </dd>
      </dl>

      <section className="mt-6 border-t border-line pt-4">
        <h2 className="mb-3 text-xs font-medium uppercase tracking-wide text-ink-faint">Task details</h2>
        <dl className="grid grid-cols-[7rem_1fr] gap-y-2 text-sm">
          <dt className="text-ink-faint">Priority</dt>
          <dd className="flex">
            {PRIORITIES.map((p, i) => (
              <button
                key={p}
                type="button"
                onClick={() => p !== task.priority && save({ priority: p })}
                className={`px-3 py-1 text-xs capitalize ${i === 0 ? 'rounded-l-full' : ''} ${
                  i === PRIORITIES.length - 1 ? 'rounded-r-full' : ''
                } border border-line ${i > 0 ? '-ml-px' : ''} ${p === task.priority ? 'font-bold text-ink' : 'text-ink-muted'}`}
                style={{ background: p === task.priority ? 'var(--pale)' : 'var(--surface)' }}
              >
                {p}
              </button>
            ))}
          </dd>

          <dt className="text-ink-faint">Due date</dt>
          <dd className="flex items-center gap-2">
            <input
              type="date"
              aria-label="Due date"
              value={task.due_date ?? ''}
              onChange={(e) => save({ due_date: e.target.value || null })}
              className="rounded-[8px] px-2 py-1"
              style={{
                background: 'var(--surface)',
                color: task.due_date && task.due_date < today && !finished ? 'var(--over)' : undefined,
              }}
            />
          </dd>

          <dt className="text-ink-faint">Time spent</dt>
          <dd className="text-ink-muted">
            {statsQuery.data
              ? `${formatMinutes(statsQuery.data.minutes_this_week)} this week · ${formatMinutes(
                  statsQuery.data.minutes_this_month,
                )} this month · ${formatMinutes(statsQuery.data.minutes_all_time)} all time`
              : '—'}
          </dd>
        </dl>

        {/* The user's own fields (from the task board), editable in place. */}
        <div className="mt-4">
          <TaskFieldsSection task={task} />
        </div>

        {/* The series' other occurrences; hidden for a task that doesn't repeat. */}
        {series.data?.rule && (
          <SeriesLists
            upcoming={series.data.upcoming.map(taskSeriesEntry)}
            past={series.data.past.map(taskSeriesEntry)}
            busy={tickOccurrence.isPending}
            onToggle={(entry) =>
              tickOccurrence.mutate({ id: entry.id, body: { status: entry.done ? 'todo' : 'done' } })
            }
          />
        )}
        {tickOccurrence.isError && (
          <p className="mt-1 text-xs" style={{ color: 'var(--over)' }}>
            {errorMessage(tickOccurrence.error)}
          </p>
        )}

        {(upcoming.length > 0 || recent.length > 0) && (
          <div className="mt-4 grid grid-cols-2 gap-6">
            <EventList title="Upcoming" events={upcoming} />
            <EventList title="Recent" events={recent} />
          </div>
        )}

        <div className="mt-6">
          <RemindersSection taskId={task.id} />
        </div>
      </section>

      <div className="mt-6">
        <button
          type="button"
          onClick={() =>
            inSeries
              ? ask({
                  run: (scope) =>
                    archiveTask.mutate({ id: task.id, scope }, { onSuccess: () => navigate('/tasks') }),
                  title: 'Archive repeating task',
                  confirmLabel: 'Archive',
                })
              : setArchiveOpen(true)
          }
          className="rounded-[8px] px-3 py-1.5 text-sm transition-colors hover:bg-[var(--blush)]/40"
          style={{ color: 'var(--over)' }}
        >
          Archive
        </button>
      </div>

      <Modal open={archiveOpen} onClose={() => setArchiveOpen(false)} title="Archive this task?">
        <p className="mb-4 text-sm text-ink-muted">
          Archiving removes "{task.name}" from your task lists. Its events and history are
          preserved — nothing on the calendar changes, and past totals stay intact.
        </p>
        <div className="flex justify-end gap-2">
          <button
            type="button"
            onClick={() => setArchiveOpen(false)}
            className="rounded-[8px] px-3 py-1.5 text-sm text-ink-muted hover:bg-[var(--pale)]/50"
          >
            Cancel
          </button>
          <button
            type="button"
            disabled={archiveTask.isPending}
            onClick={() => archiveTask.mutate(task.id, { onSuccess: () => navigate('/tasks') })}
            className="rounded-[8px] bg-[var(--over)] px-3 py-1.5 text-sm font-medium text-white transition-opacity hover:opacity-80 disabled:opacity-50"
          >
            {archiveTask.isPending ? 'Archiving…' : 'Archive'}
          </button>
        </div>
      </Modal>

      {dialog}
    </div>
  )
}

function EventList({ title, events }: { title: string; events: AveryEvent[] }) {
  return (
    <div>
      <h2 className="mb-2 text-xs font-medium uppercase tracking-wide text-ink-faint">{title}</h2>
      {events.length === 0 ? (
        <p className="text-sm text-ink-faint">None.</p>
      ) : (
        <ul className="flex flex-col gap-1.5">
          {events.map((event) => (
            <li key={event.id} className="text-sm">
              <Link
                to={`/?week=${formatDate(mondayOf(parseLocal(event.start_at)))}&focus=${event.id}`}
                className="text-ink hover:underline"
              >
                {formatDate(parseLocal(event.start_at))} · {formatTimeRange(event.start_at, event.end_at)}
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function RemindersSection({ taskId }: { taskId: number }) {
  const queryClient = useQueryClient()
  const remindersQuery = useQuery({
    queryKey: qk.reminders({ task_id: taskId }),
    queryFn: () => listReminders({ task_id: taskId }),
  })

  // Invalidating the exact key (['reminders', {task_id}]) does not prefix-match
  // TasksPage's ['reminders', {pending_only: true}] — React Query keys match by
  // exact-prefix array equality, not by overlapping filter params. Invalidating the
  // bare ['reminders'] prefix catches every reminders query, including the bells
  // on the Tasks page.
  const invalidate = () => queryClient.invalidateQueries({ queryKey: ['reminders'] })

  const setDismissed = useMutation({
    mutationFn: ({ id, dismissedAt }: { id: number; dismissedAt: string | null }) =>
      updateReminder(id, { dismissed_at: dismissedAt }),
    onSuccess: invalidate,
  })
  const remove = useMutation({
    mutationFn: (id: number) => deleteReminder(id),
    onSuccess: invalidate,
  })
  const create = useMutation({
    mutationFn: (body: Partial<Reminder>) => createReminder(body),
    onSuccess: invalidate,
  })

  const [remindAt, setRemindAt] = useState('')
  const [channel, setChannel] = useState<Channel>('inapp')

  const reminders = remindersQuery.data ?? []

  const handleAdd = () => {
    if (!remindAt) return
    // parseLocal/formatLocal are the only sanctioned datetime paths in this codebase
    // (toISOString() shifts to UTC and was banned for exactly that reason) — `new
    // Date(remindAt)` was the one place that still bypassed it. It also directly
    // handles the seconds-less "YYYY-MM-DDTHH:mm" a datetime-local input produces,
    // reading it as local wall-clock, the same assumption the rest of the app makes.
    const d = parseLocal(remindAt)
    create.mutate(
      { task_id: taskId, remind_at: formatLocal(d), channel },
      { onSuccess: () => setRemindAt('') },
    )
  }

  return (
    <section>
      <h2 className="mb-2 text-xs font-medium uppercase tracking-wide text-ink-faint">Reminders</h2>

      {remindersQuery.isLoading && <p className="text-sm text-ink-faint">Loading reminders…</p>}
      {remindersQuery.isError && <p className="text-sm text-ink-faint">Couldn't load reminders.</p>}

      {reminders.length > 0 && (
        <ul className="mb-3 flex flex-col gap-1.5">
          {reminders.map((r) => {
            const dismissed = !!r.dismissed_at
            return (
              <li
                key={r.id}
                className="flex items-center gap-3 rounded-[8px] border border-line bg-surface px-3 py-2 text-sm"
              >
                <span className={dismissed ? 'text-ink-faint line-through' : 'text-ink'}>
                  {remindAtLabel(r.remind_at)} · {r.channel}
                </span>
                <div className="ml-auto flex gap-2 text-xs">
                  <button
                    type="button"
                    className="text-ink-muted hover:text-ink"
                    onClick={() =>
                      setDismissed.mutate({
                        id: r.id,
                        dismissedAt: dismissed ? null : formatLocal(new Date()),
                      })
                    }
                  >
                    {dismissed ? 'Un-dismiss' : 'Dismiss'}
                  </button>
                  <button
                    type="button"
                    className="text-[var(--over)] hover:opacity-80"
                    onClick={() => remove.mutate(r.id)}
                  >
                    Delete
                  </button>
                </div>
              </li>
            )
          })}
        </ul>
      )}

      <div className="flex items-end gap-2">
        <input
          type="datetime-local"
          value={remindAt}
          onChange={(e) => setRemindAt(e.target.value)}
          className={INPUT}
        />
        <select
          value={channel}
          onChange={(e) => setChannel(e.target.value as Channel)}
          className={INPUT}
        >
          {CHANNELS.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
        <button
          type="button"
          disabled={!remindAt || create.isPending}
          onClick={handleAdd}
          className="rounded-[8px] bg-[var(--pale)] px-3 py-1.5 text-sm font-medium text-ink transition-opacity hover:opacity-80 disabled:opacity-50"
        >
          Add reminder
        </button>
      </div>
    </section>
  )
}
