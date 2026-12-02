import { parseLocal } from './datetime'

const MONTH_SHORT = [
  'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec',
]
const WEEKDAY_SHORT = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']

/** `"Aug 12, Wed"` — deliberately not `toLocaleDateString`, whose weekday/month
 *  order and abbreviations vary by locale; this format is fixed regardless of the
 *  viewer's locale, matching the rest of the app's date labels (see `WeekPage`'s
 *  `rangeLabel`). */
export function formatDueDate(dueDate: string): string {
  const d = parseLocal(dueDate)
  return `${MONTH_SHORT[d.getMonth()]} ${d.getDate()}, ${WEEKDAY_SHORT[d.getDay()]}`
}
