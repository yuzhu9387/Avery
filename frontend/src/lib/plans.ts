import type { PlanPatch, TaskPatch } from '../api/plans'
import type { GoalLevel, Plan, PlanCheckin, PlanDetail, PlanPhase, PlanTask } from '../api/types'
import { formatDate } from './datetime'

export interface DayGroup {
  /** `null` for the tasks with no day. */
  day: string | null
  tasks: PlanTask[]
}

export interface TaskGroup {
  /** A phase id, or 'other' / 'undated' / 'all'. Stable, for React keys. */
  key: string
  /** `null` for tasks outside every phase, or for a plan with no phases. */
  phase: PlanPhase | null
  days: DayGroup[]
  done: number
  total: number
}

function byStartThenId(a: PlanTask, b: PlanTask): number {
  if (a.start !== b.start) {
    if (a.start === null) return 1
    if (b.start === null) return -1
    return a.start < b.start ? -1 : 1
  }
  return a.id - b.id
}

function toGroup(key: string, phase: PlanPhase | null, tasks: PlanTask[]): TaskGroup {
  const byDay = new Map<string, DayGroup>()
  for (const t of tasks) {
    const k = t.day ?? ''
    let group = byDay.get(k)
    if (!group) {
      group = { day: t.day, tasks: [] }
      byDay.set(k, group)
    }
    group.tasks.push(t)
  }
  const days = [...byDay.values()].sort((a, b) => ((a.day ?? '') < (b.day ?? '') ? -1 : 1))
  for (const d of days) d.tasks.sort(byStartThenId)
  const counted = tasks.filter((t) => t.state !== 'skipped')
  return {
    key,
    phase,
    days,
    done: counted.filter((t) => t.state === 'done').length,
    total: counted.length,
  }
}

const inside = (day: string | null, phase: PlanPhase) =>
  day !== null && day >= phase.start_date && day <= phase.end_date

/** Tasks under their phases, by the day each sits on (a task moved on the
 *  calendar moves here too). Every phase appears, even an empty one, since tasks
 *  are added inside a phase; dated tasks in no phase come next, undated ones last.
 *  A plan with no phases has one plain group of whatever tasks it already has. */
export function groupTasks(tasks: PlanTask[], phases: PlanPhase[]): TaskGroup[] {
  const dated = tasks.filter((t) => t.day !== null)
  const undated = tasks.filter((t) => t.day === null)
  const groups: TaskGroup[] = []
  if (phases.length === 0) {
    if (dated.length > 0) groups.push(toGroup('all', null, dated))
  } else {
    const ordered = [...phases].sort((a, b) => (a.start_date < b.start_date ? -1 : 1))
    for (const p of ordered) groups.push(toGroup(p.id, p, dated.filter((t) => inside(t.day, p))))
    const rest = dated.filter((t) => !ordered.some((p) => inside(t.day, p)))
    if (rest.length > 0) groups.push(toGroup('other', null, rest))
  }
  if (undated.length > 0) groups.push(toGroup('undated', null, undated))
  return groups
}

/** Where the phase's add row starts: the first day in the phase with no task on
 *  it (skipped ones leave their day free), from today on while the phase is
 *  under way. A phase with every day taken offers that first day again. */
export function nextFreeDay(phase: PlanPhase, tasks: PlanTask[], today: string): string {
  const taken = new Set(tasks.filter((t) => t.state !== 'skipped' && t.day !== null).map((t) => t.day))
  const from = today > phase.start_date && today <= phase.end_date ? today : phase.start_date
  for (let day = from; day <= phase.end_date; day = nextDay(day)) {
    if (!taken.has(day)) return day
  }
  return from
}

const hhmm = (iso: string) => iso.slice(11, 16)

/** "06:30–07:26" where it sits; without a time, its length alone. */
export function formatSlot(task: PlanTask): string {
  if (task.start && task.end) return `${hhmm(task.start)}–${hhmm(task.end)}`
  if (task.minutes) return `${task.minutes} min`
  return ''
}

export interface SlotDraft {
  /** "YYYY-MM-DD", or '' for none. */
  day: string
  /** "HH:MM", or '' for none. */
  time: string
  /** Whole minutes as typed, or '' for none. */
  minutes: string
}

/** A task's day, time and length as they are — where it sits on the calendar
 *  (moving it there moves it here too). */
export function slotDraft(task: PlanTask): SlotDraft {
  return {
    day: task.day ?? '',
    time: task.time?.slice(0, 5) ?? '',
    minutes: task.minutes !== null ? String(task.minutes) : '',
  }
}

/** Only what the editor changed, compared against what it showed, so a length
 *  nobody touched is never written. An emptied day takes the task off the
 *  calendar; the server clears its time with it. */
export function slotPatch(task: PlanTask, draft: SlotDraft): TaskPatch {
  const shown = slotDraft(task)
  const patch: TaskPatch = {}
  if (draft.day !== shown.day) patch.day = draft.day || null
  if (draft.day && draft.time !== shown.time) patch.time = draft.time ? `${draft.time}:00` : null
  if (draft.minutes.trim() !== shown.minutes) patch.minutes = draft.minutes.trim() ? Number(draft.minutes) : null
  return patch
}

