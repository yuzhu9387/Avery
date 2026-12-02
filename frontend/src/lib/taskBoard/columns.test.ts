import { describe, expect, it } from 'vitest'
import { boardFields } from './fields'
import { moveColumn, panelOrder, toggleColumn } from './columns'

describe('toggleColumn', () => {
  it('appends on, once', () => {
    expect(toggleColumn(['a'], 'b', true)).toEqual(['a', 'b'])
    expect(toggleColumn(['a', 'b'], 'b', true)).toEqual(['a', 'b'])
  })
  it('removes off, and ignores absent keys', () => {
    expect(toggleColumn(['a', 'b', 'c'], 'b', false)).toEqual(['a', 'c'])
    expect(toggleColumn(['a'], 'z', false)).toEqual(['a'])
  })
  it('does not mutate', () => {
    const cols = ['a']
    toggleColumn(cols, 'b', true)
    expect(cols).toEqual(['a'])
  })
})

describe('moveColumn', () => {
  it('moves down to land after the target', () => {
    expect(moveColumn(['a', 'b', 'c'], 'a', 'c')).toEqual(['b', 'c', 'a'])
  })
  it('moves up to land before the target', () => {
    expect(moveColumn(['a', 'b', 'c'], 'c', 'a')).toEqual(['c', 'a', 'b'])
  })
  it('swaps neighbours', () => {
    expect(moveColumn(['a', 'b'], 'a', 'b')).toEqual(['b', 'a'])
  })
  it('ignores same or unknown keys', () => {
    const cols = ['a', 'b']
    expect(moveColumn(cols, 'a', 'a')).toBe(cols)
    expect(moveColumn(cols, 'a', 'x')).toBe(cols)
    expect(moveColumn(cols, 'x', 'a')).toBe(cols)
  })
})

describe('panelOrder', () => {
  const fields = boardFields([])
  it('lists visible fields in column order, then the rest in field order', () => {
    const { visible, hidden } = panelOrder(fields, ['priority', 'due'])
    expect(visible.map((f) => f.key)).toEqual(['priority', 'due'])
    expect(hidden.map((f) => f.key)).toEqual([
      'start', 'category', 'estimate', 'created', 'completed', 'modified', 'id',
    ])
  })
  it('drops unknown and duplicate keys', () => {
    const { visible } = panelOrder(fields, ['cf:9', 'due', 'due'])
    expect(visible.map((f) => f.key)).toEqual(['due'])
  })
  it('with no columns everything is hidden', () => {
    const { visible, hidden } = panelOrder(fields, [])
    expect(visible).toEqual([])
    expect(hidden).toHaveLength(fields.length)
  })
})
