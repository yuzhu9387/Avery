import { useState } from 'react'

import type { RepeatSpec } from '../api/types'
import { WEEKDAY_SHORT, describeRepeat, nextDates, specError } from '../lib/recurrence'
import type { RepeatChoice } from '../lib/repeatDraft'
import { chooseFreq, sameSpec, setInterval_, setMonthDay, setUntil, toggleWeekday } from '../lib/repeatDraft'

const UNIT: Record<RepeatSpec['freq'], [string, string]> = {
  daily: ['day', 'days'],
  weekly: ['week', 'weeks'],
  monthly: ['month', 'months'],
}

const CONTROL = 'rounded-[8px] px-2 py-1 text-sm disabled:opacity-50'
const SURFACE = { background: 'var(--surface)' }
// Controls inside the repeat box sit on its surface, so they take the raised tone.
const RAISED = { background: 'var(--surface-raised)' }

/**
 * The Repeat row: None / Daily / Weekly (weekday picker) / Monthly, every N, ends
 * never or on a date. Unlike the other rows it does not save itself on every
 * change: a rule change reaches every occurrence from today on (the past is left as
 * it was) and removes the ones that no longer match, so a half-made choice must
 * never be applied. The
 * draft is applied with Save; Cancel puts it back.
 *
 * `day` is the item's own day: a new rule's weekday / day of month default to it,
 * and the preview counts from it.
 */
export function RepeatEditor({
  saved,
  day,
  disabled = false,
  pending = false,
  error,
  onSave,
}: {
  saved: RepeatSpec | null
  day: string
  disabled?: boolean
  pending?: boolean
  error?: string | null
  onSave: (spec: RepeatSpec | null) => void
}) {
  // `undefined` = no draft: show what is saved.
  const [draft, setDraft] = useState<RepeatSpec | null | undefined>(undefined)
  const spec = draft === undefined ? saved : draft
  const dirty = draft !== undefined && !sameSpec(draft, saved)
  const invalid = spec ? specError(spec, day) : null
  const edit = (next: RepeatSpec | null) => setDraft(next)

  const preview = spec && !invalid ? nextDates({ ...spec, starts_on: day }, day, 3) : []

  const freqSelect = (
    <select
      aria-label="Repeat"
      value={spec?.freq ?? 'none'}
      disabled={disabled || pending}
      onChange={(e) => edit(chooseFreq(spec, e.target.value as RepeatChoice, day))}
      className={CONTROL}
      style={SURFACE}
    >
      <option value="none">None</option>
      <option value="daily">Daily</option>
      <option value="weekly">Weekly</option>
      <option value="monthly">Monthly</option>
    </select>
  )

  const footer = (
    <>
      {dirty ? (
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
          {invalid ? (
            <span style={{ color: 'var(--over)' }}>{invalid}</span>
          ) : spec ? (
            <span className="text-ink-faint">
              {describeRepeat(spec)}
              {preview.length > 0 && ` · next ${preview.map((d) => d.slice(5)).join(', ')}`}
            </span>
          ) : (
            <span className="text-ink-faint">Stops repeating from this one on.</span>
          )}
          <span className="flex items-center gap-1">
            <button
              type="button"
              onClick={() => setDraft(undefined)}
              className="rounded-[8px] px-2 py-0.5 text-ink-muted hover:text-ink"
            >
              Cancel
            </button>
            <button
              type="button"
              disabled={invalid !== null || pending}
              onClick={() => onSave(spec ?? null)}
              className="rounded-[8px] bg-[var(--pale)] px-2.5 py-0.5 font-medium text-ink transition-opacity hover:opacity-80 disabled:opacity-50"
            >
              {pending ? 'Saving…' : saved && spec ? 'Save from today' : 'Save'}
            </button>
          </span>
        </div>
      ) : (
        saved && <p className="text-xs text-ink-faint">{describeRepeat(saved)}</p>
      )}
      {error && (
        <p className="text-xs" style={{ color: 'var(--over)' }}>
          {error}
        </p>
      )}
    </>
  )

  // Not repeating: just the choice, no box.
  if (!spec) {
    return (
      <div className="flex flex-col gap-1.5">
        <div>{freqSelect}</div>
        {footer}
      </div>
    )
  }

  // Repeating: the whole setting in its own box, one labelled line per part.
  const label = 'w-14 shrink-0 text-xs text-ink-faint'
  return (
    <div className="flex flex-col gap-2 rounded-[10px] border border-line p-3" style={{ background: 'var(--surface)' }}>
      <div className="flex flex-wrap items-center gap-2">
        <span className={label}>Repeats</span>
        {freqSelect}
        <span className="text-ink-faint">every</span>
        <input
          type="number"
          min={1}
          max={366}
          aria-label="Repeat every"
          value={spec.interval}
          disabled={disabled || pending}
          onChange={(e) => edit(setInterval_(spec, e.target.value))}
          className={`w-14 ${CONTROL}`}
          style={RAISED}
        />
        <span className="text-ink-faint">{UNIT[spec.freq][spec.interval === 1 ? 0 : 1]}</span>
      </div>

      {spec.freq === 'weekly' && (
        <div className="flex items-center gap-2">
          <span className={label}>On</span>
          <div className="flex gap-1" role="group" aria-label="Repeat on">
            {WEEKDAY_SHORT.map((name, i) => {
              const on = spec.weekdays.includes(i + 1)
              return (
                <button
                  key={name}
                  type="button"
                  aria-pressed={on}
                  aria-label={name}
                  disabled={disabled || pending}
                  onClick={() => edit(toggleWeekday(spec, i + 1))}
                  className={`h-6 w-6 rounded-full border border-line text-[10px] ${on ? 'font-bold text-ink' : 'text-ink-muted'}`}
                  style={{ background: on ? 'var(--pale)' : 'var(--surface-raised)' }}
                >
                  {name[0]}
                </button>
              )
            })}
          </div>
        </div>
      )}

      {spec.freq === 'monthly' && (
        <div className="flex items-center gap-2">
          <span className={label}>On day</span>
          <input
            type="number"
            min={1}
            max={31}
            aria-label="Day of the month"
            value={spec.month_day ?? ''}
            disabled={disabled || pending}
            onChange={(e) => edit(setMonthDay(spec, e.target.value))}
            className={`w-14 ${CONTROL}`}
            style={RAISED}
          />
          {(spec.month_day ?? 0) > 28 && <span className="text-xs text-ink-faint">skips shorter months</span>}
        </div>
      )}

      <div className="flex flex-wrap items-center gap-2">
        <span className={label}>Ends</span>
        <select
          aria-label="Repeat ends"
          value={spec.until ? 'on' : 'never'}
          disabled={disabled || pending}
          onChange={(e) => edit(setUntil(spec, e.target.value === 'on' ? spec.until ?? day : ''))}
          className={CONTROL}
          style={RAISED}
        >
          <option value="never">Never</option>
          <option value="on">On</option>
        </select>
        {spec.until && (
          <input
            type="date"
            aria-label="Repeat until"
            value={spec.until}
            min={day}
            disabled={disabled || pending}
            onChange={(e) => edit(setUntil(spec, e.target.value))}
            className={CONTROL}
            style={RAISED}
          />
        )}
      </div>

      <div className="border-t border-line pt-2">{footer}</div>
    </div>
  )
}

/** Reset the editor's draft after a save by remounting it: key it on this. */
export function repeatEditorKey(saved: RepeatSpec | null): string {
  return JSON.stringify(saved)
}
