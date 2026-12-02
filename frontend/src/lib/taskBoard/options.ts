import type { FieldOptionInput } from '../../api/taskFields'
import type { FieldOption } from '../../api/types'
import { TASK_COLOR_VARS } from './palette'

export const MAX_OPTIONS = 100
export const MAX_NAME_LENGTH = 64

/** An option being edited. `id` is absent until the server has created it. */
export interface DraftOption {
  /** Stable React key: the server id, or a client-made one for a new option. */
  key: string
  id?: string
  name: string
  color: number
  hidden: boolean
}

export function draftsFromOptions(options: FieldOption[]): DraftOption[] {
  return options.map((o) => ({ key: o.id, id: o.id, name: o.name, color: o.color, hidden: o.hidden }))
}

/** First colour index no option uses; once all eight are taken, cycle by count. */
export function nextColor(drafts: DraftOption[]): number {
  const used = new Set(drafts.map((d) => d.color))
  for (let i = 0; i < TASK_COLOR_VARS.length; i++) if (!used.has(i)) return i
  return drafts.length % TASK_COLOR_VARS.length
}

export function addOption(drafts: DraftOption[], name: string, key: string): DraftOption[] {
  return [...drafts, { key, name, color: nextColor(drafts), hidden: false }]
}

export function updateOption(
  drafts: DraftOption[],
  key: string,
  patch: Partial<Pick<DraftOption, 'name' | 'color' | 'hidden'>>,
): DraftOption[] {
  return drafts.map((d) => (d.key === key ? { ...d, ...patch } : d))
}

/** Shift an option up (-1) or down (+1); out-of-range moves are no-ops. */
export function moveOption(drafts: DraftOption[], key: string, delta: -1 | 1): DraftOption[] {
  const i = drafts.findIndex((d) => d.key === key)
  const j = i + delta
  if (i < 0 || j < 0 || j >= drafts.length) return drafts
  const next = [...drafts]
  ;[next[i], next[j]] = [next[j], next[i]]
  return next
}

/** A message for the first problem, or null when the list can be sent. */
export function validateOptions(drafts: DraftOption[]): string | null {
  if (drafts.length > MAX_OPTIONS) return `At most ${MAX_OPTIONS} options`
  for (const d of drafts) {
    const n = d.name.trim().length
    if (n === 0) return 'Option names cannot be empty'
    if (n > MAX_NAME_LENGTH) return `Option names are at most ${MAX_NAME_LENGTH} characters`
  }
  return null
}

/** The full list for a request: every option, hidden ones included, ids kept. */
export function optionInputs(drafts: DraftOption[]): FieldOptionInput[] {
  return drafts.map((d) => ({
    ...(d.id !== undefined ? { id: d.id } : {}),
    name: d.name.trim(),
    color: d.color,
    hidden: d.hidden,
  }))
}
