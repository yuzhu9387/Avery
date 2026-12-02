import type { AveryEvent, Task } from '../api/types'
import { formatLocal } from './datetime'

/** Tasks and events are peers, drawn differently on one calendar. A calendar item
 *  is either, in the shape the grid already lays out: `kind` tells them apart on
 *  the client only, and a task item's id is the task's id negated so the two id
 *  spaces never collide. */
export type CalendarItem = AveryEvent & { kind: 'event' | 'task'; taskId: number | null }

export const DEFAULT_TASK_MINUTES = 30

export function eventItem(event: AveryEvent): CalendarItem {
  return { ...event, kind: 'event', taskId: null }
}

/** A timed task as a grid item; null when it has no planned day and time. */
export function taskItem(task: Task): CalendarItem | null {
  if (!task.planned_date || !task.planned_time) return null
  const [y, m, d] = task.planned_date.split('-').map(Number)
  const [hh, mm] = task.planned_time.split(':').map(Number)
  const start = new Date(y, m - 1, d, hh, mm)
  const end = new Date(start.getTime() + (task.est_minutes ?? DEFAULT_TASK_MINUTES) * 60000)
  return {
    id: -task.id,
    taskId: task.id,
    kind: 'task',
    task_id: task.id,
    title: task.name,
    start_at: formatLocal(start),
    end_at: formatLocal(end),
    tag_ids: task.tag_ids,
    source: 'manual',
    routine_block_id: null,
    external_id: null,
    all_day: false,
    notes: task.notes,
    completed_at: task.status === 'done' ? task.completed_at ?? formatLocal(start) : null,
  }
}

const isOpen = (t: Task) => t.status !== 'done' && t.status !== 'archived'
const isOverdue = (t: Task, today: string) => isOpen(t) && !!t.planned_date && t.planned_date < today
/** The group whose missed tasks stay on their own days: a repeating series, or a
 *  plan (whose missed sessions the plan itself keeps count of). Null for a one-off. */
const seriesOf = (t: Task): string | null =>
  t.repeat_rule_id != null ? `repeat:${t.repeat_rule_id}` : t.plan_id != null ? `plan:${t.plan_id}` : null
const inSeries = (t: Task) => seriesOf(t) !== null

/**
 * Missed occurrences of a repeating task, and missed sessions of a plan, don't pile
 * up on today. Per series or plan with any missed (open, planned before today) one,
 * ONE stands for it on today: today's own if there is one, else the latest missed.
 * Maps that task's id to how many were missed. The other missed ones stay on their
 * own days, unfinished and not greyed.
 */
export function seriesOnToday(tasks: Task[], today: string): Map<number, number> {
  const missed = new Map<string, Task[]>()
  const todays = new Map<string, Task>()
  for (const t of tasks) {
    if (!inSeries(t) || t.status === 'archived') continue
    const rule = seriesOf(t)!
    if (isOverdue(t, today)) missed.set(rule, [...(missed.get(rule) ?? []), t])
    else if (t.planned_date === today && !todays.has(rule)) todays.set(rule, t)
  }
  const out = new Map<number, number>()
  for (const [rule, list] of missed) {
    const latest = list.reduce((a, b) => (b.planned_date! > a.planned_date! ? b : a))
    out.set((todays.get(rule) ?? latest).id, list.length)
  }
  return out
}

/** Shown on today instead of its own day: a one-off overdue task, or the
 *  occurrence standing for a series with missed ones. */
const movesToToday = (t: Task, today: string, reps: Map<number, number>) =>
  reps.has(t.id) || (!inSeries(t) && isOverdue(t, today))
/** Finished after the day it was planned for: shown on the day it was finished. */
const finishedLateOn = (t: Task): string | null => {
  if (t.status !== 'done' || !t.completed_at || !t.planned_date) return null
  const day = t.completed_at.slice(0, 10)
  return day > t.planned_date ? day : null
}

