import { errorMessage } from '../../api/client'
import type { PlanDetail } from '../../api/types'
import { useUpdatePlanTask } from '../../hooks/usePlans'
import { shortDay } from '../../lib/plans'
import { InlineText } from '../InlineText'
import { InlineTextarea } from './inline'
import { PANEL, SECTION_HEADING } from './styles'
import { ErrorLine } from './ui'

/** What happened, session by session: every finished session with its result. The
 *  list scrolls inside a fixed height, and each result cell has a fixed width. */
export function ResultsSection({ plan }: { plan: PlanDetail }) {
  const update = useUpdatePlanTask()
  const finished = plan.tasks
    .filter((t) => t.state === 'done')
    .sort((a, b) => ((a.effective_day ?? '') < (b.effective_day ?? '') ? -1 : 1))
  if (finished.length === 0) return null

  return (
    <section className="mb-10" aria-label="Results">
      <h2 className={SECTION_HEADING}>Results</h2>
      <ErrorLine message={errorMessage(update.error)} />
      <ul className={`${PANEL} max-h-72 overflow-y-auto`}>
        {finished.map((t) => (
          <li
            key={t.id}
            className="grid grid-cols-[3.5rem_minmax(0,1fr)_minmax(0,16rem)] items-center gap-x-4 border-b border-line/70 px-4 py-1.5 last:border-b-0"
          >
            <span className="text-xs text-ink-faint tabular-nums">{t.effective_day ? shortDay(t.effective_day) : '—'}</span>
            <span className="truncate text-sm text-ink-muted">{t.title}</span>
            <InlineText
              value={t.result}
              onCommit={(result) => update.mutate({ id: t.id, body: { result } })}
              ariaLabel={`Result of ${t.title}`}
              placeholder="Add result"
              allowEmpty
              className="text-sm text-ink"
            />
          </li>
        ))}
      </ul>
    </section>
  )
}

/** The retrospective of a finished plan, in a fixed-size box. */
export function RetroSection({ retro, onSave }: { retro: string; onSave: (retro: string) => void }) {
  return (
    <section className="mb-10" aria-label="Looking back">
      <h2 className={SECTION_HEADING}>Looking back</h2>
      <div className={`${PANEL} px-3 py-2`}>
        <InlineTextarea
          value={retro}
          onCommit={onSave}
          ariaLabel="Looking back"
          placeholder="What worked, what didn't, what to do differently next time"
          rows={5}
          className="h-32 text-sm text-ink"
        />
      </div>
    </section>
  )
}
