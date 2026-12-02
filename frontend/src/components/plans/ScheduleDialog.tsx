import { useState } from 'react'
import type { FormEvent } from 'react'

import { errorMessage } from '../../api/client'
import type { PlanDetail } from '../../api/types'
import { useSchedulePlan } from '../../hooks/usePlans'
import { formatDate } from '../../lib/datetime'
import { schedulable, shortDay, weekdayShort } from '../../lib/plans'
import { Field } from '../Field'
import { BUTTON_PRIMARY, BUTTON_QUIET, INPUT } from './styles'
import { ErrorLine } from './ui'

/** Put sessions on the calendar: every session not on it yet, ticked if it is
 *  today or later. Unticked ones stay to-dos. Sessions without a time of their
 *  own start at the default chosen here, or sit at the top of their day when the
 *  default is left empty. */
export function ScheduleDialog({
  plan,
  onDone,
  onCancel,
}: {
  plan: PlanDetail
  onDone: () => void
  onCancel: () => void
}) {
  const schedule = useSchedulePlan()
  const rows = schedulable(plan.tasks, formatDate(new Date()))
  const [picked, setPicked] = useState<Set<number>>(() => new Set(rows.filter((r) => r.checked).map((r) => r.task.id)))
  // Once Put on calendar has been used, what it saved — an empty default time
  // included — is what it offers again; before that, 07:00 and the calendar's
  // own default length.
  const used = plan.default_start_time !== null || plan.default_minutes !== null
  const [time, setTime] = useState(used ? (plan.default_start_time?.slice(0, 5) ?? '') : '07:00')
  const [minutes, setMinutes] = useState(String(plan.default_minutes ?? 30))

  const toggle = (id: number) =>
    setPicked((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  const allPicked = rows.length > 0 && rows.every((r) => picked.has(r.task.id))

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault()
    schedule.mutate(
      {
        id: plan.id,
        body: {
          task_ids: rows.filter((r) => picked.has(r.task.id)).map((r) => r.task.id),
          default_start_time: time ? `${time}:00` : null,
          ...(minutes.trim() ? { default_minutes: Number(minutes) } : {}),
        },
      },
      { onSuccess: onDone },
    )
  }

  return (
    <form onSubmit={handleSubmit} className="flex flex-col">
      <ErrorLine message={errorMessage(schedule.error)} />
      {rows.length === 0 ? (
        <p className="mb-4 text-sm text-ink">Every session is already on your calendar.</p>
      ) : (
        <>
          <div className="mb-1 flex items-center justify-between text-xs text-ink-muted">
            <span>Unticked sessions stay on your to-do list only.</span>
            <button
              type="button"
              onClick={() => setPicked(allPicked ? new Set() : new Set(rows.map((r) => r.task.id)))}
              className="rounded-[6px] px-1.5 py-0.5 hover:text-ink"
            >
              {allPicked ? 'Untick all' : 'Tick all'}
            </button>
          </div>
          <ul className="mb-4 max-h-72 overflow-y-auto rounded-[10px] border border-line">
            {rows.map(({ task }) => (
              <li key={task.id} className="border-b border-line/70 last:border-b-0">
                <label className="grid cursor-pointer grid-cols-[1.25rem_5rem_minmax(0,1fr)_4rem] items-center gap-x-3 px-3 py-1.5 text-sm">
                  <input
                    type="checkbox"
                    checked={picked.has(task.id)}
                    onChange={() => toggle(task.id)}
                    className="size-4 accent-[var(--pass)]"
                  />
                  <span className="text-xs text-ink-muted tabular-nums">
                    {shortDay(task.day!)} {weekdayShort(task.day!)}
                  </span>
                  <span className="truncate text-ink">{task.title}</span>
                  <span className="text-right text-xs text-ink-faint tabular-nums">
                    {task.time ? task.time.slice(0, 5) : time ? 'default' : 'all day'}
                  </span>
                </label>
              </li>
            ))}
          </ul>
        </>
      )}
      <div className="flex gap-3">
        <Field label="Default time (optional)">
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
      <p className="-mt-1 mb-4 text-xs text-ink-faint">
        For sessions with no time or length of their own. With no default time they sit at the top of their day.
        Sessions already past start unticked: placed with a time, they count as time spent that week.
      </p>
      <div className="flex justify-end gap-2">
        <button type="button" onClick={onCancel} className={BUTTON_QUIET}>
          Cancel
        </button>
        <button type="submit" disabled={schedule.isPending || picked.size === 0} className={BUTTON_PRIMARY}>
          {schedule.isPending
            ? 'Placing…'
            : picked.size === 0
              ? 'Put on calendar'
              : `Put ${picked.size} on calendar`}
        </button>
      </div>
    </form>
  )
}
