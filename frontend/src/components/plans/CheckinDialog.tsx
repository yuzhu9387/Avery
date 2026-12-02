import { useState } from 'react'
import type { FormEvent } from 'react'

import { errorMessage } from '../../api/client'
import type { CheckinDecision, PlanCheckin, PlanDetail } from '../../api/types'
import { useAddCheckin, useDeleteCheckin, useUpdateCheckin } from '../../hooks/usePlans'
import { Field } from '../Field'
import { BUTTON_PRIMARY, BUTTON_QUIET, DECISIONS, INPUT, percent } from './styles'
import { ErrorLine } from './ui'

/** A check-in ends in a decision. "Push the rest back" and "Drop the plan" carry
 *  straight on into the shift and finish dialogs. */
export function CheckinDialog({
  plan,
  checkin,
  onDone,
  onCancel,
}: {
  plan: PlanDetail
  /** Present when editing an existing check-in. */
  checkin?: PlanCheckin
  onDone: (decision: CheckinDecision) => void
  onCancel: () => void
}) {
  const add = useAddCheckin()
  const update = useUpdateCheckin()
  const remove = useDeleteCheckin()
  const [note, setNote] = useState(checkin?.note ?? '')
  const [decision, setDecision] = useState<CheckinDecision>(checkin?.decision ?? 'continue')
  const { progress } = plan
  const pending = add.isPending || update.isPending || remove.isPending

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault()
    if (checkin) {
      update.mutate({ id: checkin.id, body: { note, decision } }, { onSuccess: () => onDone(decision) })
    } else {
      add.mutate({ planId: plan.id, body: { note, decision } }, { onSuccess: () => onDone(decision) })
    }
  }

  return (
    <form onSubmit={handleSubmit} className="flex flex-col">
      <ErrorLine message={errorMessage(add.error ?? update.error ?? remove.error)} />
      {!checkin && (
        <p className="mb-4 text-sm text-ink-muted">
          {progress.due === 0
            ? 'Nothing was due yet.'
            : `${progress.done} of ${progress.due} due sessions done (${percent(progress.adherence)})`}
          {progress.missed > 0 && ` · ${progress.missed} missed`}
          {progress.skipped > 0 && ` · ${progress.skipped} skipped`}
        </p>
      )}
      <Field label="How is it going?">
        <textarea value={note} onChange={(e) => setNote(e.target.value)} rows={3} className={INPUT} autoFocus />
      </Field>
      <fieldset className="mb-4 flex flex-col gap-1.5">
        <legend className="mb-1 text-xs font-medium text-ink-muted">Next</legend>
        {DECISIONS.map((d) => (
          <label key={d.value} className="flex items-center gap-2 text-sm text-ink">
            <input
              type="radio"
              name="decision"
              value={d.value}
              checked={decision === d.value}
              onChange={() => setDecision(d.value)}
            />
            {d.label}
          </label>
        ))}
      </fieldset>
      <div className="flex items-center gap-2">
        {checkin && (
          <button
            type="button"
            onClick={() => remove.mutate(checkin.id, { onSuccess: onCancel })}
            className={BUTTON_QUIET}
          >
            Delete
          </button>
        )}
        <span className="flex-1" />
        <button type="button" onClick={onCancel} className={BUTTON_QUIET}>
          Cancel
        </button>
        <button type="submit" disabled={pending} className={BUTTON_PRIMARY}>
          {pending ? 'Saving…' : checkin ? 'Save' : 'Check in'}
        </button>
      </div>
    </form>
  )
}
