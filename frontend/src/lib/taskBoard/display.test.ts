import { describe, expect, it } from 'vitest'
import { formatEstimate, formatShortDay, formatStamp } from './display'

describe('formatEstimate', () => {
  it('reads as hours and minutes', () => {
    expect(formatEstimate(90)).toBe('1h 30m')
    expect(formatEstimate(45)).toBe('45m')
    expect(formatEstimate(120)).toBe('2h')
  })
  it('shows a dash when unset', () => {
    expect(formatEstimate(null)).toBe('—')
  })
})

describe('formatStamp', () => {
  it('shows the date and the time of day', () => {
    expect(formatStamp('2026-11-01T09:05:00')).toBe('Nov 1, Sun 09:05')
  })
})

describe('formatShortDay', () => {
  it('drops the weekday', () => {
    expect(formatShortDay('2026-11-25')).toBe('Nov 25')
    expect(formatShortDay('2026-12-01')).toBe('Dec 1')
  })
})
