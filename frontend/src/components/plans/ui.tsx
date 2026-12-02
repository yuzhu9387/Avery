import type { ReactNode } from 'react'

import type { Health, PlanOutcome } from '../../api/types'
import { labelColor } from '../../lib/plans'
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

export function LabelChip({ label, color }: { label: string; color?: string }) {
  if (!label.trim()) return null
  return <Pill color={color ?? labelColor(label)}>{label}</Pill>
}

/** A thin done-of-total bar. */
export function ProgressBar({ done, total }: { done: number; total: number }) {
  const share = total > 0 ? Math.min(1, done / total) : 0
  return (
    <div
      className="h-1.5 overflow-hidden rounded-full"
      style={{ background: wash('var(--pale)', 70) }}
      role="progressbar"
      aria-valuemin={0}
      aria-valuemax={total}
      aria-valuenow={done}
    >
      <div className="h-full rounded-full" style={{ width: `${share * 100}%`, background: 'var(--pass)' }} />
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
