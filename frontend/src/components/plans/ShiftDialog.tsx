import { useState } from 'react'
import type { FormEvent } from 'react'

import { errorMessage } from '../../api/client'
import type { PlanDetail } from '../../api/types'
import { useShiftPlan } from '../../hooks/usePlans'
import { formatDate } from '../../lib/datetime'
import { shiftCount } from '../../lib/plans'
import { Field } from '../Field'
import { BUTTON_PRIMARY, BUTTON_QUIET, INPUT } from './styles'
import { ErrorLine } from './ui'

/** Push the rest of the plan back. Says how many items will move before it moves
 *  anything; done and skipped sessions stay where they are. */
export function ShiftDialog({
  plan,
  onDone,
  onCancel,
}: {
  plan: PlanDetail
  onDone: () => void
  onCancel: () => void
}) {
  const shift = useShiftPlan()
  const [days, setDays] = useState('7')
  const [fromDay, setFromDay] = useState(formatDate(new Date()))
  const n = Number(days)
  const valid = Number.isInteger(n) && n >= 1 && n <= 365 && fromDay !== ''
  const count = fromDay ? shiftCount(plan.items, fromDay) : 0

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault()
    if (!valid) return
    shift.mutate({ id: plan.id, body: { days: n, from_day: fromDay } }, { onSuccess: onDone })
  }

  return (
    <form onSubmit={handleSubmit} className="flex flex-col">
      <ErrorLine message={errorMessage(shift.error)} />
      <div className="flex gap-3">
        <Field label="Days later">
          <input
            type="number"
            min={1}
            max={365}
            value={days}
            onChange={(e) => setDays(e.target.value)}
            className={`${INPUT} w-24`}
            autoFocus
          />
        </Field>
        <Field label="Starting from">
          <input type="date" value={fromDay} onChange={(e) => setFromDay(e.target.value)} className={INPUT} />
        </Field>
      </div>
      <p className="mb-4 text-sm text-ink">
        {count === 0
          ? 'Nothing from that day on is left to move.'
          : `${count} ${count === 1 ? 'item moves' : 'items move'}${valid ? ` ${n} ${n === 1 ? 'day' : 'days'} later` : ''}, calendar cards included. The target date moves with them.`}
      </p>
      <div className="flex justify-end gap-2">
        <button type="button" onClick={onCancel} className={BUTTON_QUIET}>
          Cancel
        </button>
        <button type="submit" disabled={shift.isPending || !valid || count === 0} className={BUTTON_PRIMARY}>
          {shift.isPending ? 'Moving…' : 'Shift'}
        </button>
      </div>
    </form>
  )
}
