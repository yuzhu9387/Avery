import type { CheckinDecision, PlanOutcome } from '../../api/types'

/** Shared look for the Plans pages — the same tokens the rest of the app uses. */
export const INPUT = 'rounded-[8px] border border-line bg-surface px-2 py-1.5 text-sm text-ink'
export const BUTTON_PRIMARY =
  'rounded-[8px] bg-[var(--pale)] px-3 py-1.5 text-sm font-medium text-ink transition-opacity hover:opacity-80 disabled:opacity-50'
export const BUTTON_QUIET =
  'rounded-[8px] px-3 py-1.5 text-sm text-ink-muted transition-colors hover:bg-[var(--pale)]/50 hover:text-ink disabled:opacity-50'
export const BUTTON_LINK =
  'rounded-full px-2 py-0.5 text-xs text-ink-muted transition-colors hover:bg-[var(--pale)]/50 hover:text-ink'
export const SECTION_HEADING = 'mb-2 text-xs font-bold uppercase tracking-wide text-ink-faint'

/** A soft wash of a theme colour behind dark text: the word always carries the
 *  meaning, the colour only backs it up. */
export function wash(color: string, percent = 45): string {
  return `color-mix(in srgb, ${color} ${percent}%, transparent)`
}

export const OUTCOME: Record<PlanOutcome, { label: string; color: string }> = {
  achieved: { label: 'Achieved', color: 'var(--pass)' },
  partial: { label: 'Partly achieved', color: 'var(--under)' },
  missed: { label: 'Missed', color: 'var(--over)' },
  dropped: { label: 'Dropped', color: 'var(--pale)' },
}

export const OUTCOMES = Object.keys(OUTCOME) as PlanOutcome[]

export function outcomeLabel(outcome: PlanOutcome): string {
  return OUTCOME[outcome].label
}

export function percent(share: number): string {
  return `${Math.round(share * 100)}%`
}

export const DECISIONS: { value: CheckinDecision; label: string }[] = [
  { value: 'continue', label: 'Keep going' },
  { value: 'adjust', label: "I'll adjust the plan" },
  { value: 'shift', label: 'Push the rest back' },
  { value: 'drop', label: 'Drop the plan' },
]

export function decisionLabel(decision: CheckinDecision): string {
  return DECISIONS.find((d) => d.value === decision)?.label ?? decision
}
