import type { PlanPatch, TaskPatch } from '../api/plans'
import type { DayNote, GoalLevel, Plan, PlanDetail, PlanPhase, PlanTask } from '../api/types'
import { formatDate } from './datetime'

export interface DayGroup {
  /** `null` for the sessions whose day was cleared elsewhere. */
  day: string | null
  notes: DayNote[]
  tasks: PlanTask[]
}

export interface SessionGroup {
  /** A phase id, or 'other' / 'undated' / 'all'. Stable, for React keys. */
  key: string
  /** `null` for sessions outside every phase, or for a plan with no phases. */
  phase: PlanPhase | null
  days: DayGroup[]
  done: number
  total: number
}

function byStartThenId(a: PlanTask, b: PlanTask): number {
  if (a.effective_start !== b.effective_start) {
    if (a.effective_start === null) return 1
    if (b.effective_start === null) return -1
    return a.effective_start < b.effective_start ? -1 : 1
  }
  return a.id - b.id
}

function toGroup(key: string, phase: PlanPhase | null, tasks: PlanTask[], notes: DayNote[]): SessionGroup {
  const byDay = new Map<string, DayGroup>()
  const dayOf = (day: string | null) => {
    const k = day ?? ''
    let group = byDay.get(k)
    if (!group) {
      group = { day, notes: [], tasks: [] }
      byDay.set(k, group)
    }
    return group
  }
  for (const n of notes) dayOf(n.day).notes.push(n)
  for (const t of tasks) dayOf(t.effective_day).tasks.push(t)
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

/** Sessions and day notes under their phases, by the day each actually sits on (a
 *  card dragged on the calendar moves its session). Every phase appears, even an
 *  empty one, so there is somewhere to add the first session; dated sessions in no
 *  phase come next, undated ones last. */
export function groupSessions(tasks: PlanTask[], phases: PlanPhase[], notes: DayNote[]): SessionGroup[] {
  const dated = tasks.filter((t) => t.effective_day !== null)
  const undated = tasks.filter((t) => t.effective_day === null)
  const groups: SessionGroup[] = []
  if (phases.length === 0) {
    if (dated.length > 0 || notes.length > 0) groups.push(toGroup('all', null, dated, notes))
  } else {
    const ordered = [...phases].sort((a, b) => (a.start_date < b.start_date ? -1 : 1))
    for (const p of ordered) {
      groups.push(
        toGroup(
          p.id,
          p,
          dated.filter((t) => inside(t.effective_day, p)),
          notes.filter((n) => inside(n.day, p)),
        ),
      )
    }
    const claimed = (day: string | null) => ordered.some((p) => inside(day, p))
    const restTasks = dated.filter((t) => !claimed(t.effective_day))
    const restNotes = notes.filter((n) => !claimed(n.day))
    if (restTasks.length > 0 || restNotes.length > 0) groups.push(toGroup('other', null, restTasks, restNotes))
  }
  if (undated.length > 0) groups.push(toGroup('undated', null, undated, []))
  return groups
}

export interface SchedulableRow {
  task: PlanTask
  /** Ticked by default: today or later. A past card counts as time spent. */
  checked: boolean
}

/** What Put on calendar can place — the server's rule: no card yet, not done, not
 *  skipped, and a day to put it on. */
export function schedulable(tasks: PlanTask[], today: string): SchedulableRow[] {
  return tasks
    .filter((t) => t.event_id === null && t.state !== 'done' && t.state !== 'skipped' && t.day !== null)
    .sort((a, b) => (a.day! < b.day! ? -1 : a.day! > b.day! ? 1 : a.id - b.id))
    .map((t) => ({ task: t, checked: t.day! >= today }))
}

const hhmm = (iso: string) => iso.slice(11, 16)

/** "06:30–07:26" where it sits; before that, its time or length alone. */
export function formatSlot(task: PlanTask): string {
  if (task.effective_start && task.effective_end) {
    return `${hhmm(task.effective_start)}–${hhmm(task.effective_end)}`
  }
  if (task.time) return task.time.slice(0, 5)
  if (task.minutes) return `${task.minutes} min`
  return ''
}

export interface SlotDraft {
  day: string
  /** "HH:MM", or '' for none. */
  time: string
  /** Whole minutes as typed, or '' for none. */
  minutes: string
}

/** A session's day, time and length as the plan page shows them: where its card
 *  actually sits if it has one, otherwise its planned values. */
export function slotDraft(task: PlanTask): SlotDraft {
  const start = task.effective_start
  const end = task.effective_end
  return {
    day: task.effective_day ?? task.day ?? '',
    time: start ? start.slice(11, 16) : (task.time?.slice(0, 5) ?? ''),
    minutes:
      start && end
        ? String(Math.round((Date.parse(end) - Date.parse(start)) / 60000))
        : task.minutes !== null
          ? String(task.minutes)
          : '',
  }
}

/** Only what the editor changed, compared against what it showed — so putting a
 *  dragged card back where it was planned is a change, and a length nobody
 *  touched is never written. */
export function slotPatch(task: PlanTask, draft: SlotDraft): TaskPatch {
  const shown = slotDraft(task)
  const patch: TaskPatch = {}
  if (draft.day && draft.day !== shown.day) patch.day = draft.day
  if (draft.time !== shown.time) patch.time = draft.time ? `${draft.time}:00` : null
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
  const { goals, criteria, phases, day_notes, ...rest } = body
  Object.assign(next, rest)
  if (goals) next.goals = goals.map((g) => ({ ...g, id: g.id || newId() }))
  if (criteria) {
    next.criteria = criteria.map((c) => ({ result: null, actual: '', ...c, id: c.id || newId() }))
  }
  if (phases) next.phases = phases.map((p) => ({ ...p, id: p.id || newId() }))
  if (day_notes) next.day_notes = day_notes.map((n) => ({ ...n, id: n.id || newId() }))
  return next
}

/** What deleting the plan does to its sessions, for the confirmation. A
 *  finished plan's sessions were settled when it closed. */
export function deleteSummary(plan: PlanDetail): string {
  const keeping = plan.tasks.filter((t) => t.state === 'done').length
  const kept =
    keeping === 0
      ? ''
      : `${keeping} completed ${keeping === 1 ? 'session stays as an ordinary to-do' : 'sessions stay as ordinary to-dos'}.`
  if (plan.status === 'done') return [kept, 'Nothing else changes.'].filter(Boolean).join(' ')
  const leaving = plan.tasks.filter((t) => t.state !== 'done' && t.state !== 'skipped').length
  const off =
    leaving === 0
      ? 'Nothing comes off your calendar.'
      : `${leaving} ${leaving === 1 ? 'session that has not happened comes' : 'sessions that have not happened come'} off your calendar and to-do list.`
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

/** Done and total sessions in the Monday-to-Sunday week holding `day`. */
export function weekProgress(tasks: PlanTask[], day: string): { done: number; total: number } {
  const date = parseDay(day)
  const monday = new Date(date)
  monday.setDate(date.getDate() - ((date.getDay() + 6) % 7))
  const sunday = new Date(monday)
  sunday.setDate(monday.getDate() + 6)
  const [from, to] = [formatDate(monday), formatDate(sunday)]
  const inWeek = tasks.filter(
    (t) => t.state !== 'skipped' && t.effective_day !== null && t.effective_day >= from && t.effective_day <= to,
  )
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
