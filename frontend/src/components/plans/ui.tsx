import type { ReactNode } from 'react'

import type { Health, PlanOutcome } from '../../api/types'
import { OUTCOME, wash } from './styles'

export function Pill({
  color,
  children,
  muted = false,
}: {
  color: string
  children: ReactNode
  muted?: boolean
}) {
  return (
    <span
      className="inline-flex shrink-0 items-center rounded-full px-2 py-px text-[11px] font-medium"
      style={{ background: wash(color), color: muted ? 'var(--ink-muted)' : 'var(--ink)' }}
    >
      {children}
    </span>
  )
}

const HEALTH: Record<Health, { label: string; color: string }> = {
  on_track: { label: 'On track', color: 'var(--pass)' },
  at_risk: { label: 'At risk', color: 'var(--under)' },
  off_track: { label: 'Off track', color: 'var(--over)' },
}

export function HealthPill({ health }: { health: Health | null }) {
  if (!health) return null
  const { label, color } = HEALTH[health]
  return <Pill color={color}>{label}</Pill>
}

export function OutcomePill({ outcome }: { outcome: PlanOutcome | null }) {
  if (!outcome) return null
  const { label, color } = OUTCOME[outcome]
  return (
    <Pill color={color} muted={outcome === 'dropped'}>
      {label}
    </Pill>
  )
}

/** A done-of-total bar. `missed` shows as a second, softer segment after the
 *  done one, so falling behind is visible at a glance. */
export function ProgressBar({
  done,
  total,
  missed = 0,
  size = 'sm',
}: {
  done: number
  total: number
  missed?: number
  size?: 'sm' | 'lg'
}) {
  const share = (n: number) => (total > 0 ? Math.min(1, n / total) * 100 : 0)
  return (
    <div
      className={`flex overflow-hidden rounded-full ${size === 'lg' ? 'h-2.5' : 'h-1.5'}`}
      style={{ background: wash('var(--pale)', 70) }}
      role="progressbar"
      aria-label="Tasks done"
      aria-valuemin={0}
      aria-valuemax={total}
      aria-valuenow={done}
    >
      <div className="h-full" style={{ width: `${share(done)}%`, background: 'var(--pass)' }} />
      {missed > 0 && (
        <div className="h-full" style={{ width: `${share(missed)}%`, background: wash('var(--over)', 55) }} />
      )}
    </div>
  )
}

export function ErrorLine({ message }: { message: string | null }) {
  if (!message) return null
  return (
    <p className="mb-3 text-xs" style={{ color: 'var(--over)' }} role="alert">
      {message}
    </p>
  )
}

/** The head of one of the plan page's sections: a title you can find at a glance,
 *  a line on what the section holds, and the section's own actions on the right,
 *  over a rule that marks where the section starts. */
export function SectionHeader({
  title,
  hint,
  aside,
  children,
}: {
  title: string
  hint?: string
  /** A small count or status beside the title. */
  aside?: ReactNode
  /** The section's actions. */
  children?: ReactNode
}) {
  return (
    <div className="mb-4 flex flex-wrap items-end justify-between gap-x-4 gap-y-2 border-b border-line pb-2">
      <div className="min-w-0">
        <h2 className="flex items-baseline gap-2 font-display text-xl leading-tight text-ink">
          {title}
          {aside !== undefined && <span className="font-sans text-xs text-ink-faint tabular-nums">{aside}</span>}
        </h2>
        {hint && <p className="mt-0.5 text-xs text-ink-muted">{hint}</p>}
      </div>
      {children && <div className="flex flex-wrap items-center gap-2">{children}</div>}
    </div>
  )
}
