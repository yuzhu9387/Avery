import { useState } from 'react'

import type { CriterionInput } from '../../api/plans'
import type { PlanCriterion } from '../../api/types'
import { InlineText } from '../InlineText'
import { HOVER_ACTION, PANEL, SECTION_HEADING } from './styles'

/** Success criteria, edited in place. A finished plan shows its grades, and they
 *  can still be corrected here. */
export function CriteriaPanel({
  criteria,
  finished,
  onSave,
}: {
  criteria: PlanCriterion[]
  finished: boolean
  /** Saves an edit applied to the latest list, which may be newer than `criteria`. */
  onSave: (edit: (latest: PlanCriterion[]) => CriterionInput[]) => void
}) {
  const [adding, setAdding] = useState(false)
  const update = (id: string, patch: Partial<PlanCriterion>) =>
    onSave((latest) => latest.map((c) => (c.id === id ? { ...c, ...patch } : c)))

  return (
    <section className={`${PANEL} p-5`} aria-label="Success criteria">
      <h2 className={SECTION_HEADING}>Success criteria</h2>
      {criteria.length === 0 && !adding && (
        <p className="mb-2 text-sm text-ink-faint">How will you know you got there?</p>
      )}
      <ul className="flex flex-col gap-1">
        {criteria.map((c, i) => (
          <li key={c.id} className="group flex items-start gap-2">
            <Mark result={c.result} />
            <div className="min-w-0 flex-1">
              {finished ? (
                <p className="px-1 text-sm text-ink">{c.text}</p>
              ) : (
                <InlineText
                  value={c.text}
                  onCommit={(text) => update(c.id, { text })}
                  ariaLabel={`Criterion ${i + 1}`}
                  className="-mx-0 text-sm text-ink"
                />
              )}
              {finished && (
                <div className="mt-1 flex items-center gap-1.5 pl-1">
                  {(['met', 'missed'] as const).map((result) => (
                    <button
                      key={result}
                      type="button"
                      aria-pressed={c.result === result}
                      onClick={() => update(c.id, { result })}
                      className="rounded-full border px-2 py-px text-[11px] transition-colors"
                      style={{
                        borderColor: c.result === result ? 'var(--ink)' : 'var(--line)',
                        color: c.result === result ? 'var(--ink)' : 'var(--ink-muted)',
                      }}
                    >
                      {result === 'met' ? 'Met' : 'Missed'}
                    </button>
                  ))}
                  <InlineText
                    value={c.actual}
                    onCommit={(actual) => update(c.id, { actual })}
                    ariaLabel={`What happened for criterion ${i + 1}`}
                    placeholder="What actually happened"
                    allowEmpty
                    className="text-xs text-ink-muted"
                  />
                </div>
              )}
            </div>
            {!finished && (
              <button
                type="button"
                aria-label={`Delete criterion "${c.text}"`}
                onClick={() => onSave((latest) => latest.filter((x) => x.id !== c.id))}
                className={HOVER_ACTION}
              >
                ✕
              </button>
            )}
          </li>
        ))}
        {adding && (
          <li className="flex items-start gap-2">
            <Mark result={null} />
            <NewCriterion
              onAdd={(text) => {
                onSave((latest) => [...latest, { text, result: null, actual: '' }])
                setAdding(false)
              }}
              onCancel={() => setAdding(false)}
            />
          </li>
        )}
      </ul>
      {!finished && !adding && (
        <button
          type="button"
          onClick={() => setAdding(true)}
          className="mt-2 rounded-[6px] px-1 text-xs text-ink-muted hover:text-ink"
        >
          + Add criterion
        </button>
      )}
    </section>
  )
}

function Mark({ result }: { result: PlanCriterion['result'] }) {
  return (
    <span
      aria-hidden
      className="mt-1 w-4 shrink-0 text-center text-sm leading-5"
      style={{ color: result === 'met' ? 'var(--pass)' : result === 'missed' ? 'var(--over)' : 'var(--ink-faint)' }}
    >
      {result === 'met' ? '✓' : result === 'missed' ? '✕' : '○'}
    </span>
  )
}

function NewCriterion({ onAdd, onCancel }: { onAdd: (text: string) => void; onCancel: () => void }) {
  const [text, setText] = useState('')
  const finish = () => (text.trim() ? onAdd(text.trim()) : onCancel())
  return (
    <input
      autoFocus
      value={text}
      onChange={(e) => setText(e.target.value)}
      onBlur={finish}
      onKeyDown={(e) => {
        if (e.key === 'Enter' && !e.nativeEvent.isComposing) {
          e.preventDefault()
          finish()
        } else if (e.key === 'Escape') onCancel()
      }}
      aria-label="New criterion"
      placeholder="Finish under 2:00:00"
      className="min-w-0 flex-1 rounded-[6px] border border-line bg-[var(--surface-raised)] px-1 py-0.5 text-sm text-ink outline-none"
    />
  )
}
