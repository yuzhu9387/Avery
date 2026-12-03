import { errorMessage } from '../../api/client'
import type { PlanDetail } from '../../api/types'
import { useAddCheckin, useUpdateCheckin } from '../../hooks/usePlans'
import { planResults, shortDay, weekdayShort } from '../../lib/plans'
import { InlineText } from '../InlineText'
import { InlineTextarea } from './inline'
import { PANEL, SECTION_HEADING } from './styles'
import { ErrorLine, SectionHeader } from './ui'

/**
 * What came of the plan: every finished task, in day order so a series reads as a
 * trend, with its result, and, once the plan is finished, the look back.
 *
 * A task's result is the workout log of its day, not a field of its own. Writing
 * one here adds that log (it shows in Check-ins too); editing it edits the log. A
 * day with several logs shows them all, and they are edited in Check-ins.
 */
export function ResultsSection({ plan, onSaveRetro }: { plan: PlanDetail; onSaveRetro: (retro: string) => void }) {
  const editable = plan.status !== 'done'
  const rows = planResults(plan.tasks, plan.checkins)
  const add = useAddCheckin()
  const update = useUpdateCheckin()

  return (
    <section className="mb-12" aria-label="Results">
      <SectionHeader
        title="Results"
        aside={rows.length > 0 ? `${rows.length} finished` : undefined}
        hint="Each finished task and what came of it. A result is that day's workout log."
      />
      <ErrorLine message={errorMessage(add.error ?? update.error)} />

      <div className={`${PANEL} overflow-hidden`}>
        <ul className="max-h-80 divide-y divide-line overflow-y-auto">
          {rows.length === 0 && (
            <li className="px-4 py-3 text-sm text-ink-faint">
              {editable ? 'Finished tasks show here with their results.' : 'No task was finished.'}
            </li>
          )}
          {rows.map(({ task, day, logs }) => (
            <li
              key={task.id}
              className="grid grid-cols-[4.5rem_minmax(0,1fr)] items-baseline gap-x-3 px-4 py-2 sm:grid-cols-[4.5rem_minmax(0,13rem)_minmax(0,1fr)]"
            >
              <span className="whitespace-nowrap text-xs text-ink-muted tabular-nums">
                {day ? (
                  <>
                    {shortDay(day)} <span className="text-ink-faint">{weekdayShort(day)}</span>
                  </>
                ) : (
                  '—'
                )}
              </span>
              <span className="truncate text-sm text-ink-muted">{task.title}</span>
              <div className="col-start-2 min-w-0 sm:col-start-3">
                {logs.length > 1 ? (
                  <p className="text-sm text-ink" title="Several logs on this day: edit them in Check-ins">
                    {logs.map((l) => l.note).join(' · ')}
                  </p>
                ) : editable && day ? (
                  <InlineText
                    value={logs[0]?.note ?? ''}
                    onCommit={(note) => {
                      if (!note.trim()) return
                      if (logs[0]) update.mutate({ id: logs[0].id, body: { note: note.trim() } })
                      else add.mutate({ planId: plan.id, body: { kind: 'log', note: note.trim(), day } })
                    }}
                    ariaLabel={`Result of ${task.title}`}
                    placeholder="Add result"
                    className="text-sm text-ink"
                  />
                ) : (
                  <p className="text-sm text-ink">{logs[0]?.note || <span className="text-ink-faint">—</span>}</p>
                )}
              </div>
            </li>
          ))}
        </ul>
      </div>

      {plan.status === 'done' && (
        <div className={`${PANEL} mt-4 px-4 py-3`}>
          <h3 className={SECTION_HEADING}>Looking back</h3>
          <InlineTextarea
            value={plan.retro}
            onCommit={onSaveRetro}
            ariaLabel="Looking back"
            placeholder="What worked, what didn't, what to do differently next time"
            rows={5}
            className="h-32 text-sm text-ink"
          />
        </div>
      )}
    </section>
  )
}
