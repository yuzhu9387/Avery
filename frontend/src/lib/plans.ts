import type { Plan, PlanItem, PlanPhase, PlanStatus } from '../api/types'
import { formatDate } from './datetime'

/** Chip colours for item labels, from the theme palette. A label keeps its
 *  colour wherever it appears because the colour is derived from the text. */
export const LABEL_COLORS = [
  'var(--sage)',
  'var(--clay)',
  'var(--rose)',
  'var(--teal)',
  'var(--blush)',
  'var(--rose-deep)',
] as const

export function labelColor(label: string): string {
  if (!label.trim()) return 'var(--pale)'
  let hash = 0
  for (const ch of label) hash = (hash * 31 + ch.codePointAt(0)!) >>> 0
  return LABEL_COLORS[hash % LABEL_COLORS.length]
}

/** Each label in a plan gets its own colour, in the order the labels first
 *  appear, so up to six session types never share one. Rest days stay neutral.
 *  (`labelColor` alone hashes into six colours, where collisions are the norm.) */
export function labelPalette(items: PlanItem[]): Map<string, string> {
  const ordered = [...items].sort(
    (a, b) =>
      (a.effective_day < b.effective_day ? -1 : a.effective_day > b.effective_day ? 1 : 0) ||
      a.sort_order - b.sort_order ||
      a.id - b.id,
  )
  const palette = new Map<string, string>()
  let next = 0
  for (const item of ordered) {
    const label = item.label.trim()
    if (!label || palette.has(label)) continue
    if (item.kind === 'rest') {
      palette.set(label, 'var(--pale)')
      continue
    }
    palette.set(label, LABEL_COLORS[next % LABEL_COLORS.length])
    next += 1
  }
  return palette
}

export interface DayGroup {
  day: string
  items: PlanItem[]
}

export interface PhaseGroup {
  /** `null` for items outside every phase, or for a plan with no phases. */
  phase: PlanPhase | null
  days: DayGroup[]
  done: number
  total: number
}

function countsToward(item: PlanItem): boolean {
  return item.kind === 'session' && item.state !== 'skipped'
}

function byTimeThenOrder(a: PlanItem, b: PlanItem): number {
  if (a.effective_start !== b.effective_start) {
    if (a.effective_start === null) return 1
    if (b.effective_start === null) return -1
    return a.effective_start < b.effective_start ? -1 : 1
  }
  return a.sort_order - b.sort_order || a.id - b.id
}

function toGroup(phase: PlanPhase | null, items: PlanItem[]): PhaseGroup {
  const byDay = new Map<string, PlanItem[]>()
  for (const item of items) {
    const list = byDay.get(item.effective_day)
    if (list) list.push(item)
    else byDay.set(item.effective_day, [item])
  }
  const days = [...byDay.entries()]
    .sort(([a], [b]) => (a < b ? -1 : 1))
    .map(([day, dayItems]) => ({ day, items: dayItems.sort(byTimeThenOrder) }))
  const counted = items.filter(countsToward)
  return {
    phase,
    days,
    done: counted.filter((i) => i.state === 'done').length,
    total: counted.length,
  }
}

/** Items under their phases, by the day they actually sit on (a card dragged on
 *  the calendar moves its item). Phases appear even when empty, so there is
 *  somewhere to add the first item; items in no phase go to a final group. */
export function groupItems(items: PlanItem[], phases: PlanPhase[]): PhaseGroup[] {
  if (phases.length === 0) return [toGroup(null, items)]
  const ordered = [...phases].sort((a, b) => (a.start_date < b.start_date ? -1 : 1))
  const claimed = new Set<number>()
  const groups = ordered.map((phase) => {
    const inside = items.filter(
      (i) => i.effective_day >= phase.start_date && i.effective_day <= phase.end_date,
    )
    for (const item of inside) claimed.add(item.id)
    return toGroup(phase, inside)
  })
  const rest = items.filter((i) => !claimed.has(i.id))
  if (rest.length > 0) groups.push(toGroup(null, rest))
  return groups
}

export interface YearGroup {
  year: number
  plans: Plan[]
  finished: number
  dropped: number
}

