import type { RoutineBlock } from '../api/types'
import { diffBlock } from '../hooks/useRoutine'

/**
 * A routine's blocks as edited locally, before Save.
 *
 * Unsaved blocks carry NEGATIVE temporary ids (-1, -2, …) so every existing block
 * component — keyed and addressed by `id` — renders them unchanged. Saving sends the
 * whole set (`toBlocksPayload`): an entry with an id updates that block, one without
 * creates it, and a saved block missing from the set is deleted server-side.
 * Spec: docs/superpowers/specs/2026-12-01-routine-draft-apply-design.md
 */
export interface RoutineDraft {
  saved: RoutineBlock[]
  blocks: RoutineBlock[]
  nextTempId: number
}

export type BlockFields = Pick<RoutineBlock, 'days' | 'start_time' | 'end_time' | 'task_name' | 'tag_ids'>

export type BlockPayload = BlockFields & { id?: number; sort_order: number }

export function draftFrom(saved: RoutineBlock[]): RoutineDraft {
  return { saved, blocks: saved, nextTempId: -1 }
}

export function addBlock(d: RoutineDraft, fields: BlockFields, routineId: number): RoutineDraft {
  const sortOrder = d.blocks.reduce((max, b) => Math.max(max, b.sort_order), -1) + 1
  const block: RoutineBlock = { id: d.nextTempId, routine_id: routineId, sort_order: sortOrder, ...fields }
  return { ...d, blocks: [...d.blocks, block], nextTempId: d.nextTempId - 1 }
}

export function editBlock(d: RoutineDraft, id: number, fields: BlockFields): RoutineDraft {
  return { ...d, blocks: d.blocks.map((b) => (b.id === id ? { ...b, ...pick(fields) } : b)) }
}

export function removeBlock(d: RoutineDraft, id: number): RoutineDraft {
  return { ...d, blocks: d.blocks.filter((b) => b.id !== id) }
}

/** Different from what is saved: a new block, a missing one, or any field changed —
 *  "changed" meaning exactly what the single-block editor already treats as a
 *  change (`diffBlock`: days and tags compared as sets). */
export function isDirty(d: RoutineDraft): boolean {
  if (d.blocks.some((b) => b.id < 0)) return true
  if (d.saved.some((s) => !d.blocks.some((b) => b.id === s.id))) return true
  const savedById = new Map(d.saved.map((s) => [s.id, s]))
  return d.blocks.some((b) => {
    const original = savedById.get(b.id)
    return original !== undefined && Object.keys(diffBlock(original, b)).length > 0
  })
}

export function toBlocksPayload(d: RoutineDraft): BlockPayload[] {
  return d.blocks.map((b) => ({
    ...(b.id > 0 ? { id: b.id } : {}),
    ...pick(b),
    sort_order: b.sort_order,
  }))
}

function pick(b: BlockFields): BlockFields {
  return {
    days: b.days,
    start_time: b.start_time,
    end_time: b.end_time,
    task_name: b.task_name,
    tag_ids: b.tag_ids,
  }
}
