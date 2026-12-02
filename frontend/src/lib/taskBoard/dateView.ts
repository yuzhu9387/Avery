import type { StatusFilter, Task } from '../../api/types'
import { addDays, formatDate, mondayOf, parseLocal } from '../datetime'
import { formatDueDate } from '../taskGroups'
import { dueDate, type BoardContext } from './derive'
import { applyStatus } from './filter'

export type TimelineItem =
  | { type: 'month'; key: string; label: string }
  | { type: 'week'; key: string; label: string }
  | {
      type: 'day'
      key: string
      date: string | null
      label: string
      overdue: boolean
      tasks: Task[]
    }

const MONTHS = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
]

const DONE_CAP = 20

function shortMonthDay(d: Date): string {
  return `${MONTHS[d.getMonth()].slice(0, 3)} ${d.getDate()}`
}

function weekLabel(monday: Date): string {
  return `${shortMonthDay(monday)} – ${shortMonthDay(addDays(monday, 6))}`
}

/**
 * Days ascending, undated bucket last. A week item precedes the first day of each
 * week (Monday start); a month item precedes the first day of each new month and,
 * when both begin on the same day, comes first.
 */
export function buildTimeline(
  entries: { date: string | null; task: Task }[],
  today: string,
): TimelineItem[] {
  const byDate = new Map<string, Task[]>()
  const undated: Task[] = []
  for (const { date, task } of entries) {
    if (date === null) undated.push(task)
    else byDate.set(date, [...(byDate.get(date) ?? []), task])
  }

  const out: TimelineItem[] = []
  let prevMonth = ''
  let prevWeek = ''
  for (const date of [...byDate.keys()].sort()) {
    const d = parseLocal(date)
    const month = date.slice(0, 7)
    if (month !== prevMonth) {
      out.push({ type: 'month', key: `month:${month}`, label: `${MONTHS[d.getMonth()]} ${d.getFullYear()}` })
      prevMonth = month
    }
    const monday = mondayOf(d)
    const week = formatDate(monday)
    if (week !== prevWeek) {
      out.push({ type: 'week', key: `week:${week}`, label: weekLabel(monday) })
      prevWeek = week
    }
    out.push({
      type: 'day',
      key: `day:${date}`,
      date,
      label: formatDueDate(date),
      overdue: date < today,
      tasks: byDate.get(date) ?? [],
    })
  }
  if (undated.length > 0) {
    out.push({ type: 'day', key: 'day:none', date: null, label: 'No date', overdue: false, tasks: undated })
  }
  return out
}

export function dateViewModel(
  tasks: Task[],
  status: StatusFilter,
  ctx: BoardContext,
): { timeline: TimelineItem[]; done: { tasks: Task[]; total: number; capped: boolean } | null } {
  const visible = applyStatus(tasks, status)

  if (status === 'completed') {
    const timeline = buildTimeline(
      visible.map((task) => ({ date: task.completed_at ? task.completed_at.slice(0, 10) : null, task })),
      ctx.today,
    ).map((i) => (i.type === 'day' ? { ...i, overdue: false } : i))
    return { timeline, done: null }
  }

  const active = visible.filter((t) => t.status !== 'done')
  const timeline = buildTimeline(
    active.map((task) => ({ date: dueDate(task, ctx), task })),
    ctx.today,
  )
  if (status === 'ongoing') return { timeline, done: null }

  const doneAll = visible
    .filter((t) => t.status === 'done')
    .sort((a, b) => (b.completed_at ?? '').localeCompare(a.completed_at ?? ''))
  return {
    timeline,
    done: { tasks: doneAll.slice(0, DONE_CAP), total: doneAll.length, capped: doneAll.length > DONE_CAP },
  }
}
