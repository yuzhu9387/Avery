import { useState } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'

import { errorMessage } from '../api/client'
import type { ItemInput, ItemPatch, PhaseInput, PlanInput } from '../api/plans'
import type { PlanCheckin, PlanDetail, PlanItem, PlanOutcome, PlanPhase } from '../api/types'
import { InlineText } from '../components/InlineText'
import { Modal } from '../components/Modal'
import { TagChip } from '../components/TagChip'
import { CheckinDialog } from '../components/plans/CheckinDialog'
import { CriteriaEditor } from '../components/plans/CriteriaEditor'
import { cleanCriteria } from '../components/plans/criteria'
import type { CriterionDraft } from '../components/plans/criteria'
import { FinishDialog } from '../components/plans/FinishDialog'
import { ItemForm } from '../components/plans/ItemForm'
import { ItemRow } from '../components/plans/ItemRow'
import { PhaseForm } from '../components/plans/PhaseForm'
import { PlanForm } from '../components/plans/PlanForm'
import { ScheduleDialog } from '../components/plans/ScheduleDialog'
import type { ScheduleScope } from '../components/plans/ScheduleDialog'
import { ShiftDialog } from '../components/plans/ShiftDialog'
import {
  BUTTON_LINK,
  BUTTON_PRIMARY,
  BUTTON_QUIET,
  INPUT,
  SECTION_HEADING,
  decisionLabel,
  percent,
  wash,
} from '../components/plans/styles'
import { ErrorLine, HealthPill, OutcomePill, Pill } from '../components/plans/ui'
import { useEventMutations } from '../hooks/useEventMutations'
import {
  useAddPlanItems,
  useDeletePlan,
  useDeletePlanItem,
  usePlan,
  useReopenPlan,
  useUpdatePlan,
  useUpdatePlanItem,
} from '../hooks/usePlans'
import { useTagMap } from '../hooks/useTags'
import { useUpdateTask } from '../hooks/useTasks'
import { formatDate } from '../lib/datetime'
import {
  formatDayRange,
  groupItems,
  labelPalette,
  rowActions,
  shortDay,
  unscheduledCount,
  weekProgress,
  weekdayShort,
} from '../lib/plans'
import type { RowAction } from '../lib/plans'

type Dialog =
  | { kind: 'details' }
  | { kind: 'criteria' }
  | { kind: 'retro' }
  | { kind: 'schedule'; scope: ScheduleScope }
  | { kind: 'checkin'; checkin?: PlanCheckin }
  | { kind: 'shift' }
  | { kind: 'finish'; outcome?: PlanOutcome }
  | { kind: 'delete' }
  | { kind: 'item'; item?: PlanItem; day: string }
  | { kind: 'result'; item: PlanItem }
  | { kind: 'phase'; phase?: PlanPhase; start: string }

