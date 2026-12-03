import { useState } from 'react'
import type { FormEvent } from 'react'

import { errorMessage } from '../../api/client'
import type { CheckinDecision, CheckinKind, PlanCheckin, PlanDetail } from '../../api/types'
import { useAddCheckin, useDeleteCheckin, useUpdateCheckin } from '../../hooks/usePlans'
import { shortDay } from '../../lib/plans'
import { InlineDate, InlineTextarea } from './inline'
import {
  BUTTON_PRIMARY,
  BUTTON_QUIET,
  BUTTON_STRONG,
  DECISIONS,
  HOVER_ACTION,
  INPUT,
  SECTION_HEADING,
  decisionLabel,
  percent,
  wash,
} from './styles'
import { ErrorLine, Pill } from './ui'

/** Fixed height for every note box: a long note scrolls inside it. */
const NOTE_BOX = 'h-[4.5rem]'

const KIND: Record<CheckinKind, { label: string; color: string }> = {
  log: { label: 'Log', color: 'var(--sage)' },
  review: { label: 'Weekly review', color: 'var(--clay)' },
}

/** The plan's check-in log, apart from its tasks: a record of each workout (or
 *  whatever happened that day) and the weekly reviews, newest first. Shown once
 *  the plan has started, and on a draft that already has entries. */
export function CheckinsSection({
  plan,
  today,
  onDrop,
}: {
  plan: PlanDetail
  today: string
  /** A weekly review that decides to drop the plan goes straight on to Finish. */
  onDrop: () => void
}) {
  const open = plan.status !== 'done'
  const [composing, setComposing] = useState<CheckinKind | null>(null)
  const add = useAddCheckin()
  const update = useUpdateCheckin()
  const remove = useDeleteCheckin()

  if (plan.status === 'draft' && plan.checkins.length === 0) return null

  const compose = (kind: CheckinKind) => {
    add.reset()
    setComposing(kind)
  }
  const stop = () => {
    setComposing(null)
    add.reset()
  }
  const due = open && plan.progress.check_in_due

  return (
    <section className="mb-10" aria-label="Check-ins">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <h2 className={`${SECTION_HEADING} mb-0`}>Check-ins</h2>
        {open && composing === null && (
          <div className="flex gap-2">
            <button type="button" onClick={() => compose('log')} className={BUTTON_STRONG}>
              Log a workout
            </button>
            <button type="button" onClick={() => compose('review')} className={due ? BUTTON_PRIMARY : BUTTON_STRONG}>
              Weekly review
            </button>
          </div>
        )}
      </div>
      <ErrorLine message={errorMessage(update.error ?? remove.error)} />

      {due && composing !== 'review' && (
        <button
          type="button"
          onClick={() => compose('review')}
          className="mb-3 block w-full rounded-[12px] px-4 py-2.5 text-left text-sm text-ink transition-opacity hover:opacity-80"
          style={{ background: wash('var(--clay)', 30) }}
        >
          A stretch just ended. How did it go? <span className="font-medium underline">Write the weekly review</span>
        </button>
      )}

      {composing === 'log' && (
        <NewLog
          today={today}
          pending={add.isPending}
          error={errorMessage(add.error)}
          onCancel={stop}
          onSave={(note, day) =>
            add.mutate({ planId: plan.id, body: { kind: 'log', note, day } }, { onSuccess: () => setComposing(null) })
          }
        />
      )}
      {composing === 'review' && (
        <NewReview
          pending={add.isPending}
          error={errorMessage(add.error)}
          onCancel={stop}
          onSave={(note, decision) =>
            add.mutate(
              { planId: plan.id, body: { kind: 'review', note, decision } },
              {
                onSuccess: () => {
                  setComposing(null)
                  if (decision === 'drop') onDrop()
                },
              },
            )
          }
        />
      )}

      {plan.checkins.length === 0 && composing === null && (
        <p className="text-sm text-ink-faint">
          {open ? 'Nothing logged yet. Log each workout here, and look back once a week.' : 'Nothing was logged.'}
        </p>
      )}
      <ul className="flex flex-col gap-3">
        {plan.checkins.map((c) => (
          <Entry
            key={c.id}
            entry={c}
            editable={open}
            onChange={(body) => update.mutate({ id: c.id, body })}
            onDelete={() => remove.mutate(c.id)}
          />
        ))}
      </ul>
    </section>
  )
}

