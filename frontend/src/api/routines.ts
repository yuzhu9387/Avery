import type { ApplyRequest } from '../lib/applyScope'
import type { BlockPayload } from '../lib/routineDraft'
import type { NewRoutine, PreviewResult, ReplaceBlocksResult, Routine, RoutineBlock } from './types'
import { apiGet, apiSend } from './client'

export interface MaterializeResult {
  week_start: string
  created: number
  skipped_days: string[]
}

export const listRoutines = () => apiGet<Routine[]>('/routines')

export const getActiveRoutine = () => apiGet<Routine>('/routines/active')

// `NewRoutine` rather than `Partial<Routine>`: `copy_blocks_from_active` is a
// request-only instruction, not a field a routine has.
export const createRoutine = (body: NewRoutine) => apiSend<Routine>('POST', '/routines', body)

export const updateRoutine = (id: number, body: Partial<Routine>) =>
  apiSend<Routine>('PATCH', `/routines/${id}`, body)

export const deleteRoutine = (id: number) => apiSend<void>('DELETE', `/routines/${id}`)

export const createBlock = (routineId: number, body: Partial<RoutineBlock>) =>
  apiSend<RoutineBlock>('POST', `/routines/${routineId}/blocks`, body)

export const updateBlock = (id: number, body: Partial<RoutineBlock>) =>
  apiSend<RoutineBlock>('PATCH', `/routine-blocks/${id}`, body)

export const deleteBlock = (id: number) => apiSend<void>('DELETE', `/routine-blocks/${id}`)

/** Save a routine draft: `blocks` becomes the complete set; `apply` (active routine
 *  only) carries the change onto already-generated weeks, in one transaction. */
export const replaceBlocks = (
  routineId: number,
  body: { blocks: BlockPayload[]; apply: ApplyRequest | null },
) => apiSend<ReplaceBlocksResult>('PUT', `/routines/${routineId}/blocks`, body)

export const previewWeek = (day: string) =>
  apiGet<PreviewResult>(`/routines/active/preview/${day}`)

export const materializeWeek = (day: string) =>
  apiSend<MaterializeResult>('POST', `/weeks/${day}/materialize`)
