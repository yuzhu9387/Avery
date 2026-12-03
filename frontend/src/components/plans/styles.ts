import type { CheckinDecision, GoalLevel, PlanOutcome } from '../../api/types'

/** Shared look for the Plans pages — the same tokens the rest of the app uses. */
export const INPUT = 'rounded-[8px] border border-line bg-surface px-2 py-1.5 text-sm text-ink'
export const BUTTON_PRIMARY =
  'rounded-[8px] bg-[var(--pale)] px-3 py-1.5 text-sm font-medium text-ink transition-opacity hover:opacity-80 disabled:opacity-50'
export const BUTTON_QUIET =
  'rounded-[8px] px-3 py-1.5 text-sm text-ink-muted transition-colors hover:bg-[var(--pale)]/50 hover:text-ink disabled:opacity-50'
/** The second of the two headline actions: outlined, as present as the primary. */
export const BUTTON_STRONG =
  'rounded-[8px] border border-ink/25 px-3 py-1.5 text-sm font-medium text-ink transition-colors hover:bg-[var(--pale)]/50 disabled:opacity-50'
/** The one main action of a page, in the accent colour, so it reads as a button
 *  at a glance (a pale fill on a pale page did not). */
export const BUTTON_SOLID =
  'inline-flex items-center justify-center gap-1.5 rounded-[10px] bg-[var(--rose-deep)] px-4 py-2.5 text-sm font-semibold text-[var(--surface-raised)] shadow-sm transition active:scale-[0.98] hover:opacity-90 disabled:opacity-50'
/** Its companion: outlined, same size. */
export const BUTTON_OUTLINE =
  'inline-flex items-center justify-center gap-1.5 rounded-[10px] border border-ink/20 bg-[var(--surface-raised)] px-4 py-2.5 text-sm font-semibold text-ink transition active:scale-[0.98] hover:bg-[var(--pale)]/40 disabled:opacity-50'
export const BUTTON_ICON =
  'inline-flex size-8 items-center justify-center rounded-[8px] text-ink-muted transition-colors hover:bg-[var(--pale)]/60 hover:text-ink disabled:opacity-50'
/** A small control that appears on hover of its row or card. */
export const HOVER_ACTION =
  'rounded-[6px] px-1.5 py-0.5 text-xs text-ink-faint opacity-0 transition-opacity hover:bg-[var(--pale)]/60 hover:text-ink focus:opacity-100 group-hover:opacity-100 [@media(hover:none)]:opacity-100'
/** The panels on the plan page: goal cards, progress, criteria. */
export const PANEL = 'rounded-[14px] border border-line bg-surface'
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
  { value: 'drop', label: 'Drop the plan' },
]

export function decisionLabel(decision: CheckinDecision): string {
  return DECISIONS.find((d) => d.value === decision)?.label ?? decision
}

/** Goal levels read top-down: a level-1 goal is the headline one. */
export const LEVEL_COLOR: Record<GoalLevel, string> = {
  1: 'var(--rose-deep)',
  2: 'var(--clay)',
  3: 'var(--sage)',
}
