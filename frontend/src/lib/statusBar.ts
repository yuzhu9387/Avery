import type { TaskStatus } from '../api/types'

export interface StatusSegment {
  key: 'todo' | 'doing' | 'done'
  label: string
  /** The current status and every step before it: the bar reads as progress. */
  filled: boolean
  current: boolean
}

const STEPS: { key: StatusSegment['key']; label: string }[] = [
  { key: 'todo', label: 'Todo' },
  { key: 'doing', label: 'Doing' },
  { key: 'done', label: 'Done' },
]

/** The three clickable segments of a task's status bar. Archived sits outside the
 *  progression, so nothing is current (and nothing filled) for it. */
export function statusSegments(status: TaskStatus): StatusSegment[] {
  const at = STEPS.findIndex((s) => s.key === status)
  return STEPS.map((step, i) => ({ ...step, filled: at >= 0 && i <= at, current: i === at }))
}