function Entry({
  entry,
  editable,
  onChange,
  onDelete,
}: {
  entry: PlanCheckin
  editable: boolean
  onChange: (body: { note?: string; decision?: CheckinDecision; day?: string }) => void
  onDelete: () => void
}) {
  const { label, color } = KIND[entry.kind]
  const review = entry.kind === 'review'
  const { done, due, adherence } = entry.snapshot
  return (
    <li className="group rounded-[12px] border border-line px-4 py-3">
      <div className="mb-1 flex flex-wrap items-center gap-2 text-xs">
        <Pill color={color} muted={!review}>
          {label}
        </Pill>
        <InlineDate
          value={entry.day}
          onCommit={(day) => day && onChange({ day })}
          ariaLabel={`Day of the ${label.toLowerCase()} of ${shortDay(entry.day)}`}
          disabled={!editable}
          className="-mx-1"
        />
        {review &&
          (editable && entry.decision ? (
            <select
              value={entry.decision}
              onChange={(e) => onChange({ decision: e.target.value as CheckinDecision })}
              aria-label="Decision"
              className="rounded-[6px] bg-transparent font-medium text-ink outline-none hover:bg-[var(--pale)]/50"
            >
              {DECISIONS.map((d) => (
                <option key={d.value} value={d.value}>
                  {d.label}
                </option>
              ))}
            </select>
          ) : (
            entry.decision && <span className="font-medium text-ink">{decisionLabel(entry.decision)}</span>
          ))}
        {review && due !== undefined && (
          <span className="text-ink-faint">
            {due > 0 && done !== undefined && adherence !== undefined
              ? `${done} of ${due} due done (${percent(adherence)})`
              : 'nothing due yet'}
          </span>
        )}
        <span className="flex-1" />
        {editable && (
          <button
            type="button"
            aria-label={`Delete the ${label.toLowerCase()} of ${shortDay(entry.day)}`}
            onClick={onDelete}
            className={HOVER_ACTION}
          >
            ✕
          </button>
        )}
      </div>
      <InlineTextarea
        value={entry.note}
        onCommit={(note) => onChange({ note })}
        ariaLabel={`${label} note of ${shortDay(entry.day)}`}
        placeholder={editable ? 'Add a note' : ''}
        rows={3}
        // A log entry is its note; a review can do without one.
        allowEmpty={review}
        disabled={!editable}
        className={`-mx-1.5 ${NOTE_BOX} text-sm text-ink`}
      />
    </li>
  )
}

function ComposerFooter({ pending, label, disabled, onCancel }: {
  pending: boolean
  label: string
  disabled?: boolean
  onCancel: () => void
}) {
  return (
    <>
      <span className="flex-1" />
      <button type="button" onClick={onCancel} className={BUTTON_QUIET}>
        Cancel
      </button>
      <button type="submit" disabled={pending || disabled} className={BUTTON_PRIMARY}>
        {pending ? 'Saving…' : label}
      </button>
    </>
  )
}

/** A workout, or whatever happened that day: a day (today unless changed) and
 *  what was done. */
function NewLog({
  today,
  pending,
  error,
  onSave,
  onCancel,
}: {
  today: string
  pending: boolean
  error: string | null
  onSave: (note: string, day: string) => void
  onCancel: () => void
}) {
  const [note, setNote] = useState('')
  const [day, setDay] = useState(today)
  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (!note.trim() || !day) return
    onSave(note.trim(), day)
  }
  return (
    <form
      onSubmit={submit}
      onKeyDown={(e) => e.key === 'Escape' && onCancel()}
      className="mb-4 rounded-[12px] border border-line px-4 py-3"
    >
      <ErrorLine message={error} />
      <textarea
        autoFocus
        value={note}
        onChange={(e) => setNote(e.target.value)}
        rows={3}
        placeholder="What did you do? e.g. Easy run 8 km · 52:10 · avg HR 148"
        aria-label="What did you do?"
        className={`block w-full resize-none overflow-y-auto rounded-[8px] border border-line bg-surface px-2 py-1.5 text-sm text-ink outline-none ${NOTE_BOX}`}
      />
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <input
          type="date"
          value={day}
          max={today}
          onChange={(e) => setDay(e.target.value)}
          aria-label="Day"
          className={`${INPUT} py-1 text-xs`}
        />
        <ComposerFooter pending={pending} label="Save log" disabled={!note.trim() || !day} onCancel={onCancel} />
      </div>
    </form>
  )
}

/** The weekly review: how it is going, and what to do about it. */
function NewReview({
  pending,
  error,
  onSave,
  onCancel,
}: {
  pending: boolean
  error: string | null
  onSave: (note: string, decision: CheckinDecision) => void
  onCancel: () => void
}) {
  const [note, setNote] = useState('')
  const [decision, setDecision] = useState<CheckinDecision>('continue')
  const submit = (e: FormEvent) => {
    e.preventDefault()
    onSave(note.trim(), decision)
  }
  return (
    <form
      onSubmit={submit}
      onKeyDown={(e) => e.key === 'Escape' && onCancel()}
      className="mb-4 rounded-[12px] border border-line px-4 py-3"
    >
      <ErrorLine message={error} />
      <textarea
        autoFocus
        value={note}
        onChange={(e) => setNote(e.target.value)}
        rows={3}
        placeholder="How did the week go? What got in the way?"
        aria-label="How did the week go?"
        className={`block w-full resize-none overflow-y-auto rounded-[8px] border border-line bg-surface px-2 py-1.5 text-sm text-ink outline-none ${NOTE_BOX}`}
      />
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <div role="radiogroup" aria-label="Decision" className="flex flex-wrap gap-1">
          {DECISIONS.map((d) => (
            <button
              key={d.value}
              type="button"
              role="radio"
              aria-checked={decision === d.value}
              onClick={() => setDecision(d.value)}
              className="rounded-full border px-2.5 py-0.5 text-xs transition-colors"
              style={{
                borderColor: decision === d.value ? 'var(--ink)' : 'var(--line)',
                color: decision === d.value ? 'var(--ink)' : 'var(--ink-muted)',
              }}
            >
              {d.label}
            </button>
          ))}
        </div>
        <ComposerFooter pending={pending} label="Save review" onCancel={onCancel} />
      </div>
    </form>
  )
}
