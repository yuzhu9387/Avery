import type { PlanPatch } from '../../api/plans'
import type { PlanDetail, Tag } from '../../api/types'
import { InlineText } from '../InlineText'
import { IconTrash } from '../icons'
import { CategoryPicker, InlineDate, InlineTextarea } from './inline'
import { BUTTON_ICON, BUTTON_PRIMARY, BUTTON_STRONG } from './styles'
import { HealthPill, OutcomePill, Pill } from './ui'

/** Title, description, dates and category, all edited in place; the plan's two
 *  headline actions and Delete on the right. */
export function PlanHero({
  plan,
  tags,
  toPlace,
  onPatch,
  onSchedule,
  onFinish,
  onReopen,
  onDelete,
  reopening,
}: {
  plan: PlanDetail
  tags: Tag[]
  /** Sessions Put on calendar would offer. */
  toPlace: number
  onPatch: (body: PlanPatch) => void
  onSchedule: () => void
  onFinish: () => void
  onReopen: () => void
  onDelete: () => void
  reopening: boolean
}) {
  const done = plan.status === 'done'
  return (
    <header className="mb-8">
      <div className="flex flex-wrap items-start gap-x-4 gap-y-3">
        <div className="min-w-0 flex-1">
          <InlineText
            value={plan.title}
            onCommit={(title) => onPatch({ title })}
            ariaLabel="Plan title"
            className="-mx-1 font-display text-3xl leading-tight text-ink"
          />
        </div>
        <div className="flex shrink-0 flex-wrap items-center gap-2">
          {done ? <OutcomePill outcome={plan.outcome} /> : <HealthPill health={plan.progress.health} />}
          {plan.status === 'draft' && (
            <Pill color="var(--pale)" muted>
              Draft
            </Pill>
          )}
          {done ? (
            <button type="button" onClick={onReopen} disabled={reopening} className={BUTTON_STRONG}>
              Reopen
            </button>
          ) : (
            <>
              <button
                type="button"
                onClick={onSchedule}
                disabled={toPlace === 0}
                title={toPlace === 0 ? 'Every session is on your calendar' : undefined}
                className={BUTTON_PRIMARY}
              >
                Put on calendar
                {toPlace > 0 && (
                  <span className="ml-1.5 rounded-full bg-surface/70 px-1.5 text-xs tabular-nums">{toPlace}</span>
                )}
              </button>
              <button type="button" onClick={onFinish} className={BUTTON_STRONG}>
                Finish plan
              </button>
            </>
          )}
          <button type="button" onClick={onDelete} aria-label="Delete plan" title="Delete plan" className={BUTTON_ICON}>
            <IconTrash />
          </button>
        </div>
      </div>

      <InlineTextarea
        value={plan.description}
        onCommit={(description) => onPatch({ description })}
        ariaLabel="Description"
        placeholder="What this plan is about, and why it matters"
        rows={2}
        className="-mx-1.5 mt-1 text-sm text-ink-muted"
      />

      <div className="mt-1 flex flex-wrap items-center gap-1 text-xs text-ink-faint">
        <InlineDate
          value={plan.start_date}
          onCommit={(start_date) => onPatch({ start_date })}
          ariaLabel="Start date"
          max={plan.end_date ?? undefined}
          clearable
          disabled={done}
          className="-ml-1.5"
        />
        <span aria-hidden>–</span>
        <InlineDate
          value={done ? plan.closed_on : plan.end_date}
          onCommit={(end_date) => onPatch({ end_date })}
          ariaLabel={done ? 'Finished on' : 'Target date'}
          min={plan.start_date ?? undefined}
          clearable
          disabled={done}
        />
        <span aria-hidden className="mx-1">
          ·
        </span>
        <CategoryPicker
          tags={tags}
          value={plan.tag_ids[0]}
          onChange={(id) => onPatch({ tag_ids: id === null ? [] : [id] })}
          disabled={done}
        />
      </div>
      {plan.status === 'draft' && plan.task_count > 0 && (
        <p className="mt-3 text-sm text-ink-muted">
          Its sessions are already on your to-do list. Put them on your calendar when the plan looks right.
        </p>
      )}
    </header>
  )
}
