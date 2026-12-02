import { useState } from 'react'

import type { RoutineBlock } from '../api/types'
import { DAY_LABELS } from '../hooks/useRoutine'
import { useTags } from '../hooks/useTags'
import type { BlockFields } from '../lib/routineDraft'
import { Field } from './Field'
import { TagChip } from './TagChip'

const INPUT = 'rounded-[8px] border border-line bg-surface px-2 py-1.5 text-sm text-ink'

/** `<input type="time">` speaks "HH:MM"; the backend speaks "HH:MM:SS". */
const toTimeInput = (t: string) => t.slice(0, 5)
const fromTimeInput = (t: string) => (t.length === 5 ? `${t}:00` : t)

interface FormState {
  days: number[]
  startTime: string
  endTime: string
  taskName: string
  tagIds: number[]
}

/** The block the form state describes, or null while it can't be one yet (no
 *  name, no day, or a zero-length span). Only a valid block reaches the draft. */
export function toBlockFields(s: FormState): BlockFields | null {
  if (!s.taskName.trim() || s.days.length === 0 || s.startTime === s.endTime) return null
  return {
    days: [...s.days].sort((a, b) => a - b),
    start_time: fromTimeInput(s.startTime),
    end_time: fromTimeInput(s.endTime),
    task_name: s.taskName.trim(),
    tag_ids: s.tagIds,
  }
}

/**
 * Edits one routine block live: every change that leaves a valid block goes
 * straight into the routine's draft through `onChange` — there is no Save here.
 * The page-level "Save" is the one place a routine is saved and applied.
 *
 * Seeded once from `block` (or the defaults); the parent keys it by block so a
 * different block gets a fresh form.
 */
export function BlockForm({
  block,
  initialDays,
  onChange,
}: {
  block?: RoutineBlock
  /** Days to preselect when creating (ignored when editing). */
  initialDays?: number[]
  onChange: (fields: BlockFields) => void
}) {
  const tagsQuery = useTags()
  const tags = tagsQuery.data ?? []

  const [state, setState] = useState<FormState>(() => ({
    days: block?.days ?? initialDays ?? [1, 2, 3, 4, 5],
    startTime: toTimeInput(block?.start_time ?? '09:00:00'),
    endTime: toTimeInput(block?.end_time ?? '10:00:00'),
    taskName: block?.task_name ?? '',
    tagIds: block?.tag_ids ?? [],
  }))

  const update = (patch: Partial<FormState>) => {
    const next = { ...state, ...patch }
    setState(next)
    const fields = toBlockFields(next)
    if (fields) onChange(fields)
  }

  const toggleDay = (d: number) =>
    update({ days: state.days.includes(d) ? state.days.filter((x) => x !== d) : [...state.days, d] })
  const toggleTag = (id: number) =>
    update({ tagIds: state.tagIds.includes(id) ? state.tagIds.filter((t) => t !== id) : [...state.tagIds, id] })

  // Not an error: it's how the 23:00–07:00 rest block is stored. Equality is NOT
  // "crosses midnight" — a zero-length block is never intended, so it is flagged
  // and kept out of the draft.
  const crossesMidnight = state.endTime < state.startTime
  const isZeroLength = state.endTime === state.startTime

  return (
    <div className="flex flex-col">
      <Field label="Name">
        <input
          type="text"
          value={state.taskName}
          onChange={(e) => update({ taskName: e.target.value })}
          placeholder="What happens in this block"
          className={INPUT}
          autoFocus={!block}
        />
      </Field>

      <Field label="Days">
        <div className="flex gap-1">
          {DAY_LABELS.map((label, i) => {
            const d = i + 1
            const active = state.days.includes(d)
            return (
              <button
                key={d}
                type="button"
                onClick={() => toggleDay(d)}
                aria-pressed={active}
                className="rounded-[8px] px-1.5 py-1 text-xs font-medium transition-opacity"
                style={{
                  background: active ? 'var(--pale)' : 'var(--surface)',
                  border: '1px solid var(--line)',
                  opacity: active ? 1 : 0.55,
                }}
              >
                {label}
              </button>
            )
          })}
        </div>
        {state.days.length === 0 && (
          <span className="text-xs text-[var(--over)]">Pick at least one day.</span>
        )}
      </Field>

      <div className="flex items-end gap-2">
        <Field label="Start">
          <input
            type="time"
            value={state.startTime}
            onChange={(e) => e.target.value && update({ startTime: e.target.value })}
            className={INPUT}
          />
        </Field>
        <span className="mb-5 text-ink-faint">–</span>
        <Field label="End">
          <input
            type="time"
            value={state.endTime}
            onChange={(e) => e.target.value && update({ endTime: e.target.value })}
            className={INPUT}
          />
        </Field>
      </div>
      {isZeroLength && (
        <p className="-mt-2 mb-3 text-xs text-[var(--over)]">
          Start and end time are the same — pick a different end time.
        </p>
      )}
      {crossesMidnight && (
        <p className="-mt-2 mb-3 text-xs text-ink-faint">
          Crosses midnight — ends the morning after it starts.
        </p>
      )}

      <Field label="Category">
        <div className="flex flex-wrap gap-1.5">
          {tags.map((tag) => {
            const active = state.tagIds.includes(tag.id)
            return (
              <button
                key={tag.id}
                type="button"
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
      </Field>
    </div>
  )
}
