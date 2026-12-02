import { useState } from 'react'
import type { FormEvent } from 'react'

import type { ItemInput, ItemPatch } from '../../api/plans'
import type { ItemKind, PlanItem } from '../../api/types'
import { Field } from '../Field'
import { BUTTON_PRIMARY, BUTTON_QUIET, INPUT } from './styles'
import { ErrorLine } from './ui'

const toInputTime = (t: string | null) => (t ? t.slice(0, 5) : '')

/** Add or edit one item. On an existing item only changed fields are sent, so
 *  recording a result on a finished session never trips the time lock. */
export function ItemForm({
  item,
  defaultDay,
  labels,
  timeLocked,
  structureLocked,
  submitting,
  error,
  onSubmit,
  onDelete,
  onCancel,
}: {
  item?: PlanItem
  defaultDay: string
  /** The plan's labels so far, offered as suggestions so a series keeps one name. */
  labels: string[]
  /** A finished session's day and time are fixed. */
  timeLocked: boolean
  /** On a finished plan only the result can change. */
  structureLocked: boolean
  submitting: boolean
  error: string | null
  onSubmit: (body: ItemInput | ItemPatch) => void
  onDelete?: () => void
  onCancel: () => void
}) {
  const [day, setDay] = useState(item?.day ?? defaultDay)
  const [time, setTime] = useState(toInputTime(item?.start_time ?? null))
  const [minutes, setMinutes] = useState(item?.duration_minutes != null ? String(item.duration_minutes) : '')
  const [kind, setKind] = useState<ItemKind>(item?.kind ?? 'session')
  const [label, setLabel] = useState(item?.label ?? '')
  const [title, setTitle] = useState(item?.title ?? '')
  const [detail, setDetail] = useState(item?.detail ?? '')
  const [result, setResult] = useState(item?.result ?? '')
  const [confirmingDelete, setConfirmingDelete] = useState(false)

  const needsTitle = kind === 'session' && !title.trim()

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault()
    if (needsTitle && !structureLocked) return
    const values: ItemPatch = {
      day,
      start_time: time ? `${time}:00` : null,
      duration_minutes: minutes.trim() ? Number(minutes) : null,
      kind,
      label: label.trim(),
      title: title.trim(),
      detail,
    }
    if (!item) {
      onSubmit(values as ItemInput)
      return
    }
    const changed: ItemPatch = {}
    const before: ItemPatch = {
      day: item.day,
      start_time: item.start_time,
      duration_minutes: item.duration_minutes,
      kind: item.kind,
      label: item.label,
      title: item.title,
      detail: item.detail,
    }
    if (!structureLocked) {
      for (const key of Object.keys(values) as (keyof ItemPatch)[]) {
        if (values[key] !== before[key]) Object.assign(changed, { [key]: values[key] })
      }
    }
    if (result !== item.result) changed.result = result
    onSubmit(changed)
  }

  const locked = structureLocked
  return (
    <form onSubmit={handleSubmit} className="flex flex-col">
      <ErrorLine message={error} />
      <div className="flex gap-3">
        <Field label="Day">
          <input
            type="date"
            value={day}
            onChange={(e) => setDay(e.target.value)}
            disabled={locked || timeLocked}
            className={INPUT}
            required
          />
        </Field>
        <Field label="Time">
          <input
            type="time"
            value={time}
            onChange={(e) => setTime(e.target.value)}
            disabled={locked || timeLocked}
            className={INPUT}
          />
        </Field>
        <Field label="Minutes">
          <input
            type="number"
            min={1}
            max={1440}
            value={minutes}
            onChange={(e) => setMinutes(e.target.value)}
            disabled={locked || timeLocked}
            placeholder="60"
            className={`${INPUT} w-20`}
          />
        </Field>
      </div>
      {timeLocked && !locked && (
        <p className="-mt-1 mb-3 text-xs text-ink-faint">This session is done, so its day and time are fixed.</p>
      )}

      <div className="flex gap-3">
        <Field label="Kind">
          <select
            value={kind}
            onChange={(e) => setKind(e.target.value as ItemKind)}
            disabled={locked || timeLocked}
            className={INPUT}
          >
            <option value="session">Session</option>
            <option value="rest">Rest day</option>
          </select>
        </Field>
        <Field label="Label">
          <input
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            list="plan-item-labels"
            maxLength={32}
            disabled={locked}
            placeholder="Easy run"
            className={INPUT}
          />
          <datalist id="plan-item-labels">
            {labels.map((l) => (
              <option key={l} value={l} />
            ))}
          </datalist>
        </Field>
      </div>

      <Field label="Title">
        <input
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          maxLength={200}
          disabled={locked}
          placeholder={kind === 'rest' ? 'Optional' : 'Easy run 3 km'}
          className={INPUT}
          autoFocus={!item}
        />
      </Field>
      <Field label="Target">
        <input
          value={detail}
          onChange={(e) => setDetail(e.target.value)}
          disabled={locked}
          placeholder="Conversational pace"
          className={INPUT}
        />
      </Field>
      {item && item.kind === 'session' && (
        <Field label="Result">
          <input
            value={result}
            onChange={(e) => setResult(e.target.value)}
            placeholder="21:40 · avg HR 152"
            className={INPUT}
          />
        </Field>
      )}

      <div className="flex items-center gap-2">
        {item && onDelete && !locked && (
          confirmingDelete ? (
            <span className="flex items-center gap-2 text-xs text-ink-muted">
              {item.event_id !== null && item.state !== 'done'
                ? 'Its calendar card goes too.'
                : 'Delete this item?'}
              <button
                type="button"
                onClick={onDelete}
                className="rounded-[8px] px-2 py-1 text-xs font-medium"
                style={{ color: 'var(--over)' }}
              >
                Delete
              </button>
            </span>
          ) : (
            <button type="button" onClick={() => setConfirmingDelete(true)} className={BUTTON_QUIET}>
              Delete
            </button>
          )
        )}
        <span className="flex-1" />
        <button type="button" onClick={onCancel} className={BUTTON_QUIET}>
          Cancel
        </button>
        <button type="submit" disabled={submitting || (needsTitle && !locked)} className={BUTTON_PRIMARY}>
          {submitting ? 'Saving…' : item ? 'Save' : 'Add'}
        </button>
      </div>
    </form>
  )
}
