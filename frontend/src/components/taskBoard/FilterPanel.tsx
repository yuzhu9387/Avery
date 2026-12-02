import { useRef, useState } from 'react'

import type { FilterCondition, FilterOp, Priority } from '../../api/types'
import { useTags } from '../../hooks/useTags'
import type { BoardContext } from '../../lib/taskBoard/derive'
import type { BoardField } from '../../lib/taskBoard/fields'
import { MAX_TEXT_FILTER_LENGTH, operatorsFor } from '../../lib/taskBoard/filter'
import {
  changeField, changeOp, filterableFields, filtersToPersist, isActiveRow, needsValue, newRow,
  pickItems, rowsFromStored, togglePick, withValue,
  type DraftRow, type PickItem,
} from '../../lib/taskBoard/filterRows'
import { DateValueInput } from './DateValueInput'

const CONTROL = 'rounded-[6px] border border-line bg-surface px-2 py-1 text-sm text-ink'

const OP_LABELS: Record<FilterOp, string> = {
  is: 'is',
  before: 'is before',
  after: 'is after',
  empty: 'is empty',
  not_empty: 'is not empty',
  any_of: 'is any of',
  none_of: 'is none of',
  contains_any: 'contains any of',
  contains_none: 'contains none of',
  contains: 'contains',
  not_contains: 'does not contain',
  eq: '=',
  ne: '≠',
  gt: '>',
  lt: '<',
  checked: 'is checked',
  unchecked: 'is unchecked',
}

const PRIORITIES: Array<{ value: Priority; label: string }> = [
  { value: 'high', label: 'High' },
  { value: 'normal', label: 'Normal' },
  { value: 'low', label: 'Low' },
]

function MultiPick({
  items,
  selected,
  onChange,
}: {
  items: PickItem[]
  selected: Array<string | number>
  onChange: (v: Array<string | number>) => void
}) {
  if (items.length === 0) return <span className="text-xs text-ink-faint">No options</span>
  return (
    <div className="flex flex-wrap gap-1">
      {items.map((i) => {
        const on = selected.includes(i.value)
        return (
          <button
            key={i.value}
            type="button"
            aria-pressed={on}
            onClick={() => onChange(togglePick(selected, i.value))}
            className={`rounded-full border px-2 py-0.5 text-xs ${
              on ? 'border-line-strong bg-[var(--pale)] text-ink' : 'border-line text-ink-muted hover:text-ink'
            }`}
          >
            {i.label}
          </button>
        )
      })}
    </div>
  )
}

function ValueEditor({
  row,
  field,
  onChange,
}: {
  row: DraftRow
  field: BoardField
  onChange: (v: unknown) => void
}) {
  const tags = useTags(true)
  const selected = Array.isArray(row.value) ? (row.value as Array<string | number>) : []
  switch (field.kind) {
    case 'date':
      return <DateValueInput value={row.value as never} onChange={onChange} />
    case 'priority':
      return (
        <MultiPick
          items={pickItems(PRIORITIES, selected, () => undefined)}
          selected={selected}
          onChange={(v) => onChange(v.length ? v : undefined)}
        />
      )
    case 'category': {
      const all = tags.data ?? []
      const offered = all.filter((t) => !t.archived).map((t) => ({ value: t.id, label: t.name }))
      const nameOf = (v: string | number) => all.find((t) => t.id === v)?.name
      return (
        <MultiPick
          items={pickItems(offered, selected, nameOf)}
          selected={selected}
          onChange={(v) => onChange(v.length ? v : undefined)}
        />
      )
    }
    case 'single_select':
    case 'multi_select': {
      const options = field.custom?.options ?? []
      const offered = options.filter((o) => !o.hidden).map((o) => ({ value: o.id, label: o.name }))
      const nameOf = (v: string | number) => options.find((o) => o.id === v)?.name
      return (
        <MultiPick
          items={pickItems(offered, selected, nameOf)}
          selected={selected}
          onChange={(v) => onChange(v.length ? v : undefined)}
        />
      )
    }
    case 'text':
      return (
        <input
          type="text"
          maxLength={MAX_TEXT_FILTER_LENGTH}
          aria-label="Value"
          className={`${CONTROL} w-full min-w-0`}
          value={typeof row.value === 'string' ? row.value : ''}
          onChange={(e) => onChange(e.target.value === '' ? undefined : e.target.value)}
        />
      )
    case 'number':
      return (
        <input
          type="number"
          aria-label="Value"
          className={`${CONTROL} w-24 min-w-0 max-w-full`}
          value={typeof row.value === 'number' ? row.value : ''}
          onChange={(e) => onChange(Number.isNaN(e.target.valueAsNumber) ? undefined : e.target.valueAsNumber)}
        />
      )
    default:
      return null
  }
}

