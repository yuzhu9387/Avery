import { useState } from 'react'
import type { FormEvent } from 'react'

import type { PhaseInput } from '../../api/plans'
import type { PlanPhase } from '../../api/types'
import { Field } from '../Field'
import { BUTTON_PRIMARY, BUTTON_QUIET, INPUT } from './styles'
import { ErrorLine } from './ui'

/** A named date range with a theme: "W01 · 12/1–12/6 · build baseline". */
export function PhaseForm({
  phase,
  defaultStart,
  submitting,
  error,
  onSubmit,
  onDelete,
  onCancel,
}: {
  phase?: PlanPhase
  defaultStart: string
  submitting: boolean
  error: string | null
  onSubmit: (phase: PhaseInput) => void
  onDelete?: () => void
  onCancel: () => void
}) {
  const [name, setName] = useState(phase?.name ?? '')
  const [theme, setTheme] = useState(phase?.theme ?? '')
  const [start, setStart] = useState(phase?.start_date ?? defaultStart)
  const [end, setEnd] = useState(phase?.end_date ?? defaultStart)

  const invalid = !name.trim() || !start || !end || end < start

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault()
    if (invalid) return
    onSubmit({ id: phase?.id, name: name.trim(), theme: theme.trim(), start_date: start, end_date: end })
  }

  return (
    <form onSubmit={handleSubmit} className="flex flex-col">
      <ErrorLine message={error} />
      <div className="flex gap-3">
        <Field label="Name">
          <input value={name} onChange={(e) => setName(e.target.value)} maxLength={64} placeholder="W01" className={`${INPUT} w-24`} autoFocus />
        </Field>
        <Field label="Theme">
          <input value={theme} onChange={(e) => setTheme(e.target.value)} placeholder="Build a baseline" className={INPUT} />
        </Field>
      </div>
      <div className="flex gap-3">
        <Field label="From">
          <input type="date" value={start} onChange={(e) => setStart(e.target.value)} className={INPUT} />
        </Field>
        <Field label="To">
          <input type="date" value={end} onChange={(e) => setEnd(e.target.value)} className={INPUT} />
        </Field>
      </div>
      {end < start && <p className="-mt-1 mb-3 text-xs" style={{ color: 'var(--over)' }}>The phase ends before it starts.</p>}
      <div className="flex items-center gap-2">
        {onDelete && (
          <button type="button" onClick={onDelete} className={BUTTON_QUIET}>
            Delete phase
          </button>
        )}
        <span className="flex-1" />
        <button type="button" onClick={onCancel} className={BUTTON_QUIET}>
          Cancel
        </button>
        <button type="submit" disabled={submitting || invalid} className={BUTTON_PRIMARY}>
          {submitting ? 'Saving…' : phase ? 'Save' : 'Add phase'}
        </button>
      </div>
    </form>
  )
}