/** Accomplishments: finished plans by the year they closed, newest first. */
export function groupByYear(plans: Plan[]): YearGroup[] {
  const byYear = new Map<number, Plan[]>()
  for (const plan of plans) {
    if (plan.status !== 'done' || !plan.closed_on) continue
    const year = Number(plan.closed_on.slice(0, 4))
    const list = byYear.get(year)
    if (list) list.push(plan)
    else byYear.set(year, [plan])
  }
  return [...byYear.entries()]
    .sort(([a], [b]) => b - a)
    .map(([year, list]) => {
      const sorted = [...list].sort((a, b) =>
        a.closed_on === b.closed_on ? b.id - a.id : a.closed_on! < b.closed_on! ? 1 : -1,
      )
      const dropped = sorted.filter((p) => p.outcome === 'dropped').length
      return { year, plans: sorted, finished: sorted.length - dropped, dropped }
    })
}

export type RowAction =
  | 'toggle'
  | 'schedule'
  | 'reschedule'
  | 'skip'
  | 'unskip'
  | 'result'
  | 'edit'
  | 'delete'

/** What a row offers. The only place this is decided, so the page never shows a
 *  checkbox on something that has no to-do behind it. */
export function rowActions(item: PlanItem, status: PlanStatus): RowAction[] {
  if (status === 'done') return item.kind === 'rest' ? [] : ['result']
  if (item.kind === 'rest') return ['edit', 'delete']
  switch (item.state) {
    case 'done':
      return ['toggle', 'result', 'edit', 'delete']
    case 'scheduled':
      return ['toggle', 'edit', 'skip', 'delete']
    case 'missed':
      return item.task_id !== null
        ? ['toggle', 'reschedule', 'skip', 'delete']
        : ['schedule', 'reschedule', 'skip', 'delete']
    case 'skipped':
      return ['unskip', 'delete']
    default:
      return ['schedule', 'edit', 'skip', 'delete']
  }
}

/** How many items a shift from `fromDay` would move — the server's rule: not
 *  done, not skipped, sitting on or after that day. */
export function shiftCount(items: PlanItem[], fromDay: string): number {
  return items.filter(
    (i) => i.state !== 'done' && !i.skipped && i.effective_day >= fromDay,
  ).length
}

/** How many items "Put on calendar" would place — the server's rule: sessions
 *  with no card that are neither done nor skipped, in the chosen scope, and not
 *  in the past unless named. A phase is matched by planned day, since an item
 *  without a card sits there. */
export function unscheduledCount(
  items: PlanItem[],
  phases: PlanPhase[],
  scope: { phaseId?: string; itemIds?: number[] },
  today: string,
): number {
  const phase = scope.phaseId ? phases.find((p) => p.id === scope.phaseId) : undefined
  return items.filter((i) => {
    if (i.kind !== 'session' || i.skipped || i.state === 'done' || i.event_id !== null) return false
    if (scope.itemIds) return scope.itemIds.includes(i.id)
    if (i.day < today) return false
    if (phase) return i.day >= phase.start_date && i.day <= phase.end_date
    return true
  }).length
}

function parseDay(day: string): Date {
  const [y, m, d] = day.split('-').map(Number)
  return new Date(y, m - 1, d)
}

/** Done and total sessions in the Monday-to-Sunday week holding `day`. */
export function weekProgress(items: PlanItem[], day: string): { done: number; total: number } {
  const date = parseDay(day)
  const monday = new Date(date)
  monday.setDate(date.getDate() - ((date.getDay() + 6) % 7))
  const sunday = new Date(monday)
  sunday.setDate(monday.getDate() + 6)
  const iso = (d: Date) => formatDate(d)
  const [from, to] = [iso(monday), iso(sunday)]
  const inWeek = items.filter(
    (i) => i.kind === 'session' && i.state !== 'skipped' && i.effective_day >= from && i.effective_day <= to,
  )
  return { done: inWeek.filter((i) => i.state === 'done').length, total: inWeek.length }
}

const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']

export function weekdayShort(day: string): string {
  return WEEKDAYS[parseDay(day).getDay()]
}

function shortDay(day: string): string {
  const [, m, d] = day.split('-').map(Number)
  return `${m}/${d}`
}

export function formatDayRange(start: string | null, end: string | null): string {
  if (start && end) return `${shortDay(start)} – ${shortDay(end)}`
  if (start) return shortDay(start)
  if (end) return shortDay(end)
  return ''
}

/** "W02 of 17" — where the plan is today. */
export function currentPhaseLabel(plan: Plan): string | null {
  const phase = plan.phases.find((p) => p.id === plan.progress.current_phase_id)
  return phase ? `${phase.name} of ${plan.phases.length}` : null
}

export { shortDay }
