import { useState } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'

import { errorMessage } from '../api/client'
import type { PlanPatch } from '../api/plans'
import type { PlanDetail, PlanOutcome } from '../api/types'
import { Modal } from '../components/Modal'
import { CheckinsSection } from '../components/plans/CheckinsSection'
import { CriteriaPanel } from '../components/plans/CriteriaPanel'
import { cleanCriteria } from '../components/plans/criteria'
import { FinishDialog } from '../components/plans/FinishDialog'
import { GoalCards } from '../components/plans/GoalCards'
import { PlanHero } from '../components/plans/PlanHero'
import { ProgressPanel } from '../components/plans/ProgressPanel'
import { ResultsSection, RetroSection } from '../components/plans/ResultsSection'
import { ScheduleDialog } from '../components/plans/ScheduleDialog'
import { SessionList } from '../components/plans/SessionList'
import { BUTTON_QUIET, wash } from '../components/plans/styles'
import { ErrorLine } from '../components/plans/ui'
import { useDeletePlan, usePlan, useReopenPlan, useUpdatePlan } from '../hooks/usePlans'
import { useTags } from '../hooks/useTags'
import { formatDate } from '../lib/datetime'
import { schedulable } from '../lib/plans'

type Dialog = { kind: 'schedule' } | { kind: 'finish'; outcome?: PlanOutcome } | { kind: 'delete' }

export default function PlanDetailPage() {
  const { planId } = useParams<{ planId: string }>()
  // Keyed by id so no local state (a half-typed note, an open dialog) leaks from
  // one plan into the next when navigating between them.
  return <PlanDetailView key={planId} planId={Number(planId)} />
}

function PlanDetailView({ planId }: { planId: number }) {
  const query = usePlan(planId)
  const { search } = useLocation()

  if (query.isLoading) return <p className="p-6 text-sm text-ink-faint">Loading plan…</p>
  if (query.isError || !query.data) {
    return (
      <div className="p-6 text-sm text-ink-faint">
        <p>Couldn't load this plan.</p>
        <Link to={`/plans${search}`} className="text-ink-muted hover:underline">
          ‹ Plans
        </Link>
      </div>
    )
  }
  return <PlanBody plan={query.data} search={search} />
}

function PlanBody({ plan, search }: { plan: PlanDetail; search: string }) {
  const navigate = useNavigate()
  const tags = useTags().data ?? []
  const [dialog, setDialog] = useState<Dialog | null>(null)

  const updatePlan = useUpdatePlan()
  const deletePlan = useDeletePlan()
  const reopen = useReopenPlan()

  const today = formatDate(new Date())
  const done = plan.status === 'done'
  const toPlace = schedulable(plan.tasks, today).length
  const patch = (body: PlanPatch) => updatePlan.mutate({ id: plan.id, body })
  const close = () => setDialog(null)

  return (
    <div className="mx-auto max-w-4xl px-4 py-6 sm:px-6">
      <Link to={`/plans${search}`} className="mb-4 inline-block text-xs text-ink-muted hover:underline">
        ‹ Plans
      </Link>

      <PlanHero
        plan={plan}
        tags={tags}
        toPlace={toPlace}
        onPatch={patch}
        onSchedule={() => setDialog({ kind: 'schedule' })}
        onFinish={() => setDialog({ kind: 'finish' })}
        onReopen={() => reopen.mutate(plan.id)}
        onDelete={() => setDialog({ kind: 'delete' })}
        reopening={reopen.isPending}
      />
      <ErrorLine message={errorMessage(updatePlan.error ?? reopen.error)} />

      <GoalCards goals={plan.goals} editable onSave={(goals) => patch({ goals })} />

      <div className="mb-10 grid grid-cols-1 gap-4 md:grid-cols-2">
        <ProgressPanel plan={plan} today={today} />
        <CriteriaPanel
          criteria={plan.criteria}
          finished={done}
          onSave={(criteria) => patch({ criteria: cleanCriteria(criteria.map((c) => ({ result: null, actual: '', ...c }))) })}
        />
      </div>

      <SessionList plan={plan} today={today} onPatchPlan={patch} />

      <CheckinsSection plan={plan} onDrop={() => setDialog({ kind: 'finish', outcome: 'dropped' })} />

      <ResultsSection plan={plan} />

      {done && <RetroSection retro={plan.retro} onSave={(retro) => patch({ retro })} />}

      <Modal open={dialog?.kind === 'schedule'} onClose={close} title="Put on calendar">
        {dialog?.kind === 'schedule' && <ScheduleDialog plan={plan} onDone={close} onCancel={close} />}
      </Modal>

      <Modal open={dialog?.kind === 'finish'} onClose={close} title="Finish plan">
        {dialog?.kind === 'finish' && (
          <FinishDialog plan={plan} initialOutcome={dialog.outcome} onDone={close} onCancel={close} />
        )}
      </Modal>

      <Modal open={dialog?.kind === 'delete'} onClose={close} title="Delete this plan?">
        {dialog?.kind === 'delete' && (
          <DeleteConfirm
            plan={plan}
            pending={deletePlan.isPending}
            error={errorMessage(deletePlan.error)}
            onCancel={close}
            onConfirm={() => deletePlan.mutate(plan.id, { onSuccess: () => navigate(`/plans${search}`) })}
          />
        )}
      </Modal>
    </div>
  )
}

function DeleteConfirm({
  plan,
  pending,
  error,
  onCancel,
  onConfirm,
}: {
  plan: PlanDetail
  pending: boolean
  error: string | null
  onCancel: () => void
  onConfirm: () => void
}) {
  const open = plan.tasks.filter((t) => t.state !== 'done' && t.state !== 'skipped').length
  const keeping = plan.tasks.filter((t) => t.state === 'done').length
  return (
    <div className="flex flex-col gap-4 text-sm text-ink">
      <ErrorLine message={error} />
      <p>
        {open > 0
          ? `${open} ${open === 1 ? 'session that has not happened comes' : 'sessions that have not happened come'} off your calendar and to-do list.`
          : 'Nothing comes off your calendar.'}
        {keeping > 0 && ` ${keeping} completed ${keeping === 1 ? 'session stays' : 'sessions stay'} as ordinary to-dos.`}
      </p>
      <div className="flex justify-end gap-2">
        <button type="button" onClick={onCancel} className={BUTTON_QUIET}>
          Cancel
        </button>
        <button
          type="button"
          disabled={pending}
          onClick={onConfirm}
          className="rounded-[8px] px-3 py-1.5 text-sm font-medium transition-opacity hover:opacity-80 disabled:opacity-50"
          style={{ background: wash('var(--over)', 35), color: 'var(--ink)' }}
        >
          {pending ? 'Deleting…' : 'Delete plan'}
        </button>
      </div>
    </div>
  )
}
