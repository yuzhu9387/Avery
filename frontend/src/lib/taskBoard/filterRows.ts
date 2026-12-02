import type { DateFilterValue, FilterCondition, FilterOp, RelativeDateValue } from '../../api/types'
import type { BoardContext } from './derive'
import type { BoardField } from './fields'
import { isActiveCondition, operatorsFor } from './filter'

/** One editable row in the filter panel. `field` is '' until the user picks one. */
export interface DraftRow {
  rid: number
  field: string
  op: FilterOp | ''
  value?: unknown
}

const VALUELESS: FilterOp[] = ['empty', 'not_empty', 'checked', 'unchecked']

export const needsValue = (op: FilterOp | ''): boolean => op !== '' && !VALUELESS.includes(op)

/** Fields the user may filter on (Task ID has no operators, so it is not offered). */
export const filterableFields = (fields: BoardField[]): BoardField[] =>
  fields.filter((f) => operatorsFor(f.kind).length > 0)

export const newRow = (rid: number): DraftRow => ({ rid, field: '', op: '' })

export function changeField(row: DraftRow, field: BoardField): DraftRow {
  return { rid: row.rid, field: field.key, op: operatorsFor(field.kind)[0] }
}

/** Within one field every valued operator shares a value shape, so only valueless <-> valued clears. */
export function changeOp(row: DraftRow, op: FilterOp): DraftRow {
  const keep = needsValue(row.op) && needsValue(op)
  return keep ? { ...row, op } : { rid: row.rid, field: row.field, op }
}

export const withValue = (row: DraftRow, value: unknown): DraftRow => ({ ...row, value })

const toCondition = (row: DraftRow): FilterCondition =>
  needsValue(row.op)
    ? { field: row.field, op: row.op as FilterOp, value: row.value }
    : { field: row.field, op: row.op as FilterOp }

/** Rows for the stored conditions that name a filterable field; the rest stay out of the panel. */
export function rowsFromStored(
  stored: FilterCondition[],
  fields: BoardField[],
  nextRid: () => number,
): DraftRow[] {
  const keys = new Set(filterableFields(fields).map((f) => f.key as string))
  return stored
    .filter((c) => keys.has(c.field))
    .map((c) => ({ rid: nextRid(), field: c.field, op: c.op, value: c.value }))
}

/**
 * What to save: stored conditions the panel does not show (hidden/pruned/unfilterable
 * fields) are kept as they are, followed by every draft row the engine would apply.
 */
export function filtersToPersist(
  rows: DraftRow[],
  stored: FilterCondition[],
  fields: BoardField[],
  ctx: BoardContext,
): FilterCondition[] {
  const keys = new Set(filterableFields(fields).map((f) => f.key as string))
  const unseen = stored.filter((c) => !keys.has(c.field))
  const active = rows.filter((r) => r.field !== '' && r.op !== '').map(toCondition)
  return [...unseen, ...active.filter((c) => isActiveCondition(c, fields, ctx))]
}

export const isActiveRow = (row: DraftRow, fields: BoardField[], ctx: BoardContext): boolean =>
  row.field !== '' && row.op !== '' && isActiveCondition(toCondition(row), fields, ctx)

export interface PickItem {
  value: string | number
  label: string
}

/** Offered items, plus any selected value no longer offered (archived/hidden), shown by name or id. */
export function pickItems(
  offered: PickItem[],
  selected: Array<string | number>,
  nameOf: (v: string | number) => string | undefined,
): PickItem[] {
  const known = new Set(offered.map((o) => o.value))
  const extra = selected
    .filter((v) => !known.has(v))
    .map((v) => ({ value: v, label: nameOf(v) ?? String(v) }))
  return [...offered, ...extra]
}

export function togglePick<T extends string | number>(selected: T[], v: T): T[] {
  return selected.includes(v) ? selected.filter((x) => x !== v) : [...selected, v]
}

export const RELATIVE_LABELS: Record<RelativeDateValue, string> = {
  today: 'Today',
  tomorrow: 'Tomorrow',
  yesterday: 'Yesterday',
  this_week: 'This week',
  last_week: 'Last week',
  next_week: 'Next week',
  this_month: 'This month',
  last_month: 'Last month',
  next_month: 'Next month',
  past_n_days: 'Past N days',
  next_n_days: 'Next N days',
}

export const clampN = (n: number): number => Math.min(365, Math.max(1, Math.trunc(n)))

const hasN = (r: RelativeDateValue) => r === 'past_n_days' || r === 'next_n_days'

/** Switch between exact and a relative choice; the N-day kinds start at 7, others carry no `n`. */
export function dateModeValue(mode: 'exact' | RelativeDateValue, prev: DateFilterValue | undefined): DateFilterValue {
  if (mode === 'exact') return { kind: 'exact', date: prev?.kind === 'exact' ? prev.date : '' }
  if (hasN(mode)) {
    return { kind: 'relative', value: mode, n: prev?.kind === 'relative' && prev.n ? prev.n : 7 }
  }
  return { kind: 'relative', value: mode }
}
