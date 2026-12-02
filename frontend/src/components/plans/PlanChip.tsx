import { Link } from 'react-router-dom'

import { usePlans } from '../../hooks/usePlans'
import { IconPlans } from '../icons'

/** Marks a task as a session of a plan, and links to that plan. Renders nothing
 *  for a task in no plan, or before the plans have loaded. */
export function PlanChip({ planId }: { planId: number | null | undefined }) {
  const plans = usePlans()
  if (planId == null) return null
  const plan = plans.data?.find((p) => p.id === planId)
  if (!plan) return null
  return (
    <Link
      to={`/plans/${plan.id}`}
      draggable={false}
      onClick={(e) => e.stopPropagation()}
      title={`Part of the plan "${plan.title}"`}
      // Gives way before the task's own name does: it shrinks first, down to just
      // its icon, and only then does the name start to truncate.
      style={{ flexShrink: 1000 }}
      className="inline-flex min-w-[1.4rem] max-w-[9rem] items-center gap-1 overflow-hidden rounded-full border border-line px-1.5 py-px text-[11px] text-ink-muted transition-colors hover:bg-[var(--pale)]/50 hover:text-ink"
    >
      <IconPlans width={11} height={11} className="shrink-0" />
      <span className="truncate">{plan.title}</span>
    </Link>
  )
}
