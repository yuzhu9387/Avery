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
      aria-label="Sessions done"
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
