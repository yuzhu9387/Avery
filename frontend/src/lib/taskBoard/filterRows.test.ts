import { describe, expect, it } from 'vitest'
import type { FilterCondition } from '../../api/types'
import { boardFields } from './fields'
import {
  changeField, changeOp, clampN, dateModeValue, filterableFields, filtersToPersist, isActiveRow,
  newRow, pickItems, rowsFromStored, togglePick, withValue,
} from './filterRows'
import { MAX_TEXT_FILTER_LENGTH } from './filter'
import { mkCtx } from './helpers.testutil'

const fields = boardFields([
  { id: 1, name: 'Notes', type: 'text', options: [], sort_order: 1, hidden: false, created_at: '' },
])
const ctx = mkCtx('2026-12-01')
const f = (key: string) => fields.find((x) => x.key === key)!

describe('rows', () => {
  it('Task ID is not offered', () => {
    expect(filterableFields(fields).map((x) => x.key)).not.toContain('id')
  })
  it('changing field resets op to the first valid one and clears value', () => {
    const r = changeField(withValue({ ...newRow(1), field: 'priority', op: 'none_of' }, ['low']), f('due'))
    expect(r).toEqual({ rid: 1, field: 'due', op: 'is' })
  })
  it('op change keeps the value between valued ops, clears it to/from valueless', () => {
    const base = { rid: 1, field: 'due', op: 'is' as const, value: { kind: 'relative', value: 'today' } }
    expect(changeOp(base, 'before').value).toEqual(base.value)
    expect(changeOp(base, 'empty').value).toBeUndefined()
    expect(changeOp({ ...base, op: 'empty', value: undefined }, 'after').value).toBeUndefined()
  })
})

describe('persisting', () => {
  it('saves only rows the engine would apply, and keeps unseen stored conditions', () => {
    const stored: FilterCondition[] = [
      { field: 'cf:99', op: 'checked' },
      { field: 'id', op: 'eq', value: 3 },
    ]
    const rows = [
      { rid: 1, field: 'priority', op: 'any_of' as const, value: ['high'] },
      { rid: 2, field: 'priority', op: 'any_of' as const },
      { rid: 3, field: '', op: '' as const },
      { rid: 4, field: 'due', op: 'not_empty' as const, value: 'stale' },
    ]
    expect(filtersToPersist(rows, stored, fields, ctx)).toEqual([
      ...stored,
      { field: 'priority', op: 'any_of', value: ['high'] },
      { field: 'due', op: 'not_empty' },
    ])
  })
  it('flags incomplete rows as inactive', () => {
    expect(isActiveRow({ rid: 1, field: 'cf:1', op: 'contains', value: '' }, fields, ctx)).toBe(false)
    expect(isActiveRow({ rid: 1, field: 'cf:1', op: 'contains', value: 'x' }, fields, ctx)).toBe(true)
    expect(isActiveRow(newRow(1), fields, ctx)).toBe(false)
  })
  it('rowsFromStored skips unknown and unfilterable fields', () => {
    let n = 0
    const rows = rowsFromStored(
      [{ field: 'cf:9', op: 'checked' }, { field: 'id', op: 'eq', value: 1 }, { field: 'due', op: 'empty' }],
      fields,
      () => ++n,
    )
    expect(rows).toEqual([{ rid: 1, field: 'due', op: 'empty', value: undefined }])
  })
})

describe('text length cap', () => {
  const row = (n: number) => ({ rid: 1, field: 'cf:1', op: 'contains' as const, value: 'x'.repeat(n) })
  it('a value at the cap is active and persists; one over is inactive and does not', () => {
    expect(isActiveRow(row(MAX_TEXT_FILTER_LENGTH), fields, ctx)).toBe(true)
    expect(filtersToPersist([row(MAX_TEXT_FILTER_LENGTH)], [], fields, ctx)).toHaveLength(1)
    expect(isActiveRow(row(MAX_TEXT_FILTER_LENGTH + 1), fields, ctx)).toBe(false)
    expect(filtersToPersist([row(MAX_TEXT_FILTER_LENGTH + 1)], [], fields, ctx)).toEqual([])
  })
})

describe('picks and dates', () => {
  it('keeps a selected value that is no longer offered, by name else id', () => {
    const items = pickItems([{ value: 'a', label: 'A' }], ['a', 'b', 'c'], (v) => (v === 'b' ? 'Bee' : undefined))
    expect(items.map((i) => i.label)).toEqual(['A', 'Bee', 'c'])
  })
  it('togglePick adds and removes', () => {
    expect(togglePick(['a'], 'b')).toEqual(['a', 'b'])
    expect(togglePick(['a', 'b'], 'a')).toEqual(['b'])
  })
  it('clampN bounds to 1..365', () => {
    expect([clampN(0), clampN(400), clampN(12.9)]).toEqual([1, 365, 12])
  })
  it('dateModeValue defaults n for N-day kinds and drops it otherwise', () => {
    expect(dateModeValue('past_n_days', undefined)).toEqual({ kind: 'relative', value: 'past_n_days', n: 7 })
    expect(dateModeValue('past_n_days', { kind: 'relative', value: 'next_n_days', n: 30 })).toMatchObject({ n: 30 })
    expect(dateModeValue('this_week', { kind: 'relative', value: 'next_n_days', n: 30 })).toEqual({
      kind: 'relative', value: 'this_week',
    })
    expect(dateModeValue('exact', undefined)).toEqual({ kind: 'exact', date: '' })
  })
})
