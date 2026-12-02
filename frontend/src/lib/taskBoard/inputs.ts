import type { Task } from '../../api/types'
import type { GroupDrop } from './group'

/** The trimmed title for a new task, or null when there is nothing to create. */
export function normalizeNewTitle(raw: string): string | null {
  const title = raw.trim()
  return title === '' ? null : title
}

const DECIMAL = /^[+-]?(\d+(\.\d+)?|\.\d+)$/

/**
 * Parses a typed number. Empty clears (null); a plain decimal parses; anything else
 * (comma decimals, words, Infinity, NaN, values that overflow) is 'invalid' and must
 * never be sent: the backend rejects a non-finite number with a 422.
 */
export function parseNumberInput(raw: string): number | null | 'invalid' {
  const text = raw.trim()
  if (text === '') return null
  if (!DECIMAL.test(text)) return 'invalid'
  const n = Number(text)
  return Number.isFinite(n) ? n : 'invalid'
}

/** The fields a task created inside a group starts with, so it lands in that group. */
export function groupPreset(drop: GroupDrop | null): Partial<Task> {
  if (!drop) return {}
  switch (drop.kind) {
    case 'category':
      return { tag_ids: drop.tagId === null ? [] : [drop.tagId] }
    case 'option':
      return drop.optionId === null ? {} : { custom_fields: { [String(drop.fieldId)]: drop.optionId } }
    case 'priority':
      return { priority: drop.priority }
  }
}

/** Estimates are whole minutes (the backend column is an int): like
 *  `parseNumberInput`, but a fraction or a negative is 'invalid' too. */
export function parseMinutesInput(raw: string): number | null | 'invalid' {
  const n = parseNumberInput(raw)
  if (n === null || n === 'invalid') return n
  return Number.isInteger(n) && n >= 0 ? n : 'invalid'
}

/** Whether a native date input's value is a finished date worth saving. Chrome fires
 *  `change` with a valid value after the first year digit (0002-12-25), so a year
 *  below 1000 (or above 9999) is treated as a partial entry, never saved. */
export function isCompleteDate(value: string): boolean {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value)
  if (!m) return false
  const [y, mo, d] = [Number(m[1]), Number(m[2]), Number(m[3])]
  if (y < 1000) return false
  const date = new Date(y, mo - 1, d)
  return date.getFullYear() === y && date.getMonth() === mo - 1 && date.getDate() === d
}

/** Whether a date editor should save its draft now: a finished date that differs
 *  from the stored one. An empty draft never saves; clearing is the explicit button. */
export function shouldCommitDate(draft: string, stored: string): boolean {
  return isCompleteDate(draft) && draft !== stored
}

/** The task a new one is placed after: the group's task with the highest `sort_order`
 *  (the last in manual order, whatever sort the view shows), or null for an empty group. */
export function manualLastId(tasks: Pick<Task, 'id' | 'sort_order'>[]): number | null {
  let last: Pick<Task, 'id' | 'sort_order'> | null = null
  for (const t of tasks) if (last === null || t.sort_order > last.sort_order) last = t
  return last === null ? null : last.id
}
