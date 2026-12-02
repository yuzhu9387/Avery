import { useState } from 'react'
import type { FormEvent } from 'react'

import { errorMessage } from '../../api/client'
import type { PlanDetail, PlanOutcome } from '../../api/types'
import { useFinishPlan } from '../../hooks/usePlans'
import { formatDate } from '../../lib/datetime'
import { Field } from '../Field'
import { CriteriaEditor } from './CriteriaEditor'
import type { CriterionDraft } from './criteria'
import { BUTTON_PRIMARY, BUTTON_QUIET, INPUT, OUTCOMES, outcomeLabel } from './styles'
import { ErrorLine } from './ui'

/** Close the plan: an outcome, each criterion graded against what happened, and
 *  a few lines looking back. Sessions that did not happen come off the calendar. */
export function FinishDialog({
  plan,
  initialOutcome = 'achieved',
  onDone,
  onCancel,
}: {
  plan: PlanDetail
  initialOutcome?: PlanOutcome
  onDone: () => void
  onCancel: () => void
}) {
  const finish = useFinishPlan()
  const [outcome, setOutcome] = useState<PlanOutcome>(initialOutcome)
  const [criteria, setCriteria] = useState<CriterionDraft[]>(plan.criteria)
  const [retro, setRetro] = useState(plan.retro)
  const [closedOn, setClosedOn] = useState(formatDate(new Date()))

  const ungraded = criteria.filter((c) => c.result === null).length
  const blocked = ungraded > 0 && outcome !== 'dropped'
  // The server's rule: every session not done and not skipped is released.
  const leaving = plan.tasks.filter((t) => t.state !== 'done' && t.state !== 'skipped').length

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault()
    if (blocked) return
    finish.mutate(
      {
        id: plan.id,
        body: {
          outcome,
          criteria: criteria
            .filter((c) => c.id && c.result)
            .map((c) => ({ id: c.id!, result: c.result!, actual: c.actual })),
          retro,
          ...(closedOn ? { closed_on: closedOn } : {}),
        },
      },
      { onSuccess: onDone },
    )
  }

  return (
    <form onSubmit={handleSubmit} className="flex flex-col">
      <ErrorLine message={errorMessage(finish.error)} />
      <div className="flex gap-3">
        <Field label="Outcome">
          <select value={outcome} onChange={(e) => setOutcome(e.target.value as PlanOutcome)} className={INPUT}>
            {OUTCOMES.map((o) => (
              <option key={o} value={o}>
                {outcomeLabel(o)}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Finished on">
          <input
            type="date"
            value={closedOn}
            max={formatDate(new Date())}
            onChange={(e) => setClosedOn(e.target.value)}
            className={INPUT}
          />
        </Field>
      </div>
      {criteria.length > 0 && (
        <div className="mb-3 flex flex-col gap-1 text-sm">
          <span className="text-xs font-medium text-ink-muted">Success criteria</span>
          <CriteriaEditor value={criteria} onChange={setCriteria} grading fixed />
          {blocked && (
            <p className="text-xs text-ink-faint">
              Grade every criterion, or finish it as dropped.
            </p>
          )}
        </div>
      )}
      <Field label="Looking back">
        <textarea
          value={retro}
          onChange={(e) => setRetro(e.target.value)}
          rows={4}
          placeholder="What worked, what didn't, what to do differently next time"
          className={INPUT}
        />
      </Field>
      {leaving > 0 && (
        <p className="mb-3 text-xs text-ink-muted">
          {leaving} {leaving === 1 ? 'session that has not happened comes' : 'sessions that have not happened come'} off
          your calendar and to-do list. Finished ones stay. Reopening the plan brings them back.
        </p>
      )}
      <div className="flex justify-end gap-2">
        <button type="button" onClick={onCancel} className={BUTTON_QUIET}>
          Cancel
        </button>
        <button type="submit" disabled={finish.isPending || blocked} className={BUTTON_PRIMARY}>
          {finish.isPending ? 'Finishing…' : 'Finish plan'}
        </button>
      </div>
    </form>
  )
}
