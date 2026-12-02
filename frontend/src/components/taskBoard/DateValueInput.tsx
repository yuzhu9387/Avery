import type { DateFilterValue, RelativeDateValue } from '../../api/types'
import { clampN, dateModeValue, RELATIVE_LABELS } from '../../lib/taskBoard/filterRows'

// min-w-0/max-w-full: the controls shrink to fit a narrow value column instead of spilling out.
const CONTROL = 'min-w-0 max-w-full rounded-[6px] border border-line bg-surface px-2 py-1 text-sm text-ink'

/** Exact date (native `YYYY-MM-DD` input) or one of the relative choices; N-day kinds also take `n` (1-365). */
export function DateValueInput({
  value,
  onChange,
}: {
  value: DateFilterValue | undefined
  onChange: (v: DateFilterValue) => void
}) {
  const mode = value ? (value.kind === 'exact' ? 'exact' : value.value) : ''
  return (
    <>
      <select
        aria-label="Date"
        className={CONTROL}
        value={mode}
        onChange={(e) => onChange(dateModeValue(e.target.value as 'exact' | RelativeDateValue, value))}
      >
        <option value="" disabled>
          Select date
        </option>
        <option value="exact">Exact date</option>
        {(Object.keys(RELATIVE_LABELS) as RelativeDateValue[]).map((r) => (
          <option key={r} value={r}>
            {RELATIVE_LABELS[r]}
          </option>
        ))}
      </select>
      {value?.kind === 'exact' && (
        <input
          type="date"
          aria-label="Exact date"
          className={CONTROL}
          value={value.date}
          onChange={(e) => onChange({ kind: 'exact', date: e.target.value })}
        />
      )}
      {value?.kind === 'relative' && (value.value === 'past_n_days' || value.value === 'next_n_days') && (
        <input
          type="number"
          aria-label="Number of days"
          min={1}
          max={365}
          className={`${CONTROL} w-16`}
          value={value.n ?? ''}
          onChange={(e) => {
            const n = e.target.valueAsNumber
            onChange({ ...value, n: Number.isNaN(n) ? null : clampN(n) })
          }}
        />
      )}
    </>
  )
}
