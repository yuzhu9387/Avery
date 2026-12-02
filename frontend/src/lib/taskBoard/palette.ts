/**
 * The eight task-board colours (select options, Gantt bars). CSS variable *names*
 * only: theme.css is the one place a colour is defined. A stored colour is an
 * index 0..7 into this list; the backend enforces the same range.
 */
export const TASK_COLOR_VARS: readonly string[] = [
  '--pale',
  '--blush',
  '--sage',
  '--clay',
  '--rose',
  '--rose-deep',
  '--mist-blue',
  '--slate',
]

/** `var(--…)` for a colour index; out-of-range indexes wrap rather than index nothing. */
export function taskColor(index: number): string {
  const n = TASK_COLOR_VARS.length
  const i = ((Math.trunc(index) % n) + n) % n
  return `var(${TASK_COLOR_VARS[i]})`
}