/** Timed tasks the grid draws: not moved to today's strip (a one-off overdue task,
 *  or the occurrence standing for a series with missed ones) and not finished late
 *  (those sit in the strip of the day they were finished). A series' other missed
 *  occurrences stay on their own day's grid. */
export function gridTasks(tasks: Task[], today: string): Task[] {
  const reps = seriesOnToday(tasks, today)
  return tasks.filter(
    (t) =>
      !!t.planned_time && !!t.planned_date && !movesToToday(t, today, reps) && finishedLateOn(t) === null,
  )
}

export interface StripEntry {
  task: Task
  /** The original planned day of an overdue task shown on today, else null. */
  overdueFrom: string | null
  /** On today's entry for a repeating task: how many of its occurrences were missed. */
  missed?: number
}

/** The per-day strip above the grid: untimed tasks on their day, every overdue
 *  task on today, and late-finished tasks on the day they were finished. Overdue
 *  first, then by name. Days with nothing are absent from the map. */
export function stripTasksByDay(tasks: Task[], days: string[], today: string): Map<string, StripEntry[]> {
  const inWeek = new Set(days)
  const strip = new Map<string, StripEntry[]>()
  const put = (day: string, entry: StripEntry) => {
    if (!inWeek.has(day)) return
    const list = strip.get(day) ?? []
    list.push(entry)
    strip.set(day, list)
  }
  const reps = seriesOnToday(tasks, today)
  for (const task of tasks) {
    if (!task.planned_date || task.status === 'archived') continue
    if (movesToToday(task, today, reps)) {
      const missed = reps.get(task.id)
      put(today, {
        task,
        overdueFrom: task.planned_date < today ? task.planned_date : null,
        ...(missed ? { missed } : {}),
      })
      continue
    }
    const late = finishedLateOn(task)
    if (late) {
      put(late, { task, overdueFrom: null })
      continue
    }
    if (!task.planned_time) put(task.planned_date, { task, overdueFrom: null })
  }
  // Overdue first, then series with missed occurrences, then the rest; by name.
  const rank = (e: StripEntry) => (e.overdueFrom !== null ? 0 : e.missed ? 1 : 2)
  for (const list of strip.values()) {
    list.sort((a, b) => rank(a) - rank(b) || a.task.name.localeCompare(b.task.name))
  }
  return strip
}

/** A task shown on a day without a slot: an all-day task item on that day. */
function dayTaskItem(task: Task, day: string): CalendarItem {
  return {
    id: -task.id,
    taskId: task.id,
    kind: 'task',
    task_id: task.id,
    title: task.name,
    start_at: `${day}T00:00:00`,
    end_at: `${day}T00:00:00`,
    tag_ids: task.tag_ids,
    source: 'manual',
    routine_block_id: null,
    external_id: null,
    all_day: true,
    notes: task.notes,
    completed_at: task.status === 'done' ? task.completed_at ?? `${day}T00:00:00` : null,
  }
}

/** The month view's tasks per day, by the same placement as the week: timed tasks
 *  on their day (as slotted items), and the strip's untimed / overdue /
 *  late-finished tasks as all-day items. Timed first, in time order. */
export function monthTasksByDay(tasks: Task[], days: string[], today: string): Map<string, CalendarItem[]> {
  const inMonth = new Set(days)
  const byDay = new Map<string, CalendarItem[]>()
  const put = (day: string, item: CalendarItem) => {
    if (!inMonth.has(day)) return
    byDay.set(day, [...(byDay.get(day) ?? []), item])
  }
  for (const task of gridTasks(tasks, today).sort((a, b) => (a.planned_time ?? '').localeCompare(b.planned_time ?? ''))) {
    const item = taskItem(task)
    if (item) put(task.planned_date!, item)
  }
  for (const [day, entries] of stripTasksByDay(tasks, days, today)) {
    for (const { task } of entries) put(day, dayTaskItem(task, day))
  }
  return byDay
}
