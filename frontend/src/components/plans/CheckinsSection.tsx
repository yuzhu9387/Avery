import { useState } from 'react'
import type { FormEvent } from 'react'

import { errorMessage } from '../../api/client'
import type { CheckinDecision, PlanDetail } from '../../api/types'
import { useAddCheckin, useDeleteCheckin, useUpdateCheckin } from '../../hooks/usePlans'
import { shortDay } from '../../lib/plans'
import { InlineTextarea } from './inline'
import { BUTTON_PRIMARY, BUTTON_QUIET, BUTTON_STRONG, DECISIONS, HOVER_ACTION, SECTION_HEADING, decisionLabel, percent, wash } from './styles'
import { ErrorLine } from './ui'

/** Fixed height for every note box: a long note scrolls inside it. */
const NOTE_BOX = 'h-[4.5rem]'

/** Check-ins: the button to make one, the prompt when one is due, and the
 *  history, each note in a fixed-size box edited in place. */
export function CheckinsSection({
  plan,
  onDrop,
}: {
  plan: PlanDetail
  /** A check-in that decides to drop the plan goes straight on to Finish. */
  onDrop: () => void
}) {
  const open = plan.status !== 'done'
  const [composing, setComposing] = useState(false)
  const add = useAddCheckin()
  const update = useUpdateCheckin()
  const remove = useDeleteCheckin()

  // Check-ins look back on time spent on the plan: none before it is on the calendar.
  if (plan.status !== 'active' && plan.checkins.length === 0) return null

  return (
    <section className="mb-10" aria-label="Check-ins">
      <div className="mb-2 flex items-center justify-between">
        <h2 className={`${SECTION_HEADING} mb-0`}>Check-ins</h2>
        {open && !composing && (
          <button
            type="button"
            onClick={() => setComposing(true)}
            className={plan.progress.check_in_due ? BUTTON_PRIMARY : BUTTON_STRONG}
          >
            Check in
          </button>
        )}
      </div>
      <ErrorLine message={errorMessage(update.error ?? remove.error)} />

      {open && plan.progress.check_in_due && !composing && (
        <p className="mb-3 rounded-[12px] px-4 py-2.5 text-sm text-ink" style={{ background: wash('var(--clay)', 30) }}>
          A stretch just ended. How did it go?
        </p>
      )}

      {composing && (
        <NewCheckin
          pending={add.isPending}
          error={errorMessage(add.error)}
          onCancel={() => {
            setComposing(false)
            add.reset()
          }}
          onSave={(note, decision) =>
            add.mutate(
              { planId: plan.id, body: { note, decision } },
              {
                onSuccess: () => {
                  setComposing(false)
                  if (decision === 'drop') onDrop()
                },
              },
            )
          }
        />
      )}

      {plan.checkins.length === 0 && !composing && (
        <p className="text-sm text-ink-faint">No check-ins yet.</p>
      )}
      <ul className="flex flex-col gap-3">
        {plan.checkins.map((c) => (
          <li key={c.id} className="group rounded-[12px] border border-line px-4 py-3">
            <div className="mb-1 flex items-center gap-2 text-xs">
              <span className="w-10 text-ink-faint tabular-nums">{shortDay(c.day)}</span>
              {open ? (
                <select
                  value={c.decision}
                  onChange={(e) => update.mutate({ id: c.id, body: { decision: e.target.value as CheckinDecision } })}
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
                <span className="font-medium text-ink">{decisionLabel(c.decision)}</span>
              )}
              <span className="text-ink-faint">
                {c.snapshot.due > 0
                  ? `${c.snapshot.done} of ${c.snapshot.due} due done (${percent(c.snapshot.adherence)})`
                  : 'nothing due yet'}
              </span>
              <span className="flex-1" />
              {open && (
                <button
                  type="button"
                  aria-label={`Delete check-in of ${shortDay(c.day)}`}
                  onClick={() => remove.mutate(c.id)}
                  className={HOVER_ACTION}
                >
                  ✕
                </button>
              )}
            </div>
            <InlineTextarea
              value={c.note}
              onCommit={(note) => update.mutate({ id: c.id, body: { note } })}
              ariaLabel={`Check-in note of ${shortDay(c.day)}`}
              placeholder={open ? 'Add a note' : ''}
              rows={3}
              disabled={!open}
              className={`-mx-1.5 ${NOTE_BOX} text-sm text-ink`}
            />
          </li>
        ))}
      </ul>
    </section>
  )
}

function NewCheckin({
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
    <form onSubmit={submit} className="mb-4 rounded-[12px] border border-line px-4 py-3">
      <ErrorLine message={error} />
      <textarea
        autoFocus
        value={note}
        onChange={(e) => setNote(e.target.value)}
        rows={3}
        placeholder="How is it going? What got in the way?"
        aria-label="How is it going?"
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
        <span className="flex-1" />
        <button type="button" onClick={onCancel} className={BUTTON_QUIET}>
          Cancel
        </button>
        <button type="submit" disabled={pending} className={BUTTON_PRIMARY}>
          {pending ? 'Saving…' : 'Save check-in'}
        </button>
      </div>
    </form>
  )
}
