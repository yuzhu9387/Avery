import type {
  CheckinDecision,
  Plan,
  PlanCheckin,
  PlanCriterion,
  PlanDetail,
  PlanItem,
  PlanOutcome,
  PlanPhase,
} from './types'
import { apiGet, apiSend } from './client'

/** A criterion or phase on its way to the server: no id means a new one. */
export type CriterionInput = Partial<Pick<PlanCriterion, 'id' | 'result' | 'actual'>> & {
  text: string
}
export type PhaseInput = Omit<PlanPhase, 'id'> & { id?: string }

export interface ItemInput {
  day: string
  start_time?: string | null
  duration_minutes?: number | null
  kind?: PlanItem['kind']
  label?: string
  title?: string
  detail?: string
  sort_order?: number
}

export interface PlanInput {
  title: string
  goal?: string
  why?: string
  start_date?: string | null
  end_date?: string | null
  tag_ids?: number[]
  default_start_time?: string | null
  default_minutes?: number | null
  criteria?: CriterionInput[]
  phases?: PhaseInput[]
  items?: ItemInput[]
  status?: 'draft' | 'done'
  outcome?: PlanOutcome | null
  closed_on?: string | null
  retro?: string
}

export type PlanPatch = Partial<Omit<PlanInput, 'items' | 'status' | 'outcome' | 'closed_on'>>

export type ItemPatch = Partial<ItemInput> & { result?: string; skipped?: boolean }

export interface ScheduleInput {
  phase_id?: string
  item_ids?: number[]
  default_start_time?: string
  default_minutes?: number
}

export interface FinishInput {
  outcome: PlanOutcome
  criteria: { id: string; result: 'met' | 'missed'; actual: string }[]
  retro: string
  closed_on?: string
}

export const listPlans = () => apiGet<Plan[]>('/plans')
export const getPlan = (id: number) => apiGet<PlanDetail>(`/plans/${id}`)
export const createPlan = (body: PlanInput) => apiSend<Plan>('POST', '/plans', body)
export const updatePlan = (id: number, body: PlanPatch) =>
  apiSend<Plan>('PATCH', `/plans/${id}`, body)
export const deletePlan = (id: number) =>
  apiSend<{ cards_removed: number; tasks_archived: number }>('DELETE', `/plans/${id}`)
export const schedulePlan = (id: number, body: ScheduleInput) =>
  apiSend<PlanDetail>('POST', `/plans/${id}/schedule`, body)
export const shiftPlan = (id: number, body: { days: number; from_day?: string }) =>
  apiSend<PlanDetail>('POST', `/plans/${id}/shift`, body)
export const finishPlan = (id: number, body: FinishInput) =>
  apiSend<PlanDetail>('POST', `/plans/${id}/finish`, body)
export const reopenPlan = (id: number) => apiSend<PlanDetail>('POST', `/plans/${id}/reopen`)

export const addPlanItems = (planId: number, body: ItemInput | ItemInput[]) =>
  apiSend<PlanItem[]>('POST', `/plans/${planId}/items`, body)
export const updatePlanItem = (id: number, body: ItemPatch) =>
  apiSend<PlanItem>('PATCH', `/plan-items/${id}`, body)
export const deletePlanItem = (id: number) => apiSend<void>('DELETE', `/plan-items/${id}`)

export const addCheckin = (
  planId: number,
  body: { note: string; decision: CheckinDecision; day?: string },
) => apiSend<PlanCheckin>('POST', `/plans/${planId}/checkins`, body)
export const updateCheckin = (id: number, body: { note?: string; decision?: CheckinDecision }) =>
  apiSend<PlanCheckin>('PATCH', `/plan-checkins/${id}`, body)
export const deleteCheckin = (id: number) => apiSend<void>('DELETE', `/plan-checkins/${id}`)
