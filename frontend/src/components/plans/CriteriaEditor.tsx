import { emptyCriterion } from './criteria'
import type { CriterionDraft } from './criteria'
import { BUTTON_LINK, INPUT } from './styles'

/** Success criteria: sentences written when the plan is made, graded met or
 *  missed — with what actually happened — when it is finished. */
export function CriteriaEditor({
  value,
  onChange,
  grading,
  readOnly = false,
  fixed = false,
}: {
  value: CriterionDraft[]
  onChange: (next: CriterionDraft[]) => void
  grading: boolean
  readOnly?: boolean
  /** Grade the existing criteria without adding, removing or rewording any —
   *  what Finish needs, since grades refer to criteria by id. */
  fixed?: boolean
}) {
  if (readOnly) {
    if (value.length === 0) return <p className="text-sm text-ink-faint">No success criteria.</p>
    return (
      <ul className="flex flex-col gap-1.5">
        {value.map((c, i) => (
          <li key={c.id ?? i} className="flex items-baseline gap-2 text-sm">
            <span
              aria-hidden
              className="w-4 shrink-0 text-center"
              style={{
                color:
                  c.result === 'met' ? 'var(--pass)' : c.result === 'missed' ? 'var(--over)' : 'var(--ink-faint)',
              }}
            >
              {c.result === 'met' ? '✓' : c.result === 'missed' ? '✕' : '○'}
            </span>
            <span className="text-ink">
              {c.text}
              {c.result && <span className="sr-only"> — {c.result}</span>}
              {c.actual && <span className="text-ink-muted"> — {c.actual}</span>}
            </span>
          </li>
        ))}
      </ul>
    )
  }

  const update = (index: number, patch: Partial<CriterionDraft>) =>
    onChange(value.map((c, i) => (i === index ? { ...c, ...patch } : c)))

  return (
    <div className="flex flex-col gap-2">
      {value.map((c, i) => (
        <div key={c.id ?? `new-${i}`} className="flex flex-col gap-1.5">
          {fixed ? (
            <p className="text-sm text-ink">{c.text}</p>
          ) : (
            <div className="flex items-center gap-2">
              <input
                value={c.text}
                onChange={(e) => update(i, { text: e.target.value })}
                placeholder="Finish without walking"
                aria-label={`Criterion ${i + 1}`}
                className={`${INPUT} min-w-0 flex-1`}
              />
              <button
                type="button"
                aria-label={`Remove criterion ${i + 1}`}
                onClick={() => onChange(value.filter((_, j) => j !== i))}
                className={BUTTON_LINK}
              >
                ✕
              </button>
            </div>
          )}
          {grading && (
            <div className="flex items-center gap-2 pl-1">
              {(['met', 'missed'] as const).map((result) => (
                <button
                  key={result}
                  type="button"
                  aria-pressed={c.result === result}
                  onClick={() => update(i, { result })}
                  className="rounded-full border px-2 py-0.5 text-xs transition-colors"
                  style={{
                    borderColor: c.result === result ? 'var(--ink)' : 'var(--line)',
                    color: c.result === result ? 'var(--ink)' : 'var(--ink-muted)',
                  }}
                >
                  {result === 'met' ? 'Met' : 'Missed'}
                </button>
              ))}
              <input
                value={c.actual}
                onChange={(e) => update(i, { actual: e.target.value })}
                placeholder="What actually happened"
                aria-label={`Actual result for criterion ${i + 1}`}
                className={`${INPUT} min-w-0 flex-1 py-1 text-xs`}
              />
            </div>
          )}
        </div>
      ))}
      {!fixed && (
        <div>
          <button type="button" onClick={() => onChange([...value, emptyCriterion()])} className={BUTTON_LINK}>
            + Add criterion
          </button>
        </div>
      )}
    </div>
  )
}