let fresh = 0
const newId = () => `new-${Date.now().toString(36)}-${fresh++}`

/** The plan with a patch folded in, as the server will have it once the patch
 *  lands — list entries without an id get a temporary one. Written into the
 *  query cache before the request goes out, so an edit made right after
 *  another (a blur that saves, then a click) builds on the first instead of
 *  on stale data. */
export function applyPlanPatch<P extends Plan>(plan: P, body: PlanPatch): P {
  const next: P = { ...plan }
  const { goals, criteria, phases, ...rest } = body
  Object.assign(next, rest)
  if (goals) next.goals = goals.map((g) => ({ ...g, id: g.id || newId() }))
  if (criteria) {
    next.criteria = criteria.map((c) => ({ result: null, actual: '', ...c, id: c.id || newId() }))
  }
  if (phases) next.phases = phases.map((p) => ({ ...p, id: p.id || newId() }))
  return next
}

/** What deleting the plan does to its tasks, for the confirmation. A finished
 *  plan's tasks were settled when it closed. */
export function deleteSummary(plan: PlanDetail): string {
  const keeping = plan.tasks.filter((t) => t.state === 'done').length
  const kept =
    keeping === 0
      ? ''
      : `${keeping} completed ${keeping === 1 ? 'task stays as an ordinary to-do' : 'tasks stay as ordinary to-dos'}.`
  if (plan.status === 'done') return [kept, 'Nothing else changes.'].filter(Boolean).join(' ')
  const leaving = plan.tasks.filter((t) => t.state !== 'done' && t.state !== 'skipped').length
  const off =
    leaving === 0
      ? 'Nothing comes off your calendar.'
      : `${leaving} ${leaving === 1 ? 'task that has not happened comes' : 'tasks that have not happened come'} off your calendar and to-do list.`
  return [off, kept].filter(Boolean).join(' ')
}

export function moveItem<T>(list: T[], from: number, to: number): T[] {
  const next = [...list]
  const [moved] = next.splice(from, 1)
  next.splice(to, 0, moved)
  return next
}

export function levelLabel(level: GoalLevel): string {
  return `L${level}`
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

function parseDay(day: string): Date {
  const [y, m, d] = day.split('-').map(Number)
  return new Date(y, m - 1, d)
}

/** Done and total tasks in the Monday-to-Sunday week holding `day`. */
export function weekProgress(tasks: PlanTask[], day: string): { done: number; total: number } {
  const date = parseDay(day)
  const monday = new Date(date)
  monday.setDate(date.getDate() - ((date.getDay() + 6) % 7))
  const sunday = new Date(monday)
  sunday.setDate(monday.getDate() + 6)
  const [from, to] = [formatDate(monday), formatDate(sunday)]
  const inWeek = tasks.filter((t) => t.state !== 'skipped' && t.day !== null && t.day >= from && t.day <= to)
  return { done: inWeek.filter((t) => t.state === 'done').length, total: inWeek.length }
}

const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']

export function weekdayShort(day: string): string {
  return WEEKDAYS[parseDay(day).getDay()]
}

export function shortDay(day: string): string {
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

/** The day after `day`, "YYYY-MM-DD". */
export function nextDay(day: string): string {
  const date = parseDay(day)
  date.setDate(date.getDate() + 1)
  return formatDate(date)
}

export interface ResultRow {
  task: PlanTask
  /** The day it counts for: its own, or the day it was finished when it has none. */
  day: string | null
  /** The workout logs written on that day: its result, oldest first. */
  logs: PlanCheckin[]
}

/**
 * The Results list: every finished task, in day order so a series reads as a
 * trend, each with the workout logs of its day. A task's result is not a field
 * of its own: it is what was logged that day, so it is written once and shows in
 * both Check-ins and Results.
 */
export function planResults(tasks: PlanTask[], checkins: PlanCheckin[]): ResultRow[] {
  const logsByDay = new Map<string, PlanCheckin[]>()
  for (const c of checkins) {
    if (c.kind === 'log') logsByDay.set(c.day, [...(logsByDay.get(c.day) ?? []), c])
  }
  for (const list of logsByDay.values()) list.sort((a, b) => a.created_at.localeCompare(b.created_at) || a.id - b.id)
  return tasks
    .filter((t) => t.state === 'done')
    .map((task) => {
      const day = task.day ?? task.completed_at?.slice(0, 10) ?? null
      return { task, day, logs: day ? (logsByDay.get(day) ?? []) : [] }
    })
    .sort((a, b) => (a.day ?? '').localeCompare(b.day ?? '') || a.task.id - b.task.id)
}

/** Where a running plan is: its current phase, which one, and of how many. */
export function currentPhase(plan: Plan): { name: string; index: number; count: number } | null {
  const index = plan.phases.findIndex((p) => p.id === plan.progress.current_phase_id)
  return index < 0 ? null : { name: plan.phases[index].name, index: index + 1, count: plan.phases.length }
}

/** Whole days from `today` to the plan's end date: 0 on the last day, null with no
 *  end date or once it has passed. */
export function daysLeft(end: string | null, today: string): number | null {
  if (!end) return null
  const days = Math.round((parseDay(end).getTime() - parseDay(today).getTime()) / 86_400_000)
  return days >= 0 ? days : null
}
