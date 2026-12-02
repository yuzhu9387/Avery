import { useState } from 'react'
import type { FormEvent } from 'react'

import { errorMessage } from '../../api/client'
import type { PlanDetail } from '../../api/types'
import { useSchedulePlan } from '../../hooks/usePlans'
import { formatDate } from '../../lib/datetime'
import { unscheduledCount } from '../../lib/plans'
import { Field } from '../Field'
import { BUTTON_PRIMARY, BUTTON_QUIET, INPUT } from './styles'
import { ErrorLine } from './ui'

export interface ScheduleScope {
  phaseId?: string
  itemIds?: number[]
}

/** Put the whole plan, one phase, or one item on the calendar. Items without a
 *  time of their own start at the default chosen here, which is saved on the plan. */
export function ScheduleDialog({
  plan,
  scope,
  onDone,
  onCancel,
}: {
  plan: PlanDetail
  scope: ScheduleScope
  onDone: () => void
  onCancel: () => void
}) {
  const schedule = useSchedulePlan()
  const [time, setTime] = useState(plan.default_start_time?.slice(0, 5) ?? '08:00')
  const [minutes, setMinutes] = useState(String(plan.default_minutes ?? 60))
  const count = unscheduledCount(plan.items, plan.phases, scope, formatDate(new Date()))

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault()
    schedule.mutate(
      {
        id: plan.id,
        body: {
          ...(scope.phaseId ? { phase_id: scope.phaseId } : {}),
          ...(scope.itemIds ? { item_ids: scope.itemIds } : {}),
          ...(time ? { default_start_time: `${time}:00` } : {}),
          ...(minutes.trim() ? { default_minutes: Number(minutes) } : {}),
        },
      },
      { onSuccess: onDone },
    )
  }

  return (
    <form onSubmit={handleSubmit} className="flex flex-col">
      <ErrorLine message={errorMessage(schedule.error)} />
      <p className="mb-4 text-sm text-ink">
        {count === 0
          ? 'Everything here is already on your calendar.'
          : `${count} ${count === 1 ? 'session goes' : 'sessions go'} onto your calendar as to-dos you can tick off.`}
      </p>
      <div className="flex gap-3">
        <Field label="Default time">
          <input type="time" value={time} onChange={(e) => setTime(e.target.value)} className={INPUT} />
        </Field>
        <Field label="Default minutes">
          <input
            type="number"
            min={1}
            max={1440}
            value={minutes}
            onChange={(e) => setMinutes(e.target.value)}
            className={`${INPUT} w-24`}
          />
        </Field>
      </div>
      <p className="-mt-1 mb-4 text-xs text-ink-faint">Used for sessions that have no time of their own.</p>
      <div className="flex justify-end gap-2">
        <button type="button" onClick={onCancel} className={BUTTON_QUIET}>
          Cancel
        </button>
        <button type="submit" disabled={schedule.isPending || count === 0} className={BUTTON_PRIMARY}>
          {schedule.isPending ? 'Placing…' : 'Put on calendar'}
        </button>
      </div>
    </form>
  )
}
