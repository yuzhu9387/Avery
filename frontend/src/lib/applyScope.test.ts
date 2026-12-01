import { describe, expect, it } from 'vitest'

import { rangeError, toApplyRequest } from './applyScope'

describe('toApplyRequest', () => {
  it('maps the two open-ended scopes without dates', () => {
    expect(toApplyRequest({ kind: 'all' })).toEqual({ scope: 'all' })
    expect(toApplyRequest({ kind: 'from_today' })).toEqual({ scope: 'from_today' })
  })

  it('carries start and end for a custom range', () => {
    expect(toApplyRequest({ kind: 'range', start: '2026-12-01', end: '2026-12-14' })).toEqual({
      scope: 'range',
      start: '2026-12-01',
      end: '2026-12-14',
    })
  })
})

describe('rangeError', () => {
  it('asks for both dates when either is missing', () => {
    expect(rangeError('', '2026-12-14')).toBe('Pick both dates.')
    expect(rangeError('2026-12-01', '')).toBe('Pick both dates.')
  })

  it('rejects an end before the start', () => {
    expect(rangeError('2026-12-14', '2026-12-01')).toBe('End must be on or after start.')
  })

  it('accepts a same-day or forward range', () => {
    expect(rangeError('2026-12-01', '2026-12-01')).toBeNull()
    expect(rangeError('2026-12-01', '2026-12-14')).toBeNull()
  })
})
