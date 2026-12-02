import { describe, expect, it } from 'vitest'
import type { FieldOption } from '../../api/types'
import {
  addOption, draftsFromOptions, moveOption, nextColor, optionInputs, updateOption, validateOptions,
} from './options'

const opts: FieldOption[] = [
  { id: 'a', name: 'A', color: 0, hidden: false },
  { id: 'b', name: 'B', color: 1, hidden: true },
]
const drafts = draftsFromOptions(opts)

describe('nextColor', () => {
  it('picks the first unused index', () => {
    expect(nextColor(drafts)).toBe(2)
    expect(nextColor([])).toBe(0)
  })
  it('fills gaps left by recolouring', () => {
    expect(nextColor(updateOption(drafts, 'a', { color: 5 }))).toBe(0)
  })
  it('cycles once all eight are used', () => {
    let d = drafts
    for (let i = 0; i < 6; i++) d = addOption(d, `n${i}`, `k${i}`)
    expect(d.map((x) => x.color)).toEqual([0, 1, 2, 3, 4, 5, 6, 7])
    expect(nextColor(d)).toBe(0)
    d = addOption(d, 'x', 'kx')
    expect(d[8].color).toBe(0)
    expect(nextColor(d)).toBe(1 /* 9 options % 8 */)
  })
})

describe('edits', () => {
  it('addOption appends a visible option without an id', () => {
    const d = addOption(drafts, 'C', 'new-1')
    expect(d[2]).toEqual({ key: 'new-1', name: 'C', color: 2, hidden: false })
    expect(d[2].id).toBeUndefined()
  })
  it('updateOption touches only the keyed option', () => {
    const d = updateOption(drafts, 'b', { hidden: false, name: 'B2' })
    expect(d[0]).toBe(drafts[0])
    expect(d[1]).toMatchObject({ name: 'B2', hidden: false, id: 'b' })
  })
  it('moveOption shifts and clamps at the ends', () => {
    expect(moveOption(drafts, 'b', -1).map((d) => d.key)).toEqual(['b', 'a'])
    expect(moveOption(drafts, 'a', 1).map((d) => d.key)).toEqual(['b', 'a'])
    expect(moveOption(drafts, 'a', -1)).toBe(drafts)
    expect(moveOption(drafts, 'b', 1)).toBe(drafts)
  })
})

describe('validateOptions', () => {
  it('accepts a normal list', () => {
    expect(validateOptions(drafts)).toBeNull()
  })
  it('rejects blank and over-long names', () => {
    expect(validateOptions(updateOption(drafts, 'a', { name: '   ' }))).toMatch(/empty/)
    expect(validateOptions(updateOption(drafts, 'a', { name: 'x'.repeat(65) }))).toMatch(/64/)
    expect(validateOptions(updateOption(drafts, 'a', { name: 'x'.repeat(64) }))).toBeNull()
  })
  it('measures the trimmed name', () => {
    expect(validateOptions(updateOption(drafts, 'a', { name: ` ${'x'.repeat(64)} ` }))).toBeNull()
  })
  it('caps the count at 100', () => {
    const many = Array.from({ length: 101 }, (_, i) => ({ key: `k${i}`, name: 'n', color: 0, hidden: false }))
    expect(validateOptions(many)).toMatch(/100/)
    expect(validateOptions(many.slice(0, 100))).toBeNull()
  })
})

describe('optionInputs', () => {
  it('keeps every option, hidden included, with ids; trims names; omits id on new ones', () => {
    const d = addOption(updateOption(drafts, 'a', { name: '  A2 ' }), ' C ', 'new-1')
    expect(optionInputs(d)).toEqual([
      { id: 'a', name: 'A2', color: 0, hidden: false },
      { id: 'b', name: 'B', color: 1, hidden: true },
      { name: 'C', color: 2, hidden: false },
    ])
  })
})
