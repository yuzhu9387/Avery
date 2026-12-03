import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'

import { errorMessage } from '../api/client'
import type { GoalLevel, Plan } from '../api/types'
import { Modal } from '../components/Modal'
import { PlanForm } from '../components/plans/PlanForm'
import { BUTTON_OUTLINE, BUTTON_SOLID, LEVEL_COLOR, OUTCOME, wash } from '../components/plans/styles'
import { HealthPill, OutcomePill, Pill, ProgressBar, SectionHeader } from '../components/plans/ui'
import { useCreatePlan, usePlans } from '../hooks/usePlans'
import { formatDate } from '../lib/datetime'
import { currentPhase, daysLeft, formatDayRange, groupByYear } from '../lib/plans'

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

  const finished = plans.length - active.length - drafts.length
  const today = formatDate(new Date())

  return (
    <div className="mx-auto max-w-3xl px-4 py-5 sm:p-6">
      <div className="mb-8 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div className="flex gap-2.5">
          <Stat value={active.length} label="In progress" />
          <Stat value={finished} label="Finished" />
          {drafts.length > 0 && <Stat value={drafts.length} label={drafts.length === 1 ? 'Draft' : 'Drafts'} />}
        </div>
        <div className="grid grid-cols-2 gap-2 sm:flex">
          <button type="button" onClick={() => setForm('new')} className={BUTTON_SOLID}>
            <span aria-hidden className="text-base leading-none">+</span> New plan
          </button>
          <button type="button" onClick={() => setForm('log')} className={BUTTON_OUTLINE}>
            Log accomplishment
          </button>
        </div>
      </div>

      {plansQuery.isLoading && <p className="text-sm text-ink-faint">Loading plans…</p>}
      {plansQuery.isError && <p className="text-sm text-ink-faint">Couldn't load plans.</p>}

      {plansQuery.isSuccess && (
        <>
          <section className="mb-10" aria-label="In progress">
            <SectionHeader title="In progress" hint="Open one to check in, tick off tasks and see how it is going." />
            {active.length === 0 && drafts.length === 0 ? (
              <div className="flex flex-col items-start gap-3 rounded-[16px] border border-dashed border-line p-5 text-sm">
                <div>
                  <p className="font-display text-lg text-ink">Start your first plan</p>
                  <p className="mt-1 text-ink-muted">
                    Write down your goals and how you'll know you got there, add a phase and its tasks,
                    then start the plan.
                  </p>
                </div>
                <button type="button" onClick={() => setForm('new')} className={BUTTON_SOLID}>
                  <span aria-hidden className="text-base leading-none">+</span> New plan
                </button>
              </div>
            ) : (
              <div className="flex flex-col gap-3">
                {active.map((plan) => (
                  <ActiveCard key={plan.id} plan={plan} search={search} today={today} />
                ))}
                {drafts.map((plan) => (
                  <DraftCard key={plan.id} plan={plan} search={search} />
                ))}
              </div>
            )}
          </section>

          <section aria-label="Accomplishments">
            <SectionHeader title="Accomplishments" hint="Finished plans, by year: material for your annual review." />
            {years.length === 0 ? (
              <p className="text-sm text-ink-faint">Nothing finished yet.</p>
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
                    <div className="flex flex-col gap-3">
                      {group.plans.map((plan) => (
                        <AccomplishmentCard key={plan.id} plan={plan} search={search} />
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

/** A card on this page: raised, rounded, with an accent edge in `accent`. */
const CARD =
  'group relative block overflow-hidden rounded-[16px] border border-line bg-[var(--surface-raised)] p-4 transition hover:shadow-[var(--shadow-card)] active:scale-[0.995] sm:px-5'
const accentEdge = (accent: string) => ({ boxShadow: `inset 4px 0 0 0 ${accent}` })

const HEALTH_ACCENT: Record<string, string> = {
  on_track: 'var(--pass)',
  at_risk: 'var(--under)',
  off_track: 'var(--over)',
}

function Stat({ value, label }: { value: number; label: string }) {
  return (
    <div className="min-w-[5.5rem] rounded-[12px] border border-line bg-[var(--surface-raised)] px-3.5 py-2.5">
      <div className="font-display text-2xl leading-none text-ink tabular-nums">{value}</div>
      <div className="mt-1 text-[11px] font-semibold uppercase tracking-wide text-ink-faint">{label}</div>
    </div>
  )
}

/** The chevron that says "this opens". */
function Chevron() {
  return (
    <span aria-hidden className="shrink-0 pt-0.5 text-xl leading-none text-ink-faint transition-transform group-hover:translate-x-0.5">
      ›
    </span>
  )
}

/** The plan's headline: its first level-1 goal, else its description. */
function headline(plan: Plan): { text: string; level: number | null } | undefined {
  const goal = plan.goals.find((g) => g.level === 1) ?? plan.goals[0]
  if (goal) return { text: goal.text, level: goal.level }
  const line = plan.description.split('\n').find((l) => l.trim())
  return line ? { text: line, level: null } : undefined
}

function Headline({ plan }: { plan: Plan }) {
  const line = headline(plan)
  if (!line) return null
  return (
    <p className="mt-3 flex items-start gap-2 text-sm text-ink">
      {line.level !== null && (
        <span
          className="mt-px shrink-0 rounded-full px-1.5 text-[10px] font-bold leading-[18px]"
          style={{ background: wash(LEVEL_COLOR[line.level as GoalLevel], 30) }}
        >
          L{line.level}
        </span>
      )}
      <span className="min-w-0">{line.text}</span>
    </p>
  )
}

function ActiveCard({ plan, search, today }: { plan: Plan; search: string; today: string }) {
  const { progress } = plan
  const phase = currentPhase(plan)
  const left = daysLeft(plan.end_date, today)
  const share = progress.total > 0 ? Math.round((progress.done / progress.total) * 100) : 0
  const meta = [
    formatDayRange(plan.start_date, plan.end_date),
    phase && `${phase.name} · ${phase.index}/${phase.count}`,
    left !== null && (left === 0 ? 'last day' : `${left} ${left === 1 ? 'day' : 'days'} to go`),
  ].filter(Boolean)
  return (
    <Link
      to={{ pathname: `/plans/${plan.id}`, search }}
      className={CARD}
      style={accentEdge(HEALTH_ACCENT[progress.health ?? ''] ?? 'var(--line-strong)')}
    >
      <div className="flex items-start gap-3">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <h3 className="font-display text-lg leading-snug text-ink">{plan.title}</h3>
            <HealthPill health={progress.health} />
            {progress.check_in_due && <Pill color="var(--clay)">Review due</Pill>}
          </div>
          <p className="mt-1 text-xs text-ink-muted">{meta.join(' · ')}</p>
        </div>
        <Chevron />
      </div>
      <Headline plan={plan} />
      <div className="mt-4 flex items-center gap-3">
        <span className="w-14 shrink-0 font-display text-[28px] leading-none text-ink tabular-nums">{share}%</span>
        <div className="min-w-0 flex-1">
          <ProgressBar done={progress.done} total={progress.total} missed={progress.missed} size="lg" />
          <p className="mt-1.5 text-xs text-ink-muted">
            {progress.done} of {progress.total} done
            {progress.missed > 0 && ` · ${progress.missed} missed`}
            {progress.skipped > 0 && ` · ${progress.skipped} skipped`}
          </p>
        </div>
      </div>
    </Link>
  )
}

function DraftCard({ plan, search }: { plan: Plan; search: string }) {
  const meta = [
    formatDayRange(plan.start_date, plan.end_date),
    `${plan.task_count} ${plan.task_count === 1 ? 'task' : 'tasks'}`,
  ].filter(Boolean)
  return (
    <Link to={{ pathname: `/plans/${plan.id}`, search }} className={CARD} style={accentEdge('var(--line-strong)')}>
      <div className="flex items-start gap-3">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <h3 className="font-display text-lg leading-snug text-ink">{plan.title}</h3>
            <Pill color="var(--pale)" muted>
              Draft
            </Pill>
          </div>
          <p className="mt-1 text-xs text-ink-muted">{meta.join(' · ')}</p>
        </div>
        <Chevron />
      </div>
      <Headline plan={plan} />
    </Link>
  )
}

function AccomplishmentCard({ plan, search }: { plan: Plan; search: string }) {
  const graded = plan.criteria.filter((c) => c.result !== null)
  const met = graded.filter((c) => c.result === 'met').length
  const final = plan.final
  const firstLine = plan.retro.split('\n').find((line) => line.trim())
  const accent = plan.outcome ? OUTCOME[plan.outcome].color : 'var(--line-strong)'
  const facts = [
    formatDayRange(plan.start_date, plan.closed_on),
    graded.length > 0 && `${met} of ${plan.criteria.length} criteria met`,
    // The plain count, not adherence: a plan closed early is 100% on what was
    // due, which reads as "did everything" in a year-end list.
    final && final.total > 0 && `${final.done} of ${final.total} tasks done`,
  ].filter(Boolean)
  return (
    <Link to={{ pathname: `/plans/${plan.id}`, search }} className={CARD} style={accentEdge(accent)}>
      <div className="flex items-start gap-3">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <h3 className="font-display text-lg leading-snug text-ink">{plan.title}</h3>
            <OutcomePill outcome={plan.outcome} />
          </div>
          <p className="mt-1 text-xs text-ink-muted">{facts.join(' · ')}</p>
        </div>
        <Chevron />
      </div>
      <Headline plan={plan} />
      {firstLine && <p className="mt-2 line-clamp-2 text-xs text-ink-faint">{firstLine}</p>}
    </Link>
  )
}
