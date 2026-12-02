import type { Priority, Tag, Task, TaskPatch } from '../../api/types'
import { addDays, formatDate, mondayOf, parseLocal } from '../datetime'
import { taskColor } from './palette'
import { dueDate, isPastDue, startTime, type BoardContext } from './derive'
import type { BoardField } from './fields'

export type GroupDrop =
  | { kind: 'category'; tagId: number | null }
  | { kind: 'option'; fieldId: number; optionId: string | null }
  | { kind: 'priority'; priority: Priority }

export interface TaskGroup {
  /** Stable across renders and reloads: the List view persists collapsed groups by it. */
  key: string
  label: string
  /** A CSS colour value: `var(--…)` for select options, the tag's own hex for categories. */
  colorVar?: string
  tasks: Task[]
  /** null: not a drop target (date buckets, archived categories). */
  drop: GroupDrop | null
  muted?: boolean
  overdue?: boolean
}

export interface GroupOpts {
  tags: Tag[]
  fields: BoardField[]
  ctx: BoardContext
}

function category(tasks: Task[], tags: Tag[]): TaskGroup[] {
  const byTag = new Map<number, Task[]>()
  const none: Task[] = []
  const known = new Set(tags.map((t) => t.id))
  for (const t of tasks) {
    const first = t.tag_ids[0]
    if (first === undefined || !known.has(first)) none.push(t)
    else byTag.set(first, [...(byTag.get(first) ?? []), t])
  }
  const sorted = [...tags].sort((a, b) => a.sort_order - b.sort_order || a.id - b.id)
  const live = sorted
    .filter((t) => !t.archived)
    .map<TaskGroup>((t) => ({
      key: `tag:${t.id}`,
      label: t.name,
      colorVar: t.color,
      tasks: byTag.get(t.id) ?? [],
      drop: { kind: 'category', tagId: t.id },
    }))
  const archived = sorted
    .filter((t) => t.archived && (byTag.get(t.id)?.length ?? 0) > 0)
    .map<TaskGroup>((t) => ({
      key: `tag:${t.id}`,
      label: `${t.name} (archived)`,
      colorVar: t.color,
      tasks: byTag.get(t.id) ?? [],
      drop: null,
      muted: true,
    }))
  const uncategorised: TaskGroup = {
    key: 'uncategorised',
    label: 'Uncategorised',
    tasks: none,
    drop: { kind: 'category', tagId: null },
  }
  return [...live, ...archived, uncategorised]
}

function singleSelect(tasks: Task[], field: BoardField): TaskGroup[] {
  const custom = field.custom
  if (!custom) return []
  const fieldId = custom.id
  const valueOf = (t: Task) => t.custom_fields[String(fieldId)]
  const inOption = (id: string) => tasks.filter((t) => valueOf(t) === id)
  const optionIds = new Set(custom.options.map((o) => o.id))
  const opt = (o: (typeof custom.options)[number], muted: boolean): TaskGroup => ({
    key: `opt:${o.id}`,
    label: o.name,
    colorVar: taskColor(o.color),
    tasks: inOption(o.id),
    drop: muted ? null : { kind: 'option', fieldId, optionId: o.id },
    ...(muted ? { muted: true } : {}),
  })
  return [
    ...custom.options.filter((o) => !o.hidden).map((o) => opt(o, false)),
    {
      key: 'opt:none',
      label: 'No value',
      tasks: tasks.filter((t) => {
        const v = valueOf(t)
        return typeof v !== 'string' || !optionIds.has(v)
      }),
      drop: { kind: 'option', fieldId, optionId: null },
    },
    ...custom.options.filter((o) => o.hidden && inOption(o.id).length > 0).map((o) => opt(o, true)),
  ]
}

function priority(tasks: Task[]): TaskGroup[] {
  const defs: [Priority, string][] = [
    ['high', 'High'],
    ['normal', 'Normal'],
    ['low', 'Low'],
  ]
  return defs.map(([p, label]) => ({
    key: `priority:${p}`,
    label,
    tasks: tasks.filter((t) => t.priority === p),
    drop: { kind: 'priority', priority: p },
  }))
}

/** Weeks start Monday. */
function bucketOf(date: string, today: string): 'past' | 'today' | 'this_week' | 'next_week' | 'later' {
  if (date < today) return 'past'
  if (date === today) return 'today'
  const monday = mondayOf(parseLocal(today))
  if (date < formatDate(addDays(monday, 7))) return 'this_week'
  if (date < formatDate(addDays(monday, 14))) return 'next_week'
  return 'later'
}

const BUCKET_LABELS: Record<string, string> = {
  overdue: 'Overdue',
  earlier: 'Earlier',
  past: 'Past',
  today: 'Today',
  this_week: 'This week',
  next_week: 'Next week',
  later: 'Later',
  none: 'No date',
}

function byDate(tasks: Task[], order: string[], keyOf: (t: Task) => string): TaskGroup[] {
  const buckets = new Map<string, Task[]>()
  for (const t of tasks) {
    const k = keyOf(t)
    buckets.set(k, [...(buckets.get(k) ?? []), t])
  }
  return order
    .filter((k) => buckets.has(k))
    .map((k) => ({
      key: k,
      label: BUCKET_LABELS[k],
      tasks: buckets.get(k) ?? [],
      drop: null,
      ...(k === 'overdue' ? { overdue: true } : {}),
    }))
}

/** The groups a view shows: all of them normally, but only those with tasks while a
 *  filter is applied, so a filtered board isn't padded with empty columns. */
export function visibleGroups(groups: TaskGroup[], filtering: boolean): TaskGroup[] {
  return filtering ? groups.filter((g) => g.tasks.length > 0) : groups
}

/**
 * Splits `tasks` into groups, preserving the given order inside each group
 * (callers sort first). Unknown `groupBy` yields a single "All" group.
 */
export function groupTasks(tasks: Task[], groupBy: string, opts: GroupOpts): TaskGroup[] {
  const { ctx } = opts
  switch (groupBy) {
    case 'category':
      return category(tasks, opts.tags)
    case 'priority':
      return priority(tasks)
    case 'due':
      return byDate(tasks, ['overdue', 'earlier', 'today', 'this_week', 'next_week', 'later', 'none'], (t) => {
        const d = dueDate(t, ctx)
        if (d === null) return 'none'
        const b = bucketOf(d, ctx.today)
        if (b === 'past') return isPastDue(t, ctx) ? 'overdue' : 'earlier'
        return b
      })
    case 'start':
      return byDate(tasks, ['past', 'today', 'this_week', 'next_week', 'later', 'none'], (t) => {
        const s = startTime(t, ctx)
        return s === null ? 'none' : bucketOf(s.slice(0, 10), ctx.today)
      })
    default: {
      const field = opts.fields.find((f) => f.key === groupBy && f.kind === 'single_select')
      if (field) return singleSelect(tasks, field)
      return [{ key: 'all', label: 'All', tasks, drop: null }]
    }
  }
}

export function dropPatch(task: Task, drop: GroupDrop): TaskPatch {
  switch (drop.kind) {
    case 'category': {
      if (drop.tagId === null) return { tag_ids: [] }
      const { tagId } = drop
      return { tag_ids: [tagId, ...task.tag_ids.slice(1).filter((id) => id !== tagId)] }
    }
    case 'option':
      return { custom_fields: { [String(drop.fieldId)]: drop.optionId } }
    case 'priority':
      return { priority: drop.priority }
  }
}
