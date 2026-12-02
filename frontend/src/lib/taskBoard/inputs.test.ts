import { describe, expect, it } from 'vitest'
import { groupPreset, manualLastId, isCompleteDate, normalizeNewTitle, parseMinutesInput, parseNumberInput, shouldCommitDate } from './inputs'

describe('normalizeNewTitle', () => {
  it('rejects blank titles', () => {
    expect(normalizeNewTitle('')).toBeNull()
    expect(normalizeNewTitle('   ')).toBeNull()
    expect(normalizeNewTitle('\n')).toBeNull()
  })
  it('trims a real title', () => {
    expect(normalizeNewTitle('  Write spec \n')).toBe('Write spec')
  })
})

describe('parseNumberInput', () => {
  it('accepts decimals and negatives, rejects commas and non-finite', () => {
    expect(parseNumberInput('1.5')).toBe(1.5)
    expect(parseNumberInput('-2')).toBe(-2)
    expect(parseNumberInput('0')).toBe(0)
    expect(parseNumberInput('1,5')).toBe('invalid')
    expect(parseNumberInput('abc')).toBe('invalid')
    expect(parseNumberInput('Infinity')).toBe('invalid')
    expect(parseNumberInput('NaN')).toBe('invalid')
  })
  it('treats empty or whitespace as a clear', () => {
    expect(parseNumberInput('')).toBeNull()
    expect(parseNumberInput('  ')).toBeNull()
  })
})

describe('groupPreset', () => {
  it('presets nothing without a drop target', () => {
    expect(groupPreset(null)).toEqual({})
  })
  it('category: the tag, or none for Uncategorised', () => {
    expect(groupPreset({ kind: 'category', tagId: 4 })).toEqual({ tag_ids: [4] })
    expect(groupPreset({ kind: 'category', tagId: null })).toEqual({ tag_ids: [] })
  })
  it('option: the custom field value, nothing for "no value"', () => {
    expect(groupPreset({ kind: 'option', fieldId: 7, optionId: 'a' })).toEqual({ custom_fields: { '7': 'a' } })
    expect(groupPreset({ kind: 'option', fieldId: 7, optionId: null })).toEqual({})
  })
  it('priority', () => {
    expect(groupPreset({ kind: 'priority', priority: 'high' })).toEqual({ priority: 'high' })
  })
})

describe('parseMinutesInput', () => {
  it('accepts whole non-negative minutes and empty', () => {
    expect(parseMinutesInput('90')).toBe(90)
    expect(parseMinutesInput('')).toBeNull()
  })
  it('rejects fractions, negatives and junk', () => {
    expect(parseMinutesInput('1.5')).toBe('invalid')
    expect(parseMinutesInput('-5')).toBe('invalid')
    expect(parseMinutesInput('1h')).toBe('invalid')
  })
})

describe('isCompleteDate', () => {
  it('accepts a finished date', () => {
    expect(isCompleteDate('2026-12-25')).toBe(true)
  })
  it('treats a partially typed year as incomplete', () => {
    expect(isCompleteDate('0002-12-25')).toBe(false)
    expect(isCompleteDate('0202-12-25')).toBe(false)
    expect(isCompleteDate('20261-12-25')).toBe(false)
  })
  it('rejects empty, malformed and impossible dates', () => {
    expect(isCompleteDate('')).toBe(false)
    expect(isCompleteDate('2026-13-01')).toBe(false)
    expect(isCompleteDate('2026-02-30')).toBe(false)
  })
})

describe('shouldCommitDate', () => {
  it('commits a complete, changed date', () => {
    expect(shouldCommitDate('2026-03-14', '2026-12-25')).toBe(true)
    expect(shouldCommitDate('2026-03-14', '')).toBe(true)
  })
  it('does not commit an unchanged date', () => {
    expect(shouldCommitDate('2026-12-25', '2026-12-25')).toBe(false)
  })
  it('does not commit a partial date', () => {
    expect(shouldCommitDate('0002-12-25', '2026-12-25')).toBe(false)
  })
  it('does not commit an empty draft over a stored value', () => {
    expect(shouldCommitDate('', '2026-12-25')).toBe(false)
  })
})

describe('manualLastId', () => {
  it('is null for an empty group', () => {
    expect(manualLastId([])).toBeNull()
  })
  it('picks the highest sort_order regardless of display order', () => {
    expect(manualLastId([{ id: 1, sort_order: 5 }, { id: 2, sort_order: 9 }, { id: 3, sort_order: 2 }])).toBe(2)
  })
})
