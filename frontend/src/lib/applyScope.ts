/**
 * The "apply routine changes" dialog's choice, and the request it becomes.
 * Dates are "YYYY-MM-DD" strings straight from <input type="date">, which compare
 * correctly as strings. Spec: docs/superpowers/specs/2026-12-01-routine-draft-apply-design.md
 */
export type ScopeChoice =
  | { kind: 'all' }
  | { kind: 'from_today' }
  | { kind: 'range'; start: string; end: string }

export interface ApplyRequest {
  scope: 'all' | 'from_today' | 'range'
  start?: string
  end?: string
}

export function toApplyRequest(choice: ScopeChoice): ApplyRequest {
  return choice.kind === 'range'
    ? { scope: 'range', start: choice.start, end: choice.end }
    : { scope: choice.kind }
}

/** The custom range's validation message, or null when it is valid. */
export function rangeError(start: string, end: string): string | null {
  if (!start || !end) return 'Pick both dates.'
  if (end < start) return 'End must be on or after start.'
  return null
}
