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
/** Finished after the day it was planned for: shown on the day it was finished. */
const finishedLateOn = (t: Task): string | null => {
  if (t.status !== 'done' || !t.completed_at || !t.planned_date) return null
  const day = t.completed_at.slice(0, 10)
  return day > t.planned_date ? day : null
}

/** Timed tasks the grid draws: not overdue (those sit in today's strip) and not
 *  finished late (those sit in the strip of the day they were finished). */
export function gridTasks(tasks: Task[], today: string): Task[] {
  return tasks.filter(
    (t) => !!t.planned_time && !!t.planned_date && !isOverdue(t, today) && finishedLateOn(t) === null,
  )
}

export interface StripEntry {
  task: Task
  /** The original planned day of an overdue task shown on today, else null. */
  overdueFrom: string | null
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
  for (const task of tasks) {
    if (!task.planned_date || task.status === 'archived') continue
    if (isOverdue(task, today)) {
      put(today, { task, overdueFrom: task.planned_date })
      continue
    }
    const late = finishedLateOn(task)
    if (late) {
      put(late, { task, overdueFrom: null })
      continue
    }
    if (!task.planned_time) put(task.planned_date, { task, overdueFrom: null })
  }
  for (const list of strip.values()) {
    list.sort((a, b) =>
      a.overdueFrom !== null && b.overdueFrom === null
        ? -1
        : a.overdueFrom === null && b.overdueFrom !== null
          ? 1
          : a.task.name.localeCompare(b.task.name),
    )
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
