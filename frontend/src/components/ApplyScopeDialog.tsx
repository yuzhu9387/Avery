import { useState } from 'react'

import type { ScopeChoice } from '../lib/applyScope'
import { rangeError } from '../lib/applyScope'
import { Modal } from './Modal'

type Kind = ScopeChoice['kind']

const OPTIONS: { kind: Kind; label: string }[] = [
  { kind: 'all', label: 'Everything — past and future' },
  { kind: 'from_today', label: 'From today on' },
  { kind: 'range', label: 'Custom range' },
]

/**
 * Asks how far a routine change should reach onto weeks already on the calendar.
 * Spec: docs/superpowers/specs/2026-12-01-routine-draft-apply-design.md
 */
export function ApplyScopeDialog({
  pending,
  error,
  onConfirm,
  onCancel,
}: {
  pending: boolean
  error: string | null
  onConfirm: (choice: ScopeChoice) => void
  onCancel: () => void
}) {
  const [kind, setKind] = useState<Kind>('from_today')
  const [start, setStart] = useState('')
  const [end, setEnd] = useState('')
  const invalid = kind === 'range' ? rangeError(start, end) : null

  const confirm = () => {
    if (invalid || pending) return
    onConfirm(kind === 'range' ? { kind, start, end } : { kind })
  }

  return (
    <Modal open onClose={onCancel} title="Apply routine changes">
      <div className="flex flex-col gap-3 text-sm">
        <fieldset className="flex flex-col gap-2">
          {OPTIONS.map((option) => (
            <label key={option.kind} className="flex cursor-pointer items-center gap-2">
              <input
                type="radio"
                name="apply-scope"
                value={option.kind}
                checked={kind === option.kind}
                onChange={() => setKind(option.kind)}
              />
              {option.label}
            </label>
          ))}
        </fieldset>

        {kind === 'range' && (
          <div className="flex flex-col gap-2 pl-6">
            <div className="flex flex-wrap gap-3">
              <label className="flex items-center gap-2">
                <span className="text-xs text-ink-muted">Start</span>
                <input
                  type="date"
                  value={start}
                  onChange={(e) => setStart(e.target.value)}
                  className="rounded-[8px] border border-line bg-surface px-2 py-1 text-sm text-ink"
                />
              </label>
              <label className="flex items-center gap-2">
                <span className="text-xs text-ink-muted">End</span>
                <input
                  type="date"
                  value={end}
                  onChange={(e) => setEnd(e.target.value)}
                  className="rounded-[8px] border border-line bg-surface px-2 py-1 text-sm text-ink"
                />
              </label>
            </div>
            {invalid && <p className="text-xs text-[var(--over)]">{invalid}</p>}
          </div>
        )}

        <p className="text-xs text-ink-muted">Occurrences you deleted or changed stay as they are.</p>
        {error && <p className="text-xs text-[var(--over)]">{error}</p>}

        <div className="mt-1 flex justify-end gap-2">
          <button
            type="button"
            onClick={onCancel}
            className="rounded-[8px] px-3 py-1.5 text-sm text-ink-muted transition-colors hover:bg-[var(--pale)]/50"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={confirm}
            disabled={invalid !== null || pending}
            className="rounded-[8px] bg-[var(--pale)] px-3 py-1.5 text-sm font-medium text-ink transition-opacity hover:opacity-80 disabled:opacity-50"
          >
            {pending ? 'Saving…' : 'Save and apply'}
          </button>
        </div>
      </div>
    </Modal>
  )
}
