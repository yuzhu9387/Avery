import { useState } from 'react'
import type { FormEvent } from 'react'

import type { Priority, Task } from '../api/types'
import { useTags } from '../hooks/useTags'
import { TagChip } from './TagChip'

const PRIORITIES: Priority[] = ['low', 'normal', 'high']

const INPUT = 'rounded-[8px] border border-line bg-surface px-2 py-1.5 text-sm text-ink'

/** Create and edit share one form: pass `task` to seed the fields and change the
 *  submit label, omit it to start blank. */
export function TaskForm({
  task,
  onSubmit,
  onCancel,
  submitting = false,
}: {
  task?: Task
  onSubmit: (body: Partial<Task>) => void
  onCancel: () => void
  submitting?: boolean
}) {
  const tagsQuery = useTags()
  const tags = tagsQuery.data ?? []

  const [name, setName] = useState(task?.name ?? '')
  const [tagIds, setTagIds] = useState<number[]>(task?.tag_ids ?? [])
  const [notes, setNotes] = useState(task?.notes ?? '')
  const [dueDate, setDueDate] = useState(task?.due_date ?? '')
  const [plannedDate, setPlannedDate] = useState(task?.planned_date ?? '')
  const [plannedTime, setPlannedTime] = useState(task?.planned_time?.slice(0, 5) ?? '')
  const [estMinutes, setEstMinutes] = useState(
    task?.est_minutes != null ? String(task.est_minutes) : '',
  )
  const [priority, setPriority] = useState<Priority>(task?.priority ?? 'normal')

  const toggleTag = (id: number) => {
    setTagIds((prev) => (prev.includes(id) ? prev.filter((t) => t !== id) : [...prev, id]))
  }

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault()
    if (!name.trim()) return
    onSubmit({
      name: name.trim(),
      tag_ids: tagIds,
      notes,
      due_date: dueDate === '' ? null : dueDate,
      planned_date: plannedDate === '' ? null : plannedDate,
      // A time only means something on a day.
      planned_time: plannedDate !== '' && plannedTime !== '' ? `${plannedTime}:00` : null,
      est_minutes: estMinutes.trim() === '' ? null : Math.max(1, Math.round(Number(estMinutes))),
      priority,
    })
  }

  // Same label/value grid as the task page, so the two read as one design.
  const label = 'pt-1.5 text-xs text-ink-faint'
  return (
    <form onSubmit={handleSubmit} className="flex flex-col gap-4">
      <input
        type="text"
        value={name}
        onChange={(e) => setName(e.target.value)}
        placeholder="What needs doing?"
        aria-label="Name"
        className="w-full rounded-[8px] border border-line px-2.5 py-2 text-base text-ink outline-none focus:border-ink-muted"
        style={{ background: 'var(--surface)' }}
        autoFocus
      />

      <div className="grid grid-cols-[5.5rem_minmax(0,1fr)] items-start gap-x-3 gap-y-3 text-sm">
        <span className={label}>When</span>
        <div className="flex min-w-0 flex-wrap items-center gap-2">
          {/* The day it goes on the calendar; left empty, the task is unscheduled. */}
          <input
            type="date"
            aria-label="Planned date"
            value={plannedDate}
            onChange={(e) => setPlannedDate(e.target.value)}
            className={INPUT}
          />
          <input
            type="time"
            aria-label="Planned time"
            value={plannedTime}
            disabled={plannedDate === ''}
            onChange={(e) => setPlannedTime(e.target.value)}
            className={`${INPUT} disabled:opacity-50`}
          />
          <span className="inline-flex items-center gap-1">
            <input
              type="number"
              min={1}
              aria-label="Estimated minutes"
              placeholder="30"
              value={estMinutes}
              onChange={(e) => setEstMinutes(e.target.value)}
              className={`${INPUT} w-16`}
            />
            <span className="text-ink-faint">min</span>
          </span>
        </div>

        <span className={label}>Due date</span>
        <div>
          <input
            type="date"
            aria-label="Due date"
            value={dueDate ?? ''}
            onChange={(e) => setDueDate(e.target.value)}
            className={INPUT}
          />
        </div>

        <span className={label}>Priority</span>
        <div className="flex">
          {PRIORITIES.map((p, i) => (
            <button
              key={p}
              type="button"
              aria-pressed={p === priority}
              onClick={() => setPriority(p)}
              className={`border border-line px-3 py-1 text-xs capitalize ${i === 0 ? 'rounded-l-full' : '-ml-px'} ${
                i === PRIORITIES.length - 1 ? 'rounded-r-full' : ''
              } ${p === priority ? 'font-bold text-ink' : 'text-ink-muted'}`}
              style={{ background: p === priority ? 'var(--pale)' : 'var(--surface)' }}
            >
              {p}
            </button>
          ))}
        </div>

        <span className={label}>Categories</span>
        <div className="flex flex-wrap gap-1.5 pt-0.5">
          {tags.map((tag) => {
            const active = tagIds.includes(tag.id)
            return (
              <button
                key={tag.id}
                type="button"
                aria-pressed={active}
                onClick={() => toggleTag(tag.id)}
                className="rounded-full transition-opacity"
                style={{ opacity: active ? 1 : 0.4 }}
              >
                <TagChip tag={tag} size="xs" />
              </button>
            )
          })}
          {tagsQuery.isSuccess && tags.length === 0 && (
            <span className="text-xs text-ink-faint">No tags yet.</span>
          )}
        </div>

        <span className={label}>Notes</span>
        <textarea
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
          rows={3}
          aria-label="Notes"
          placeholder="Add notes…"
          className={`${INPUT} w-full`}
        />
      </div>

      <div className="flex justify-end gap-2 border-t border-line pt-3">
        <button
          type="button"
          onClick={onCancel}
          className="rounded-[8px] px-3 py-1.5 text-sm text-ink-muted transition-colors hover:bg-[var(--pale)]/50"
        >
          Cancel
        </button>
        <button
          type="submit"
          disabled={submitting || !name.trim()}
          className="rounded-[8px] bg-[var(--pale)] px-3 py-1.5 text-sm font-medium text-ink transition-opacity hover:opacity-80 disabled:opacity-50"
        >
          {submitting ? 'Saving…' : task ? 'Save' : 'Create'}
        </button>
      </div>
    </form>
  )
}
