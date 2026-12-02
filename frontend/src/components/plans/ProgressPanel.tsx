import type { PlanDetail } from '../../api/types'
import { weekProgress } from '../../lib/plans'
import { PANEL, SECTION_HEADING, percent } from './styles'
import { ProgressBar } from './ui'

/** The plan's progress: one bar, the counts behind it, and where it is now. */
export function ProgressPanel({ plan, today }: { plan: PlanDetail; today: string }) {
  const { progress } = plan
  const done = plan.status === 'done'
  const phase = plan.phases.find((p) => p.id === progress.current_phase_id)
  const phaseCounts = progress.phases.find((p) => p.id === progress.current_phase_id)
  const week = weekProgress(plan.tasks, today)
  const now = phase && phaseCounts
    ? `${phase.name} · ${phaseCounts.done} of ${phaseCounts.total} this phase`
    : week.total > 0
      ? `This week · ${week.done} of ${week.total}`
      : null

  return (
    <section className={`${PANEL} p-5`} aria-label="Progress">
      <h2 className={SECTION_HEADING}>Progress</h2>
      <p className="mb-3 flex items-baseline gap-2">
        <span className="font-display text-3xl leading-none text-ink tabular-nums">{progress.done}</span>
        <span className="text-sm text-ink-muted">
          of {progress.total} {progress.total === 1 ? 'session' : 'sessions'} done
        </span>
        {progress.total > 0 && (
          <span className="ml-auto text-sm text-ink-muted tabular-nums">
            {percent(progress.done / progress.total)}
          </span>
        )}
      </p>
      <ProgressBar done={progress.done} total={progress.total} missed={progress.missed} size="lg" />
      <dl className="mt-4 grid grid-cols-3 gap-2 text-xs">
        <Stat label="Of what was due" value={progress.due === 0 ? '—' : percent(progress.adherence)} />
        <Stat label="Missed" value={String(progress.missed)} warn={progress.missed > 0} />
        <Stat label="Skipped" value={String(progress.skipped)} />
      </dl>
      {!done && now && <p className="mt-3 text-xs text-ink-muted">{now}</p>}
    </section>
  )
}

function Stat({ label, value, warn = false }: { label: string; value: string; warn?: boolean }) {
  return (
    <div>
      <dt className="text-ink-faint">{label}</dt>
      <dd className="mt-0.5 text-base text-ink tabular-nums" style={warn ? { color: 'var(--over)' } : undefined}>
        {value}
      </dd>
    </div>
  )
}
