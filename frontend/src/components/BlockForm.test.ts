import { describe, expect, it } from 'vitest'

import { toBlockFields } from './BlockForm'

const base = { days: [3, 1], startTime: '09:00', endTime: '10:00', taskName: ' Deep work ', tagIds: [2] }

describe('toBlockFields', () => {
  it('turns a valid form into block fields: sorted days, trimmed name, seconds on times', () => {
    expect(toBlockFields(base)).toEqual({
      days: [1, 3],
      start_time: '09:00:00',
      end_time: '10:00:00',
      task_name: 'Deep work',
      tag_ids: [2],
    })
  })

  it('keeps an overnight block (end before start)', () => {
    expect(toBlockFields({ ...base, startTime: '23:00', endTime: '07:00' })?.end_time).toBe('07:00:00')
  })

  it.each([
    ['a blank name', { taskName: '   ' }],
    ['no days', { days: [] }],
    ['a zero-length span', { endTime: '09:00' }],
  ])('returns null for %s, so it never reaches the draft', (_label, patch) => {
    expect(toBlockFields({ ...base, ...patch })).toBeNull()
  })
})
