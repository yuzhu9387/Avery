import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { errorMessage } from '../api/client'
import { qk } from '../api/keys'
import { changeSeriesReminder, createReminder, deleteReminder, listReminders } from '../api/reminders'
import type { Reminder, ReminderCreate, ReminderTarget, SeriesScope } from '../api/types'
import { useSeriesScope } from './SeriesScopeDialog'
import { formatLocal, parseLocal } from '../lib/datetime'
import { presetsAvailable, reminderLabel } from '../lib/reminders'

const CUSTOM = 'custom'

/**
 * The "Reminders" row of a detail page's label/value grid (renders its own `dt`
 * and `dd`). Existing reminders are removable chips; the select adds one from a
 * preset ("15 min before", which then follows the target when it moves) or a
 * custom fixed date-time. Delivery is in-app only, so there is no channel choice.
 */
export function RemindersRow({
  target,
  offsetsDisabledReason = null,
  inSeries = false,
}: {
  target: ReminderTarget
  /** The target is an occurrence of a repeating series: adding or removing a
   *  "before" reminder asks whether it is for this one only or for the series. */
  inSeries?: boolean
  /** Why "before" presets can't be used (a to-do with no planned date has no start
   *  to count back from); the custom time still works. */
  offsetsDisabledReason?: string | null
}) {
  const queryClient = useQueryClient()
  const params = 'event_id' in target ? { event_id: target.event_id } : { task_id: target.task_id }
  const query = useQuery({ queryKey: qk.reminders(params), queryFn: () => listReminders(params) })
  // The bare ['reminders'] prefix catches every reminder list; the bell reads the
  // same rows once they fire.
  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ['reminders'] })
    queryClient.invalidateQueries({ queryKey: qk.notifications })
  }
  const create = useMutation({
    mutationFn: (body: ReminderCreate) => createReminder(body),
    onSuccess: invalidate,
  })
  const remove = useMutation({ mutationFn: (id: number) => deleteReminder(id), onSuccess: invalidate })
  const kind = 'event_id' in target ? 'event' : 'task'
  const targetId = 'event_id' in target ? target.event_id : target.task_id
  const series = useMutation({
    mutationFn: (body: { offset_minutes: number; action: 'add' | 'remove'; scope: 'following' | 'all' }) =>
      changeSeriesReminder(kind, targetId, body),
    onSuccess: invalidate,
  })
  const scope = useSeriesScope(inSeries, kind === 'event' ? 'event' : 'task')
  const asSeries = (s: SeriesScope): 'following' | 'all' | null => (s === 'this' ? null : s)

  const removeOne = (r: Reminder) => {
    if (r.offset_minutes === null) return remove.mutate(r.id)
    scope.ask({
      title: 'Remove this reminder from…',
      confirmLabel: 'Remove',
      run: (s) => {
        const wide = asSeries(s)
        if (wide) series.mutate({ offset_minutes: r.offset_minutes!, action: 'remove', scope: wide })
        else remove.mutate(r.id)
      },
    })
  }

  const [custom, setCustom] = useState(false)
  const [customAt, setCustomAt] = useState('')

  const reminders = query.data ?? []
  const presets = presetsAvailable(reminders)

  const pick = (value: string) => {
    if (value === CUSTOM) {
      setCustom(true)
      return
    }
    if (value === '') return
    create.reset()
    const offset = Number(value)
    scope.ask({
      title: 'Add this reminder to…',
      confirmLabel: 'Add',
      run: (s) => {
        const wide = asSeries(s)
        if (wide) series.mutate({ offset_minutes: offset, action: 'add', scope: wide })
        else create.mutate({ ...target, offset_minutes: offset })
      },
    })
  }

  const addCustom = () => {
    if (!customAt) return
    create.reset()
    // datetime-local gives "YYYY-MM-DDTHH:mm" in local wall-clock time; parseLocal /
    // formatLocal are the only sanctioned paths (toISOString would shift to UTC).
    create.mutate(
      { ...target, remind_at: formatLocal(parseLocal(customAt)) },
      {
        onSuccess: () => {
          setCustom(false)
          setCustomAt('')
        },
      },
    )
  }

  return (
    <>
      <dt className="text-ink-faint">Reminders</dt>
      <dd>
        <div className="flex flex-wrap items-center gap-1.5">
          {reminders.map((r) => {
            const label = reminderLabel(r)
            const sent = r.sent_at !== null
            return (
              <span
                key={r.id}
                title={sent ? 'Already delivered' : undefined}
                className={`inline-flex items-center gap-1 rounded-full border border-line py-0.5 pl-2.5 pr-1 text-xs ${
                  sent ? 'text-ink-faint' : 'text-ink'
                }`}
                style={{ background: 'var(--surface)' }}
              >
                {label}
                <button
                  type="button"
                  aria-label={`Remove reminder: ${label}`}
                  disabled={remove.isPending || series.isPending}
                  onClick={() => removeOne(r)}
                  className="rounded-full px-1 leading-none text-ink-faint hover:bg-[var(--pale)] hover:text-ink"
                >
                  ×
                </button>
              </span>
            )
          })}

          {custom ? (
            <span className="inline-flex items-center gap-1.5">
              <input
                type="datetime-local"
                aria-label="Reminder time"
                value={customAt}
                onChange={(e) => setCustomAt(e.target.value)}
                className="rounded-[8px] px-2 py-1 text-sm"
                style={{ background: 'var(--surface)' }}
              />
              <button
                type="button"
                disabled={!customAt || create.isPending}
                onClick={addCustom}
                className="rounded-[8px] bg-[var(--pale)] px-2 py-1 text-xs font-medium text-ink hover:opacity-80 disabled:opacity-50"
              >
                Add
              </button>
              <button
                type="button"
                onClick={() => {
                  setCustom(false)
                  setCustomAt('')
                }}
                className="px-1 text-xs text-ink-muted hover:text-ink"
              >
                Cancel
              </button>
            </span>
          ) : (
            <select
              aria-label="Add a reminder"
              value=""
              disabled={create.isPending}
              onChange={(e) => pick(e.target.value)}
              className="rounded-[8px] px-2 py-1 text-sm text-ink-muted"
              style={{ background: 'var(--surface)' }}
            >
              <option value="">{reminders.length > 0 ? 'Add…' : 'Add reminder…'}</option>
              {presets.map((p) => (
                <option key={p.offset} value={p.offset} disabled={offsetsDisabledReason !== null}>
                  {p.label}
                </option>
              ))}
              <option value={CUSTOM}>Custom time…</option>
            </select>
          )}
        </div>
        {offsetsDisabledReason && !custom && (
          <p className="mt-1 text-xs text-ink-faint">{offsetsDisabledReason}</p>
        )}
        {query.isError && <p className="mt-1 text-xs text-ink-faint">Couldn't load reminders.</p>}
        {(create.isError || remove.isError || series.isError) && (
          <p className="mt-1 text-xs" style={{ color: 'var(--over)' }}>
            {errorMessage(create.error ?? remove.error ?? series.error)}
          </p>
        )}
      </dd>
      {scope.dialog}
    </>
  )
}
