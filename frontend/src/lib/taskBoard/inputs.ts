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
