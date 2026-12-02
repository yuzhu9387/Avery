import type { Task } from '../../api/types'
import { parseLocal } from '../datetime'
import type { GanttBar, GanttScale, TimelineColumn } from './gantt'
import type { TaskGroup } from './group'

/** Pixel width of one timeline column per scale. */
export const COLUMN_WIDTH: Record<GanttScale, number> = { days: 36, weeks: 96, months: 120 }

const DAY_MS = 86_400_000

/** Whole days from `a` to `b` (both `YYYY-MM-DD`); rounding absorbs DST hours. */
function daysBetween(a: string, b: string): number {
  return Math.round((parseLocal(b).getTime() - parseLocal(a).getTime()) / DAY_MS)
}

/** Where one calendar day sits on the timeline: left edge and width. A date outside
 *  every column clamps to the nearest end. */
export function daySpan(columns: TimelineColumn[], date: string, scale: GanttScale): { x: number; w: number } {
  const width = COLUMN_WIDTH[scale]
  if (columns.length === 0) return { x: 0, w: width }
  let i = columns.findIndex((c) => date >= c.start && date <= c.end)
  if (i < 0) i = date < columns[0].start ? 0 : columns.length - 1
  const col = columns[i]
  const len = daysBetween(col.start, col.end) + 1
  const w = width / len
  const offset = Math.min(len - 1, Math.max(0, daysBetween(col.start, date)))
  return { x: i * width + offset * w, w }
}

/** A bar's left edge and width: from the start day's left edge to the end day's right edge. */
export function barRect(columns: TimelineColumn[], bar: GanttBar, scale: GanttScale): { left: number; width: number } {
  const a = daySpan(columns, bar.start, scale)
  const b = daySpan(columns, bar.end, scale)
  return { left: a.x, width: Math.max(2, b.x + b.w - a.x) }
}

/** Horizontal centre of a day, where the today dot sits. */
export function dayCenter(columns: TimelineColumn[], date: string, scale: GanttScale): number {
  const s = daySpan(columns, date, scale)
  return s.x + s.w / 2
}

/** The scrollLeft that puts `x` about a third in from the left of the visible timeline. */
export function initialScrollLeft(x: number, visibleWidth: number): number {
  return Math.max(0, Math.round(x - visibleWidth / 3))
}

const CHAR_PX = 6.5
const BAR_PAD = 16

function fits(text: string, barWidth: number): boolean {
  return text.length * CHAR_PX + BAR_PAD <= barWidth
}

/** What a bar says inside itself and what goes beside it (to the right). The duration
 *  stays inside while it fits; on a bar too short for it, it moves outside with the
 *  title ("1 day · Title", or "Title · 1 day" in timeline mode). In timeline mode the
 *  title joins the duration inside when both fit. An empty string means nothing there. */
export function barLabels(
  title: string,
  duration: string,
  barWidth: number,
  timelineMode: boolean,
): { inside: string; outside: string } {
  if (timelineMode) {
    const joined = `${title} · ${duration}`
    if (fits(joined, barWidth)) return { inside: joined, outside: '' }
    if (fits(duration, barWidth)) return { inside: duration, outside: title }
    return { inside: '', outside: joined }
  }
  if (fits(duration, barWidth)) return { inside: duration, outside: title }
  return { inside: '', outside: `${duration} · ${title}` }
}

/** An outside title goes right of the bar unless too little timeline remains there. */
export function titleSide(barRight: number, totalWidth: number, title: string): 'right' | 'left' {
  const need = Math.min(240, title.length * CHAR_PX + 12)
  return totalWidth - barRight >= need ? 'right' : 'left'
}

export type GanttRow =
  | { kind: 'group'; group: TaskGroup; collapsed: boolean }
  | { kind: 'task'; task: Task; group: TaskGroup }

/** The one row list both sides render, so table and timeline can never drift apart. */
export function flattenRows(groups: TaskGroup[], collapsed: ReadonlySet<string>): GanttRow[] {
  return groups.flatMap((group): GanttRow[] => {
    const isCollapsed = collapsed.has(group.key)
    const head: GanttRow = { kind: 'group', group, collapsed: isCollapsed }
    return isCollapsed ? [head] : [head, ...group.tasks.map((task): GanttRow => ({ kind: 'task', task, group }))]
  })
}

/** Fixed heights (px) so table rows, timeline rows and group headers line up exactly. */
export const ROW_HEIGHT = 36
export const HEADER_ROW_HEIGHT = 28

export const TABLE_TITLE_WIDTH = 260
export const TABLE_COLUMN_WIDTH = 120

/** The table's natural width: the title column plus one column per visible field. */
export function tableNaturalWidth(columnCount: number): number {
  return TABLE_TITLE_WIDTH + columnCount * TABLE_COLUMN_WIDTH
}