/**
 * The filter popover body. Rows are a local draft; only rows the engine would apply
 * are saved, the rest stay here muted. Stored conditions on fields that are no longer
 * offered are not shown but are kept in what gets saved.
 */
export function FilterPanel({
  filters,
  fields,
  ctx,
  onChange,
}: {
  filters: FilterCondition[]
  fields: BoardField[]
  ctx: BoardContext
  onChange: (filters: FilterCondition[]) => void
}) {
  const rid = useRef(0)
  const nextRid = () => ++rid.current
  const [rows, setRows] = useState<DraftRow[]>(() => rowsFromStored(filters, fields, nextRid))
  const offered = filterableFields(fields)

  const commit = (next: DraftRow[]) => {
    setRows(next)
    const out = filtersToPersist(next, filters, fields, ctx)
    if (JSON.stringify(out) !== JSON.stringify(filters)) onChange(out)
  }
  const update = (r: DraftRow, next: DraftRow) => commit(rows.map((x) => (x.rid === r.rid ? next : x)))

  return (
    <div className="w-[37rem] max-w-[calc(100vw-2rem)] px-3 py-2">
      <div className="mb-2 flex items-center justify-between">
        <h2 className="text-sm font-medium text-ink">Filter</h2>
        <button
          type="button"
          disabled={rows.length === 0}
          onClick={() => commit([])}
          className="text-xs text-ink-muted hover:text-ink disabled:opacity-40"
        >
          Clear all
        </button>
      </div>
      <div className="flex flex-col gap-2">
        {rows.map((r) => {
          const field = offered.find((f) => f.key === r.field)
          const active = isActiveRow(r, fields, ctx)
          return (
            <div key={r.rid} className={`flex flex-col gap-1 ${active ? '' : 'opacity-60'}`}>
              {/* Fixed field and operator columns keep rows aligned; the value column
               *  takes the rest and wraps inside itself, so nothing spills out of the panel. */}
              <div className="grid grid-cols-[1rem_minmax(0,9rem)_minmax(0,8.5rem)_minmax(0,1fr)_auto] items-center gap-1.5">
                <span className="text-xs text-ink-faint">If</span>
                <select
                  aria-label="Field"
                  className={`${CONTROL} w-full min-w-0`}
                  value={r.field}
                  onChange={(e) => {
                    const f = offered.find((x) => x.key === e.target.value)
                    if (f) update(r, changeField(r, f))
                  }}
                >
                  <option value="" disabled>
                    Field
                  </option>
                  {offered.map((f) => (
                    <option key={f.key} value={f.key}>
                      {f.label}
                    </option>
                  ))}
                </select>
                {field ? (
                  <select
                    aria-label="Operator"
                    className={`${CONTROL} w-full min-w-0`}
                    value={r.op}
                    onChange={(e) => update(r, changeOp(r, e.target.value as FilterOp))}
                  >
                    {operatorsFor(field.kind).map((op) => (
                      <option key={op} value={op}>
                        {OP_LABELS[op]}
                      </option>
                    ))}
                  </select>
                ) : (
                  <span />
                )}
                <div className="flex min-w-0 flex-wrap items-center gap-1.5">
                  {field && needsValue(r.op) && field.kind !== 'priority' && field.kind !== 'category' &&
                    field.kind !== 'single_select' && field.kind !== 'multi_select' && (
                      <ValueEditor row={r} field={field} onChange={(v) => update(r, withValue(r, v))} />
                    )}
                </div>
                <div className="flex items-center gap-1">
                  {!active && <span className="text-xs text-ink-faint">Incomplete</span>}
                  <button
                    type="button"
                    aria-label="Remove condition"
                    onClick={() => commit(rows.filter((x) => x.rid !== r.rid))}
                    className="px-1 text-ink-faint hover:text-ink"
                  >
                    ×
                  </button>
                </div>
              </div>
              {field && needsValue(r.op) &&
                (field.kind === 'priority' || field.kind === 'category' ||
                  field.kind === 'single_select' || field.kind === 'multi_select') && (
                  <div className="pl-6">
                    <ValueEditor row={r} field={field} onChange={(v) => update(r, withValue(r, v))} />
                  </div>
                )}
            </div>
          )
        })}
      </div>
      <button
        type="button"
        onClick={() => setRows([...rows, newRow(nextRid())])}
        className="mt-2 text-sm text-ink-muted hover:text-ink"
      >
        + Add condition
      </button>
    </div>
  )
}
