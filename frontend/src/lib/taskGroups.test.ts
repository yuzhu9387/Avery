import { describe, expect, it } from 'vitest'

import { formatDueDate } from './taskGroups'

describe('formatDueDate', () => {
  it('formats as "Mon D, Ddd"', () => {
    expect(formatDueDate('2026-08-12')).toBe('Aug 12, Wed')
  })

  it('handles a different month/weekday combination', () => {
    expect(formatDueDate('2026-01-01')).toBe('Jan 1, Thu')
  })
})
