import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'

import { errorMessage } from '../api/client'
import type { Plan } from '../api/types'
import { Modal } from '../components/Modal'
import { PlanForm } from '../components/plans/PlanForm'
import { BUTTON_PRIMARY, BUTTON_QUIET, SECTION_HEADING } from '../components/plans/styles'
import { HealthPill, OutcomePill, Pill, ProgressBar } from '../components/plans/ui'
import { useCreatePlan, usePlans } from '../hooks/usePlans'
import { currentPhaseLabel, formatDayRange, groupByYear } from '../lib/plans'

/** Plans in progress and finished ones on one page: set goals, then look back. */
export default function PlansPage() {
  const plansQuery = usePlans()
  const createPlan = useCreatePlan()
  const navigate = useNavigate()
  const { search } = useLocation()
  const [form, setForm] = useState<'new' | 'log' | null>(null)

  const plans = plansQuery.data ?? []
  const active = plans.filter((p) => p.status === 'active')
  const drafts = plans.filter((p) => p.status === 'draft')
  const years = groupByYear(plans)

  const close = () => {
    setForm(null)
    createPlan.reset()
  }

  return (
    <div className="mx-auto max-w-3xl p-6">
      <div className="mb-6 flex items-center justify-between gap-3">
        <p className="text-sm text-ink-faint">
          {active.length} in progress · {plans.length - active.length - drafts.length} finished
        </p>
        <div className="flex gap-2">
          <button type="button" onClick={() => setForm('log')} className={BUTTON_QUIET}>
            Log accomplishment
          </button>
          <button type="button" onClick={() => setForm('new')} className={BUTTON_PRIMARY}>
            New plan
          </button>
        </div>
      </div>

      {plansQuery.isLoading && <p className="text-sm text-ink-faint">Loading plans…</p>}
      {plansQuery.isError && <p className="text-sm text-ink-faint">Couldn't load plans.</p>}

      {plansQuery.isSuccess && (
        <>
          <section className="mb-8">
            <h2 className={SECTION_HEADING}>In progress</h2>
            {active.length === 0 && drafts.length === 0 ? (
              <div className="rounded-[12px] border border-dashed border-line p-5 text-sm">
                <p className="font-medium text-ink">Start your first plan</p>
                <p className="mt-1 text-ink-muted">
                  Write down your goals and how you'll know you got there, add the sessions, then put
                  them on your calendar.
                </p>
              </div>
            ) : (
              <div className="flex flex-col gap-2">
                {active.map((plan) => (
                  <ActiveRow key={plan.id} plan={plan} search={search} />
                ))}
                {drafts.length > 0 && (
                  <>
                    <h3 className="mt-3 text-[11px] font-bold uppercase tracking-wide text-ink-faint">
                      Drafts
                    </h3>
                    {drafts.map((plan) => (
                      <DraftRow key={plan.id} plan={plan} search={search} />
                    ))}
                  </>
                )}
              </div>
            )}
          </section>

          <section>
            <h2 className={SECTION_HEADING}>Accomplishments</h2>
            {years.length === 0 ? (
              <p className="text-sm text-ink-faint">
                Finished plans land here, by year — material for your annual review.
              </p>
            ) : (
              <div className="flex flex-col gap-6">
                {years.map((group) => (
                  <div key={group.year}>
                    <div className="mb-2 flex items-baseline gap-2">
                      <span className="font-display text-lg text-ink">{group.year}</span>
                      <span className="text-xs text-ink-faint">
                        {group.finished} finished
                        {group.dropped > 0 && ` · ${group.dropped} dropped`}
                      </span>
                    </div>
                    <div className="flex flex-col gap-2">
                      {group.plans.map((plan) => (
                        <AccomplishmentRow key={plan.id} plan={plan} search={search} />
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        </>
      )}

      <Modal
        open={form !== null}
        onClose={close}
        title={form === 'log' ? 'Log an accomplishment' : 'New plan'}
      >
        {form && (
          <PlanForm
            key={form}
            mode={form}
            submitting={createPlan.isPending}
            error={errorMessage(createPlan.error)}
            onCancel={close}
            onSubmit={(body) =>
              createPlan.mutate(body, {
                onSuccess: (plan) => {
                  close()
                  if (form === 'new') navigate(`/plans/${plan.id}${search}`)
                },
              })
            }
          />
        )}
      </Modal>
    </div>
  )
}

const ROW = 'block rounded-[12px] border border-line bg-surface px-4 py-3 transition-colors hover:bg-[var(--pale)]/25'

/** The line under a plan's title: its first level-1 goal, else its description. */
function summary(plan: Plan): string | undefined {
  const goal = plan.goals.find((g) => g.level === 1) ?? plan.goals[0]
  return goal?.text ?? plan.description.split('\n').find((line) => line.trim())
}

function ActiveRow({ plan, search }: { plan: Plan; search: string }) {
  const { progress } = plan
  const phase = currentPhaseLabel(plan)
  const line = summary(plan)
  return (
    <Link to={{ pathname: `/plans/${plan.id}`, search }} className={ROW}>
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-medium text-ink">{plan.title}</span>
        <HealthPill health={progress.health} />
        {progress.check_in_due && <Pill color="var(--clay)">Check-in due</Pill>}
        <span className="flex-1" />
        <span className="text-xs text-ink-faint">
          {[formatDayRange(plan.start_date, plan.end_date), phase].filter(Boolean).join(' · ')}
        </span>
      </div>
      {line && <p className="mt-0.5 truncate text-sm text-ink-muted">{line}</p>}
      <div className="mt-2.5 mb-1.5">
        <ProgressBar done={progress.done} total={progress.total} missed={progress.missed} />
      </div>
      <p className="text-xs text-ink-muted">
        {progress.done} of {progress.total} done
        {progress.missed > 0 && ` · ${progress.missed} missed`}
        {progress.skipped > 0 && ` · ${progress.skipped} skipped`}
      </p>
    </Link>
  )
}

function DraftRow({ plan, search }: { plan: Plan; search: string }) {
  const line = summary(plan)
  return (
    <Link to={{ pathname: `/plans/${plan.id}`, search }} className={ROW}>
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-medium text-ink">{plan.title}</span>
        <Pill color="var(--pale)" muted>
          Draft
        </Pill>
        <span className="flex-1" />
        <span className="text-xs text-ink-faint">
          {[
            formatDayRange(plan.start_date, plan.end_date),
            `${plan.task_count} ${plan.task_count === 1 ? 'session' : 'sessions'}`,
          ]
            .filter(Boolean)
            .join(' · ')}
        </span>
      </div>
      {line && <p className="mt-0.5 truncate text-sm text-ink-muted">{line}</p>}
    </Link>
  )
}

function AccomplishmentRow({ plan, search }: { plan: Plan; search: string }) {
  const graded = plan.criteria.filter((c) => c.result !== null)
  const met = graded.filter((c) => c.result === 'met').length
  const final = plan.final
  const firstLine = plan.retro.split('\n').find((line) => line.trim())
  const line = summary(plan)
  return (
    <Link to={{ pathname: `/plans/${plan.id}`, search }} className={ROW}>
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-medium text-ink">{plan.title}</span>
        <OutcomePill outcome={plan.outcome} />
        <span className="flex-1" />
        <span className="text-xs text-ink-faint">{formatDayRange(plan.start_date, plan.closed_on)}</span>
      </div>
      {line && <p className="mt-0.5 truncate text-sm text-ink-muted">{line}</p>}
      {(graded.length > 0 || (final && final.total > 0)) && (
        <p className="mt-1.5 text-xs text-ink-muted">
          {[
            graded.length > 0 && `${met} of ${plan.criteria.length} criteria met`,
            // The plain count, not adherence: a plan closed early is 100% on what
            // was due, which reads as "did everything" in a year-end list.
            final && final.total > 0 && `${final.done} of ${final.total} sessions done`,
          ]
            .filter(Boolean)
            .join(' · ')}
        </p>
      )}
      {firstLine && <p className="mt-1 truncate text-xs text-ink-faint">{firstLine}</p>}
    </Link>
  )
}
