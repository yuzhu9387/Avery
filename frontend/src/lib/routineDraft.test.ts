import { describe, expect, it } from 'vitest'

import type { RoutineBlock } from '../api/types'
import { addBlock, draftFrom, editBlock, isDirty, removeBlock, toBlocksPayload } from './routineDraft'

const GYM: RoutineBlock = {
  id: 5,
  routine_id: 1,
  days: [1, 2, 3, 4, 5],
  start_time: '09:00:00',
  end_time: '10:00:00',
  task_name: 'Gym',
  tag_ids: [],
  sort_order: 0,
}
const FIELDS = { days: [6], start_time: '08:00:00', end_time: '09:00:00', task_name: 'Run', tag_ids: [] }

describe('routine draft', () => {
  it('starts clean', () => {
    expect(isDirty(draftFrom([GYM]))).toBe(false)
  })

  it('an added block is dirty and saved without an id', () => {
    const d = addBlock(draftFrom([GYM]), FIELDS, 1)
    expect(isDirty(d)).toBe(true)
    const payload = toBlocksPayload(d)
    expect(payload).toHaveLength(2)
    expect(payload[1]).not.toHaveProperty('id')
    expect(payload[1].task_name).toBe('Run')
    expect(payload[0].id).toBe(5)
  })

  it('two adds get distinct negative temporary ids', () => {
    const d = addBlock(addBlock(draftFrom([GYM]), FIELDS, 1), FIELDS, 1)
    expect(d.blocks.map((b) => b.id)).toEqual([5, -1, -2])
  })

  it('editing back to the saved values is clean again', () => {
    const changed = editBlock(draftFrom([GYM]), 5, { ...GYM, start_time: '18:00:00' })
    expect(isDirty(changed)).toBe(true)
    expect(isDirty(editBlock(changed, 5, { ...GYM }))).toBe(false)
  })

  it('removing a saved block is dirty and drops it from the payload', () => {
    const d = removeBlock(draftFrom([GYM]), 5)
    expect(isDirty(d)).toBe(true)
    expect(toBlocksPayload(d)).toEqual([])
  })

  it('removing an unsaved block restores a clean draft', () => {
    const added = addBlock(draftFrom([GYM]), FIELDS, 1)
    expect(isDirty(removeBlock(added, -1))).toBe(false)
  })

  it('compares days as a set', () => {
    expect(isDirty(editBlock(draftFrom([GYM]), 5, { ...GYM, days: [5, 4, 3, 2, 1] }))).toBe(false)
  })
})
