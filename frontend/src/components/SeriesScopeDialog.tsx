import { useState } from 'react'

import type { SeriesScope } from '../api/types'
import { SCOPE_OPTIONS } from '../lib/repeatDraft'
import { Modal } from './Modal'

/**
 * Asks how far an edit or a delete of a repeating item reaches: Only this, This
 * and following, or All (past occurrences included). Completion is never copied,
 * whatever the choice.
 */
export function SeriesScopeDialog({
  title,
  confirmLabel,
  onConfirm,
  onCancel,
}: {
  title: string
  confirmLabel: string
  onConfirm: (scope: SeriesScope) => void
  onCancel: () => void
}) {
  const [scope, setScope] = useState<SeriesScope>('this')
  return (
    <Modal open onClose={onCancel} title={title}>
      <div className="flex flex-col gap-3 text-sm">
        <fieldset className="flex flex-col gap-2">
          {SCOPE_OPTIONS.map((option) => (
            <label key={option.scope} className="flex cursor-pointer items-center gap-2">
              <input
                type="radio"
                name="series-scope"
                value={option.scope}
                checked={scope === option.scope}
                onChange={() => setScope(option.scope)}
              />
              {option.label}
            </label>
          ))}
        </fieldset>
        <p className="text-xs text-ink-muted">
          “All” includes past occurrences. Done states are never copied, and occurrences you
          changed on their own stay as they are.
        </p>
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
            onClick={() => onConfirm(scope)}
            className="rounded-[8px] bg-[var(--pale)] px-3 py-1.5 text-sm font-medium text-ink transition-opacity hover:opacity-80"
          >
            {confirmLabel}
          </button>
        </div>
      </div>
    </Modal>
  )
}

interface Ask {
  run: (scope: SeriesScope) => void
  /** Called when the dialog is dismissed, so the caller can drop its draft. */
  cancel?: () => void
  title?: string
  confirmLabel?: string
}

/**
 * `ask(run)` runs `run('this')` straight away off a series, and on a series
 * occurrence opens the scope dialog first. Render `dialog` somewhere in the page.
 */
export function useSeriesScope(inSeries: boolean, noun: string) {
  const [pending, setPending] = useState<Ask | null>(null)
  const ask = (request: Ask) => {
    if (!inSeries) request.run('this')
    else setPending(request)
  }
  const dialog = pending && (
    <SeriesScopeDialog
      title={pending.title ?? `Change repeating ${noun}`}
      confirmLabel={pending.confirmLabel ?? 'Save'}
      onConfirm={(scope) => {
        setPending(null)
        pending.run(scope)
      }}
      onCancel={() => {
        setPending(null)
        pending.cancel?.()
      }}
    />
  )
  return { ask, dialog }
}
