import { describe, expect, it } from 'vitest'

import type { AveryEvent } from '../api/types'
import { formatDueDate, latestEventEndDate } from './taskGroups'

/** Every field an `AveryEvent` needs, with sane defaults. */
function makeEvent(overrides: Partial<AveryEvent> & { id: number; task_id: number }): AveryEvent {
  return {
    title: `Event ${overrides.id}`,
    start_at: '2026-08-12T09:00:00',
    end_at: '2026-08-12T10:00:00',
    tag_ids: [],
    source: 'manual',
    routine_block_id: null,
    external_id: null,
    all_day: false,
    notes: '',
    kind: 'event',
    completed_at: null,
    ...overrides,
  }
}

describe('latestEventEndDate', () => {
  it('returns null for an empty list', () => {
    expect(latestEventEndDate([])).toBeNull()
  })

  it('returns the YYYY-MM-DD of the latest end_at among several events', () => {
    const events = [
      makeEvent({ id: 1, task_id: 1, end_at: '2026-08-12T10:00:00' }),
      makeEvent({ id: 2, task_id: 1, end_at: '2026-08-20T09:00:00' }),
      makeEvent({ id: 3, task_id: 1, end_at: '2026-08-15T23:00:00' }),
    ]
    expect(latestEventEndDate(events)).toBe('2026-08-20')
  })
})

describe('formatDueDate', () => {
  it('formats as "Mon D, Ddd"', () => {
    expect(formatDueDate('2026-08-12')).toBe('Aug 12, Wed')
  })

  it('handles a different month/weekday combination', () => {
    expect(formatDueDate('2026-01-01')).toBe('Jan 1, Thu')
  })
})
