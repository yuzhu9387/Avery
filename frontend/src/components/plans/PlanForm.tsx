import { useState } from 'react'
import type { FormEvent } from 'react'

import type { PlanInput } from '../../api/plans'
import type { Plan, PlanOutcome } from '../../api/types'
import { useTags } from '../../hooks/useTags'
import { formatDate } from '../../lib/datetime'
import { Field } from '../Field'
import { TagChip } from '../TagChip'
import { CriteriaEditor } from './CriteriaEditor'
import { cleanCriteria, emptyCriterion } from './criteria'
import type { CriterionDraft } from './criteria'
import { BUTTON_PRIMARY, BUTTON_QUIET, INPUT, OUTCOMES, outcomeLabel } from './styles'
import { ErrorLine } from './ui'

/** "08:15:00" from the API → "08:15" for a time input, and back. */
const toInputTime = (t: string | null) => (t ? t.slice(0, 5) : '')

/**
 * Three uses, one form:
 * - `new` starts a draft plan;
 * - `edit` changes an existing plan's description and defaults;
 * - `log` records something already achieved, straight into Accomplishments.
 */
export function PlanForm({
  mode,
  plan,
  submitting,
  error,
  onCancel,
  onSubmit,
}: {
  mode: 'new' | 'edit' | 'log'
  plan?: Plan
  submitting: boolean
  error: string | null
  onCancel: () => void
  onSubmit: (body: PlanInput) => void
}) {
  const tagsQuery = useTags()
  const tags = tagsQuery.data ?? []

  const [title, setTitle] = useState(plan?.title ?? '')
  const [goal, setGoal] = useState(plan?.goal ?? '')
  const [why, setWhy] = useState(plan?.why ?? '')
  const [startDate, setStartDate] = useState(plan?.start_date ?? '')
  const [endDate, setEndDate] = useState(plan?.end_date ?? '')
  const [tagId, setTagId] = useState<number | null>(plan?.tag_ids[0] ?? null)
  const [defaultTime, setDefaultTime] = useState(toInputTime(plan?.default_start_time ?? null))
  const [defaultMinutes, setDefaultMinutes] = useState(
    plan?.default_minutes != null ? String(plan.default_minutes) : '',
  )
  const [closedOn, setClosedOn] = useState(formatDate(new Date()))
  const [outcome, setOutcome] = useState<PlanOutcome>('achieved')
  const [criteria, setCriteria] = useState<CriterionDraft[]>([emptyCriterion()])
  const [retro, setRetro] = useState('')

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault()
    if (!title.trim()) return
    const shared = {
      title: title.trim(),
      start_date: startDate || null,
      tag_ids: tagId !== null ? [tagId] : [],
    }
    if (mode === 'log') {
      onSubmit({
        ...shared,
        status: 'done',
        outcome,
        closed_on: closedOn || null,
        criteria: cleanCriteria(criteria),
        retro,
      })
      return
    }
    onSubmit({
      ...shared,
      goal,
      why,
      end_date: endDate || null,
      default_start_time: defaultTime ? `${defaultTime}:00` : null,
      default_minutes: defaultMinutes.trim() ? Number(defaultMinutes) : null,
    })
  }

  return (
    <form onSubmit={handleSubmit} className="flex flex-col">
      <ErrorLine message={error} />
      <Field label="Title">
        <input
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          placeholder={mode === 'log' ? '10K race' : 'Marathon training'}
          className={INPUT}
          autoFocus
        />
      </Field>

      {mode !== 'log' && (
        <>
          <Field label="Goal">
            <textarea
              value={goal}
              onChange={(e) => setGoal(e.target.value)}
              rows={2}
              placeholder="Finish my first full marathon on 3/28"
              className={INPUT}
            />
          </Field>
          <Field label="Why it matters">
            <textarea value={why} onChange={(e) => setWhy(e.target.value)} rows={2} className={INPUT} />
          </Field>
        </>
      )}

      <div className="flex gap-3">
        <Field label={mode === 'log' ? 'Started (optional)' : 'Start'}>
          <input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} className={INPUT} />
        </Field>
        {mode === 'log' ? (
          <Field label="Finished">
            <input
              type="date"
              value={closedOn}
              max={formatDate(new Date())}
              onChange={(e) => setClosedOn(e.target.value)}
              className={INPUT}
            />
          </Field>
        ) : (
          <Field label="Target date">
            <input type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} className={INPUT} />
          </Field>
        )}
      </div>

      <Field label="Category">
        <div className="flex flex-wrap gap-1.5">
          {tags.map((tag) => (
            <button
              key={tag.id}
              type="button"
              aria-pressed={tagId === tag.id}
              onClick={() => setTagId((current) => (current === tag.id ? null : tag.id))}
              className="rounded-full transition-opacity"
              style={{ opacity: tagId === tag.id ? 1 : 0.4 }}
            >
              <TagChip tag={tag} size="xs" />
            </button>
          ))}
          {tagsQuery.isSuccess && tags.length === 0 && (
            <span className="text-xs text-ink-faint">No categories yet.</span>
          )}
        </div>
      </Field>

      {mode !== 'log' && (
        <div className="flex gap-3">
          <Field label="Default time">
            <input
              type="time"
              value={defaultTime}
              onChange={(e) => setDefaultTime(e.target.value)}
              className={INPUT}
            />
          </Field>
          <Field label="Default minutes">
            <input
              type="number"
              min={1}
              max={1440}
              value={defaultMinutes}
              onChange={(e) => setDefaultMinutes(e.target.value)}
              placeholder="60"
              className={INPUT}
            />
          </Field>
        </div>
      )}

      {mode === 'log' && (
        <>
          <Field label="Outcome">
            <select value={outcome} onChange={(e) => setOutcome(e.target.value as PlanOutcome)} className={INPUT}>
              {OUTCOMES.map((o) => (
                <option key={o} value={o}>
                  {outcomeLabel(o)}
                </option>
              ))}
            </select>
          </Field>
          <div className="mb-3 flex flex-col gap-1 text-sm">
            <span className="text-xs font-medium text-ink-muted">Success criteria</span>
            <CriteriaEditor value={criteria} onChange={setCriteria} grading />
          </div>
          <Field label="Looking back">
            <textarea value={retro} onChange={(e) => setRetro(e.target.value)} rows={3} className={INPUT} />
          </Field>
        </>
      )}

      <div className="flex justify-end gap-2">
        <button type="button" onClick={onCancel} className={BUTTON_QUIET}>
          Cancel
        </button>
        <button type="submit" disabled={submitting || !title.trim()} className={BUTTON_PRIMARY}>
          {submitting ? 'Saving…' : mode === 'edit' ? 'Save' : mode === 'log' ? 'Log it' : 'Create plan'}
        </button>
      </div>
    </form>
  )
}