export default function PlanDetailPage() {
  const { planId } = useParams<{ planId: string }>()
  // Keyed by id so no local state (a half-typed result, an open dialog) leaks
  // from one plan into the next when navigating between them.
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
  const tagMap = useTagMap()
  const [dialog, setDialog] = useState<Dialog | null>(null)

  const updatePlan = useUpdatePlan()
  const deletePlan = useDeletePlan()
  const reopen = useReopenPlan()
  const addItems = useAddPlanItems()
  const updateItem = useUpdatePlanItem()
  const deleteItem = useDeletePlanItem()
  const updateTask = useUpdateTask()
  const { complete, uncomplete } = useEventMutations()

  const today = formatDate(new Date())
  const done = plan.status === 'done'
  const groups = groupItems(plan.items, plan.phases)
  const palette = labelPalette(plan.items)
  const unscheduled = unscheduledCount(plan.items, plan.phases, {}, today)
  const labels = [...new Set(plan.items.map((i) => i.label).filter(Boolean))]
  const results = plan.items
    .filter((i) => i.result.trim())
    .sort((a, b) => (a.effective_day < b.effective_day ? -1 : a.effective_day > b.effective_day ? 1 : 0))
  const rowPending =
    updateItem.isPending || deleteItem.isPending || updateTask.isPending || complete.isPending || uncomplete.isPending
  const rowError = errorMessage(updateItem.error ?? deleteItem.error ?? updateTask.error ?? complete.error ?? uncomplete.error)

  const close = () => {
    setDialog(null)
    updatePlan.reset()
    addItems.reset()
    updateItem.reset()
    deleteItem.reset()
  }

  const savePlan = (body: Partial<PlanInput>) =>
    updatePlan.mutate({ id: plan.id, body }, { onSuccess: close })

  const onRowAction = (item: PlanItem, action: RowAction) => {
    switch (action) {
      case 'toggle':
        if (item.state === 'done') {
          if (item.event_id !== null) uncomplete.mutate(item.event_id)
          else if (item.task_id !== null) updateTask.mutate({ id: item.task_id, body: { status: 'todo' } })
        } else if (item.event_id !== null) complete.mutate(item.event_id)
        else if (item.task_id !== null) updateTask.mutate({ id: item.task_id, body: { status: 'done' } })
        return
      case 'schedule':
        setDialog({ kind: 'schedule', scope: { itemIds: [item.id] } })
        return
      case 'edit':
      case 'reschedule':
        setDialog({ kind: 'item', item, day: item.day })
        return
      case 'result':
        setDialog({ kind: 'result', item })
        return
      case 'skip':
        updateItem.mutate({ id: item.id, body: { skipped: true } })
        return
      case 'unskip':
        updateItem.mutate({ id: item.id, body: { skipped: false } })
        return
      case 'delete':
        deleteItem.mutate(item.id)
    }
  }

  const savePhases = (phases: PhaseInput[]) => savePlan({ phases })

  const nextPhaseStart = () => {
    const last = [...plan.phases].sort((a, b) => (a.end_date < b.end_date ? 1 : -1))[0]
    if (!last) return plan.start_date ?? today
    const [y, m, d] = last.end_date.split('-').map(Number)
    return formatDate(new Date(y, m - 1, d + 1))
  }

  const toDelete = plan.items.filter((i) => i.event_id !== null && i.state !== 'done').length
  const keeping = plan.items.filter((i) => i.state === 'done').length

  return (
    <div className="mx-auto max-w-3xl p-6">
      <Link to={`/plans${search}`} className="mb-3 inline-block text-xs text-ink-muted hover:underline">
        ‹ Plans
      </Link>

      {/* 1. Header */}
      <header className="mb-6">
        <div className="flex flex-wrap items-center gap-2">
          <InlineText
            value={plan.title}
            onCommit={(title) => updatePlan.mutate({ id: plan.id, body: { title } })}
            ariaLabel="Plan title"
            className="min-w-0 flex-1 border-none bg-transparent font-display text-2xl text-ink outline-none focus:ring-0"
          />
          {done ? <OutcomePill outcome={plan.outcome} /> : <HealthPill health={plan.progress.health} />}
          {plan.status === 'draft' && (
            <Pill color="var(--pale)" muted>
              Draft
            </Pill>
          )}
        </div>
        {plan.goal && <p className="mt-1 text-sm text-ink">{plan.goal}</p>}
        {plan.why && <p className="mt-0.5 text-sm text-ink-muted">Why: {plan.why}</p>}
        <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-ink-faint">
          {formatDayRange(plan.start_date, done ? plan.closed_on : plan.end_date) && (
            <span>{formatDayRange(plan.start_date, done ? plan.closed_on : plan.end_date)}</span>
          )}
          {plan.tag_ids[0] !== undefined && <TagChip tag={tagMap.get(plan.tag_ids[0])} size="xs" />}
        </div>

        <div className="mt-4 flex flex-wrap gap-2">
          {done ? (
            <button type="button" onClick={() => reopen.mutate(plan.id)} disabled={reopen.isPending} className={BUTTON_PRIMARY}>
              Reopen
            </button>
          ) : (
            <>
              {unscheduled > 0 && (
                <button type="button" onClick={() => setDialog({ kind: 'schedule', scope: {} })} className={BUTTON_PRIMARY}>
                  Put on calendar
                </button>
              )}
              {plan.status === 'active' && (
                <>
                  <button type="button" onClick={() => setDialog({ kind: 'checkin' })} className={BUTTON_QUIET}>
                    Check in
                  </button>
                  <button type="button" onClick={() => setDialog({ kind: 'shift' })} className={BUTTON_QUIET}>
                    Shift
                  </button>
                  <button type="button" onClick={() => setDialog({ kind: 'finish' })} className={BUTTON_QUIET}>
                    Finish plan
                  </button>
                </>
              )}
            </>
          )}
          <span className="flex-1" />
          <button type="button" onClick={() => setDialog({ kind: 'details' })} className={BUTTON_QUIET}>
            Edit details
          </button>
          <button type="button" onClick={() => setDialog({ kind: 'delete' })} className={BUTTON_QUIET}>
            Delete
          </button>
        </div>
        <ErrorLine message={errorMessage(reopen.error ?? (dialog ? null : updatePlan.error))} />
        {plan.status === 'draft' && (
          <p className="mt-3 text-sm text-ink-muted">
            Not on your calendar yet. Put it there when the plan looks right.
          </p>
        )}
        {plan.progress.check_in_due && (
          <div
            className="mt-3 flex items-center gap-3 rounded-[12px] px-4 py-2.5 text-sm"
            style={{ background: wash('var(--clay)', 30) }}
          >
            <span className="flex-1 text-ink">A stretch just ended. How did it go?</span>
            <button type="button" onClick={() => setDialog({ kind: 'checkin' })} className={BUTTON_PRIMARY}>
              Check in
            </button>
          </div>
        )}
      </header>

      {/* 2. Success criteria */}
      <section className="mb-6">
        <div className="flex items-center justify-between">
          <h2 className={SECTION_HEADING}>Success criteria</h2>
          <button type="button" onClick={() => setDialog({ kind: 'criteria' })} className={BUTTON_LINK}>
            {done ? 'Edit grades' : 'Edit'}
          </button>
        </div>
        <CriteriaEditor value={plan.criteria} onChange={() => {}} grading={done} readOnly />
      </section>

      {/* 3. Progress */}
      <Progress plan={plan} today={today} />

      {done && (
        <section className="mb-6">
          <div className="flex items-center justify-between">
            <h2 className={SECTION_HEADING}>Looking back</h2>
            <button type="button" onClick={() => setDialog({ kind: 'retro' })} className={BUTTON_LINK}>
              Edit
            </button>
          </div>
          <p className="whitespace-pre-wrap text-sm text-ink">{plan.retro || '—'}</p>
        </section>
      )}

      {/* 4. Results */}
      {results.length > 0 && (
        <section className="mb-6">
          <h2 className={SECTION_HEADING}>Results</h2>
          <ul className="flex flex-col gap-1">
            {results.map((item) => (
              <li key={item.id} className="flex gap-3 text-sm">
                <span className="w-12 shrink-0 text-xs text-ink-faint">{shortDay(item.effective_day)}</span>
                <span className="min-w-0 flex-1 truncate text-ink-muted">{item.title}</span>
                <span className="text-ink">{item.result}</span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {/* 5. Check-ins */}
      {plan.checkins.length > 0 && (
        <section className="mb-6">
          <h2 className={SECTION_HEADING}>Check-ins</h2>
          <ul className="flex flex-col gap-2">
            {plan.checkins.map((c) => (
              <li key={c.id} className="rounded-[12px] border border-line px-4 py-2.5">
                <div className="flex items-center gap-2 text-xs">
                  <span className="text-ink-faint">{shortDay(c.day)}</span>
                  <span className="font-medium text-ink">{decisionLabel(c.decision)}</span>
                  <span className="text-ink-faint">
                    {c.snapshot.due > 0
                      ? `${c.snapshot.done} of ${c.snapshot.due} due done (${percent(c.snapshot.adherence)})`
                      : 'nothing due yet'}
                  </span>
                  <span className="flex-1" />
                  {!done && (
                    <button type="button" onClick={() => setDialog({ kind: 'checkin', checkin: c })} className={BUTTON_LINK}>
                      Edit
                    </button>
                  )}
                </div>
                {c.note && <p className="mt-1 whitespace-pre-wrap text-sm text-ink">{c.note}</p>}
              </li>
            ))}
          </ul>
        </section>
      )}

      {/* 6. Phases and items */}
      <section>
        <h2 className={SECTION_HEADING}>Sessions</h2>
        <ErrorLine message={dialog ? null : rowError} />
        {plan.items.length === 0 && plan.phases.length === 0 && (
          <p className="mb-3 text-sm text-ink-muted">
            No sessions yet. Add them one by one, group them into phases, or ask Claude to draft them.
          </p>
        )}
        <div className="flex flex-col gap-6">
          {groups.map((group) => {
            const phase = group.phase
            const phaseUnscheduled = phase ? unscheduledCount(plan.items, plan.phases, { phaseId: phase.id }, today) : 0
            const showHeading = phase !== null || plan.phases.length > 0
            return (
              <div key={phase?.id ?? 'other'}>
                {showHeading && (
                  <div className="mb-1 flex flex-wrap items-baseline gap-2 border-b border-line pb-1.5">
                    <span className="font-display text-lg text-ink">{phase?.name ?? 'Other dates'}</span>
                    {phase && (
                      <span className="text-xs text-ink-muted">
                        {formatDayRange(phase.start_date, phase.end_date)}
                        {phase.theme && ` · ${phase.theme}`}
                      </span>
                    )}
                    <span className="text-xs text-ink-faint">
                      {group.done}/{group.total}
                    </span>
                    <span className="flex-1" />
                    {!done && phase && phaseUnscheduled > 0 && plan.status !== 'draft' && (
                      <button
                        type="button"
                        onClick={() => setDialog({ kind: 'schedule', scope: { phaseId: phase.id } })}
                        className={BUTTON_LINK}
                      >
                        Put this phase on calendar
                      </button>
                    )}
                    {!done && phase && (
                      <button type="button" onClick={() => setDialog({ kind: 'phase', phase, start: phase.start_date })} className={BUTTON_LINK}>
                        Edit
                      </button>
                    )}
                  </div>
                )}
                {group.days.map(({ day, items }) => (
                  <div key={day} className="grid grid-cols-[56px_1fr] gap-x-3 border-b border-line/60 py-1.5 last:border-b-0">
                    <div className={`pt-1.5 text-xs ${day === today ? 'font-bold text-ink' : 'text-ink-muted'}`}>
                      {shortDay(day)}
                      <br />
                      <span className="text-ink-faint">{weekdayShort(day)}</span>
                    </div>
                    <div>
                      {items.map((item) => (
                        <ItemRow
                          key={item.id}
                          item={item}
                          actions={rowActions(item, plan.status)}
                          pending={rowPending}
                          labelColor={palette.get(item.label.trim())}
                          onAction={(action) => onRowAction(item, action)}
                        />
                      ))}
                    </div>
                  </div>
                ))}
                {!done && (
                  <button
                    type="button"
                    onClick={() => setDialog({ kind: 'item', day: phase?.start_date ?? plan.start_date ?? today })}
                    className={`${BUTTON_LINK} mt-1`}
                  >
                    + Add session
                  </button>
                )}
              </div>
            )
          })}
        </div>
        {!done && (
          <div className="mt-4">
            <button type="button" onClick={() => setDialog({ kind: 'phase', start: nextPhaseStart() })} className={BUTTON_LINK}>
              + Add phase
            </button>
          </div>
        )}
      </section>

      {/* Dialogs */}
      <Modal open={dialog?.kind === 'details'} onClose={close} title="Edit plan">
        {dialog?.kind === 'details' && (
          <PlanForm
            mode="edit"
            plan={plan}
            submitting={updatePlan.isPending}
            error={errorMessage(updatePlan.error)}
            onCancel={close}
            // A finished plan's dates and category are its record; only its words change.
            onSubmit={(body) =>
              savePlan(done ? { title: body.title, goal: body.goal, why: body.why } : body)
            }
          />
        )}
      </Modal>

      <Modal open={dialog?.kind === 'criteria'} onClose={close} title="Success criteria">
        {dialog?.kind === 'criteria' && (
          <CriteriaDialog
            initial={plan.criteria}
            gradeOnly={done}
            submitting={updatePlan.isPending}
            error={errorMessage(updatePlan.error)}
            onCancel={close}
            onSave={(criteria) => savePlan({ criteria: cleanCriteria(criteria) })}
          />
        )}
      </Modal>

      <Modal open={dialog?.kind === 'retro'} onClose={close} title="Looking back">
        {dialog?.kind === 'retro' && (
          <TextDialog
            initial={plan.retro}
            multiline
            submitting={updatePlan.isPending}
            error={errorMessage(updatePlan.error)}
            onCancel={close}
            onSave={(retro) => savePlan({ retro })}
          />
        )}
      </Modal>

      <Modal open={dialog?.kind === 'schedule'} onClose={close} title="Put on calendar">
        {dialog?.kind === 'schedule' && (
          <ScheduleDialog plan={plan} scope={dialog.scope} onDone={close} onCancel={close} />
        )}
      </Modal>

      <Modal open={dialog?.kind === 'checkin'} onClose={close} title={dialog?.kind === 'checkin' && dialog.checkin ? 'Edit check-in' : 'Check in'}>
        {dialog?.kind === 'checkin' && (
          <CheckinDialog
            plan={plan}
            checkin={dialog.checkin}
            onCancel={close}
            onDone={(decision) => {
              if (dialog.checkin) close()
              else if (decision === 'shift') setDialog({ kind: 'shift' })
              else if (decision === 'drop') setDialog({ kind: 'finish', outcome: 'dropped' })
              else close()
            }}
          />
        )}
      </Modal>

      <Modal open={dialog?.kind === 'shift'} onClose={close} title="Push the rest back">
        {dialog?.kind === 'shift' && <ShiftDialog plan={plan} onDone={close} onCancel={close} />}
      </Modal>

      <Modal open={dialog?.kind === 'finish'} onClose={close} title="Finish plan">
        {dialog?.kind === 'finish' && (
          <FinishDialog plan={plan} initialOutcome={dialog.outcome} onDone={close} onCancel={close} />
        )}
      </Modal>

      <Modal open={dialog?.kind === 'delete'} onClose={close} title="Delete this plan?">
        {dialog?.kind === 'delete' && (
          <div className="flex flex-col gap-4 text-sm text-ink">
            <ErrorLine message={errorMessage(deletePlan.error)} />
            <p>
              {toDelete > 0
                ? `${toDelete} ${toDelete === 1 ? 'session that has not happened comes' : 'sessions that have not happened come'} off your calendar.`
                : 'Nothing comes off your calendar.'}
              {keeping > 0 && ` ${keeping} completed ${keeping === 1 ? 'session stays' : 'sessions stay'} as they are.`}
            </p>
            <div className="flex justify-end gap-2">
              <button type="button" onClick={close} className={BUTTON_QUIET}>
                Cancel
              </button>
              <button
                type="button"
                disabled={deletePlan.isPending}
                onClick={() => deletePlan.mutate(plan.id, { onSuccess: () => navigate(`/plans${search}`) })}
                className="rounded-[8px] px-3 py-1.5 text-sm font-medium transition-opacity hover:opacity-80 disabled:opacity-50"
                style={{ background: wash('var(--over)', 35), color: 'var(--ink)' }}
              >
                {deletePlan.isPending ? 'Deleting…' : 'Delete plan'}
              </button>
            </div>
          </div>
        )}
      </Modal>

      <Modal open={dialog?.kind === 'item'} onClose={close} title={dialog?.kind === 'item' && dialog.item ? 'Edit session' : 'Add session'}>
        {dialog?.kind === 'item' && (
          <ItemForm
            item={dialog.item}
            defaultDay={dialog.day}
            labels={labels}
            timeLocked={dialog.item?.state === 'done'}
            structureLocked={done}
            submitting={addItems.isPending || updateItem.isPending}
            error={errorMessage(addItems.error ?? updateItem.error ?? deleteItem.error)}
            onCancel={close}
            onDelete={dialog.item ? () => deleteItem.mutate(dialog.item!.id, { onSuccess: close }) : undefined}
            onSubmit={(body) =>
              dialog.item
                ? updateItem.mutate({ id: dialog.item.id, body: body as ItemPatch }, { onSuccess: close })
                : addItems.mutate({ planId: plan.id, body: body as ItemInput }, { onSuccess: close })
            }
          />
        )}
      </Modal>

      <Modal open={dialog?.kind === 'result'} onClose={close} title={dialog?.kind === 'result' ? `Result · ${dialog.item.title}` : ''}>
        {dialog?.kind === 'result' && (
          <TextDialog
            initial={dialog.item.result}
            placeholder="21:40 · avg HR 152"
            submitting={updateItem.isPending}
            error={errorMessage(updateItem.error)}
            onCancel={close}
            onSave={(result) => updateItem.mutate({ id: dialog.item.id, body: { result } }, { onSuccess: close })}
          />
        )}
      </Modal>

      <Modal open={dialog?.kind === 'phase'} onClose={close} title={dialog?.kind === 'phase' && dialog.phase ? 'Edit phase' : 'Add phase'}>
        {dialog?.kind === 'phase' && (
          <PhaseForm
            phase={dialog.phase}
            defaultStart={dialog.start}
            submitting={updatePlan.isPending}
            error={errorMessage(updatePlan.error)}
            onCancel={close}
            onDelete={
              dialog.phase ? () => savePhases(plan.phases.filter((p) => p.id !== dialog.phase!.id)) : undefined
            }
            onSubmit={(next) =>
              savePhases(
                dialog.phase
                  ? plan.phases.map((p) => (p.id === dialog.phase!.id ? next : p))
                  : [...plan.phases, next],
              )
            }
          />
        )}
      </Modal>
    </div>
  )
}

function Progress({ plan, today }: { plan: PlanDetail; today: string }) {
  const { progress } = plan
  const tile = 'rounded-[12px] px-4 py-3'
  const tileStyle = { background: wash('var(--pale)', 45) }

  if (plan.status === 'done') {
    return (
      <section className="mb-6 grid grid-cols-3 gap-3">
        <div className={tile} style={tileStyle}>
          <p className="text-xs text-ink-muted">Sessions done</p>
          <p className="text-lg text-ink">
            {progress.done} of {progress.total}
          </p>
        </div>
        <div className={tile} style={tileStyle}>
          <p className="text-xs text-ink-muted">Of what was due</p>
          <p className="text-lg text-ink">{percent(progress.adherence)}</p>
        </div>
        <div className={tile} style={tileStyle}>
          <p className="text-xs text-ink-muted">Missed · skipped</p>
          <p className="text-lg text-ink">
            {progress.missed} · {progress.skipped}
          </p>
        </div>
      </section>
    )
  }

  const phase = plan.phases.find((p) => p.id === progress.current_phase_id)
  const phaseCounts = progress.phases.find((p) => p.id === progress.current_phase_id)
  const week = weekProgress(plan.items, today)
  const lastCheckin = plan.checkins[0]
  return (
    <section className="mb-6 grid grid-cols-3 gap-3">
      <div className={tile} style={tileStyle}>
        <p className="text-xs text-ink-muted">{phase ? `This phase · ${phase.name}` : 'This week'}</p>
        <p className="text-lg text-ink">
          {phaseCounts ? `${phaseCounts.done} / ${phaseCounts.total}` : `${week.done} / ${week.total}`}
        </p>
      </div>
      <div className={tile} style={tileStyle}>
        <p className="text-xs text-ink-muted">Done of what was due</p>
        <p className="text-lg text-ink">
          {progress.due === 0 ? '—' : `${progress.done} / ${progress.due}`}
          {progress.due > 0 && <span className="ml-1.5 text-xs text-ink-muted">{percent(progress.adherence)}</span>}
        </p>
        {progress.missed > 0 && <p className="text-xs" style={{ color: 'var(--over)' }}>{progress.missed} missed</p>}
      </div>
      <div className={tile} style={tileStyle}>
        <p className="text-xs text-ink-muted">Last check-in</p>
        <p className="text-lg text-ink">{lastCheckin ? shortDay(lastCheckin.day) : 'None yet'}</p>
        {lastCheckin && <p className="text-xs text-ink-muted">{decisionLabel(lastCheckin.decision)}</p>}
      </div>
    </section>
  )
}

function CriteriaDialog({
  initial,
  gradeOnly,
  submitting,
  error,
  onSave,
  onCancel,
}: {
  initial: CriterionDraft[]
  gradeOnly: boolean
  submitting: boolean
  error: string | null
  onSave: (criteria: CriterionDraft[]) => void
  onCancel: () => void
}) {
  const [value, setValue] = useState<CriterionDraft[]>(initial.length > 0 || gradeOnly ? initial : [{ text: '', result: null, actual: '' }])
  return (
    <div className="flex flex-col gap-4">
      <ErrorLine message={error} />
      {!gradeOnly && (
        <p className="text-xs text-ink-muted">How you'll know you got there. You grade each one when you finish.</p>
      )}
      <CriteriaEditor value={value} onChange={setValue} grading={gradeOnly} fixed={gradeOnly} />
      <div className="flex justify-end gap-2">
        <button type="button" onClick={onCancel} className={BUTTON_QUIET}>
          Cancel
        </button>
        <button type="button" disabled={submitting} onClick={() => onSave(value)} className={BUTTON_PRIMARY}>
          {submitting ? 'Saving…' : 'Save'}
        </button>
      </div>
    </div>
  )
}

function TextDialog({
  initial,
  multiline = false,
  placeholder,
  submitting,
  error,
  onSave,
  onCancel,
}: {
  initial: string
  multiline?: boolean
  placeholder?: string
  submitting: boolean
  error: string | null
  onSave: (text: string) => void
  onCancel: () => void
}) {
  const [text, setText] = useState(initial)
  return (
    <form
      className="flex flex-col gap-4"
      onSubmit={(e) => {
        e.preventDefault()
        onSave(text)
      }}
    >
      <ErrorLine message={error} />
      {multiline ? (
        <textarea value={text} onChange={(e) => setText(e.target.value)} rows={5} placeholder={placeholder} className={INPUT} autoFocus />
      ) : (
        <input value={text} onChange={(e) => setText(e.target.value)} placeholder={placeholder} className={INPUT} autoFocus />
      )}
      <div className="flex justify-end gap-2">
        <button type="button" onClick={onCancel} className={BUTTON_QUIET}>
          Cancel
        </button>
        <button type="submit" disabled={submitting} className={BUTTON_PRIMARY}>
          {submitting ? 'Saving…' : 'Save'}
        </button>
      </div>
    </form>
  )
}
