import type { EventSource } from '../api/types'
import type { CalendarItem } from './calendarItems'

const WEEKDAY = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']
const MONTH = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

/** "Tue, Dec 1" from a naive local `YYYY-MM-DD...` — read from the string, so no
 *  timezone conversion can shift the day. */
function dayLabel(iso: string): string {
  const [y, m, d] = iso.slice(0, 10).split('-').map(Number)
  const dow = new Date(y, m - 1, d).getDay()
  return `${WEEKDAY[dow]}, ${MONTH[m - 1]} ${d}`
}

function clock(iso: string): { text: string; meridiem: 'AM' | 'PM' } {
  const h = Number(iso.slice(11, 13))
  const mm = iso.slice(14, 16)
  return { text: `${h % 12 || 12}:${mm}`, meridiem: h < 12 ? 'AM' : 'PM' }
}

/** The popover's date-and-time line. A time range keeps one meridiem when both
 *  ends share it ("1:00 – 2:00 PM"); crossing midnight names both days. */
export function whenLine(item: CalendarItem): string {
  if (item.all_day) return `${dayLabel(item.start_at)} · ${item.kind === 'task' ? 'No time' : 'All day'}`
  const a = clock(item.start_at)
  const b = clock(item.end_at)
  if (item.start_at.slice(0, 10) !== item.end_at.slice(0, 10)) {
    return `${dayLabel(item.start_at)}, ${a.text} ${a.meridiem} – ${dayLabel(item.end_at)}, ${b.text} ${b.meridiem}`
  }
  const start = a.meridiem === b.meridiem ? a.text : `${a.text} ${a.meridiem}`
  return `${dayLabel(item.start_at)}, ${start} – ${b.text} ${b.meridiem}`
}

const SOURCE_LABELS: Record<EventSource, string> = {
  manual: 'Manual',
  routine: 'Routine',
  agent: 'Agent',
  google: 'Google Calendar',
  lark: 'Lark Calendar',
}

export function sourceLabel(source: EventSource): string {
  return SOURCE_LABELS[source]
}

export type PopoverRow = 'categories' | 'source' | 'notes' | 'task'

/** Which detail rows the popover shows, in order — only the ones with something
 *  to say. Source and the linked-task row belong to events; a task item is the
 *  task itself. */
export function popoverRows(item: CalendarItem): PopoverRow[] {
  const rows: PopoverRow[] = []
  if (item.tag_ids.length > 0) rows.push('categories')
  if (item.kind === 'event') rows.push('source')
  if (item.notes.trim()) rows.push('notes')
  if (item.kind === 'event' && item.task_id !== null) rows.push('task')
  return rows
}
